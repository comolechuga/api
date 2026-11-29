import express, { type NextFunction, type Request, type Response } from "express";
import { z } from "zod";
import { innermostActor, requireScope, type AuthedRequest, type TokenVerifier } from "./auth.js";
import type { Config } from "./config.js";
import { openApiDocument } from "./openapi.js";
import { ORDER_STATUSES, type OrderStore } from "./orders.js";
import { listCities, quote, resolveCity, VARIETIES } from "./prices.js";

const newOrderSchema = z.strictObject({
  city: z.string().min(1).max(100),
  variety: z.enum(VARIETIES),
  quantity: z.int().min(1).max(50),
  address: z.string().trim().min(5).max(200),
});

const statusSchema = z.enum(ORDER_STATUSES).optional();

function sendError(res: Response, status: number, error: string, message: string): void {
  res.status(status).json({ error, message });
}

function unknownCity(res: Response, city: string): void {
  sendError(res, 404, "unknown_city", `Unknown city "${city}". Supported cities: ${listCities().join(", ")}.`);
}

/** CORS per contract section 8. Disallowed origins get no CORS headers. */
function cors(origins: readonly string[]) {
  const allowed = new Set(origins);
  return (req: Request, res: Response, next: NextFunction) => {
    res.vary("Origin");
    const origin = req.headers.origin;
    if (origin && allowed.has(origin)) {
      res.set("Access-Control-Allow-Origin", origin);
      res.set("Access-Control-Expose-Headers", "WWW-Authenticate");
    }
    if (req.method === "OPTIONS") {
      if (origin && allowed.has(origin)) {
        res.set("Access-Control-Allow-Methods", "GET, POST, OPTIONS");
        res.set("Access-Control-Allow-Headers", "authorization, content-type");
        res.set("Access-Control-Max-Age", "600");
      }
      res.status(204).end();
      return;
    }
    next();
  };
}

/**
 * One structured line per request, in the Cloud Logging JSON format. Records
 * who acted (sub, client, delegation chain); never tokens or bodies.
 */
function requestLog(req: AuthedRequest, res: Response, next: NextFunction) {
  const started = process.hrtime.bigint();
  res.on("finish", () => {
    const principal = req.principal;
    const entry = {
      severity: res.statusCode >= 500 ? "ERROR" : "INFO",
      message: `${req.method} ${req.path} ${res.statusCode}`,
      method: req.method,
      path: req.path,
      status: res.statusCode,
      latencyMs: Number((process.hrtime.bigint() - started) / 1_000_000n),
      sub: principal?.sub,
      client_id: principal?.clientId,
      actor_chain: principal?.actorChain.length ? principal.actorChain : undefined,
    };
    console.log(JSON.stringify(entry));
  });
  next();
}

export function createApp(config: Config, verifier: TokenVerifier, store: OrderStore): express.Express {
  const app = express();
  app.disable("x-powered-by");
  app.set("trust proxy", true);
  app.use(requestLog);
  app.use(cors(config.corsOrigins));

  // --- Public routes: any Authorization header is ignored. ---------------

  app.get("/healthz", (_req, res) => {
    res.json({ status: "ok" });
  });

  app.get("/openapi.json", (_req, res) => {
    res.json(openApiDocument(config));
  });

  app.get("/v1/cities", (_req, res) => {
    res.json({ cities: listCities() });
  });

  app.get("/v1/prices", (req, res) => {
    const input = typeof req.query.city === "string" ? req.query.city : "";
    if (!input.trim()) {
      sendError(res, 400, "invalid_request", "Query parameter city is required.");
      return;
    }
    const city = resolveCity(input);
    if (!city) return unknownCity(res, input);
    res.json(quote(city));
  });

  // --- Protected routes: ownership is always the token's sub. ------------

  app.get("/v1/orders", requireScope(verifier, "orders:read"), async (req: AuthedRequest, res) => {
    const status = statusSchema.safeParse(req.query.status);
    if (!status.success) {
      sendError(res, 400, "invalid_request", `status must be one of ${ORDER_STATUSES.join(", ")}.`);
      return;
    }
    res.json({ orders: await store.list(req.principal!.sub, status.data) });
  });

  app.get("/v1/orders/:id", requireScope(verifier, "orders:read"), async (req: AuthedRequest, res) => {
    const order = await store.get(req.principal!.sub, String(req.params.id));
    if (!order) {
      sendError(res, 404, "not_found", "Order not found.");
      return;
    }
    res.json({ order });
  });

  app.post(
    "/v1/orders",
    requireScope(verifier, "orders:write"),
    express.json({ limit: "16kb" }),
    async (req: AuthedRequest, res) => {
      const parsed = newOrderSchema.safeParse(req.body);
      if (!parsed.success) {
        const detail = parsed.error.issues.map((issue) => `${issue.path.join(".") || "body"}: ${issue.message}`);
        sendError(res, 400, "invalid_request", `Invalid order: ${detail.join("; ")}.`);
        return;
      }
      const city = resolveCity(parsed.data.city);
      if (!city) return unknownCity(res, parsed.data.city);

      const principal = req.principal!;
      const order = await store.create(
        principal.sub,
        { ...parsed.data, city },
        { clientId: principal.clientId, actor: innermostActor(principal) },
      );
      res.status(201).json({ order });
    },
  );

  app.use((_req, res) => {
    sendError(res, 404, "not_found", "Route not found.");
  });

  // Express 5 forwards rejected promises here. Malformed JSON bodies are 400.
  app.use((error: unknown, _req: Request, res: Response, _next: NextFunction) => {
    const status = (error as { status?: number }).status;
    if (status && status >= 400 && status < 500) {
      sendError(res, 400, "invalid_request", "The request body is not valid JSON or is too large.");
      return;
    }
    console.error(JSON.stringify({ severity: "ERROR", message: "Unhandled error", error: String(error) }));
    sendError(res, 500, "internal_error", "Internal server error.");
  });

  return app;
}

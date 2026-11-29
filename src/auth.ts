/**
 * Bearer token verification and per-route scope checks (contract section 8).
 * Each API validates tokens itself: the caller is the token's `sub`.
 */
import type { NextFunction, Request, Response } from "express";
import { createRemoteJWKSet, jwtVerify, type JWTPayload } from "jose";
import type { Config } from "./config.js";

export const SCOPES = ["orders:read", "orders:write"] as const;
export type Scope = (typeof SCOPES)[number];

/** The authenticated caller, derived only from a verified token. */
export interface Principal {
  sub: string;
  /** `client_id` (RFC 9068), falling back to `azp`. */
  clientId: string;
  /** `act.sub` values from the outermost to the innermost delegation. */
  actorChain: string[];
  scopes: string[];
}

export class TokenVerifier {
  private readonly jwks: ReturnType<typeof createRemoteJWKSet>;

  constructor(private readonly config: Pick<Config, "issuer" | "audience">) {
    this.jwks = createRemoteJWKSet(new URL(".well-known/jwks.json", config.issuer));
  }

  /** Verifies signature (RS256), issuer, audience and expiry. Throws on failure. */
  async verify(token: string): Promise<Principal> {
    const { payload } = await jwtVerify(token, this.jwks, {
      issuer: this.config.issuer,
      audience: this.config.audience,
      algorithms: ["RS256"],
      requiredClaims: ["exp", "sub"],
    });
    return {
      sub: payload.sub!,
      clientId: clientIdOf(payload),
      actorChain: actorChainOf(payload),
      scopes: typeof payload.scope === "string" ? payload.scope.split(" ").filter(Boolean) : [],
    };
  }
}

function clientIdOf(payload: JWTPayload): string {
  const value = payload.client_id ?? payload.azp;
  return typeof value === "string" ? value : "";
}

/** Walks a nested RFC 8693 `act` claim: `{ sub, act: { sub, act: ... } }`. */
export function actorChainOf(payload: JWTPayload): string[] {
  const chain: string[] = [];
  let act = payload.act;
  // Bounded to guard against pathological tokens.
  while (act && typeof act === "object" && chain.length < 10) {
    const { sub } = act as { sub?: unknown };
    if (typeof sub === "string") chain.push(sub);
    act = (act as { act?: unknown }).act;
  }
  return chain;
}

/** Innermost actor: the original client behind a delegation chain. */
export function innermostActor(principal: Principal): string | undefined {
  return principal.actorChain.at(-1);
}

export type AuthedRequest = Request & { principal?: Principal };

function unauthorized(res: Response, withError: boolean): void {
  res
    .status(401)
    .set("WWW-Authenticate", withError ? 'Bearer realm="api", error="invalid_token"' : 'Bearer realm="api"')
    .json({
      error: withError ? "invalid_token" : "unauthorized",
      message: withError ? "The access token is invalid or expired." : "This route requires a bearer token.",
    });
}

/** Requires a valid token carrying `scope`. Sets `req.principal`. */
export function requireScope(verifier: TokenVerifier, scope: Scope) {
  return async (req: AuthedRequest, res: Response, next: NextFunction) => {
    const header = req.headers.authorization;
    if (!header) return unauthorized(res, false);

    const match = /^Bearer +([^ ]+) *$/i.exec(header);
    if (!match) return unauthorized(res, true);

    let principal: Principal;
    try {
      principal = await verifier.verify(match[1]!);
    } catch {
      return unauthorized(res, true);
    }
    req.principal = principal;

    if (!principal.scopes.includes(scope)) {
      res
        .status(403)
        .set("WWW-Authenticate", `Bearer error="insufficient_scope", scope="${scope}"`)
        .json({ error: "insufficient_scope", message: `This route requires the ${scope} scope.` });
      return;
    }
    next();
  };
}

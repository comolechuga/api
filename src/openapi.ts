/** Hand-written OpenAPI 3.1 description of the routes in app.ts (contract section 8). */
import type { Config } from "./config.js";
import { ORDER_STATUSES, SHIPPING_FEE_CLP } from "./orders.js";
import { VARIETIES } from "./prices.js";

const errorResponse = (description: string) => ({
  description,
  content: { "application/json": { schema: { $ref: "#/components/schemas/Error" } } },
});

const authErrors = {
  "401": {
    ...errorResponse("Missing, invalid or expired token."),
    headers: { "WWW-Authenticate": { $ref: "#/components/headers/WWWAuthenticate" } },
  },
  "403": {
    ...errorResponse("The token lacks the required scope."),
    headers: { "WWW-Authenticate": { $ref: "#/components/headers/WWWAuthenticate" } },
  },
};

export function openApiDocument(config: Pick<Config, "issuer" | "audience">) {
  return {
    openapi: "3.1.0",
    info: {
      title: "comolechuga API",
      version: "1.0.0",
      description:
        "Lettuce prices (public) and orders (signed in). Access tokens are Auth0 JWTs with audience " +
        `${config.audience}. Every order belongs to the token's sub.`,
    },
    servers: [{ url: config.audience }],
    paths: {
      "/healthz": {
        get: {
          operationId: "health",
          security: [],
          responses: {
            "200": {
              description: "The service is up.",
              content: {
                "application/json": {
                  schema: {
                    type: "object",
                    required: ["status"],
                    properties: { status: { const: "ok" } },
                  },
                },
              },
            },
          },
        },
      },
      "/v1/cities": {
        get: {
          operationId: "listCities",
          summary: "Supported cities.",
          security: [],
          responses: {
            "200": {
              description: "Canonical city names.",
              content: {
                "application/json": {
                  schema: {
                    type: "object",
                    required: ["cities"],
                    properties: { cities: { type: "array", items: { type: "string" } } },
                  },
                },
              },
            },
          },
        },
      },
      "/v1/prices": {
        get: {
          operationId: "getPrices",
          summary: "Lettuce prices in a city.",
          security: [],
          parameters: [
            {
              name: "city",
              in: "query",
              required: true,
              description: "City name. Matching ignores case, accents and extra spaces.",
              schema: { type: "string" },
            },
          ],
          responses: {
            "200": {
              description: "Unit prices per variety.",
              content: { "application/json": { schema: { $ref: "#/components/schemas/Prices" } } },
            },
            "400": errorResponse("Missing city."),
            "404": errorResponse("Unknown city (error unknown_city). The message lists the supported cities."),
          },
        },
      },
      "/v1/orders": {
        get: {
          operationId: "listOrders",
          summary: "The caller's orders, newest first.",
          security: [{ auth0: ["orders:read"] }],
          parameters: [
            { name: "status", in: "query", required: false, schema: { $ref: "#/components/schemas/OrderStatus" } },
          ],
          responses: {
            "200": {
              description: "Orders of the token's subject.",
              content: {
                "application/json": {
                  schema: {
                    type: "object",
                    required: ["orders"],
                    properties: { orders: { type: "array", items: { $ref: "#/components/schemas/Order" } } },
                  },
                },
              },
            },
            "400": errorResponse("Invalid status."),
            ...authErrors,
          },
        },
        post: {
          operationId: "createOrder",
          summary: "Place an order for the caller.",
          security: [{ auth0: ["orders:write"] }],
          requestBody: {
            required: true,
            content: { "application/json": { schema: { $ref: "#/components/schemas/NewOrder" } } },
          },
          responses: {
            "201": { $ref: "#/components/responses/OrderResponse" },
            "400": errorResponse("Invalid request (error invalid_request)."),
            "404": errorResponse("Unknown city (error unknown_city)."),
            ...authErrors,
          },
        },
      },
      "/v1/orders/{id}": {
        get: {
          operationId: "getOrder",
          summary: "One of the caller's orders.",
          security: [{ auth0: ["orders:read"] }],
          parameters: [{ name: "id", in: "path", required: true, schema: { type: "string" } }],
          responses: {
            "200": { $ref: "#/components/responses/OrderResponse" },
            "404": errorResponse("Missing order or another user's order (error not_found)."),
            ...authErrors,
          },
        },
      },
      "/openapi.json": {
        get: {
          operationId: "openApi",
          security: [],
          responses: { "200": { description: "This document.", content: { "application/json": {} } } },
        },
      },
    },
    components: {
      securitySchemes: {
        auth0: {
          type: "oauth2",
          description: `Auth0 access token (RS256 JWT) with audience ${config.audience}.`,
          flows: {
            authorizationCode: {
              authorizationUrl: `${config.issuer}authorize`,
              tokenUrl: `${config.issuer}oauth/token`,
              scopes: {
                "orders:read": "Read your lettuce orders",
                "orders:write": "Place lettuce orders on your behalf",
              },
            },
          },
        },
      },
      headers: {
        WWWAuthenticate: {
          description: 'Bearer challenge, e.g. `Bearer realm="api", error="invalid_token"`.',
          schema: { type: "string" },
        },
      },
      responses: {
        OrderResponse: {
          description: "The order.",
          content: {
            "application/json": {
              schema: {
                type: "object",
                required: ["order"],
                properties: { order: { $ref: "#/components/schemas/Order" } },
              },
            },
          },
        },
      },
      schemas: {
        Error: {
          type: "object",
          required: ["error", "message"],
          properties: { error: { type: "string" }, message: { type: "string" } },
        },
        Variety: { type: "string", enum: [...VARIETIES] },
        OrderStatus: { type: "string", enum: [...ORDER_STATUSES] },
        Prices: {
          type: "object",
          required: ["city", "currency", "prices"],
          properties: {
            city: { type: "string", description: "Canonical city name." },
            currency: { const: "CLP" },
            prices: {
              type: "array",
              items: {
                type: "object",
                required: ["variety", "unitPrice"],
                properties: {
                  variety: { $ref: "#/components/schemas/Variety" },
                  unitPrice: { type: "integer", description: "Unit price in CLP." },
                },
              },
            },
          },
        },
        NewOrder: {
          type: "object",
          additionalProperties: false,
          required: ["city", "variety", "quantity", "address"],
          properties: {
            city: { type: "string" },
            variety: { $ref: "#/components/schemas/Variety" },
            quantity: { type: "integer", minimum: 1, maximum: 50 },
            address: { type: "string", minLength: 5, maxLength: 200 },
          },
        },
        Order: {
          type: "object",
          required: [
            "id", "city", "variety", "quantity", "address", "unitPrice", "shippingFee",
            "total", "currency", "status", "createdAt", "createdBy",
          ],
          properties: {
            id: { type: "string" },
            city: { type: "string" },
            variety: { $ref: "#/components/schemas/Variety" },
            quantity: { type: "integer" },
            address: { type: "string" },
            unitPrice: { type: "integer" },
            shippingFee: { type: "integer", const: SHIPPING_FEE_CLP },
            total: { type: "integer", description: "unitPrice * quantity + shippingFee" },
            currency: { const: "CLP" },
            status: {
              $ref: "#/components/schemas/OrderStatus",
              description: "Derived from age: pending, shipped after 5 minutes, delivered after 30 minutes.",
            },
            createdAt: { type: "string", format: "date-time" },
            createdBy: {
              type: "object",
              required: ["clientId"],
              properties: {
                clientId: { type: "string", description: "Token client_id (or azp)." },
                actor: { type: "string", description: "Innermost act.sub, e.g. the original client behind OBO." },
              },
            },
          },
        },
      },
    },
  };
}

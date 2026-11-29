export interface Config {
  port: number;
  /** Auth0 issuer, with trailing slash. */
  issuer: string;
  /** Expected `aud` of access tokens. */
  audience: string;
  /** Origins allowed by CORS. */
  corsOrigins: string[];
  firestoreDatabaseId: string;
}

export const DEFAULT_AUDIENCE = "https://api.comolechuga.cl";
export const DEFAULT_CORS_ORIGINS = ["https://comolechuga.cl", "http://localhost:5173"];

function required(name: string): string {
  const value = process.env[name];
  if (!value) {
    throw new Error(`Missing required environment variable ${name}`);
  }
  return value;
}

export function loadConfig(): Config {
  const origins = process.env.CORS_ORIGINS;
  return {
    port: Number(process.env.PORT ?? 8080),
    issuer: required("AUTH0_ISSUER"),
    audience: process.env.AUTH0_AUDIENCE || DEFAULT_AUDIENCE,
    corsOrigins: origins
      ? origins.split(",").map((origin) => origin.trim()).filter(Boolean)
      : DEFAULT_CORS_ORIGINS,
    firestoreDatabaseId: required("FIRESTORE_DATABASE_ID"),
  };
}

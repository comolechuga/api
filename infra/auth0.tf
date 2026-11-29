locals {
  scopes = {
    "orders:read"  = "Read your lettuce orders"
    "orders:write" = "Place lettuce orders on your behalf"
  }
}

# Consumers (web, mcp) request access with client grants in their own repositories.
resource "auth0_resource_server" "api" {
  name        = "comolechuga API"
  identifier  = local.audience
  signing_alg = "RS256"

  # RFC 9068 JWT access tokens (`client_id` claim, `at+jwt` type).
  token_dialect  = "rfc9068_profile"
  token_lifetime = 900

  # The SPA keeps sessions alive with rotating refresh tokens.
  allow_offline_access = true

  skip_consent_for_verifiable_first_party_clients = true

  # User tokens require an explicit client grant; no machine-to-machine access.
  subject_type_authorization {
    user {
      policy = "require_client_grant"
    }
    client {
      policy = "deny_all"
    }
  }
}

resource "auth0_resource_server_scopes" "api" {
  resource_server_identifier = auth0_resource_server.api.identifier

  dynamic "scopes" {
    for_each = local.scopes
    content {
      name        = scopes.key
      description = scopes.value
    }
  }
}

# --- Swagger UI client --------------------------------------------------------
# /docs signs in as a first-party public client (authorization code + PKCE, no
# secret), like the web SPA. The page is served by this API, so the client and
# its grant live here (consumers declare their own grants).

locals {
  docs_origins = ["https://${local.platform.hosts.api}", "http://localhost:8081"]
}

resource "auth0_client" "docs" {
  name        = "comolechuga-api-docs"
  description = "Swagger UI at https://${local.platform.hosts.api}/docs (authorization code + PKCE)."
  app_type    = "spa"

  is_first_party  = true
  oidc_conformant = true

  callbacks   = [for origin in local.docs_origins : "${origin}/docs/oauth2-redirect"]
  web_origins = local.docs_origins

  # No refresh tokens: a docs session lasts one access token (15 minutes).
  grant_types = ["authorization_code"]

  jwt_configuration {
    alg = "RS256"
  }
}

resource "auth0_client_credentials" "docs" {
  client_id             = auth0_client.docs.client_id
  authentication_method = "none"
}

# Domain connections are only automatic for third-party clients (see web).
data "auth0_connection" "login" {
  for_each = toset(["google-oauth2", "Username-Password-Authentication"])
  name     = each.key
}

resource "auth0_connection_client" "docs" {
  for_each      = data.auth0_connection.login
  connection_id = each.value.id
  client_id     = auth0_client.docs.client_id
}

resource "auth0_client_grant" "docs_api" {
  client_id    = auth0_client.docs.client_id
  audience     = auth0_resource_server.api.identifier
  subject_type = "user"
  scopes       = keys(local.scopes)
}

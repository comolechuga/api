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

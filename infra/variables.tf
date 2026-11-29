variable "image" {
  description = "Container image of the API, as <repository>@sha256:<digest>. Passed by CI."
  type        = string
}

variable "auth0_cli_login" {
  description = "Authenticate the Auth0 provider with the Auth0 CLI session (local plans only)."
  type        = bool
  default     = false
}

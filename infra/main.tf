# Platform outputs (docs/contracts.md in comolechuga/platform, section 5).
data "terraform_remote_state" "platform" {
  backend = "gcs"
  config = {
    bucket = "lettuce-mcp-tfstate"
    prefix = "platform"
  }
}

locals {
  platform   = data.terraform_remote_state.platform.outputs
  project_id = local.platform.project_id
  region     = local.platform.region
  audience   = "https://${local.platform.hosts.api}"

  cors_origins = ["https://${local.platform.hosts.web}", "http://localhost:5173"]
}

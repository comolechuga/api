# The serverless NEG in platform refers to this service by name.
resource "google_cloud_run_v2_service" "api" {
  name                = "api"
  location            = local.region
  ingress             = "INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER"
  deletion_protection = false

  template {
    service_account = local.platform.runtime_service_accounts.api

    scaling {
      # One warm instance: no cold starts. With cpu_idle = true it is billed
      # at the lower idle rate between requests (CPU only during requests).
      min_instance_count = 1
      max_instance_count = 2
    }

    containers {
      image = var.image

      ports {
        container_port = 8080
      }

      resources {
        limits = {
          cpu    = "1"
          memory = "512Mi"
        }
        cpu_idle = true
        # More CPU while starting: Python cold starts are otherwise slow.
        startup_cpu_boost = true
      }

      # Probe every second: with the default 10 s period, the first attempt
      # fails while the app starts and every cold start waits 10 s.
      startup_probe {
        period_seconds    = 1
        timeout_seconds   = 1
        failure_threshold = 30
        http_get {
          path = "/healthz"
        }
      }

      env {
        name  = "AUTH0_ISSUER"
        value = local.platform.auth0_issuer
      }
      env {
        name  = "AUTH0_AUDIENCE"
        value = local.audience
      }
      env {
        name  = "FIRESTORE_DATABASE_ID"
        value = google_firestore_database.orders.name
      }
      env {
        name  = "DOCS_CLIENT_ID"
        value = auth0_client.docs.client_id
      }
      env {
        name  = "CORS_ORIGINS"
        value = jsonencode(local.cors_origins)
      }
    }
  }
}

# The load balancer sends no Google identity; protection is OAuth in the API.
resource "google_cloud_run_v2_service_iam_member" "public_invoker" {
  name     = google_cloud_run_v2_service.api.name
  location = google_cloud_run_v2_service.api.location
  role     = "roles/run.invoker"
  member   = "allUsers"
}

output "audience" {
  value = auth0_resource_server.api.identifier
}

output "scopes" {
  value = keys(local.scopes)
}

output "firestore_database_id" {
  value = google_firestore_database.orders.name
}

output "service_name" {
  value = google_cloud_run_v2_service.api.name
}

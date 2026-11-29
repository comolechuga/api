# Deleted Firestore databases keep their name reserved for a while, so a
# random suffix lets `terraform destroy` + `apply` create a fresh database.
resource "random_id" "firestore_suffix" {
  byte_length = 3
}

resource "google_firestore_database" "orders" {
  name        = "api-${random_id.firestore_suffix.hex}"
  location_id = local.region
  type        = "FIRESTORE_NATIVE"

  # Mock data only: allow `terraform destroy` to remove the database.
  delete_protection_state = "DELETE_PROTECTION_DISABLED"
  deletion_policy         = "DELETE"
}

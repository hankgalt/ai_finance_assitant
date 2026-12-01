resource "google_storage_bucket" "staging" {
  name                        = "${var.project_id}-aifa-tf-staging"
  project                     = var.project_id
  location                    = upper(var.region)
  storage_class               = "STANDARD"
  force_destroy               = false
  deletion_policy             = "ABANDON"
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"

  versioning {
    enabled = true
  }

  soft_delete_policy {
    retention_duration_seconds = 604800
  }

  labels = {
    application = "finance-assistant"
    capability  = "terraform-state"
    environment = "staging"
    managed-by  = "terraform"
  }

  lifecycle {
    prevent_destroy = true
  }
}

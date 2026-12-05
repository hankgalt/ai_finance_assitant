locals {
  required_services = toset([
    "artifactregistry.googleapis.com",
    "billingbudgets.googleapis.com",
    "cloudbilling.googleapis.com",
    "cloudresourcemanager.googleapis.com",
    "compute.googleapis.com",
    "dns.googleapis.com",
    "iam.googleapis.com",
    "iamcredentials.googleapis.com",
    "run.googleapis.com",
    "secretmanager.googleapis.com",
    "serviceusage.googleapis.com",
    "sqladmin.googleapis.com",
    "sts.googleapis.com",
  ])
}

module "project_services" {
  source = "../project_services"

  project_id = var.project_id
  services   = local.required_services
}

resource "google_artifact_registry_repository" "containers" {
  project         = var.project_id
  location        = var.region
  repository_id   = "finance-containers"
  description     = "Immutable Finance Assistant App Platform images."
  format          = "DOCKER"
  deletion_policy = "ABANDON"

  docker_config {
    immutable_tags = true
  }

  labels = {
    application = "finance-assistant"
    capability  = "delivery"
    managed-by  = "terraform"
    state-owner = "application"
  }

  lifecycle {
    prevent_destroy = true
  }

  depends_on = [module.project_services]
}

module "delivery_identity" {
  source = "../delivery_identity"

  project_id          = var.project_id
  environment         = "staging"
  pool_id             = "finance-stg-github"
  provider_id         = "github"
  service_account_id  = "finance-staging-plan"
  repository          = var.repository
  repository_id       = var.repository_id
  repository_owner_id = var.repository_owner_id
  ref                 = var.ref
  roles = [
    "roles/serviceusage.serviceUsageConsumer",
    "roles/viewer",
  ]

  depends_on = [module.project_services]
}

resource "google_storage_bucket_iam_member" "delivery_state" {
  bucket = var.state_bucket_name
  role   = "roles/storage.objectAdmin"
  member = "serviceAccount:${module.delivery_identity.service_account_email}"
}

resource "google_artifact_registry_repository_iam_member" "delivery_writer" {
  project    = var.project_id
  location   = google_artifact_registry_repository.containers.location
  repository = google_artifact_registry_repository.containers.repository_id
  role       = "roles/artifactregistry.writer"
  member     = "serviceAccount:${module.delivery_identity.service_account_email}"
}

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

  service_accounts = {
    frontend  = "finance-frontend"
    runtime   = "finance-backend"
    migration = "finance-migration"
    retention = "finance-retention"
    release   = "finance-knowledge-release"
  }

  database_roles = {
    runtime_client = {
      identity = "runtime"
      role     = "roles/cloudsql.client"
    }
    runtime_instance_user = {
      identity = "runtime"
      role     = "roles/cloudsql.instanceUser"
    }
    migration_client = {
      identity = "migration"
      role     = "roles/cloudsql.client"
    }
    migration_instance_user = {
      identity = "migration"
      role     = "roles/cloudsql.instanceUser"
    }
    retention_client = {
      identity = "retention"
      role     = "roles/cloudsql.client"
    }
    retention_instance_user = {
      identity = "retention"
      role     = "roles/cloudsql.instanceUser"
    }
  }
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

resource "google_service_account" "workload" {
  for_each = local.service_accounts

  project         = var.project_id
  account_id      = each.value
  display_name    = "Finance Assistant staging ${each.key}"
  description     = "Finance-owned least-privilege identity for ${each.key} operations."
  deletion_policy = "DELETE"
}

resource "google_project_iam_member" "database_roles" {
  for_each = local.database_roles

  project = var.project_id
  role    = each.value.role
  member  = "serviceAccount:${google_service_account.workload[each.value.identity].email}"
}

resource "google_service_account_iam_member" "delivery_workload_user" {
  for_each = google_service_account.workload

  service_account_id = each.value.name
  role               = "roles/iam.serviceAccountUser"
  member             = "serviceAccount:${module.delivery_identity.service_account_email}"
}

resource "google_secret_manager_secret" "qdrant_runtime" {
  project             = var.project_id
  secret_id           = "finance-staging-qdrant-runtime-api-key"
  deletion_protection = false

  replication {
    user_managed {
      replicas {
        location = var.region
      }
    }
  }

  labels = {
    application = "finance-assistant"
    capability  = "knowledge-runtime"
    environment = "staging"
    managed-by  = "terraform"
    state-owner = "application"
  }
}

resource "google_secret_manager_secret" "qdrant_release" {
  project             = var.project_id
  secret_id           = "finance-staging-qdrant-release-api-key"
  deletion_protection = false

  replication {
    user_managed {
      replicas {
        location = var.region
      }
    }
  }

  labels = {
    application = "finance-assistant"
    capability  = "knowledge-release"
    environment = "staging"
    managed-by  = "terraform"
    state-owner = "application"
  }
}

resource "google_secret_manager_secret_iam_member" "runtime_qdrant" {
  project   = var.project_id
  secret_id = google_secret_manager_secret.qdrant_runtime.secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.workload["runtime"].email}"
}

resource "google_secret_manager_secret_iam_member" "release_qdrant" {
  project   = var.project_id
  secret_id = google_secret_manager_secret.qdrant_release.secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.workload["release"].email}"
}

module "managed_state" {
  source = "../managed_state_psc"

  project_id       = var.project_id
  project_number   = var.project_number
  region           = var.region
  environment      = "staging"
  tier             = var.database_tier
  platform_network = var.platform_network
  service_account_emails = {
    runtime   = google_service_account.workload["runtime"].email
    migration = google_service_account.workload["migration"].email
    retention = google_service_account.workload["retention"].email
  }

  depends_on = [module.project_services]
}

module "managed_state_jobs" {
  source = "../managed_state_jobs"

  project_id               = var.project_id
  region                   = var.region
  environment              = "staging"
  backend_image            = var.backend_image
  cloud_sql_proxy_image    = var.cloud_sql_proxy_image
  cloud_sql_proxy_ip_type  = "psc"
  vpc_egress               = "ALL_TRAFFIC"
  network_id               = var.platform_network.network_reference
  subnetwork_id            = var.platform_network.subnetwork_reference
  instance_connection_name = module.managed_state.instance_connection_name
  database_name            = module.managed_state.database_name
  service_account_emails = {
    runtime   = google_service_account.workload["runtime"].email
    migration = google_service_account.workload["migration"].email
    retention = google_service_account.workload["retention"].email
  }
}

resource "google_billing_budget" "staging" {
  billing_account = var.billing_account_id
  display_name    = "Finance Assistant App Platform staging"

  budget_filter {
    projects = ["projects/${var.project_number}"]
  }

  amount {
    specified_amount {
      currency_code = "USD"
      units         = tostring(var.monthly_budget_usd)
    }
  }

  dynamic "threshold_rules" {
    for_each = toset([0.5, 0.8, 1.0])
    content {
      threshold_percent = threshold_rules.value
      spend_basis       = "CURRENT_SPEND"
    }
  }

  depends_on = [module.project_services]
}

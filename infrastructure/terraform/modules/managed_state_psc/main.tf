resource "google_sql_database_instance" "postgres" {
  project             = var.project_id
  name                = "aifa-${var.environment}-postgres"
  region              = var.region
  database_version    = "POSTGRES_17"
  deletion_protection = false

  settings {
    tier                        = var.tier
    edition                     = "ENTERPRISE"
    availability_type           = "ZONAL"
    disk_type                   = "PD_SSD"
    disk_size                   = 10
    disk_autoresize             = true
    disk_autoresize_limit       = 20
    deletion_protection_enabled = false
    retain_backups_on_delete    = false

    backup_configuration {
      enabled                        = false
      point_in_time_recovery_enabled = false
    }

    ip_configuration {
      ipv4_enabled = false
      ssl_mode     = "ENCRYPTED_ONLY"

      psc_config {
        psc_enabled               = true
        allowed_consumer_projects = [var.project_number]
      }
    }

    database_flags {
      name  = "cloudsql.iam_authentication"
      value = "on"
    }

    final_backup_config {
      enabled = false
    }

    user_labels = {
      application = "finance-assistant"
      environment = var.environment
      managed-by  = "terraform"
      state-owner = "application"
    }
  }
}

resource "google_compute_address" "database_psc" {
  project      = var.project_id
  name         = "aifa-${var.environment}-database-psc"
  region       = var.region
  address_type = "INTERNAL"
  subnetwork   = var.platform_network.subnetwork_reference
}

resource "google_compute_forwarding_rule" "database_psc" {
  project                 = var.project_id
  name                    = "aifa-${var.environment}-database-psc"
  region                  = var.region
  network                 = var.platform_network.network_reference
  subnetwork              = var.platform_network.subnetwork_reference
  ip_address              = google_compute_address.database_psc.id
  load_balancing_scheme   = ""
  target                  = google_sql_database_instance.postgres.psc_service_attachment_link
  allow_psc_global_access = true
}

resource "google_dns_managed_zone" "database_psc" {
  project     = var.project_id
  name        = "aifa-${var.environment}-database-psc"
  dns_name    = "${var.region}.sql.goog."
  description = "Finance-owned Cloud SQL PSC records bound to the Platform Shared VPC."
  visibility  = "private"

  private_visibility_config {
    networks {
      network_url = "https://www.googleapis.com/compute/v1/${var.platform_network.network_reference}"
    }
  }
}

resource "google_dns_record_set" "database_psc" {
  project      = var.project_id
  managed_zone = google_dns_managed_zone.database_psc.name
  name         = google_sql_database_instance.postgres.dns_name
  type         = "A"
  ttl          = 300
  rrdatas      = [google_compute_address.database_psc.address]
}

resource "google_sql_database" "application" {
  project         = var.project_id
  name            = "aifa"
  instance        = google_sql_database_instance.postgres.name
  deletion_policy = "DELETE"

  depends_on = [
    google_sql_user.runtime,
    google_sql_user.migration,
    google_sql_user.owner_bootstrap,
    google_sql_user.retention,
  ]
}

resource "google_sql_user" "runtime" {
  project         = var.project_id
  name            = trimsuffix(var.service_account_emails.runtime, ".gserviceaccount.com")
  instance        = google_sql_database_instance.postgres.name
  type            = "CLOUD_IAM_SERVICE_ACCOUNT"
  deletion_policy = "DELETE"
}

resource "google_sql_user" "migration" {
  project         = var.project_id
  name            = trimsuffix(var.service_account_emails.migration, ".gserviceaccount.com")
  instance        = google_sql_database_instance.postgres.name
  type            = "CLOUD_IAM_SERVICE_ACCOUNT"
  deletion_policy = "DELETE"
}

resource "google_sql_user" "owner_bootstrap" {
  project         = var.project_id
  name            = trimsuffix(var.service_account_emails.owner_bootstrap, ".gserviceaccount.com")
  instance        = google_sql_database_instance.postgres.name
  type            = "CLOUD_IAM_SERVICE_ACCOUNT"
  deletion_policy = "DELETE"
}

resource "google_sql_user" "retention" {
  project         = var.project_id
  name            = trimsuffix(var.service_account_emails.retention, ".gserviceaccount.com")
  instance        = google_sql_database_instance.postgres.name
  type            = "CLOUD_IAM_SERVICE_ACCOUNT"
  deletion_policy = "DELETE"
}

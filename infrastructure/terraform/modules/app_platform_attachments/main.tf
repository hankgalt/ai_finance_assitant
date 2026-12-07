locals {
  application_id  = "finance-assistant"
  external_origin = trimsuffix(var.platform_identity.issuer, "/_platform")
  runtime_database_username = trimsuffix(
    var.backend_service_account_email,
    ".gserviceaccount.com",
  )
  runtime_database_uri_user = replace(local.runtime_database_username, "@", "%40")
  common_labels = {
    application_id  = local.application_id
    attachment-rev  = tostring(var.attachment_revision)
    environment     = var.deployment_stage
    managed-by      = "terraform"
    source-revision = var.application_source_revision
    state_owner     = "application"
  }
  provider_secret_environment = var.live_provider_runtime == null ? {} : {
    model  = var.live_provider_runtime.model_secret
    market = var.live_provider_runtime.market_secret
    news   = var.live_provider_runtime.news_secret
  }
  backend_environment = merge({
    AIFA_MODE                             = "production"
    AIFA_HOST                             = "0.0.0.0"
    AIFA_PORT                             = "8080"
    AIFA_BASE_PATH                        = "/finance_assistant"
    AIFA_OWNER_BOOTSTRAP_PROTOCOL_VERSION = "2"
    AIFA_IDENTITY_MODE                    = "app_platform"
    AIFA_APP_PLATFORM_ISSUER              = var.platform_identity.issuer
    AIFA_APP_PLATFORM_AUDIENCE            = var.platform_identity.audience
    AIFA_APP_PLATFORM_JWKS_URI            = var.platform_identity.jwks_uri
    APP_PLATFORM_ASSERTION_AUDIENCE       = var.platform_identity.audience
    AIFA_CORS_ORIGINS                     = jsonencode([local.external_origin])
    AIFA_QDRANT_URL                       = var.qdrant_url
    AIFA_STORAGE_BACKEND                  = "postgres"
    AIFA_POSTGRES_DSN                     = "postgresql://${local.runtime_database_uri_user}@127.0.0.1:5432/${var.database_name}?sslmode=disable"
    AIFA_POSTGRES_POOL_MIN_SIZE           = "1"
    AIFA_POSTGRES_POOL_MAX_SIZE           = "2"
    AIFA_STORAGE_MIGRATION_MODE           = "verify_only"
    AIFA_RETENTION_EXECUTION_MODE         = "scheduled"
    AIFA_STORAGE_EXPECTED_SCHEMA_VERSION  = "6"
    AIFA_RESPONSE_CACHE_ADAPTER           = "disabled"
    AIFA_WORKFLOW_ID                      = local.application_id
    AIFA_OTEL_SERVICE_NAME                = "finance-assistant-backend-${var.deployment_stage}"
    AIFA_OTEL_EXPORT_ENABLED              = "false"
    AIFA_LANGSMITH_TRACING_ENABLED        = "false"
    AIFA_LANGSMITH_PROJECT                = "finance-assistant-${var.deployment_stage}"
  }, var.provider_literal_environment, var.backend_runtime_overrides)
  frontend_environment = {
    AIFA_BASE_PATH                  = "/finance_assistant"
    AIFA_APP_PLATFORM_ISSUER        = var.platform_identity.issuer
    AIFA_APP_PLATFORM_AUDIENCE      = var.platform_identity.audience
    AIFA_APP_PLATFORM_JWKS_URI      = var.platform_identity.jwks_uri
    APP_PLATFORM_ASSERTION_AUDIENCE = var.platform_identity.audience
  }
  edge_access = {
    api_invoker = {
      service = "finance-backend"
      role    = "roles/run.invoker"
    }
    api_viewer = {
      service = "finance-backend"
      role    = "roles/run.viewer"
    }
    web_invoker = {
      service = "finance-frontend"
      role    = "roles/run.invoker"
    }
    web_viewer = {
      service = "finance-frontend"
      role    = "roles/run.viewer"
    }
  }
}

resource "terraform_data" "migration_gate" {
  input = var.migration_readback

  lifecycle {
    precondition {
      condition = (
        var.migration_readback.status == "succeeded" &&
        var.migration_readback.schema_version == 6 &&
        var.migration_readback.application_source_revision == var.application_source_revision &&
        var.migration_readback.backend_image == var.backend_image &&
        startswith(var.migration_readback.job_name, "aifa-") &&
        length(var.migration_readback.execution_name) > 0
      )
      error_message = "backend deployment requires successful schema-v6 migration readback for the exact source and image."
    }

    precondition {
      condition = (
        var.provider_mode == "credential_free" ?
        (
          var.model_mode == "credential_free" &&
          var.live_provider_runtime == null &&
          var.live_provider_capability_activation_digest == null
        ) :
        (
          var.model_mode == "openai_live" &&
          var.provider_secret_metadata != null &&
          var.live_provider_runtime != null &&
          var.live_provider_capability_activation_digest != null &&
          try(
            var.live_provider_runtime.model_secret.id == var.provider_secret_metadata.model &&
            var.live_provider_runtime.market_secret.id == var.provider_secret_metadata.market &&
            var.live_provider_runtime.news_secret.id == var.provider_secret_metadata.news,
            false,
          )
        )
      )
      error_message = "provider attachment input must be complete and mode-consistent."
    }
  }
}

resource "google_cloud_run_v2_service" "backend" {
  project  = var.project_id
  location = var.region
  name     = "finance-backend"
  ingress  = "INGRESS_TRAFFIC_INTERNAL_ONLY"
  # Shared Edge resolves the provider-derived run.app URI at request time. Internal ingress and
  # exact Invoker IAM keep that URI private; disabling it makes the registered target unroutable.
  default_uri_disabled = false
  launch_stage         = "BETA"
  deletion_protection  = false
  annotations = {
    "comfforts.com/identity-audience" = var.platform_identity.audience
  }

  lifecycle {
    ignore_changes = [launch_stage]
  }

  labels = merge(local.common_labels, {
    attachment = "api"
    tier       = "backend"
  })

  template {
    service_account                  = var.backend_service_account_email
    execution_environment            = "EXECUTION_ENVIRONMENT_GEN2"
    timeout                          = "300s"
    max_instance_request_concurrency = 4

    scaling {
      min_instance_count = 0
      max_instance_count = 1
    }

    containers {
      name       = "backend"
      image      = var.backend_image
      depends_on = ["cloud-sql-proxy"]

      ports {
        name           = "http1"
        container_port = 8080
      }

      dynamic "env" {
        for_each = local.backend_environment
        content {
          name  = env.key
          value = env.value
        }
      }

      env {
        name = "AIFA_QDRANT_API_KEY"
        value_source {
          secret_key_ref {
            secret  = var.qdrant_secret_id
            version = var.qdrant_secret_version
          }
        }
      }

      dynamic "env" {
        for_each = local.provider_secret_environment
        content {
          name = env.value.environment_variable
          value_source {
            secret_key_ref {
              secret  = env.value.id
              version = env.value.version
            }
          }
        }
      }

      startup_probe {
        initial_delay_seconds = 2
        timeout_seconds       = 2
        period_seconds        = 5
        failure_threshold     = 24

        http_get {
          path = "/api/health/live"
          port = 8080
        }
      }

      liveness_probe {
        initial_delay_seconds = 10
        timeout_seconds       = 2
        period_seconds        = 10
        failure_threshold     = 3

        http_get {
          path = "/api/health/live"
          port = 8080
        }
      }

      resources {
        limits = {
          cpu    = "1"
          memory = "2Gi"
        }
        cpu_idle          = true
        startup_cpu_boost = true
      }
    }

    containers {
      name  = "cloud-sql-proxy"
      image = var.cloud_sql_proxy_image
      args = [
        "--structured-logs",
        "--psc",
        "--auto-iam-authn",
        "--address=0.0.0.0",
        "--port=5432",
        var.instance_connection_name,
      ]

      startup_probe {
        initial_delay_seconds = 1
        timeout_seconds       = 1
        period_seconds        = 2
        failure_threshold     = 15

        tcp_socket {
          port = 5432
        }
      }

      resources {
        limits = {
          cpu    = "1"
          memory = "512Mi"
        }
        cpu_idle = true
      }
    }

    vpc_access {
      egress = "ALL_TRAFFIC"

      network_interfaces {
        network    = var.platform_network.network_reference
        subnetwork = var.platform_network.subnetwork_reference
      }
    }
  }

  depends_on = [terraform_data.migration_gate]
}

resource "google_cloud_run_v2_service" "frontend" {
  project  = var.project_id
  location = var.region
  name     = "finance-frontend"
  ingress  = "INGRESS_TRAFFIC_INTERNAL_ONLY"
  # Shared Edge resolves the provider-derived run.app URI at request time. Internal ingress and
  # exact Invoker IAM keep that URI private; disabling it makes the registered target unroutable.
  default_uri_disabled = false
  launch_stage         = "BETA"
  deletion_protection  = false
  annotations = {
    "comfforts.com/identity-audience" = var.platform_identity.audience
  }

  lifecycle {
    ignore_changes = [launch_stage]
  }

  labels = merge(local.common_labels, {
    attachment = "web"
    tier       = "frontend"
  })

  template {
    service_account                  = var.frontend_service_account_email
    execution_environment            = "EXECUTION_ENVIRONMENT_GEN2"
    timeout                          = "60s"
    max_instance_request_concurrency = 40

    scaling {
      min_instance_count = 0
      max_instance_count = 1
    }

    containers {
      name  = "frontend"
      image = var.frontend_image

      ports {
        name           = "http1"
        container_port = 8080
      }

      dynamic "env" {
        for_each = local.frontend_environment
        content {
          name  = env.key
          value = env.value
        }
      }

      startup_probe {
        initial_delay_seconds = 1
        timeout_seconds       = 2
        period_seconds        = 5
        failure_threshold     = 12

        http_get {
          path = "/finance_assistant/healthz"
          port = 8080
        }
      }

      liveness_probe {
        initial_delay_seconds = 5
        timeout_seconds       = 2
        period_seconds        = 10
        failure_threshold     = 3

        http_get {
          path = "/finance_assistant/healthz"
          port = 8080
        }
      }

      resources {
        limits = {
          cpu    = "1"
          memory = "512Mi"
        }
        cpu_idle          = true
        startup_cpu_boost = true
      }
    }

    vpc_access {
      egress = "ALL_TRAFFIC"

      network_interfaces {
        network    = var.platform_network.network_reference
        subnetwork = var.platform_network.subnetwork_reference
      }
    }
  }
}

resource "google_cloud_run_v2_service_iam_member" "edge_access" {
  for_each = local.edge_access

  project  = var.project_id
  location = var.region
  name = {
    "finance-backend"  = google_cloud_run_v2_service.backend.name
    "finance-frontend" = google_cloud_run_v2_service.frontend.name
  }[each.value.service]
  role   = each.value.role
  member = var.platform_identity.edge_caller_reference
}

resource "google_secret_manager_secret_iam_member" "live_provider_runtime" {
  for_each = local.provider_secret_environment

  project   = var.project_id
  secret_id = each.value.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${var.backend_service_account_email}"
}

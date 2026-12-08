output "attachment_targets" {
  value = {
    api = {
      service_name       = google_cloud_run_v2_service.backend.name
      resource_reference = "urn:comfforts:app-platform:gcp:cloud-run:${var.project_number}:${var.region}:${google_cloud_run_v2_service.backend.name}"
      mount_path         = "/api"
      forwarding_mode    = "strip_application_prefix"
    }
    web = {
      service_name       = google_cloud_run_v2_service.frontend.name
      resource_reference = "urn:comfforts:app-platform:gcp:cloud-run:${var.project_number}:${var.region}:${google_cloud_run_v2_service.frontend.name}"
      mount_path         = "/"
      forwarding_mode    = "preserve"
    }
  }
}

output "readback_expectation" {
  value = {
    application_id                             = "finance-assistant"
    application_source_revision                = var.application_source_revision
    attachment_revision                        = var.attachment_revision
    deployment_stage                           = var.deployment_stage
    integration_bundle_digest                  = var.integration_bundle_digest
    edge_caller_reference                      = var.platform_identity.edge_caller_reference
    audience                                   = var.platform_identity.audience
    network_reference                          = var.platform_network.network_reference
    subnetwork_reference                       = var.platform_network.subnetwork_reference
    egress_mode                                = var.platform_network.egress_mode
    provider_mode                              = var.provider_mode
    model_mode                                 = var.model_mode
    live_provider_capability_activation_digest = var.live_provider_capability_activation_digest
  }
}

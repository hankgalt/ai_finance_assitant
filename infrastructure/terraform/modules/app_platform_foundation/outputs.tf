output "artifact_registry_repository" {
  value = google_artifact_registry_repository.containers.name
}

output "delivery_identity" {
  value = {
    workload_identity_provider = module.delivery_identity.provider_name
    service_account_email      = module.delivery_identity.service_account_email
  }
}

output "service_account_emails" {
  value = { for key, identity in google_service_account.workload : key => identity.email }
}

output "managed_state" {
  value = {
    instance_name            = module.managed_state.instance_name
    instance_connection_name = module.managed_state.instance_connection_name
    database_name            = module.managed_state.database_name
    psc_address              = module.managed_state.psc_address
    psc_dns_name             = module.managed_state.psc_dns_name
    operator_jobs            = module.managed_state_jobs.job_names
  }
}

output "integration_bundle_digest" {
  value = var.integration_bundle_digest
}

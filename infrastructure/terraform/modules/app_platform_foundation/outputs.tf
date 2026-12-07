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

output "live_provider_secret_metadata" {
  value = {
    for provider, secret in google_secret_manager_secret.live_provider : provider => {
      resource_name      = secret.name
      secret_id          = secret.secret_id
      replication_region = var.region
    }
  }
}

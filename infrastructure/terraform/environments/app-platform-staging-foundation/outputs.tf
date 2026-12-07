output "foundation" {
  value = {
    service_account_emails    = module.foundation.service_account_emails
    managed_state             = module.foundation.managed_state
    integration_bundle_digest = module.foundation.integration_bundle_digest
    live_provider_secrets     = module.foundation.live_provider_secret_metadata
  }
}

output "review" {
  value = {
    state_bucket             = module.terraform_state.bucket_name
    foundation               = module.foundation
    external_mutation        = false
    qualification_only       = true
    application_registration = false
  }
}

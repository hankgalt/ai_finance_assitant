output "review" {
  value = {
    attachments              = module.attachments.attachment_targets
    external_mutation        = false
    qualification_only       = true
    application_registration = false
  }
}

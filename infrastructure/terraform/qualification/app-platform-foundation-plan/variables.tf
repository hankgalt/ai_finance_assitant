variable "project_id" {
  type = string
}

variable "project_number" {
  type = string
}

variable "region" {
  type = string
}

variable "billing_account_id" {
  type = string
}

variable "monthly_budget_usd" {
  type = number
}

variable "integration_bundle_digest" {
  type = string
}

variable "platform_network" {
  type = object({
    host_project_id      = string
    host_project_number  = string
    network_reference    = string
    subnetwork_reference = string
    egress_mode          = string
  })
}

variable "backend_image" {
  type = string
}

variable "cloud_sql_proxy_image" {
  type = string
}

variable "database_tier" {
  type = string
}

variable "repository" {
  type = string
}

variable "repository_id" {
  type = string
}

variable "repository_owner_id" {
  type = string
}

variable "ref" {
  type = string
}

variable "live_provider_secret_ids" {
  type = object({
    model  = string
    market = string
    news   = string
  })
}

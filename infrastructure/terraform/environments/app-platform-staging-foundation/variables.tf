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

variable "state_bucket_name" {
  type = string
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
  type    = string
  default = "db-g1-small"
}

variable "repository" {
  type    = string
  default = "hankgalt/ai_finance_assitant"
}

variable "repository_id" {
  type    = string
  default = "1435001816"
}

variable "repository_owner_id" {
  type    = string
  default = "2118128"
}

variable "ref" {
  type    = string
  default = "refs/heads/main"
}

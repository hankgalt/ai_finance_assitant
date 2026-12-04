variable "project_id" {
  type = string
}

variable "project_number" {
  type = string
}

variable "region" {
  type = string
}

variable "environment" {
  type = string
}

variable "tier" {
  type = string
}

variable "platform_network" {
  description = "Validated network facts copied from one Platform Integration Bundle."
  type = object({
    host_project_id      = string
    host_project_number  = string
    network_reference    = string
    subnetwork_reference = string
    egress_mode          = string
  })

  validation {
    condition = (
      startswith(
        var.platform_network.network_reference,
        "projects/${var.platform_network.host_project_id}/global/networks/"
        ) && startswith(
        var.platform_network.subnetwork_reference,
        "projects/${var.platform_network.host_project_id}/regions/${var.region}/subnetworks/"
      ) && var.platform_network.egress_mode == "all-traffic"
    )
    error_message = "platform_network must be the exact validated Shared VPC network and regional subnet."
  }
}

variable "service_account_emails" {
  type = object({
    runtime         = string
    migration       = string
    owner_bootstrap = string
    retention       = string
  })
}

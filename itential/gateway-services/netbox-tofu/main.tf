# Read-only OpenTofu plan against NetBox: data sources only, never creates resources.
terraform {
  required_providers {
    netbox = { source = "e-breuninger/netbox" }
  }
}
variable "netbox_url"   { type = string }
variable "netbox_token" {
  type      = string
  sensitive = true
}
variable "site_slug" {
  type    = string
  default = ""
}
provider "netbox" {
  server_url           = var.netbox_url
  api_token            = var.netbox_token
  skip_version_check   = true
}
data "netbox_sites" "all" {}
output "site_count" { value = length(data.netbox_sites.all.sites) }
output "site_names" { value = [for s in data.netbox_sites.all.sites : s.name] }

# Pure policy for review. No backend, cloud calls or VM resources.
terraform {
  required_version = ">= 1.10"
}

variable "admin_cidrs" {
  type     = set(string)
  default  = []
  nullable = false
  validation {
    condition = alltrue([for c in var.admin_cidrs : try(
    cidrnetmask(c) != "0.0.0.0" && cidrsubnet(c, 0, 0) == c, false)])
    error_message = "Supply confirmed canonical IPv4 networks only. Default routes are forbidden."
  }
}

variable "user_cidrs" {
  type     = set(string)
  default  = []
  nullable = false
  validation {
    condition = alltrue([for c in var.user_cidrs : try(
    cidrnetmask(c) != "0.0.0.0" && cidrsubnet(c, 0, 0) == c, false)])
    error_message = "Supply confirmed canonical IPv4 networks only. Default routes are forbidden."
  }
}

locals {
  external = concat(
    [for rule in setproduct(["sg-gitlab", "sg-build-runner", "sg-k3s"], var.admin_cidrs) :
    { group = rule[0], tcp = 22, remote_ip_prefix = rule[1] }],
    [for rule in setproduct(["sg-gitlab", "sg-k3s"], setunion(var.admin_cidrs, var.user_cidrs)) :
    { group = rule[0], tcp = 443, remote_ip_prefix = rule[1] }]
  )
}

output "ingress" {
  value = {
    preserve_existing_ssh = length(var.admin_cidrs) == 0
    external              = local.external
    retain_internal = [for source in ["sg-build-runner", "sg-k3s"] :
    { group = "sg-gitlab", tcp = 443, remote_group = source }]
  }
}

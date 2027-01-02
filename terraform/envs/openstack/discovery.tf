# Read-only references. No managed resources, imports or provisioning.
variable "approved_servers" {
  type        = map(string)
  description = "Approved server UUIDs from the sanitized ownership report"
  validation {
    condition = (
      toset(keys(var.approved_servers)) == toset(["gitlab", "runner", "k3s"]) &&
      length(distinct(values(var.approved_servers))) == 3 &&
      alltrue([for id in values(var.approved_servers) :
        can(regex("^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", id)) &&
        id != "00000000-0000-0000-0000-000000000000"
      ])
    )
    error_message = "Three unique, verified server UUIDs are required."
  }
}

# Nova display names differ from Linux hostnames and Ansible inventory keys.
locals {
  nova_names = { gitlab = "Gitlab", runner = "Runner", k3s = "k3s" }
}

data "openstack_compute_instance_v2" "existing" {
  for_each = var.approved_servers
  id       = each.value

  lifecycle {
    postcondition {
      condition     = self.name == local.nova_names[each.key] && self.id == each.value
      error_message = "Server identity mismatch. Stop before adoption."
    }
  }
}

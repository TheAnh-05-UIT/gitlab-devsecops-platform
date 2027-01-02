terraform {
  required_version = ">= 1.10"
  backend "local" {
    path = "storage.tfstate"
  }
  required_providers {
    openstack = {
      source  = "terraform-provider-openstack/openstack"
      version = "~> 3.0"
    }
  }
}

# OpenRC, separate state. No instance or boot volume resources.
provider "openstack" {}

variable "storage_review" {
  type = object({
    project_id   = string
    cinder_zones = map(string)
    free_gib     = number
    approved     = bool
    # Only IDs already verified against Cinder and the storage state.
    existing = optional(map(string), {})
  })
  nullable = false
}

locals {
  additional_gib = sum(concat([0], [for k, t in local.targets : t.size if !contains(keys(var.storage_review.existing), k)]))
}

data "openstack_compute_instance_v2" "target" {
  for_each = local.targets
  id       = each.value.server
  lifecycle {
    postcondition {
      condition     = self.name == each.value.nova && self.id == each.value.server && self.availability_zone == "az-03"
      error_message = "Unexpected Nova target."
    }
  }
}

resource "openstack_blockstorage_volume_v3" "data" {
  for_each          = local.targets
  name              = each.value.name
  size              = each.value.size
  volume_type       = "ssd"
  availability_zone = var.storage_review.cinder_zones[each.key]
  depends_on        = [data.openstack_compute_instance_v2.target]
  lifecycle {
    prevent_destroy = true
    postcondition {
      condition     = self.id == lookup(var.storage_review.existing, each.key, self.id)
      error_message = "Unexpected managed volume identity."
    }
    precondition {
      condition = (
        var.storage_review.approved &&
        var.storage_review.project_id == local.approved_project &&
        var.storage_review.free_gib >= 10 + local.additional_gib &&
        alltrue([for key in keys(local.targets) : var.storage_review.cinder_zones[key] == "az-03"])
      )
      error_message = "Require approved Cinder zones and at least 10 GiB after allocation."
    }
  }
}

resource "openstack_compute_volume_attach_v2" "data" {
  for_each    = local.targets
  instance_id = data.openstack_compute_instance_v2.target[each.key].id
  volume_id   = openstack_blockstorage_volume_v3.data[each.key].id
  lifecycle {
    prevent_destroy = true
  }
}

output "attached_data_volumes" {
  value = { for key, attachment in openstack_compute_volume_attach_v2.data : key => attachment.volume_id }
}

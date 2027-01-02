locals {
  adoption_addresses = {
    for name, server in var.approved_servers : name => "openstack_compute_instance_v2.existing[${jsonencode(name)}]"
  }
}

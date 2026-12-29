output "vms" {
  description = "VMs in use, read by scripts/generate-inventory.sh and by make stop/start."
  value = {
    for name, vm in module.vm : name => {
      instance_id    = vm.instance_id
      private_ip     = vm.private_ip
      public_ip      = vm.public_ip
      data_volume_id = vm.data_volume_id
    } if !contains(local.retired_vms, name)
  }
}

output "active_gitlab" {
  description = "The VM that serves GitLab."
  value       = local.active_gitlab
}

output "dns" {
  description = "Internal names. private_zone says whether Route 53 serves them."
  value = {
    domain       = local.domain
    records      = local.dns_records
    private_zone = var.enable_private_dns
  }
}

output "aws" {
  description = "Profile and region for the AWS CLI calls in the Makefile."
  value = {
    profile = var.aws_profile
    region  = var.region
  }
}

output "ssh_private_key_path" {
  description = "Path only, derived from the public key path. The key itself is never read by Terraform."
  value       = trimsuffix(var.ssh_public_key_path, ".pub")
}

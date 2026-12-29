locals {
  domain = "devsecops.internal"

  # VM GitLab đang phục vụ. Tên miền nội bộ, Ansible và mọi script đi theo giá trị này.
  # Đổi máy theo docs/restore.md.
  active_gitlab = "gitlab-2"
  # Đã thay thế: tắt nhưng giữ lại, make start không bật và Ansible không cấu hình.
  retired_vms = ["gitlab"]

  vms = {
    gitlab = {
      instance_type = var.instance_types.gitlab
      network       = "gitlab"
      private_ip    = "10.20.10.10"
      root_disk_gb  = 30
      data_disk_gb  = 50
      elastic_ip    = true
      # Quyền rất rộng, đã chấp nhận rủi ro: docs/aws-limits.md. Không gắn cho VM khác.
      instance_profile = "LabInstanceProfile"
    }
    # Dựng lại từ backup ở bước 7.
    gitlab-2 = {
      instance_type    = var.instance_types.gitlab
      network          = "gitlab"
      private_ip       = "10.20.10.20"
      root_disk_gb     = 30
      data_disk_gb     = 50
      elastic_ip       = true
      instance_profile = "LabInstanceProfile"
    }
    build-runner = {
      instance_type = var.instance_types.build_runner
      network       = "build"
      private_ip    = "10.20.20.10"
      root_disk_gb  = 50
      data_disk_gb  = null
      elastic_ip    = false
    }
    k3s-1 = {
      instance_type = var.instance_types.k3s_1
      network       = "k3s"
      private_ip    = "10.20.30.10"
      root_disk_gb  = 50
      data_disk_gb  = 20
      elastic_ip    = true
    }
  }

  # Dùng cho cả Route 53 lẫn dnsmasq.
  dns_records = {
    "gitlab"   = local.vms[local.active_gitlab].private_ip
    "registry" = local.vms[local.active_gitlab].private_ip
    "*.apps"   = local.vms["k3s-1"].private_ip
  }
}

data "aws_ami" "ubuntu" {
  most_recent = true
  owners      = ["099720109477"] # Canonical

  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-amd64-server-*"]
  }
}

resource "aws_key_pair" "admin" {
  key_name   = "${var.project_name}-admin"
  public_key = trimspace(file(pathexpand(var.ssh_public_key_path)))
}

module "network" {
  source = "../../modules/network"

  name     = var.project_name
  vpc_cidr = "10.20.0.0/16"
  az       = var.az

  subnets = {
    gitlab = { cidr = "10.20.10.0/24", auto_public_ip = false }
    build  = { cidr = "10.20.20.0/24", auto_public_ip = true }
    k3s    = { cidr = "10.20.30.0/24", auto_public_ip = false }
  }
}

module "security" {
  source = "../../modules/security"

  name       = var.project_name
  vpc_id     = module.network.vpc_id
  admin_cidr = var.admin_cidr
}

module "vm" {
  source   = "../../modules/vm"
  for_each = local.vms

  name              = "${var.project_name}-${each.key}"
  role              = each.key
  ami_id            = data.aws_ami.ubuntu.id
  instance_type     = each.value.instance_type
  az                = var.az
  subnet_id         = module.network.subnet_ids[each.value.network]
  private_ip        = each.value.private_ip
  security_group_id = module.security.group_ids[each.value.network]
  key_name          = aws_key_pair.admin.key_name
  root_disk_gb      = each.value.root_disk_gb
  data_disk_gb      = each.value.data_disk_gb
  elastic_ip        = each.value.elastic_ip
  instance_profile  = try(each.value.instance_profile, null)
}

module "dns" {
  source = "../../modules/dns"
  count  = var.enable_private_dns ? 1 : 0

  domain  = local.domain
  vpc_id  = module.network.vpc_id
  records = local.dns_records
}

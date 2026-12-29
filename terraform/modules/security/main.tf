# Bảng cổng và lý do: docs/network.md. Sửa ở đây thì sửa cả bảng đó.
locals {
  groups = {
    gitlab = "GitLab CE and Registry"
    build  = "Build runner, untrusted"
    k3s    = "K3s node"
  }

  admin_ports = {
    gitlab = [22, 443]
    build  = [22]
    k3s    = [22, 443, 6443]
  }

  admin_ingress = merge([
    for group, ports in local.admin_ports : {
      for port in ports : "${group}-${port}" => { group = group, port = port }
    }
  ]...)

  internal_ingress = {
    gitlab-443-from-build = { group = "gitlab", port = 443, source = "build" }
    gitlab-443-from-k3s   = { group = "gitlab", port = 443, source = "k3s" }
  }

  egress = {
    for pair in setproduct(keys(local.groups), [80, 443]) :
    "${pair[0]}-${pair[1]}" => { group = pair[0], port = pair[1] }
  }
}

resource "aws_security_group" "this" {
  for_each = local.groups

  name        = "${var.name}-${each.key}"
  description = each.value
  vpc_id      = var.vpc_id

  tags = { Name = "${var.name}-${each.key}" }
}

resource "aws_vpc_security_group_ingress_rule" "admin" {
  for_each = local.admin_ingress

  security_group_id = aws_security_group.this[each.value.group].id
  description       = "Admin"
  cidr_ipv4         = var.admin_cidr
  ip_protocol       = "tcp"
  from_port         = each.value.port
  to_port           = each.value.port

  tags = { Name = each.key }
}

resource "aws_vpc_security_group_ingress_rule" "internal" {
  for_each = local.internal_ingress

  security_group_id            = aws_security_group.this[each.value.group].id
  description                  = "From ${each.value.source}"
  referenced_security_group_id = aws_security_group.this[each.value.source].id
  ip_protocol                  = "tcp"
  from_port                    = each.value.port
  to_port                      = each.value.port

  tags = { Name = each.key }
}

resource "aws_vpc_security_group_egress_rule" "web" {
  for_each = local.egress

  security_group_id = aws_security_group.this[each.value.group].id
  description       = "HTTP and HTTPS out"
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "tcp"
  from_port         = each.value.port
  to_port           = each.value.port

  tags = { Name = each.key }
}

locals {
  has_data_disk = var.data_disk_gb != null
  tags          = { Name = var.name, Role = var.role }
}

# Không đặt associate_public_ip_address: với VM có Elastic IP, AWS báo giá trị
# này là true và Terraform sẽ đòi tạo lại VM.
resource "aws_instance" "this" {
  ami                    = var.ami_id
  instance_type          = var.instance_type
  subnet_id              = var.subnet_id
  private_ip             = var.private_ip
  vpc_security_group_ids = [var.security_group_id]
  key_name               = var.key_name
  iam_instance_profile   = var.instance_profile

  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
  }

  root_block_device {
    volume_type = "gp3"
    volume_size = var.root_disk_gb
    encrypted   = true
    tags        = local.tags
  }

  tags = local.tags

  lifecycle {
    # Canonical phát hành AMI mới liên tục. Muốn đổi AMI thì chủ động -replace.
    ignore_changes = [ami]
  }
}

resource "aws_ebs_volume" "data" {
  count = local.has_data_disk ? 1 : 0

  availability_zone = var.az
  type              = "gp3"
  size              = var.data_disk_gb
  encrypted         = true

  tags = merge(local.tags, { Name = "${var.name}-data" })
}

resource "aws_volume_attachment" "data" {
  count = local.has_data_disk ? 1 : 0

  device_name = "/dev/sdf"
  volume_id   = aws_ebs_volume.data[0].id
  instance_id = aws_instance.this.id

  # Tắt VM trước khi tháo đĩa để không hỏng filesystem đang mount.
  stop_instance_before_detaching = true
}

resource "aws_eip" "this" {
  count = var.elastic_ip ? 1 : 0

  domain = "vpc"

  tags = local.tags
}

resource "aws_eip_association" "this" {
  count = var.elastic_ip ? 1 : 0

  allocation_id = aws_eip.this[0].id
  instance_id   = aws_instance.this.id
}

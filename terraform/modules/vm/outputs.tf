output "instance_id" {
  description = "EC2 instance ID."
  value       = aws_instance.this.id
}

output "private_ip" {
  description = "Fixed private IP."
  value       = aws_instance.this.private_ip
}

output "public_ip" {
  description = "Elastic IP if there is one, otherwise the auto-assigned IP, which changes on every stop/start."
  value       = var.elastic_ip ? aws_eip.this[0].public_ip : aws_instance.this.public_ip
}

output "data_volume_id" {
  description = "EBS volume ID of the data disk, or null."
  value       = local.has_data_disk ? aws_ebs_volume.data[0].id : null
}

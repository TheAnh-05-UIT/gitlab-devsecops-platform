output "group_ids" {
  description = "Security group IDs by name (gitlab, build, k3s)."
  value       = { for name, group in aws_security_group.this : name => group.id }
}

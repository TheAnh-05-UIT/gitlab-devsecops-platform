output "vpc_id" {
  description = "ID of the VPC."
  value       = aws_vpc.this.id
}

output "subnet_ids" {
  description = "Subnet IDs by name, available once internet routing is in place."
  value       = { for name, subnet in aws_subnet.public : name => subnet.id }

  depends_on = [aws_route.internet, aws_route_table_association.public]
}

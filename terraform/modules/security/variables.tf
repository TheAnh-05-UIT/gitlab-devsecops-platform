variable "name" {
  description = "Prefix for resource names."
  type        = string
}

variable "vpc_id" {
  description = "VPC the security groups belong to."
  type        = string
}

variable "admin_cidr" {
  description = "The only external CIDR allowed inbound."
  type        = string
}

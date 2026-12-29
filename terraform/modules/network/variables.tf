variable "name" {
  description = "Prefix for resource names."
  type        = string
}

variable "vpc_cidr" {
  description = "CIDR block of the VPC."
  type        = string
}

variable "az" {
  description = "Availability zone holding every subnet."
  type        = string
}

variable "subnets" {
  description = "Public subnets. auto_public_ip gives instances a public IP at launch; leave it off for VMs that use an Elastic IP."
  type = map(object({
    cidr           = string
    auto_public_ip = bool
  }))
}

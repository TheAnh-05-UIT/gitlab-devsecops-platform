variable "domain" {
  description = "Private zone name."
  type        = string
}

variable "vpc_id" {
  description = "VPC the zone is attached to."
  type        = string
}

variable "records" {
  description = "A records: name relative to the domain => IPv4 address."
  type        = map(string)
}

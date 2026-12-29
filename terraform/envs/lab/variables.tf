variable "aws_profile" {
  description = "AWS CLI profile holding the temporary lab credentials."
  type        = string
}

variable "region" {
  description = "AWS region."
  type        = string
  default     = "us-east-1"
}

variable "az" {
  description = "Availability zone for every VM and disk."
  type        = string
  default     = "us-east-1a"

  validation {
    condition     = startswith(var.az, var.region)
    error_message = "az must belong to region."
  }
}

variable "project_name" {
  description = "Prefix for resource names and value of the Project tag."
  type        = string
  default     = "gitlab-devsecops-platform"
}

variable "environment" {
  description = "Value of the Environment tag."
  type        = string
  default     = "lab"
}

variable "admin_cidr" {
  description = "The only external CIDR allowed inbound, usually your public IP as x.x.x.x/32."
  type        = string

  validation {
    condition     = can(cidrnetmask(var.admin_cidr)) && !endswith(var.admin_cidr, "/0")
    error_message = "admin_cidr must be an IPv4 CIDR and must not be 0.0.0.0/0."
  }

  validation {
    condition     = try(cidrsubnet(var.admin_cidr, 0, 0) == var.admin_cidr, false)
    error_message = "admin_cidr must be a network address, for example 203.0.113.0/24, not 203.0.113.7/24."
  }
}

variable "ssh_public_key_path" {
  description = "Path to the SSH public key installed on every VM."
  type        = string

  validation {
    condition     = endswith(var.ssh_public_key_path, ".pub")
    error_message = "ssh_public_key_path must point to a .pub file, never to the private key."
  }
}

variable "instance_types" {
  description = "EC2 instance type of each VM."
  type = object({
    gitlab       = optional(string, "m5.large")
    build_runner = optional(string, "t3.medium")
    k3s_1        = optional(string, "t3.large")
  })
  default = {}
}

variable "enable_private_dns" {
  description = "Create the Route 53 private zone. Learner Lab denies it, so by default Ansible sets up dnsmasq on each VM instead."
  type        = bool
  default     = false
}

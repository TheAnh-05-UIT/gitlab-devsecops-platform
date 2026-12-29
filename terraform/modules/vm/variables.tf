variable "name" {
  description = "Resource name, also the Name tag."
  type        = string
}

variable "role" {
  description = "Value of the Role tag."
  type        = string
}

variable "ami_id" {
  description = "AMI used at creation. Later changes are ignored."
  type        = string
}

variable "instance_type" {
  description = "EC2 instance type."
  type        = string
}

variable "az" {
  description = "Availability zone, must match the subnet."
  type        = string
}

variable "subnet_id" {
  description = "Subnet to launch in."
  type        = string
}

variable "private_ip" {
  description = "Fixed private IP."
  type        = string
}

variable "security_group_id" {
  description = "Security group attached to the VM."
  type        = string
}

variable "key_name" {
  description = "EC2 key pair name."
  type        = string
}

variable "instance_profile" {
  description = "IAM instance profile, or null for no AWS permissions."
  type        = string
  default     = null
}

variable "root_disk_gb" {
  description = "Root disk size."
  type        = number
}

variable "data_disk_gb" {
  description = "Size of the separate data disk, or null for none."
  type        = number
  default     = null
}

variable "elastic_ip" {
  description = "Attach an Elastic IP. If false, the subnet must assign public IPs."
  type        = bool
}

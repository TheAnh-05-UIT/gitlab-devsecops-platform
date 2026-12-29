variable "aws_profile" {
  description = "AWS CLI profile holding the temporary lab credentials."
  type        = string
}

variable "region" {
  description = "AWS region."
  type        = string
  default     = "us-east-1"
}

variable "project_name" {
  description = "Prefix for resource names and value of the Project tag."
  type        = string
  default     = "gitlab-devsecops-platform"
}

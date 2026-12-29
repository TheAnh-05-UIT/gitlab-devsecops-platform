# State của bootstrap nằm cục bộ (đã gitignore): bucket này chứa state của
# envs/lab nên không thể tự chứa state của chính nó.
terraform {
  required_version = ">= 1.10"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }
}

provider "aws" {
  profile = var.aws_profile
  region  = var.region

  default_tags {
    tags = {
      Project     = var.project_name
      Environment = "shared"
      Role        = "terraform-state"
      ManagedBy   = "terraform"
    }
  }
}

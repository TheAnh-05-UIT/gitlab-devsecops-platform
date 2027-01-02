terraform {
  required_version = ">= 1.10"
  backend "local" {
    path = "openstack.tfstate"
  }
  required_providers {
    openstack = {
      source  = "terraform-provider-openstack/openstack"
      version = "~> 3.0"
    }
  }
}

provider "openstack" {}

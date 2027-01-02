# Synthetic ownership pins. Review independently from the plan input.
locals {
  approved_project = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
  targets = {
    gitlab = { name = "gitlab-data", size = 20, server = "00000066-0000-4000-8000-000000000000", nova = "Gitlab" }
    k3s    = { name = "postgresql-data", size = 10, server = "0000006c-0000-4000-8000-000000000000", nova = "k3s" }
  }
}

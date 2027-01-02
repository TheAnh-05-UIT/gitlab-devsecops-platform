run "dynamic" {
  command = plan
  assert {
    condition     = output.ingress.preserve_existing_ssh && length(output.ingress.external) == 0
    error_message = "No inferred source"
  }
}
run "separation" {
  command = plan
  variables {
    admin_cidrs = ["192.0.2.0/28"]
    user_cidrs  = ["198.51.100.0/25"]
  }
  assert {
    condition = length(output.ingress.external) == 7 && alltrue([for r in output.ingress.external :
      r.tcp == 22 ? r.remote_ip_prefix == "192.0.2.0/28" : r.tcp == 443 && r.group != "sg-build-runner"
    ]) && length(output.ingress.retain_internal) == 2 && alltrue([for r in output.ingress.retain_internal : r.group == "sg-gitlab" && r.tcp == 443])
    error_message = "Invalid ingress"
  }
}
run "reject" {
  command = plan
  variables {
    admin_cidrs = ["0.0.0.0/0"]
    user_cidrs  = ["192.0.2.1/24"]
  }
  expect_failures = [var.admin_cidrs, var.user_cidrs]
}

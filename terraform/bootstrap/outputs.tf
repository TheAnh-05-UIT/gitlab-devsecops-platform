output "backend_config" {
  description = "Content of envs/lab/backend.hcl, written by make bootstrap."
  value       = <<-EOT
    bucket  = "${aws_s3_bucket.state.id}"
    region  = "${var.region}"
    profile = "${var.aws_profile}"
  EOT
}

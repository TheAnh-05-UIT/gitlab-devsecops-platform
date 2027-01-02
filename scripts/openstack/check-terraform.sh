#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
command -v terraform >/dev/null || { echo 'Install Terraform — see docs/testing.md' >&2; exit 1; }
export CHECKPOINT_DISABLE=1
terraform fmt -check -recursive terraform
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
for src in terraform/envs/openstack{,/ingress,/storage}; do
  dir=$work/${src##*/}
  mkdir "$dir"
  cp "$src"/*.tf "$dir/"
  if [[ -f "$src/.terraform.lock.hcl" ]]; then cp "$src/.terraform.lock.hcl" "$dir/"; fi
  terraform -chdir="$dir" init -backend=false -input=false -lockfile=readonly
  terraform -chdir="$dir" validate
  if [[ "$src" != terraform/envs/openstack ]]; then
    cp "$src"/*.tftest.hcl "$dir/"
    terraform -chdir="$dir" test
  fi
done

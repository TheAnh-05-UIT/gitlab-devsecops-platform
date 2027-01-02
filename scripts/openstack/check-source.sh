#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
for script in ansible/openstack/verify-data-disk.sh scripts/openstack/*.sh; do
  bash -n "$script"
  shellcheck "$script"
done
# Resolve sourced release helpers from the same directory as the CI job.
(cd ../event-registration && bash -n ci/promote.sh && shellcheck -x ci/promote.sh)
# Restrict scans to known source files. Never recurse through runtime directories.
for file in ansible/openstack/*.sh terraform/envs/openstack/adoption.tf.example terraform/envs/openstack/storage/{main.tf,storage.tftest.hcl,.terraform.lock.hcl} ansible/openstack/*.yml ansible/openstack/*.service \
  ansible/inventories/openstack/resource_budget.json docs/openstack/*-policy.json \
  ../event-registration/ci/{openstack.yml,promote.sh,promotion.json} \
  ansible/roles/{build_runner/templates/config.toml.j2,gitlab/templates/gitlab.rb.j2} \
  ansible/roles/k3s/{tasks/main.yml,templates/config.yaml.j2,templates/platform.yaml.j2} \
  ansible/roles/{kubernetes_runner/templates/runner.yaml.j2,monitoring/templates/monitoring.yaml.j2}; do
  [[ -f "$file" && ! -L "$file" ]] || exit 1
  gitleaks stdin --no-banner --redact --log-level error < "$file"
done
git -C ../event-registration diff --check
for env in review staging production; do
  helm template registration ../event-registration/chart \
    -f "../event-registration/chart/values-$env.yaml" \
    --set host=example.invalid,images.backend=backend,images.frontend=frontend |
    python3 -B -c 'import sys,yaml
docs = [d for d in yaml.safe_load_all(sys.stdin) if d]
kinds = [d["kind"] for d in docs]
assert kinds.count("Deployment")==2 and kinds.count("StatefulSet")==int(sys.argv[1]!="production")
for d in docs:
    if d["kind"]=="Deployment":
        pod=d["spec"]["template"]["spec"]
        assert pod["automountServiceAccountToken"] is False
        assert all(c["securityContext"]["allowPrivilegeEscalation"] is False for c in pod["containers"])' "$env"
done

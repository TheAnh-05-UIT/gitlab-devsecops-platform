#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
fail() { echo "$* — see docs/testing.md" >&2; exit 1; }
for tool in git terraform python3 shellcheck helm ansible-galaxy ansible-playbook ansible-lint jq gitleaks bwrap age age-keygen; do
  command -v "$tool" >/dev/null || fail "Missing $tool"
done
for path in ci/{promote.sh,smoke.sh,verify_pipeline.py,openstack-validation.yml,openstack.yml,promotion.json} chart/Chart.yaml; do
  test -f "../event-registration/$path" || fail "Missing ../event-registration/$path"
done
python3 -B -c 'import yaml,jinja2,tomllib' || fail "Install Python >=3.11, PyYAML and Jinja2"
bwrap --unshare-all --die-with-parent --clearenv --setenv PATH /tools:/usr/bin:/bin \
  --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib64 /lib64 --symlink usr/bin /bin \
  --ro-bind "$(realpath "$(command -v terraform)")" /tools/terraform \
  --dev /dev --proc /proc --tmpfs /tmp --chdir /tmp -- /usr/bin/python3 -IB -c \
  'import yaml,jinja2,tomllib,shutil,sys; sys.exit(not all(map(shutil.which, ["terraform","shellcheck"])))' ||
  fail "Bubblewrap requires user namespaces, system Python modules and /usr/bin/shellcheck"
collections=$(ansible-galaxy collection list --format json)
for name in ansible.posix community.general community.postgresql; do
  jq -e --arg name "$name" 'any(.[]; has($name))' <<<"$collections" >/dev/null || fail "Missing collection $name"
done

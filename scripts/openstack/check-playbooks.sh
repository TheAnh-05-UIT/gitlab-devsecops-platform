#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
export ANSIBLE_ROLES_PATH="$PWD/ansible/roles"
paths="$(ansible-galaxy collection list --format json 2>/dev/null | jq -r 'keys | join(":")')"
export ANSIBLE_COLLECTIONS_PATH="$paths"
for play in site integrations storage; do
  ansible-playbook -i 'gitlab,runner,k3s,' --syntax-check "ansible/openstack/$play.yml"
done
ansible-lint --offline --nocolor --project-dir "$PWD/ansible" ansible/openstack/*.yml

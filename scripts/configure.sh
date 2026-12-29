#!/usr/bin/env bash
# Chạy một playbook trên mọi VM cùng lúc, mỗi VM một tiến trình Ansible.
#   scripts/configure.sh <playbook> [VM...]
# Các VM không phụ thuộc nhau trong cùng một playbook. Log in ra lần lượt từng VM.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/../ansible"
playbook="$1"; shift
hosts=("$@")
[[ ${#hosts[@]} -gt 0 ]] || mapfile -t hosts < <(jq -r '.all.hosts | keys[]' inventory/hosts.json)

logs="$(mktemp -d)"
trap 'rm -rf "$logs"' EXIT
pids=()
for host in "${hosts[@]}"; do
  ansible-playbook "$playbook" --limit "$host" >"$logs/$host" 2>&1 &
  pids+=($!)
done
status=0
for index in "${!hosts[@]}"; do
  wait "${pids[$index]}" || status=1
  echo "== $playbook: ${hosts[$index]}"
  cat "$logs/${hosts[$index]}"
done
exit "$status"

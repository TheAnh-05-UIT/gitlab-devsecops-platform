#!/usr/bin/env bash
# Chờ tới khi mọi VM trong inventory nhận SSH.
set -euo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/lib/vm.sh"
for host in $(jq -r '.all.hosts | keys[]' "$vm_inventory"); do
  for ((i = 0; ; i++)); do
    vm_ssh "$host" true 2>/dev/null && break
    ((i < 60)) || { echo "$host không nhận SSH" >&2; exit 1; }
    sleep 3
  done
  echo "$host sẵn sàng"
done

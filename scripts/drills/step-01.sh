#!/usr/bin/env bash
# Thử sự cố bước 1: reboot, rồi stop và start cả 3 VM. IP, đĩa và dữ liệu phải giữ nguyên.
set -euo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/../lib/vm.sh"
hosts=(gitlab build-runner k3s-1)
marker="drill-$(date +%s)"
failures=0

snapshot() {
  vm_ssh "$1" 'echo "ip=$(hostname -I | tr " " "\n" | grep "^10\.20\.")"
    findmnt -rno TARGET,UUID /var/opt/gitlab || findmnt -rno TARGET,UUID /var/lib/postgresql || echo "không có đĩa dữ liệu"
    cat /var/opt/gitlab/.drill /var/lib/postgresql/.drill 2>/dev/null || true'
}
boot_id() { vm_ssh "$1" cat /proc/sys/kernel/random/boot_id 2>/dev/null || true; }

compare() {
  local host now
  for host in "${hosts[@]}"; do
    now="$(snapshot "$host")"
    if [[ "$now" == "${before[$host]}" && "$(boot_id "$host")" != "${boots[$host]}" ]]; then
      echo "PASS  $1  $host: $(tr '\n' ' ' <<<"$now")"
    else
      echo "FAIL  $1  $host: trước [${before[$host]}] sau [$now]"
      failures=$((failures + 1))
    fi
    boots[$host]="$(boot_id "$host")"
  done
}

declare -A before boots
for host in "${hosts[@]}"; do
  vm_ssh "$host" "for d in /var/opt/gitlab /var/lib/postgresql; do
    if mountpoint -q \$d; then echo $marker | sudo tee \$d/.drill >/dev/null; fi; done"
  before[$host]="$(snapshot "$host")"
  boots[$host]="$(boot_id "$host")"
done
eip_before="$(vm_address gitlab) $(vm_address k3s-1)"

echo "== Reboot cả 3 VM"
started=$SECONDS
for host in "${hosts[@]}"; do vm_ssh "$host" sudo systemctl reboot || true; done
for host in "${hosts[@]}"; do
  until id="$(boot_id "$host")" && [[ -n "$id" && "$id" != "${boots[$host]}" ]]; do
    if ((SECONDS - started > 300)); then echo "FAIL  $host không lên lại sau 300 giây"; exit 1; fi
    sleep 3
  done
done
echo "Lên lại sau $((SECONDS - started)) giây"
compare reboot

echo "== make stop, make start"
started=$SECONDS
make -C "$vm_repo" stop
echo "stop: $((SECONDS - started)) giây"
started=$SECONDS
make -C "$vm_repo" start >/dev/null
echo "start: $((SECONDS - started)) giây"
compare stop-start

if [[ "$(vm_address gitlab) $(vm_address k3s-1)" == "$eip_before" ]]; then
  echo "PASS  Elastic IP giữ nguyên: $eip_before"
else
  echo "FAIL  Elastic IP đổi: $eip_before thành $(vm_address gitlab) $(vm_address k3s-1)"
  failures=$((failures + 1))
fi
[[ "$failures" -eq 0 ]]

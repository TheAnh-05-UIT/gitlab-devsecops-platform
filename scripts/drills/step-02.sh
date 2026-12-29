#!/usr/bin/env bash
# Thử sự cố bước 2: tiến trình chết, lỡ giờ backup, reboot VM gitlab.
set -euo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/../lib/vm.sh"
failures=0
check() { if [[ "$1" == "$2" ]]; then echo "PASS  $3 ($1)"; else echo "FAIL  $3: $1, cần $2"; failures=$((failures + 1)); fi; }
ready() { vm_ssh gitlab 'curl -s -o /dev/null -w "%{http_code}" --max-time 5 https://gitlab.devsecops.internal/-/readiness' 2>/dev/null || true; }
# wait_ready <giới hạn giây>: in số giây đã chờ.
wait_ready() {
  local started=$SECONDS
  until [[ "$(ready)" == 200 ]]; do
    if ((SECONDS - started > $1)); then echo "quá $1"; return; fi
    sleep 2
  done
  echo "$((SECONDS - started))"
}
last_backup() { vm_ssh gitlab 'sudo jq -r .id /var/lib/gitlab-backup/last-success.json'; }

echo "== Giết tiến trình Puma, PostgreSQL và Registry"
vm_ssh gitlab 'sudo pkill -9 -f "^[p]uma"; sudo pkill -9 -f "[e]mbedded/bin/postgres"; sudo pkill -9 -f "[e]mbedded/bin/registry"; true'
sleep 2
echo "Tự phục hồi sau $(wait_ready 300) giây"
check "$(ready)" 200 "GitLab tự phục hồi sau khi tiến trình bị giết"
check "$(vm_ssh gitlab 'curl -s -o /dev/null -w "%{http_code}" https://registry.devsecops.internal/v2/')" 401 "Registry trả lời lại"

echo "== Giả lập VM tắt qua giờ backup, rồi reboot"
before="$(last_backup)"
vm_ssh gitlab 'sudo touch -d "2 days ago" /var/lib/systemd/timers/stamp-gitlab-s3-backup.timer; sudo systemctl reboot' || true
sleep 15
echo "GitLab sẵn sàng sau reboot: $(wait_ready 600) giây"
check "$(ready)" 200 "GitLab tự chạy lại sau reboot"
started=$SECONDS
until [[ "$(last_backup 2>/dev/null)" != "$before" ]]; do
  if ((SECONDS - started > 900)); then break; fi
  sleep 10
done
after="$(last_backup)"
if [[ "$after" > "$before" ]]; then echo "PASS  backup lỡ giờ được chạy bù ($before, rồi $after)"; else echo "FAIL  không chạy bù"; failures=$((failures + 1)); fi
[[ "$failures" -eq 0 ]]

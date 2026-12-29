#!/usr/bin/env bash
# Khôi phục GitLab từ S3 vào một VM đã cài đúng phiên bản nhưng CHƯA phục vụ.
#   scripts/restore-gitlab.sh <id|latest> <VM đích>
# VM tự tải bản mã hóa từ S3. Khóa riêng đi từ máy này qua SSH, chỉ nằm trong RAM của
# tiến trình giải mã, không ghi ra đĩa của VM.
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$repo/scripts/lib/secrets.sh"
source "$repo/scripts/lib/vm.sh"

id="${1:?Thiếu id backup hoặc latest}" target="${2:?Thiếu VM đích}"
active="$(jq -r '.all.children.gitlab_active.hosts | keys[0]' "$vm_inventory")"
if [[ "$target" == "$active" ]]; then
  echo "$target đang phục vụ. Khôi phục sẽ ghi đè dữ liệu thật nên script từ chối." >&2
  exit 1
fi

bucket="$("$repo/scripts/ensure-bucket.sh" --check backup 2>/dev/null)"
export AWS_PROFILE="${AWS_PROFILE:-aws-academy}" AWS_DEFAULT_REGION=us-east-1
s3="s3://$bucket"
if [[ "$id" == latest ]]; then
  # Chỉ tính bản có manifest: đã tải lên đủ và đã kiểm checksum.
  id="$(aws s3 ls --recursive "$s3/gitlab-config/" | grep -oE '[0-9]{8}T[0-9]{6}Z/manifest\.json' | sort | tail -1 | cut -d/ -f1)"
fi
[[ "$id" =~ ^[0-9]{8}T[0-9]{6}Z$ ]] || { echo "Không tìm thấy backup" >&2; exit 1; }
manifest="$(aws s3 cp --only-show-errors "$s3/gitlab-config/$id/manifest.json" -)"

step() { printf '%5d giây  %s\n' "$SECONDS" "$1"; }
installed="$(vm_ssh "vm:$target" "dpkg-query -W -f '\${Version}' gitlab-ce")"
wanted="$(jq -r .gitlab_version <<<"$manifest")"
[[ "$installed" == "$wanted" ]] || { echo "$target có GitLab $installed, backup cần $wanted" >&2; exit 1; }
step "Khôi phục $id (GitLab $wanted) vào $target"

# fetch <khóa S3> <file đích>: tải, so SHA-256 với manifest, giải mã.
fetch() {
  local sum
  sum="$(jq -r --arg k "$1" '.sha256[$k]' <<<"$manifest")"
  vm_ssh "vm:$target" "sudo bash -c '
    set -euo pipefail; umask 077
    cat >/dev/shm/restore.key; trap \"rm -f /dev/shm/restore.key /var/opt/gitlab/restore.age\" EXIT
    /usr/local/bin/aws s3 cp --only-show-errors $s3/$1 /var/opt/gitlab/restore.age
    echo \"$sum  /var/opt/gitlab/restore.age\" | sha256sum --check --quiet
    age -d -i /dev/shm/restore.key -o $2 /var/opt/gitlab/restore.age'" <"$backup_private_key"
}

fetch "gitlab-config/$id/gitlab-secrets.json.age" /etc/gitlab/gitlab-secrets.json
fetch "gitlab-data/$id/data.tar.age" "/var/opt/gitlab/backups/${id}_gitlab_backup.tar"
step "Đã tải, đúng checksum, đã giải mã"

vm_ssh "vm:$target" sudo bash -s -- "$id" <<'REMOTE'
set -euo pipefail
backup="/var/opt/gitlab/backups/$1_gitlab_backup.tar"
trap 'rm -f "$backup"' EXIT
chown git:git "$backup"
gitlab-ctl reconfigure >/var/log/gitlab-restore.log 2>&1
gitlab-ctl stop puma >/dev/null
gitlab-ctl stop sidekiq >/dev/null
GITLAB_ASSUME_YES=1 gitlab-backup restore BACKUP="$1" force=yes >>/var/log/gitlab-restore.log 2>&1 ||
  { tail -30 /var/log/gitlab-restore.log; exit 1; }
gitlab-ctl reconfigure >>/var/log/gitlab-restore.log 2>&1
gitlab-ctl restart >/dev/null
for _ in $(seq 100); do
  [[ "$(curl -s -o /dev/null -w '%{http_code}' --resolve gitlab.devsecops.internal:443:127.0.0.1 \
    https://gitlab.devsecops.internal/-/readiness?all=1)" == 200 ]] && exit 0
  sleep 3
done
echo "GitLab không sẵn sàng sau khi khôi phục" >&2
exit 1
REMOTE
step "GitLab trên $target sẵn sàng"
# Secret giải mã được nghĩa là gitlab-secrets.json khớp với database.
vm_ssh "vm:$target" "sudo gitlab-rake gitlab:doctor:secrets 2>/dev/null | tail -2"
step "Xong"

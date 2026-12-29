#!/usr/bin/env bash
# Khôi phục database production từ S3, không cần GitLab.
#   scripts/restore-db.sh <id|latest> <database đích>
# Đích phải là database CHƯA tồn tại: script không ghi đè dữ liệu đang có. Giải mã ở máy
# này; k3s-1 chỉ nhận dữ liệu qua SSH, không nhận khóa.
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$repo/scripts/lib/secrets.sh"
source "$repo/scripts/lib/vm.sh"

id="${1:?Thiếu id backup hoặc latest}" target="${2:?Thiếu tên database đích}"
[[ "$target" =~ ^[a-z][a-z0-9_]{0,40}$ ]] || { echo "Tên database không hợp lệ: $target" >&2; exit 2; }

bucket="$("$repo/scripts/ensure-bucket.sh" --check backup 2>/dev/null)"
export AWS_PROFILE="${AWS_PROFILE:-aws-academy}" AWS_DEFAULT_REGION=us-east-1
s3="s3://$bucket/production-db"
# Có file .json nghĩa là bản đó đã được kiểm checksum sau khi lên S3.
[[ "$id" == latest ]] && id="$(aws s3 ls "$s3/" | grep -oE '[0-9]{8}T[0-9]{6}Z\.json' | sort | tail -1 | cut -d. -f1)"
[[ "$id" =~ ^[0-9]{8}T[0-9]{6}Z$ ]] || { echo "Không tìm thấy backup" >&2; exit 1; }

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
aws s3 cp --only-show-errors "$s3/$id.json" "$work/manifest.json"
aws s3 cp --only-show-errors "$s3/$id.dump.age" "$work/dump.age"
[[ "$(sha256sum <"$work/dump.age" | cut -d' ' -f1)" == "$(jq -r .sha256 "$work/manifest.json")" ]] ||
  { echo "SAI CHECKSUM: $id" >&2; exit 1; }

vm_ssh k3s-1 "sudo -u postgres createdb --owner=event_registration $target"
age -d -i "$backup_private_key" "$work/dump.age" |
  vm_ssh k3s-1 "sudo -u postgres pg_restore --exit-on-error --single-transaction --dbname=$target"
echo "Đã khôi phục $id vào $target"

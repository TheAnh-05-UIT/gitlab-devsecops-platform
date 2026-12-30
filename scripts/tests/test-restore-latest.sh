#!/usr/bin/env bash
# Test restore-gitlab.sh chọn "latest" với aws và ssh giả. Không gọi AWS, không vào VM nào.
set -uo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
failures=0

ok() {
  if [[ "$1" -eq 0 ]]; then echo "ok    $2"; else
    echo "HỎNG  $2"
    sed 's/^/        /' "$work/log"
    failures=$((failures + 1))
  fi
}

mkdir -p "$work/bin" "$work/s3" "$work/repo/scripts" "$work/repo/ansible/inventory"
cp -r "$repo/scripts/lib" "$repo/scripts/restore-gitlab.sh" "$work/repo/scripts/"
printf '#!/bin/bash\necho bucket-test\n' >"$work/repo/scripts/ensure-bucket.sh"
cat >"$work/repo/ansible/inventory/hosts.json" <<'EOF'
{"all": {"vars": {"ansible_ssh_private_key_file": "/dev/null"},
  "hosts": {"new": {"ansible_host": "192.0.2.1"}, "spare": {"ansible_host": "192.0.2.2"}},
  "children": {"gitlab_active": {"hosts": {"new": {}}}}}}
EOF
# s3/<id>: nội dung manifest. FAIL=<id>: đọc manifest đó bị từ chối. FAIL=ls: không liệt kê được.
cat >"$work/bin/aws" <<'EOF'
#!/bin/bash
[[ "$1" == s3 ]] || exit 9
if [[ "$2" == ls ]]; then
  [[ "${FAIL:-}" != ls ]] || exit 254
  for f in "$S3"/*; do
    [[ -e "$f" ]] || continue
    echo "2026-12-30 00:00:00 9 gitlab-config/${f##*/}/gitlab.rb.age"
    [[ ! -s "$f" ]] || echo "2026-12-30 00:00:00 9 gitlab-config/${f##*/}/manifest.json"
  done
elif [[ "$2" == cp ]]; then
  id="$(grep -oE '[0-9]{8}T[0-9]{6}Z' <<<"$*")"
  [[ "${FAIL:-}" != "$id" ]] || exit 254
  cat "$S3/$id"
else exit 9; fi
EOF
# ssh giả trả phiên bản khác bản backup nên script dừng trước khi ghi gì; ghi lại địa chỉ.
printf '#!/bin/bash\necho "$*" >>"$CALLS"; echo khac\n' >"$work/bin/ssh"
chmod +x "$work/bin/"* "$work/repo/scripts/ensure-bucket.sh"
export S3="$work/s3" CALLS="$work/calls"

# backup <id> <máy tạo>; máy "-": manifest đời cũ không ghi máy.
backup() {
  if [[ "$2" == - ]]; then echo "{\"gitlab_version\": \"$1\"}"; else
    echo "{\"host\": \"$2\", \"gitlab_version\": \"$1\"}"; fi >"$S3/$1"
}
# run <tham số>: phiên bản trong manifest chính là id, nên thông báo lỗi cho biết bản đã chọn.
run() { : >"$CALLS"; PATH="$work/bin:$PATH" "$work/repo/scripts/restore-gitlab.sh" "$@" >"$work/log" 2>&1; }
chose() { grep -q "có GitLab khac, backup cần $1\$" "$work/log" && grep -q '192.0.2.2' "$CALLS"; }
# Không chọn được thì phải dừng trước khi SSH vào VM đích.
refused() { [[ "$1" -ne 0 && ! -s "$CALLS" ]]; }

backup 20270101T000000Z new
backup 20270102T000000Z new
run latest spare; chose 20270102T000000Z
ok $? "lấy bản mới nhất của máy đang phục vụ"

backup 20270103T000000Z old
run latest spare; chose 20270102T000000Z && grep -q 'Bỏ qua 20270103T000000Z: máy tạo là old' "$work/log"
ok $? "máy cũ đẩy bản mới hơn: bỏ qua, có báo"

backup 20270104T000000Z -
run latest spare; chose 20270102T000000Z && grep -q 'Bỏ qua 20270104T000000Z' "$work/log"
ok $? "bản không ghi máy tạo: bỏ qua, có báo"

: >"$S3/20270105T000000Z"
run latest spare; chose 20270102T000000Z
ok $? "bản tải dở, chưa có manifest: bỏ qua"

run 20270103T000000Z spare; chose 20270103T000000Z
ok $? "chỉ đích danh id: vẫn dùng được bản của máy khác"

FAIL=20270103T000000Z run latest spare; refused $?
ok $? "không đọc được manifest: dừng, không lùi về bản cũ hơn"

FAIL="ls" run latest spare; refused $?
ok $? "không liệt kê được S3: dừng"

run latest new; refused $?
ok $? "đích là máy đang phục vụ: từ chối"

rm "$S3"/20270101* "$S3"/20270102*
run latest spare; refused $? && grep -q 'Không có backup nào do new tạo' "$work/log"
ok $? "không có bản nào của máy đang phục vụ: dừng, không dùng bản của máy khác"

[[ "$failures" -eq 0 ]] || { echo "$failures test hỏng"; exit 1; }

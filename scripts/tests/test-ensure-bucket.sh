#!/usr/bin/env bash
# Test ensure-bucket.sh với aws giả lưu trạng thái trong file. Không gọi AWS.
set -uo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
failures=0
name=gitlab-devsecops-platform-tfstate

ok() {
  if [[ "$1" -eq 0 ]]; then echo "ok    $2"; else
    echo "HỎNG  $2"
    sed 's/^/        /' "$work/log"
    failures=$((failures + 1))
  fi
}

mkdir -p "$work/bin" "$work/repo/scripts" "$work/repo/terraform/envs/lab"
cp "$repo/scripts/ensure-bucket.sh" "$work/repo/scripts/"
backend="$work/repo/terraform/envs/lab/backend.hcl"
cat >"$work/repo/terraform/envs/lab/terraform.tfvars" <<'EOF'
# aws_profile = "bị-comment"
aws_profile = "lab" # ghi chú
admin_cidr  = "203.0.113.7/32"
EOF

# db.json: {<bucket>: {<lệnh đọc>: <kết quả>}}. FAIL=<lệnh>: lệnh đó bị AccessDenied.
# DEAF=1: nhận lệnh ghi nhưng không lưu.
cat >"$work/bin/aws" <<'EOF'
#!/bin/bash
echo "$AWS_PROFILE $AWS_REGION $*" >>"$CALLS"
[[ "$1 $2" != "sts get-caller-identity" ]] || { echo 111122223333; exit; }
command="$2"; shift 2
if [[ "$command" == "${FAIL:-}" ]]; then echo "An error occurred (AccessDenied) when calling $command" >&2; exit 254; fi
while [[ $# -gt 0 ]]; do case "$1" in
  --bucket) bucket="$2"; shift 2 ;;
  --query) query="$2"; shift 2 ;;
  --expected-bucket-owner) owner="$2"; shift 2 ;;
  --output) shift 2 ;;
  *) value="$2"; shift 2 ;;
esac; done
save() { [[ -n "${DEAF:-}" ]] || { jq "$@" "$DB" >"$DB.new" && mv "$DB.new" "$DB"; }; }
absent() { echo "An error occurred ($1) when calling $command" >&2; exit 254; }
case "$command" in
  list-buckets) p="${query#*\'}"; jq --arg p "${p%%\'*}" '[keys[] | select(startswith($p))]' "$DB"; exit ;;
  create-bucket) save --arg b "$bucket" '.[$b] = {}'; exit ;;
esac
[[ "$owner" == 111122223333 ]] || absent AccessDenied
case "$command" in
  get-*)
    out="$(jq -c --arg b "$bucket" --arg c "$command" '.[$b][$c] // empty' "$DB")"
    [[ -n "$out" ]] && { echo "$out"; exit; }
    case "$command" in
      get-bucket-versioning) ;;
      get-bucket-tagging) absent NoSuchTagSet ;;
      get-bucket-encryption) absent ServerSideEncryptionConfigurationNotFoundError ;;
      get-public-access-block) absent NoSuchPublicAccessBlockConfiguration ;;
      *) absent AccessDenied ;;
    esac ;;
  put-bucket-versioning) save --arg b "$bucket" --arg v "${value#Status=}" '.[$b]["get-bucket-versioning"] = {Status: $v}' ;;
  put-bucket-tagging) save --arg b "$bucket" --argjson v "$value" '.[$b]["get-bucket-tagging"] = $v' ;;
  put-bucket-encryption) save --arg b "$bucket" --argjson v "$value" '.[$b]["get-bucket-encryption"] = {ServerSideEncryptionConfiguration: $v}' ;;
  put-public-access-block) save --arg b "$bucket" --arg v "$value" \
    '.[$b]["get-public-access-block"] = {PublicAccessBlockConfiguration: ($v | split(",") | map(split("=") | {(.[0]): (.[1] == "true")}) | add)}' ;;
  *) absent AccessDenied ;;
esac
EOF
chmod +x "$work/bin/aws"
export DB="$work/db" CALLS="$work/calls" RETRY_DELAY=0
: >"$work/all-calls"

# reset <db.json>
reset() { printf '%s' "$1" >"$DB"; rm -f "$backend"; }
run() {
  : >"$CALLS"
  PATH="$work/bin:$PATH" "$work/repo/scripts/ensure-bucket.sh" "$@" >"$work/out" 2>"$work/log"
  local status=$?
  cat "$CALLS" >>"$work/all-calls"
  return "$status"
}
writes() { grep -cE 's3api (put|create)-' "$CALLS"; }

reset '{}'
run state && [[ "$(<"$work/out")" =~ ^$name-[0-9a-f]{8}$ && "$(writes)" -eq 5 ]] &&
  grep -q "bucket  = \"$(<"$work/out")\"" "$backend" && grep -q 'profile = "lab"' "$backend" &&
  jq -e '.[] | ."get-bucket-versioning".Status == "Enabled"
    and ."get-public-access-block".PublicAccessBlockConfiguration.RestrictPublicBuckets
    and (."get-bucket-tagging".TagSet | any(.Key == "Project"))' "$DB" >/dev/null
ok $? "chưa có bucket: tạo, đặt bốn cấu hình, ghi backend.hcl"

first="$(<"$work/out")"
run state && [[ "$(writes)" -eq 0 && "$(<"$work/out")" == "$first" ]]
ok $? "chạy lại: cùng bucket, không ghi gì"
run --check state && [[ "$(writes)" -eq 0 ]]
ok $? "--check: đạt khi cấu hình đúng"

# Giống hiện trạng thật: Terraform tạo dở, còn thiếu versioning.
partial='{"'$name'-0a1b2c3d":{
 "get-bucket-encryption":{"ServerSideEncryptionConfiguration":{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"},"BucketKeyEnabled":false}]}},
 "get-public-access-block":{"PublicAccessBlockConfiguration":{"BlockPublicAcls":true,"IgnorePublicAcls":true,"BlockPublicPolicy":true,"RestrictPublicBuckets":true}},
 "get-bucket-tagging":{"TagSet":[{"Key":"Project","Value":"gitlab-devsecops-platform"},{"Key":"ManagedBy","Value":"terraform"},{"Key":"Khac","Value":"giữ"}]}}}'
reset "$partial"
! run --check state && [[ "$(writes)" -eq 0 && ! -e "$backend" ]]
ok $? "--check: báo sai khi thiếu versioning, không sửa"
run state && [[ "$(<"$work/out")" == "$name-0a1b2c3d" && "$(writes)" -eq 2 ]] &&
  ! grep -q create-bucket "$CALLS" && grep -q "$name-0a1b2c3d" "$backend" &&
  jq -e '.[]."get-bucket-tagging".TagSet | any(.Key == "Khac")' "$DB" >/dev/null
ok $? "bucket tạo dở: dùng lại, chỉ sửa versioning và tag, giữ tag khác"

reset '{"'$name'-aaaaaaaa":{},"'$name'-bbbbbbbb":{}}'
! run state && [[ "$(writes)" -eq 0 && ! -e "$backend" ]]
ok $? "hai bucket trùng tiền tố: dừng, không ghi"

reset '{"'$name'-aaaaaaaa":{"get-bucket-tagging":{"TagSet":[{"Key":"Project","Value":"openswarm"}]}}}'
! run state && [[ "$(writes)" -eq 0 && ! -e "$backend" ]]
ok $? "bucket của dự án khác: dừng, không ghi"

for command in list-buckets get-bucket-versioning get-bucket-tagging put-bucket-versioning; do
  reset "$partial"
  ! FAIL=$command run state && [[ ! -e "$backend" ]] && ! grep -q create-bucket "$CALLS"
  ok $? "$command bị từ chối: dừng, không tạo bucket, không ghi backend.hcl"
done
reset '{}'
! FAIL=create-bucket run state && [[ ! -e "$backend" ]]
ok $? "không tạo được bucket: dừng, không ghi backend.hcl"

reset "$partial"
! DEAF=1 run state && grep -q 'đọc lại vẫn sai' "$work/log" && [[ ! -e "$backend" ]]
ok $? "ghi mà đọc lại vẫn sai: dừng, không ghi backend.hcl"

reset "$partial"
run backup && [[ "$(<"$work/out")" =~ ^gitlab-devsecops-platform-backup-[0-9a-f]{8}$ && ! -e "$backend" ]]
ok $? "loại backup: bucket riêng, không đụng backend.hcl"

: >"$work/log"
! grep -vE ' (sts get-caller-identity|s3api (list-buckets|create-bucket|get-|put-))' "$work/all-calls" >"$work/log" &&
  ! grep -iE 'delete|object-lock' "$work/all-calls" >"$work/log"
ok $? "không có lệnh xóa hay Object Lock nào"

grep -rnE '"aws_s3_bucket' --include='*.tf' "$repo/terraform" >"$work/log"
[[ $? -eq 1 ]]
ok $? "Terraform không dùng aws_s3_bucket"

[[ "$failures" -eq 0 ]] || { echo "$failures test hỏng"; exit 1; }

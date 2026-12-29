#!/usr/bin/env bash
# Tạo hoặc dùng lại một bucket S3, đặt cấu hình rồi đọc lại để xác nhận.
#   scripts/ensure-bucket.sh state|backup           sửa những gì còn thiếu
#   scripts/ensure-bucket.sh --check state|backup   chỉ đọc, sai cấu hình thì thoát 1
# In tên bucket ra stdout, thông báo ra stderr. Không bao giờ xóa gì.
#
# Không dùng aws_s3_bucket của Terraform: provider luôn đọc Object Lock, mà SCP của
# Learner Lab cấm s3:GetBucketObjectLockConfiguration. Xem docs/aws-limits.md.
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
lab="$repo/terraform/envs/lab"
export AWS_PAGER=""

say() { echo "$*" >&2; }
die() { say "DỪNG: $*"; exit 1; }

check_only=false
if [[ "${1:-}" == --check ]]; then check_only=true; shift; fi
kind="${1:-}"
case "$kind" in
  state) label=tfstate role=terraform-state ;;
  backup) label=backup role=backup ;;
  *) say "Dùng: $0 [--check] state|backup"; exit 2 ;;
esac

# tfvar <tên> <mặc định>: biến chuỗi trong terraform.tfvars. Mặc định khớp variables.tf.
tfvar() {
  local value
  value="$(sed -nE "s/^[[:space:]]*$1[[:space:]]*=[[:space:]]*\"([^\"]*)\".*/\1/p" "$lab/terraform.tfvars" | tail -n 1)"
  printf '%s' "${value:-$2}"
}
[[ -r "$lab/terraform.tfvars" ]] || die "thiếu $lab/terraform.tfvars"
AWS_PROFILE="$(tfvar aws_profile "")"
AWS_REGION="$(tfvar region us-east-1)"
project="$(tfvar project_name gitlab-devsecops-platform)"
[[ -n "$AWS_PROFILE" ]] || die "chưa đặt aws_profile trong terraform.tfvars"
export AWS_PROFILE AWS_REGION

account="$(aws sts get-caller-identity --query Account --output text)" ||
  die "không đăng nhập được AWS, credentials có thể đã hết hạn"

# --- Tìm bucket theo tiền tố, vì tên có hậu tố ngẫu nhiên ---

prefix="$project-$label-"
# list-buckets chỉ trả về bucket của chính account này.
found="$(aws s3api list-buckets --query "Buckets[?starts_with(Name, '$prefix')].Name" --output json)" ||
  die "không liệt kê được bucket"
case "$(jq length <<<"$found")" in
  0) bucket="" ;;
  1) bucket="$(jq -r '.[0]' <<<"$found")" ;;
  *) die "có nhiều bucket bắt đầu bằng $prefix, không tự chọn: $(jq -r 'join(", ")' <<<"$found")" ;;
esac

if [[ -n "$bucket" ]]; then
  say "Dùng lại bucket $bucket"
elif $check_only; then
  die "chưa có bucket $prefix*"
else
  bucket="$prefix$(openssl rand -hex 4)"
  location=()
  [[ "$AWS_REGION" == us-east-1 ]] || location=(--create-bucket-configuration "LocationConstraint=$AWS_REGION")
  aws s3api create-bucket --bucket "$bucket" "${location[@]}" >/dev/null || die "không tạo được bucket $bucket"
  say "Đã tạo bucket $bucket"
fi

# --- Cấu hình: đọc, sửa nếu khác, đọc lại ---

# s3 <lệnh> [tham số]: luôn kèm account, bucket đổi chủ thì lệnh thất bại.
s3() { aws s3api "$1" --bucket "$bucket" --expected-bucket-owner "$account" "${@:2}"; }

# read_config <lệnh> <mã lỗi nghĩa là chưa đặt>: lỗi khác thì dừng, không coi là trống.
read_config() {
  local out
  if out="$(s3 "$1" --output json 2>&1)"; then
    printf '%s' "${out:-{\}}"
  elif [[ -n "$2" && "$out" == *"($2)"* ]]; then
    printf '{}'
  else
    die "$1 lỗi: $out"
  fi
}

# ensure <tên> <lệnh đọc> <mã lỗi chưa đặt> <jq rút gọn> <giá trị cần> <lệnh ghi> <tham số ghi...>
ensure() {
  local name="$1" read="$2" absent="$3" filter="$4" want="$5" current attempt
  shift 5
  want="$(jq -cS . <<<"$want")"
  current="$(read_config "$read" "$absent")"
  current="$(jq -cS "$filter" <<<"$current")"
  if [[ "$current" == "$want" ]]; then
    say "  $name: đúng"
    return
  fi
  if $check_only; then die "$name chưa đúng: $current"; fi
  s3 "$@" >/dev/null || die "không đặt được $name"
  # S3 có thể trả cấu hình cũ trong chốc lát sau khi ghi.
  for attempt in 1 2 3 4 5; do
    current="$(read_config "$read" "$absent")"
    current="$(jq -cS "$filter" <<<"$current")"
    if [[ "$current" == "$want" ]]; then
      say "  $name: đã đặt, đọc lại đúng"
      return
    fi
    [[ "$attempt" -eq 5 ]] || sleep "${RETRY_DELAY:-2}"
  done
  die "$name đọc lại vẫn sai: $current"
}

tag_filter='[.TagSet // [] | .[] | {(.Key): .Value}] | add // {}'
current_tags="$(read_config get-bucket-tagging NoSuchTagSet)"
current_tags="$(jq -c "$tag_filter" <<<"$current_tags")"
owner="$(jq -r '.Project // ""' <<<"$current_tags")"
[[ -z "$owner" || "$owner" == "$project" ]] || die "bucket $bucket mang tag Project=$owner, là của dự án khác"

# put-bucket-tagging ghi đè tất cả, nên gộp với tag đang có.
want_tags="$(jq -c --arg p "$project" --arg r "$role" \
  '. + {Project: $p, Environment: "shared", Role: $r, ManagedBy: "ensure-bucket.sh"}' <<<"$current_tags")"

ensure "chặn public" get-public-access-block NoSuchPublicAccessBlockConfiguration \
  '.PublicAccessBlockConfiguration // {}' \
  '{"BlockPublicAcls":true,"IgnorePublicAcls":true,"BlockPublicPolicy":true,"RestrictPublicBuckets":true}' \
  put-public-access-block --public-access-block-configuration \
  BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true

ensure "mã hóa" get-bucket-encryption ServerSideEncryptionConfigurationNotFoundError \
  '[.ServerSideEncryptionConfiguration.Rules[]?.ApplyServerSideEncryptionByDefault.SSEAlgorithm]' '["AES256"]' \
  put-bucket-encryption --server-side-encryption-configuration \
  '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"}}]}'

ensure "versioning" get-bucket-versioning "" '.Status // "chưa bật"' '"Enabled"' \
  put-bucket-versioning --versioning-configuration Status=Enabled

ensure "tag" get-bucket-tagging NoSuchTagSet "$tag_filter" "$want_tags" \
  put-bucket-tagging --tagging "$(jq -c '{TagSet: [to_entries[] | {Key: .key, Value: .value}]}' <<<"$want_tags")"

# --- backend.hcl cho envs/lab, chỉ ghi khi bucket đã được xác nhận ---

if [[ "$kind" == state ]]; then
  backend="$lab/backend.hcl"
  content="$(printf 'bucket  = "%s"\nregion  = "%s"\nprofile = "%s"' "$bucket" "$AWS_REGION" "$AWS_PROFILE")"
  if [[ -r "$backend" && "$(<"$backend")" == "$content" ]]; then
    say "  backend.hcl: đúng"
  elif $check_only; then
    die "backend.hcl thiếu hoặc không khớp bucket"
  else
    printf '%s\n' "$content" >"$backend.tmp"
    mv "$backend.tmp" "$backend"
    say "  backend.hcl: đã ghi"
  fi
fi

echo "$bucket"

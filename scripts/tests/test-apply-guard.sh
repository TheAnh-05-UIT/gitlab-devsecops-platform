#!/usr/bin/env bash
# Test phần chặn của make apply. Không gọi AWS, không cần credentials.
set -uo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
failures=0

ok() {
  if [[ "$1" -eq 0 ]]; then echo "ok    $2"; else
    echo "HỎNG  $2"
    [[ -n "${3:-}" ]] && printf '%s\n' "$3" | sed 's/^/        /'
    failures=$((failures + 1))
  fi
}

# --- Phần 1: plan thật do Terraform tạo, state viết tay nên không phải apply ---

cat >"$work/state.json" <<'EOF'
{"version":4,"terraform_version":"1.10.0","serial":1,"lineage":"test","outputs":{},"resources":[
 {"mode":"managed","type":"terraform_data","name":"disk","provider":"provider[\"terraform.io/builtin/terraform\"]",
  "instances":[{"schema_version":0,"attributes":{"id":"a","input":{"value":"v1","type":"string"},"output":{"value":"v1","type":"string"},"triggers_replace":{"value":"r1","type":"string"}}}]}]}
EOF

# plan_json <tên> <nội dung main.tf>
plan_json() {
  local dir="$work/$1"
  mkdir -p "$dir"
  cp "$work/state.json" "$dir/terraform.tfstate"
  printf '%s\n' "$2" >"$dir/main.tf"
  if ! { terraform -chdir="$dir" init -input=false &&
    terraform -chdir="$dir" plan -input=false -out=p &&
    terraform -chdir="$dir" show -json p >"$dir/plan.json"; } >"$dir/log" 2>&1; then
    cat "$dir/log" >&2
  fi
}

same='resource "terraform_data" "disk" {
  input            = "v1"
  triggers_replace = "r1"
}'
plan_json noop "$same" &
plan_json create "$same
resource \"terraform_data\" \"extra\" {}" &
plan_json update "${same/v1/v2}" &
plan_json replace "${same/r1/r2}" &
plan_json delete '' &
wait

for name in noop create update; do
  out="$("$repo/scripts/check-plan.sh" <"$work/$name/plan.json" 2>&1)"
  ok $? "cho qua plan thật: $name" "$out"
done
for name in replace delete; do
  out="$("$repo/scripts/check-plan.sh" <"$work/$name/plan.json" 2>&1)"
  status=$?
  result=1
  [[ "$status" -eq 1 && "$out" == *"terraform_data.disk"* ]] && result=0
  ok "$result" "chặn plan thật: $name, có nêu tên resource" "$out"
done

# --- Phần 2: đầu vào khó tạo bằng Terraform ---

# rejects <mô tả> <đầu vào>
rejects() {
  ! "$repo/scripts/check-plan.sh" <<<"$2" >/dev/null 2>&1
  ok $? "chặn: $1"
}
rejects "đầu vào rỗng" ''
rejects "không phải JSON" 'Error: something'
rejects "JSON không phải plan" '{}'
rejects "plan bị lỗi" '{"format_version":"1.2","errored":true}'
rejects "resource đã mất ngoài Terraform" '{"format_version":"1.2","resource_drift":[{"address":"x.y","change":{"actions":["delete"]}}]}'
rejects "hành động lạ" '{"format_version":"1.2","resource_changes":[{"address":"x.y","change":{"actions":["forget"]}}]}'

# --- Phần 3: make apply và make start với terraform, aws giả ---

mkdir -p "$work/bin" "$work/repo/terraform/envs/lab" "$work/repo/scripts"
cp "$repo/Makefile" "$work/repo/"
cp "$repo/scripts/check-plan.sh" "$work/repo/scripts/"
printf '#!/bin/sh\n' >"$work/repo/scripts/generate-inventory.sh"
printf '#!/bin/sh\n' >"$work/repo/scripts/ensure-bucket.sh"
printf '#!/bin/sh\n' >"$work/repo/scripts/wait-ssh.sh"
printf '#!/bin/sh\n' >"$work/bin/aws"
touch "$work/repo/terraform/envs/lab/"{terraform.tfvars,backend.hcl}
cat >"$work/bin/terraform" <<'EOF'
#!/bin/bash
echo "$*" >>"$CALLS"
case "$2" in
  plan) [[ -z "${PLAN_FAILS:-}" ]] || exit 1; touch "$(dirname "$CALLS")/repo/terraform/envs/lab/lab.tfplan" ;;
  show) cat "$PLAN_JSON" ;;
  output) echo '{"aws":{"value":{"profile":"p","region":"r"}},"vms":{"value":{"a":{"instance_id":"i-1"}}}}' ;;
esac
EOF
chmod +x "$work/bin/"* "$work/repo/scripts/"*
export CALLS="$work/calls"

# target <make target> <plan>: in ra mã thoát của make
target() {
  : >"$CALLS"
  PLAN_JSON="$work/$2/plan.json" PATH="$work/bin:$PATH" MAKEFLAGS='' make -C "$work/repo" "$1" >"$work/make.log" 2>&1
}
applied() { grep -qE '^-chdir=[^ ]+ apply' "$CALLS"; }
leftover() { [[ -e "$work/repo/terraform/envs/lab/lab.tfplan" ]]; }

target apply update && grep -qx -- '-chdir=terraform/envs/lab apply -input=false lab.tfplan' "$CALLS" && ! leftover
ok $? "make apply: plan an toàn thì apply đúng file plan, xong thì xóa file" "$(cat "$work/make.log")"

for plan in replace delete; do
  ! target apply "$plan" && ! applied && ! leftover
  ok $? "make apply: $plan thì dừng, không gọi terraform apply" "$(cat "$work/make.log")"
done

! PLAN_FAILS=1 target apply update && ! applied
ok $? "make apply: plan lỗi thì dừng" "$(cat "$work/make.log")"

! target start delete && ! applied
ok $? "make start: cũng bị chặn như make apply" "$(cat "$work/make.log")"

target start noop && grep -q 'plan -input=false -refresh-only' "$CALLS" && applied
ok $? "make start: refresh-only chạy được khi an toàn" "$(cat "$work/make.log")"

[[ "$failures" -eq 0 ]] || { echo "$failures test hỏng"; exit 1; }

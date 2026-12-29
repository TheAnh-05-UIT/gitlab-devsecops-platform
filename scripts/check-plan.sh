#!/usr/bin/env bash
# Chặn terraform plan có xóa hoặc thay thế resource.
# Dùng: terraform show -json <file plan> | scripts/check-plan.sh
# Thoát 0 nếu an toàn, 1 nếu phải dừng. Không đọc được plan thì cũng dừng.
set -euo pipefail

plan="$(cat)"

if ! jq -e 'type == "object" and has("format_version") and (.errored != true)' <<<"$plan" >/dev/null 2>&1; then
  echo "DỪNG: không đọc được plan hoặc plan bị lỗi." >&2
  exit 1
fi

# Thay thế cũng là delete kèm create. resource_drift có delete nghĩa là resource đã
# biến mất ngoài Terraform: apply sẽ lặng lẽ tạo cái mới, ví dụ một đĩa trống.
blocked="$(jq -r '
  def dangerous: any(.change.actions[]; . != "no-op" and . != "read" and . != "create" and . != "update");
  [
    (.resource_changes // [] | .[] | select(dangerous)
      | "  \(.address): \(if (.change.actions | index("create")) then "thay thế" else (.change.actions | join(",")) end)"),
    (.resource_drift // [] | .[] | select(dangerous)
      | "  \(.address): đã bị xóa ngoài Terraform")
  ] | .[]' <<<"$plan")"

if [[ -n "$blocked" ]]; then
  echo "DỪNG: plan xóa hoặc thay thế resource, không apply:" >&2
  echo "$blocked" >&2
  exit 1
fi

jq -r '
  [.resource_changes // [] | .[] | .change.actions[]]
  | "Plan an toàn: \(map(select(. == "create")) | length) tạo, \(map(select(. == "update")) | length) sửa, 0 xóa."' <<<"$plan"

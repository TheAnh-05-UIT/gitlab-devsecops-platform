#!/usr/bin/env bash
# Sinh ansible/inventory/hosts.json từ terraform output. Không commit file này.
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
out="$repo/ansible/inventory/hosts.json"

outputs="$(terraform -chdir="$repo/terraform/envs/lab" output -json)"

if ! jq -e '.vms.value | length > 0' <<<"$outputs" >/dev/null; then
  echo "Chưa có terraform output. Hãy chạy make apply trước." >&2
  exit 1
fi

missing="$(jq -r '.vms.value | to_entries[] | select((.value.public_ip // "") == "") | .key' <<<"$outputs")"
if [[ -n "$missing" ]]; then
  echo "VM chưa có IP public (đang tắt?): $missing. Hãy chạy make start." >&2
  exit 1
fi

backup_bucket="$("$repo/scripts/ensure-bucket.sh" --check backup 2>/dev/null)" ||
  { echo "Chưa có bucket backup đúng cấu hình. Hãy chạy make apply." >&2; exit 1; }

mkdir -p "$(dirname "$out")"
tmp="$(mktemp "$out.XXXXXX")"
trap 'rm -f "$tmp"' EXIT

jq --arg known_hosts "$repo/ansible/.known_hosts" --arg backup_bucket "$backup_bucket" '
  .dns.value as $dns
  | .active_gitlab.value as $active
  | {
      all: {
        vars: {
          ansible_user: "ubuntu",
          ansible_ssh_private_key_file: .ssh_private_key_path.value,
          ansible_ssh_common_args: "-o UserKnownHostsFile=\"\($known_hosts)\" -o StrictHostKeyChecking=accept-new -o IdentitiesOnly=yes",
          gitlab_backup_bucket: $backup_bucket,
          internal_dns_domain: $dns.domain,
          internal_dns_records: $dns.records,
          internal_dns_private_zone: $dns.private_zone
        },
        hosts: (.vms.value | map_values({
          ansible_host: .public_ip,
          internal_dns_address: .private_ip,
          data_disk_volume_id: .data_volume_id
        })),
        children: {
          # Mọi máy cài GitLab. Lúc khôi phục có cả máy cũ lẫn máy mới.
          gitlab_servers: {hosts: (.vms.value | with_entries(select(.key | startswith("gitlab")) | .value = {}))},
          # Máy đang phục vụ. Chỉ máy này được chạy backup.
          gitlab_active: {hosts: {($active): {}}}
        }
      }
    }' <<<"$outputs" >"$tmp"

mv "$tmp" "$out"
echo "Đã ghi $out"

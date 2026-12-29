#!/usr/bin/env bash
# Sinh ngẫu nhiên các secret còn thiếu. Không đổi giá trị đã có, không in giá trị ra.
set -euo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/lib/secrets.sh"

# Bước nào cần thêm secret thì thêm tên vào đây.
names=(
  GITLAB_ROOT_PASSWORD
  # Mã hóa backup và gitlab-secrets.json. Mất khóa này là mất khả năng khôi phục.
  BACKUP_ENCRYPTION_PASSWORD
)

umask 077
mkdir -p "$secrets_dir"
touch "$generated_secrets"
chmod 600 "$generated_secrets"

for name in "${names[@]}"; do
  if [[ -n "$(secret "$generated_secrets" "$name")" ]]; then
    echo "Đã có $name"
  else
    # 32 byte ngẫu nhiên dạng hex: không có ký tự cần escape trong shell, YAML hay URL.
    printf '%s=%s\n' "$name" "$(openssl rand -hex 32)" >>"$generated_secrets"
    echo "Đã sinh $name"
  fi
done
echo "Lưu tại $generated_secrets"

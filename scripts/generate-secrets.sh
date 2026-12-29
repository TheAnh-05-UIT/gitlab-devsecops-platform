#!/usr/bin/env bash
# Sinh ngẫu nhiên các secret còn thiếu và cặp khóa mã hóa backup. Không đổi giá trị
# đã có, không in giá trị ra.
set -euo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/lib/secrets.sh"

# Bước nào cần thêm secret thì thêm tên vào đây.
names=(
  GITLAB_ROOT_PASSWORD
  GITLAB_ADMIN_TOKEN
  PRODUCTION_DB_PASSWORD
  GRAFANA_ADMIN_PASSWORD
)

if ! command -v age-keygen >/dev/null; then
  echo "Thiếu age. Hãy chạy: sudo apt install -y age" >&2
  exit 1
fi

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

# Chỉ khóa công khai được đưa lên VM. Khóa riêng ở lại máy này, chỉ dùng khi khôi phục.
if [[ -e "$backup_private_key" ]]; then
  echo "Đã có khóa backup"
else
  age-keygen -o "$backup_private_key" 2>/dev/null
  echo "Đã sinh khóa backup"
fi
# Luôn suy ra từ khóa riêng, để hai file không bao giờ lệch nhau.
age-keygen -y "$backup_private_key" >"$backup_public_key"

echo "Lưu trong $secrets_dir"
echo "Hãy sao lưu thư mục này ra nơi khác. Mất $(basename "$backup_private_key") là không mở được backup nào."

# shellcheck shell=bash
# Đọc secret cho các script khác. Chỉ để source.
# Không source thẳng file env: một dòng gõ sai sẽ bị chạy như lệnh và lọt ra log.

# shellcheck disable=SC2034  # dùng ở script source file này
{
  secrets_dir="$HOME/.config/gitlab-devsecops-platform"
  user_secrets="$secrets_dir/secrets.env"
  generated_secrets="$secrets_dir/generated.env"
  backup_private_key="$secrets_dir/backup-age.key"
  backup_public_key="$secrets_dir/backup-age.pub"
}

# secret <file> <TÊN>: in giá trị, rỗng nếu không có. Bỏ \r do sửa file bằng Windows.
secret() {
  [[ -r "$1" ]] || return 0
  sed -n "s/^$2=//p" "$1" | tail -n 1 | tr -d '\r'
}

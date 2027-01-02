#!/usr/bin/env bash
# Tạo root CA nội bộ. Người dùng tự chạy; mật khẩu do openssl hỏi trực tiếp.
set -euo pipefail

domain="devsecops.example"
base="$HOME/.config/gitlab-devsecops-platform"
case "${DEVSECOPS_PROFILE:-aws}" in
  aws) ;;
  openstack) base="$HOME/.config/gitlab-devsecops-openstack" ;;
  *) echo "Unknown profile" >&2; exit 2 ;;
esac
ca_dir="$base/ca"
key="$ca_dir/root-ca.key"
cert="$ca_dir/root-ca.crt"

if [[ -e "$key" || -e "$cert" ]]; then
  echo "Đã có CA trong $ca_dir, không ghi đè." >&2
  exit 1
fi

umask 077
mkdir -p "$ca_dir"
chmod 700 "$ca_dir"

# Làm trong thư mục tạm cùng ổ đĩa: hỏng giữa chừng thì không để lại CA dở dang.
work="$(mktemp -d "$ca_dir/.new.XXXXXX")"
trap 'rm -rf "$work"' EXIT

cat >"$work/openssl.cnf" <<EOF
[req]
prompt = no
distinguished_name = dn
x509_extensions = root_ca

[dn]
O = gitlab-devsecops-platform
CN = DevSecOps Internal Root CA

[root_ca]
basicConstraints = critical, CA:true
keyUsage = critical, keyCertSign, cRLSign
subjectKeyIdentifier = hash
# Dù khóa bị lộ, CA này cũng không giả mạo được website khác.
nameConstraints = critical, permitted;DNS:$domain, excluded;IP:0.0.0.0/0.0.0.0, excluded;IP:0:0:0:0:0:0:0:0/0:0:0:0:0:0:0:0
EOF

echo "Đặt mật khẩu cho khóa riêng của CA (nên từ 16 ký tự, lưu trong trình quản lý mật khẩu)."
openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-384 -aes-256-cbc -out "$work/root-ca.key"

echo "Nhập lại mật khẩu đó để ký root certificate."
openssl req -x509 -new -sha384 -days 3650 \
  -config "$work/openssl.cnf" -key "$work/root-ca.key" -out "$work/root-ca.crt"

chmod 600 "$work/root-ca.key" "$work/root-ca.crt"
mv -n "$work/root-ca.key" "$key"
mv -n "$work/root-ca.crt" "$cert"

echo
echo "Đã tạo $cert"
openssl x509 -in "$cert" -noout -subject -enddate -fingerprint -sha256
echo "Hãy sao lưu $key ở nơi an toàn. Không chép vào repo hay lên VM."

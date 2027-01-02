#!/usr/bin/env bash
# Dùng CA nội bộ cấp chứng chỉ máy chủ. Người dùng tự chạy vì cần mật khẩu CA.
#   scripts/issue-cert.sh          cấp chứng chỉ còn thiếu
#   scripts/issue-cert.sh --renew  cấp lại tất cả, bản cũ giữ trong certs/old-<thời gian>
set +x
set -euo pipefail

domain="devsecops.example"
base="$HOME/.config/gitlab-devsecops-platform"
case "${DEVSECOPS_PROFILE:-aws}" in
  aws) ;;
  openstack) base="$HOME/.config/gitlab-devsecops-openstack" ;;
  *) echo "Unknown profile" >&2; exit 2 ;;
esac
days=825
ca_key="$base/ca/root-ca.key"
ca_cert="$base/ca/root-ca.crt"
certs="$base/certs"

# tên file => tên miền trên chứng chỉ
declare -A names=(
  [gitlab]="gitlab.$domain"
  [registry]="registry.$domain"
  [apps]="*.apps.$domain"
)

shared=false
if [[ ${1:-} == --shared-ca ]]; then
  [[ ${DEVSECOPS_PROFILE:-} == openstack && $# == 1 ]] || {
    echo "Use DEVSECOPS_PROFILE=openstack with --shared-ca only." >&2
    exit 2
  }
  shared=true
  shift
  ca_key="$HOME/.config/gitlab-devsecops-platform/ca/root-ca.key"
  ca_cert="$HOME/.config/gitlab-devsecops-platform/ca/root-ca.crt"
  for path in "$base" "$base/ca" "$certs" "$ca_key" "$ca_cert"; do
    [[ "$(realpath -m "$path")" == "$path" ]] || exit 1
  done
  [[ -f "$ca_cert" && -f "$ca_key" && ! -e "$base/ca/root-ca.key" && ! -L "$base/ca/root-ca.key" ]] || {
    echo "Missing original CA or conflicting OpenStack key. Stop." >&2
    exit 1
  }
  openssl verify -check_ss_sig -CAfile "$ca_cert" "$ca_cert"
  openssl x509 -in "$ca_cert" -noout -subject -issuer -dates -fingerprint -sha256 -ext basicConstraints,keyUsage,nameConstraints -checkend "$((days * 86400))"
  openssl x509 -in "$ca_cert" -noout -ext basicConstraints | grep -q 'CA:TRUE'
  openssl x509 -in "$ca_cert" -noout -ext keyUsage | grep -q 'Certificate Sign'
  trust="$base/ca/root-ca.crt"
  [[ ! -L "$trust" ]]
  if [[ -e "$trust" ]]; then
    [[ -f "$trust" ]] && cmp -s "$trust" "$ca_cert" || exit 1
  fi
  for name in gitlab registry apps; do
    for ext in key crt; do
      [[ ! -L "$certs/$name.$ext" && ! -e "$certs/$name.$ext" ]] || {
        echo "Existing OpenStack leaf. Stop without overwriting." >&2
        exit 1
      }
    done
  done
  read -r -p "Confirm trusted CA fingerprint and expiry. Type SIGN: " confirm
  [[ "$confirm" == SIGN ]] || exit 1
fi

renew=false
case "${1:-}" in
  "") ;;
  --renew) renew=true ;;
  *) echo "Dùng: $0 [--renew]" >&2; exit 2 ;;
esac

if [[ ! -r "$ca_key" || ! -r "$ca_cert" ]]; then
  echo "Chưa có CA. Hãy chạy scripts/create-ca.sh trước." >&2
  exit 1
fi

umask 077
mkdir -p "$certs"
chmod 700 "$certs"

todo=()
for name in gitlab registry apps; do
  if ! $renew && [[ -e "$certs/$name.key" || -e "$certs/$name.crt" ]]; then
    echo "Đã có $name, giữ nguyên."
  else
    todo+=("$name")
  fi
done
[[ ${#todo[@]} -gt 0 ]] || exit 0

read -rsp "Mật khẩu CA: " password
echo
# printf là lệnh có sẵn của bash và openssl đọc từ stdin, nên mật khẩu không hiện
# trong danh sách tiến trình hay file tạm.
ca_password() { printf '%s\n' "$password"; }

if ! ca_password | openssl pkey -in "$ca_key" -passin stdin -noout 2>/dev/null; then
  echo "Sai mật khẩu CA." >&2
  exit 1
fi

if $shared; then
  signing_public=$(ca_password | openssl pkey -in "$ca_key" -passin stdin -pubout)
  cert_public=$(openssl x509 -in "$ca_cert" -noout -pubkey)
  [[ -n "$signing_public" && "$signing_public" == "$cert_public" ]] || {
    echo "CA key mismatch" >&2
    exit 1
  }
fi

work="$(mktemp -d "$certs/.new.XXXXXX")"
trap 'rm -rf "$work"' EXIT

for name in "${todo[@]}"; do
  host="${names[$name]}"
  openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-256 -out "$work/$name.key"
  openssl req -new -key "$work/$name.key" -subj "/CN=$host" -out "$work/$name.csr"
  cat >"$work/$name.ext" <<EOF
basicConstraints = critical, CA:false
keyUsage = critical, digitalSignature
extendedKeyUsage = serverAuth
subjectAltName = DNS:$host
subjectKeyIdentifier = hash
authorityKeyIdentifier = keyid
EOF
  ca_password | openssl x509 -req -sha256 -days "$days" -in "$work/$name.csr" \
    -CA "$ca_cert" -CAkey "$ca_key" -passin stdin \
    -set_serial "0x01$(openssl rand -hex 15)" \
    -extfile "$work/$name.ext" -out "$work/$name.crt" 2>/dev/null
  openssl verify -CAfile "$ca_cert" -verify_hostname "${host/\*/test}" "$work/$name.crt" >/dev/null
done
unset password
if $shared; then
  mkdir -p "$base/ca"
  if [[ ! -e "$trust" ]]; then
    (set -C; openssl x509 -in "$ca_cert" -outform PEM > "$trust")
  fi
  for name in "${todo[@]}"; do
    host="${names[$name]}"
    openssl verify -purpose sslserver -CAfile "$trust" -verify_hostname "${host/\*/test}" "$work/$name.crt"
  done
fi

# Chỉ đưa vào chỗ thật khi mọi chứng chỉ đều đã cấp và kiểm được.
if $renew; then
  old="$certs/old-$(date +%Y%m%d-%H%M%S)"
  mkdir "$old"
  for name in "${todo[@]}"; do
    for ext in key crt; do
      [[ ! -e "$certs/$name.$ext" ]] || mv "$certs/$name.$ext" "$old/"
    done
  done
  rmdir "$old" 2>/dev/null || echo "Bản cũ ở $old"
fi

for name in "${todo[@]}"; do
  if $shared; then
    ln "$work/$name.key" "$certs/$name.key"
    ln "$work/$name.crt" "$certs/$name.crt"
  else
    mv "$work/$name.key" "$work/$name.crt" "$certs/"
  fi
  echo "Đã cấp ${names[$name]}, $(openssl x509 -in "$certs/$name.crt" -noout -enddate)"
done

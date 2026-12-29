#!/usr/bin/env bash
# Nghiệm thu bước 1, mục 1 đến 10. In PASS hoặc FAIL từng mục, có FAIL thì thoát 1.
set -uo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
lab="$repo/terraform/envs/lab"
inventory="$repo/ansible/inventory/hosts.json"
ca_cert="$HOME/.config/gitlab-devsecops-platform/ca/root-ca.crt"
hosts=(gitlab build-runner k3s-1)
failures=0

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

# report <mục> <0 nếu đạt> <mô tả> [chi tiết khi hỏng]
report() {
  if [[ "$2" -eq 0 ]]; then
    printf 'PASS  %-3s %s\n' "$1" "$3"
  else
    printf 'FAIL  %-3s %s\n' "$1" "$3"
    [[ -n "${4:-}" ]] && printf '%s\n' "$4" | sed 's/^/            /'
    failures=$((failures + 1))
  fi
}

# run <tên> <lệnh...>: chạy nền, lưu log và mã thoát.
run() {
  local name="$1"
  shift
  { "$@" >"$work/$name.log" 2>&1; echo $? >"$work/$name.rc"; } &
}
rc() { cat "$work/$1.rc" 2>/dev/null || echo 1; }
log() { tail -n "${2:-8}" "$work/$1.log" 2>/dev/null; }

# ansible-lint cài riêng bằng pipx không thấy collection của ansible, nên chỉ cho nó.
lint() {
  local paths
  paths="$(ansible-galaxy collection list --format json 2>/dev/null | jq -r 'keys | join(":")')"
  ANSIBLE_COLLECTIONS_PATH="$paths" ansible-lint --offline --nocolor --project-dir "$repo/ansible"
}

playbook() { cd "$repo/ansible" && ansible-playbook site.yml; }

# Chạy trên VM. Mỗi kết quả là một dòng: <khóa> <giá trị>.
# shellcheck disable=SC2016
remote='
probe() {
  local err
  if err=$(timeout 5 bash -c "exec 3<>/dev/tcp/$1/$2" 2>&1); then echo open
  elif [[ $? -eq 124 ]]; then echo timeout
  elif [[ $err == *"Connection refused"* ]]; then echo refused
  else echo "error"; fi
}
self=$1
for name in gitlab registry test.apps; do
  echo "dns_$name $(getent ahostsv4 "$name.devsecops.internal" | awk "NR==1{print \$1}")" &
done
if curl -sS --max-time 20 -o /dev/null https://github.com; then echo "https ok"; else echo "https fail"; fi &
ca=/usr/local/share/ca-certificates/devsecops-internal-root-ca.crt
if openssl verify -CAfile /etc/ssl/certs/ca-certificates.crt "$ca" >/dev/null 2>&1; then
  echo "ca $(openssl x509 -in "$ca" -noout -fingerprint -sha256)"
else echo "ca missing"; fi &
case $self in
  build-runner)
    echo "gitlab_443 $(probe 10.20.10.10 443)" &
    for port in 22 443 6443; do echo "k3s_$port $(probe 10.20.30.10 $port)" & done ;;
  k3s-1) echo "gitlab_443 $(probe 10.20.10.10 443)" & ;;
  gitlab) echo "k3s_6443 $(probe 10.20.30.10 6443)" & ;;
esac
wait
'

on_vm() {
  local host="$1" address user key
  address="$(jq -r --arg h "$host" '.all.hosts[$h].ansible_host' "$inventory")"
  user="$(jq -r '.all.vars.ansible_user' "$inventory")"
  key="$(jq -r '.all.vars.ansible_ssh_private_key_file' "$inventory")"
  # shellcheck disable=SC2029
  ssh -o BatchMode=yes -o ConnectTimeout=10 -o IdentitiesOnly=yes \
    -o StrictHostKeyChecking=accept-new \
    -o UserKnownHostsFile="\"$repo/ansible/.known_hosts\"" \
    -i "${key/#\~/$HOME}" "$user@$address" "bash -s -- $host" <<<"$remote"
}

# value <vm> <khóa>
value() { awk -v k="$2" '$1 == k { sub(/^[^ ]+ /, ""); print; exit }' "$work/vm-$1.log" 2>/dev/null; }

# expect <mục> <vm> <khóa> <mô tả> <giá trị chấp nhận...>
expect() {
  local item="$1" host="$2" key="$3" text="$4" got want
  shift 4
  got="$(value "$host" "$key")"
  for want in "$@"; do
    if [[ "$got" == "$want" ]]; then
      report "$item" 0 "$host: $text ($got)"
      return
    fi
  done
  report "$item" 1 "$host: $text" "nhận: ${got:-không có kết quả, xem lỗi SSH bên dưới}; cần: $*"
}

echo "Đang kiểm tra, mất khoảng một đến hai phút..."

run fmt terraform fmt -check -recursive "$repo/terraform"
run validate terraform -chdir="$lab" validate -no-color
run lint lint
run guard "$repo/scripts/tests/test-apply-guard.sh"
run bucket_test "$repo/scripts/tests/test-ensure-bucket.sh"
run bucket "$repo/scripts/ensure-bucket.sh" --check state
run plan terraform -chdir="$lab" plan -input=false -no-color -lock=false -detailed-exitcode
run gitleaks gitleaks git --no-banner --no-color --redact --log-opts=--all "$repo"

if [[ -f "$inventory" ]]; then
  # Playbook xong rồi mới đo mạng, để nó không restart DNS giữa lúc đang đo.
  run playbook playbook
  wait
  for host in "${hosts[@]}"; do run "vm-$host" on_vm "$host"; done
else
  echo "Chưa có inventory, hãy chạy make inventory." | tee "$work/playbook.log"
fi
wait

report 1 "$(rc fmt)" "terraform fmt -check" "$(log fmt)"
report 1 "$(rc validate)" "terraform validate" "$(log validate)"
report 1 "$(rc lint)" "ansible-lint" "$(log lint)"
report 1 "$(rc guard)" "make apply chặn plan có xóa hoặc thay thế" "$(log guard)"
report 1 "$(rc bucket_test)" "test script tạo bucket" "$(log bucket_test)"
report 1 "$(rc bucket)" "bucket state đúng cấu hình" "$(log bucket)"

report 2 "$(rc plan)" "terraform plan không có thay đổi" "$(log plan)"

recap="$(sed -n '/^PLAY RECAP/,$p' "$work/playbook.log")"
unchanged="$(grep -cE 'changed=0 +unreachable=0 +failed=0' <<<"$recap")"
idempotent=1
[[ "$(rc playbook)" -eq 0 && "$unchanged" -eq ${#hosts[@]} ]] && idempotent=0
report 3 "$idempotent" "chạy lại playbook, changed=0 trên cả 3 VM" "$(log playbook)"

for host in "${hosts[@]}"; do
  expect 4 "$host" dns_gitlab "gitlab.devsecops.internal" 10.20.10.10
  expect 4 "$host" dns_registry "registry.devsecops.internal" 10.20.10.10
  expect 4 "$host" dns_test.apps "test.apps.devsecops.internal" 10.20.30.10
done

# "open" cũng đạt: rule đã mở và từ bước 2 sẽ có GitLab trả lời.
for host in build-runner k3s-1; do
  expect 5 "$host" gitlab_443 "tới 10.20.10.10:443" refused open
done

for port in 22 443 6443; do
  expect 6 build-runner "k3s_$port" "bị chặn tới 10.20.30.10:$port" timeout
done
expect 7 gitlab k3s_6443 "bị chặn tới 10.20.30.10:6443" timeout

for host in "${hosts[@]}"; do expect 8 "$host" https "ra internet qua HTTPS" ok; done

if fingerprint="$(openssl x509 -in "$ca_cert" -noout -fingerprint -sha256 2>&1)"; then
  for host in "${hosts[@]}"; do expect 9 "$host" ca "root certificate trong kho tin cậy" "$fingerprint"; done
else
  report 9 1 "đọc root certificate tại máy" "$fingerprint"
fi

report 10 "$(rc gitleaks)" "gitleaks quét toàn bộ lịch sử" "$(log gitleaks)"

for host in "${hosts[@]}"; do
  if [[ -f "$work/vm-$host.rc" && "$(rc "vm-$host")" -ne 0 ]]; then
    printf '\nSSH tới %s lỗi:\n%s\n' "$host" "$(log "vm-$host" 3)"
  fi
done

echo
if [[ "$failures" -eq 0 ]]; then
  echo "Kết quả: đạt toàn bộ."
else
  echo "Kết quả: $failures mục không đạt."
  exit 1
fi

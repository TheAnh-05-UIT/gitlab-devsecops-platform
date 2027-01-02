#!/usr/bin/env bash
# Nghiệm thu mọi bước: bước 1 ở file này, bước sau ở scripts/verify/. In PASS hoặc FAIL từng mục, có FAIL thì thoát 1.
set -uo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
lab="$repo/terraform/envs/lab"
source "$(dirname "${BASH_SOURCE[0]}")/lib/vm.sh"
inventory="$vm_inventory"
ca_cert="$HOME/.config/gitlab-devsecops-platform/ca/root-ca.crt"
mapfile -t hosts < <(jq -r '.all.hosts | keys[]' "$inventory" 2>/dev/null)
gitlab_vm="$(jq -r '.all.children.gitlab_active.hosts | keys[0]' "$inventory" 2>/dev/null)"
gitlab_ip="$(jq -r '.all.vars.internal_dns_records.gitlab' "$inventory" 2>/dev/null)"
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

# make configure chạy playbook và các script cấu hình; tất cả phải báo không đổi gì.
playbook() { make -C "$repo" configure; }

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
self=$1 gitlab_ip=$2
for name in gitlab registry test.apps; do
  echo "dns_$name $(getent ahostsv4 "$name.devsecops.example" | awk "NR==1{print \$1}")" &
done
if curl -sS --max-time 20 -o /dev/null https://github.com; then echo "https ok"; else echo "https fail"; fi &
ca=/usr/local/share/ca-certificates/devsecops-internal-root-ca.crt
if openssl verify -CAfile /etc/ssl/certs/ca-certificates.crt "$ca" >/dev/null 2>&1; then
  echo "ca $(openssl x509 -in "$ca" -noout -fingerprint -sha256)"
else echo "ca missing"; fi &
imds=http://169.254.169.254/latest
echo "imds_no_token $(curl -s -m 5 -o /dev/null -w "%{http_code}" $imds/meta-data/)" &
echo "imds_token $(curl -s -m 5 -o /dev/null -w "%{http_code}" -H "X-aws-ec2-metadata-token: $(curl -s -m 5 -X PUT -H "X-aws-ec2-metadata-token-ttl-seconds: 60" $imds/api/token)" $imds/meta-data/)" &
echo "clock $(chronyc -n tracking | grep -q "169.254.169.123" && echo synced)" &
case $self in
  gitlab*) echo "disk $(findmnt -no FSTYPE /var/opt/gitlab)" ;;
  k3s-1) echo "disk $(findmnt -no FSTYPE /var/lib/postgresql)" ;;
esac
case $self in
  build-runner)
    echo "gitlab_443 $(probe $gitlab_ip 443)" &
    for port in 22 443 6443; do echo "k3s_$port $(probe 10.20.30.10 $port)" & done ;;
  k3s-1) echo "gitlab_443 $(probe $gitlab_ip 443)" & ;;
  gitlab*) echo "k3s_6443 $(probe 10.20.30.10 6443)" & ;;
esac
wait
'

on_vm() { vm_ssh "$1" "bash -s -- $1 $gitlab_ip" <<<"$remote"; }

# Mỗi dòng kết quả: PASS nếu máy chủ từ chối, và chỉ còn nhận khóa công khai.
denied_logins() {
  local host="$1" address out
  address="$(vm_address "$host")"
  out="$(ssh -o BatchMode=yes -o ConnectTimeout=10 -o PubkeyAuthentication=no \
    -o PreferredAuthentications=password,keyboard-interactive \
    -o UserKnownHostsFile="\"$vm_known_hosts\"" "ubuntu@$address" true 2>&1)"
  echo "password $([[ "$out" == *"Permission denied (publickey)"* ]] && echo denied || echo "$out")"
  out="$(VM_USER=root vm_ssh "$host" true 2>&1)"
  echo "root $([[ "$out" == *"Permission denied (publickey)"* ]] && echo denied || echo "$out")"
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
run restore_test "$repo/scripts/tests/test-restore-latest.sh"
run bucket "$repo/scripts/ensure-bucket.sh" --check state
run plan terraform -chdir="$lab" plan -input=false -no-color -lock=false -detailed-exitcode
run gitleaks gitleaks git --no-banner --no-color --redact --log-opts=--all "$repo"

if [[ -f "$inventory" ]]; then
  # Playbook xong rồi mới đo mạng, để nó không restart DNS giữa lúc đang đo.
  run playbook playbook
  wait
  for host in "${hosts[@]}"; do
    run "vm-$host" on_vm "$host"
    run "login-$host" denied_logins "$host"
  done
else
  echo "Chưa có inventory, hãy chạy make inventory." | tee "$work/playbook.log"
fi
wait

report 1 "$(rc fmt)" "terraform fmt -check" "$(log fmt)"
report 1 "$(rc validate)" "terraform validate" "$(log validate)"
report 1 "$(rc lint)" "ansible-lint" "$(log lint)"
report 1 "$(rc guard)" "make apply chặn plan có xóa hoặc thay thế" "$(log guard)"
report 1 "$(rc bucket_test)" "test script tạo bucket" "$(log bucket_test)"
report 7 "$(rc restore_test)" "test script khôi phục: latest chỉ nhận bản của máy đang phục vụ" "$(log restore_test)"
report 1 "$(rc bucket)" "bucket state đúng cấu hình" "$(log bucket)"

report 2 "$(rc plan)" "terraform plan không có thay đổi" "$(log plan)"

hosts_seen="$(grep -E ' ok=[0-9]+ +changed=' "$work/playbook.log" | awk '{print $1}' | sort -u | wc -l)"
not_idempotent="$(grep -E 'changed=[1-9]|unreachable=[1-9]|failed=[1-9]' "$work/playbook.log")"
idempotent=1
[[ "$(rc playbook)" -eq 0 && "$hosts_seen" -eq ${#hosts[@]} && -z "$not_idempotent" ]] && idempotent=0
report 3 "$idempotent" "make configure chạy lại, changed=0 ở mọi VM và GitLab" "${not_idempotent:-$(log playbook)}"

for host in "${hosts[@]}"; do
  expect 4 "$host" dns_gitlab "gitlab.devsecops.example" "$gitlab_ip"
  expect 4 "$host" dns_registry "registry.devsecops.example" "$gitlab_ip"
  expect 4 "$host" dns_test.apps "test.apps.devsecops.example" 10.20.30.10
done

# "open" cũng đạt: rule đã mở và từ bước 2 sẽ có GitLab trả lời.
for host in build-runner k3s-1; do
  expect 5 "$host" gitlab_443 "tới $gitlab_ip:443" refused open
done

for port in 22 443 6443; do
  expect 6 build-runner "k3s_$port" "bị chặn tới 10.20.30.10:$port" timeout
done
expect 7 "$gitlab_vm" k3s_6443 "bị chặn tới 10.20.30.10:6443" timeout

for host in "${hosts[@]}"; do expect 8 "$host" https "ra internet qua HTTPS" ok; done

if fingerprint="$(openssl x509 -in "$ca_cert" -noout -fingerprint -sha256 2>&1)"; then
  for host in "${hosts[@]}"; do expect 9 "$host" ca "root certificate trong kho tin cậy" "$fingerprint"; done
else
  report 9 1 "đọc root certificate tại máy" "$fingerprint"
fi

for host in "${hosts[@]}"; do
  expect 11 "$host" imds_no_token "IMDS từ chối yêu cầu không có token" 401
  expect 11 "$host" imds_token "IMDS trả lời khi có token" 200
  expect 11 "$host" clock "giờ đồng bộ với Amazon Time Sync" synced
  for kind in password root; do
    got="$(awk -v k="$kind" '$1 == k { print $2 }' "$work/login-$host.log" 2>/dev/null)"
    ok=1
    [[ "$got" == denied ]] && ok=0
    report 11 "$ok" "$host: SSH từ chối $kind" "$(log "login-$host")"
  done
done
expect 11 "$gitlab_vm" disk "đĩa dữ liệu mount ở /var/opt/gitlab" ext4
expect 11 k3s-1 disk "đĩa dữ liệu mount ở /var/lib/postgresql" ext4

report 10 "$(rc gitleaks)" "gitleaks quét toàn bộ lịch sử" "$(log gitleaks)"

for host in "${hosts[@]}"; do
  if [[ -f "$work/vm-$host.rc" && "$(rc "vm-$host")" -ne 0 ]]; then
    printf '\nSSH tới %s lỗi:\n%s\n' "$host" "$(log "vm-$host" 3)"
  fi
done

# Từ bước 2, mỗi bước một file. Bước 4 và 8 cùng cần Build Runner cho nhiều MR nên chạy
# sau, để bước 3 kiểm được rằng runner đang rảnh mà vẫn không nhận job trái phép.
pending=0
# steps <tên...>: chạy cùng lúc, in lần lượt.
steps() {
  local step file bad
  for step in "$@"; do
    file="$repo/scripts/verify/$step.py"
    [[ -x "$file" ]] && run "$step" "$file"
  done
  wait
  for step in "$@"; do
    [[ -e "$work/$step.log" ]] || continue
    cat "$work/$step.log"
    bad="$(grep -c '^FAIL' "$work/$step.log")"
    # Script chết mà không báo FAIL nào thì vẫn phải tính là hỏng.
    if [[ "$(rc "$step")" -ne 0 && "$bad" -eq 0 ]]; then
      report "?" 1 "$step dừng bất thường"
    fi
    failures=$((failures + bad))
    pending=$((pending + $(grep -c '^CHỜ' "$work/$step.log")))
  done
}
steps gitlab-platform runner-isolation production-release monitoring
steps staging-pipeline gitlab-recovery review-apps

echo
[[ "$pending" -eq 0 ]] || echo "$pending mục CHỜ, không tính là đạt."
if [[ "$failures" -eq 0 ]]; then
  echo "Kết quả: đạt toàn bộ."
else
  echo "Kết quả: $failures mục không đạt."
  exit 1
fi

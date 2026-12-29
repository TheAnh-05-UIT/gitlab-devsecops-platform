# shellcheck shell=bash
# SSH vào VM theo inventory. Chỉ để source.

vm_repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
vm_inventory="$vm_repo/ansible/inventory/hosts.json"
vm_known_hosts="$vm_repo/ansible/.known_hosts"

# "gitlab" nghĩa là máy GitLab đang phục vụ. Muốn chỉ đích danh một VM: "vm:<tên>".
vm_address() {
  jq -r --arg h "$1" '
    (if $h == "gitlab" then .all.children.gitlab_active.hosts | keys[0] else $h | ltrimstr("vm:") end) as $name
    | .all.hosts[$name].ansible_host' "$vm_inventory"
}

# vm_ssh <vm> [tham số ssh hoặc lệnh...]. Đặt VM_USER để đăng nhập bằng tên khác.
vm_ssh() {
  local address key
  address="$(vm_address "$1")"
  key="$(jq -r '.all.vars.ansible_ssh_private_key_file' "$vm_inventory")"
  shift
  # shellcheck disable=SC2029
  ssh -o BatchMode=yes -o ConnectTimeout=10 -o IdentitiesOnly=yes \
    -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile="\"$vm_known_hosts\"" \
    -i "${key/#\~/$HOME}" "${VM_USER:-ubuntu}@$address" "$@"
}

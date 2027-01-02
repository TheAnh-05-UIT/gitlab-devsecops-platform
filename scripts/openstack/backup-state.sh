#!/usr/bin/env bash
# Interactive WSL operator only. Never send key material to logs or arguments.
set +x
set -euo pipefail
umask 077
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
[[ -t 0 && -t 1 ]] || { echo 'Run from an interactive WSL terminal.' >&2; exit 1; }
config="$HOME/.config/gitlab-devsecops-openstack"
keys="$HOME/.local/share/gitlab-devsecops-openstack"
priv="$keys/openstack-lab.age"
pub="$config/backup-recipients.txt"
[[ ! -L "$keys" && ! -L "$config" && ! -L "$priv" && ! -L "$pub" ]]
mkdir -p "$keys" "$config"
[[ $(stat -c %a "$keys") == 700 && -O "$keys" ]]
if [[ ! -e "$priv" ]]; then
    [[ ! -e "$pub" ]] || { echo 'Existing recipient. Use its original recovery key.' >&2; exit 1; }
    read -r -p 'No existing recovery key elsewhere? Type CREATE to generate a new key: ' answer
    [[ "$answer" == CREATE ]]
    set -C
    age-keygen | age -p > "$keys/creating.age"  # encrypted output only
    mv -n "$keys/creating.age" "$priv"
fi
[[ -f "$priv" && -s "$priv" ]]
recipient=$(age -d "$priv" | age-keygen -y)
[[ "$recipient" =~ ^age1[a-z0-9]{58}$ ]]
if [[ ! -e "$pub" ]]; then
    (set -C; printf '%s\n' "$recipient" > "$pub")
fi
if [[ ! -f "$pub" ]] || ! cmp -s "$pub" <(printf '%s\n' "$recipient"); then
    echo 'Recipient mismatch. Stop.' >&2
    exit 1
fi
for kind in adoption storage; do
    name=storage.tfstate
    if [[ "$kind" == adoption ]]; then name=openstack.tfstate; fi
    target=$(python3 -B scripts/openstack/backup_destination.py state "$kind")
    python3 -B scripts/openstack/backup_destination.py audit "$kind"
    age -d -i "$priv" "$target/$name.age" | cmp -s - ".git/openstack/$kind/$name"
    printf '%s verified against source: %s\n' "$kind" "$target"
done

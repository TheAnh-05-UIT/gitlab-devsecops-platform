#!/usr/bin/env bash
# Operator only. No host database, network, bind mounts or persistent PGDATA.
set -euo pipefail
umask 077
cd "$(dirname "$0")/../.."
image=postgres:17.12-alpine
isolated() {
  docker run --rm --pull never --network none --memory 768m --user postgres \
    --tmpfs /var/lib/postgresql/data:rw,size=384m,mode=1777 \
    --entrypoint sh -i "$image" -ec '
      initdb -D "$PGDATA/data" -A trust >/dev/null 2>&1 </dev/null
      pg_ctl -D "$PGDATA/data" -l /tmp/server.log -o "-c listen_addresses= -k /tmp" -w start >/dev/null </dev/null
      export PGHOST=/tmp
      if test "$1" = fixture; then
        psql -Xq -v ON_ERROR_STOP=1 -c "CREATE TABLE probe AS SELECT 42 AS n" >/dev/null
        pg_dump -Fc postgres
      else
        pg_restore --exit-on-error --no-owner --no-acl -d postgres 2>/dev/null
        pg_dump -Fc postgres >/dev/null 2>/dev/null
        if test "$1" = check; then test "$(psql -XAtc "SELECT n FROM probe")" = 42; fi
      fi
    ' restore "$1"
}
if [[ ${1:-} == --fixture ]]; then
  isolated fixture </dev/null | isolated check
  echo 'PostgreSQL isolated fixture OK'
  exit
fi
[[ $# == 0 && -t 0 ]] || exit 2
stamp=$(PYTHONPATH=scripts/openstack python3 -B - <<'PY'
import backup_destination as b
b.check_destination()
b.require(b.audit('postgresql')['count'] > 0)
print(max((b.CATALOG/'postgresql').glob('*.json')).stem)
PY
)
SECONDS=0
age -d -i "$HOME/.local/share/gitlab-devsecops-openstack/openstack-lab.age" \
  "/mnt/d/OpenStackLabBackups/postgresql/$stamp/database.dump.age" | isolated restore
printf 'PostgreSQL isolated restore and re-export OK backup=%s seconds=%s\n' "$stamp" "$SECONDS"

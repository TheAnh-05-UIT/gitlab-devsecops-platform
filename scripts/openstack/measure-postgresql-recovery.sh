#!/usr/bin/env bash
# Controlled logical recovery drill. No mounted data, published ports or live DB.
set -euo pipefail
umask 077
cd "$(dirname "$0")/../.."
[[ $(docker context inspect --format '{{.Endpoints.docker.Host}}') == unix://* && -z ${DOCKER_HOST:-} ]]
[[ $(findmnt -n -o FSTYPE -T /dev/shm) == tmpfs ]]
tmp=$(mktemp -d /dev/shm/event-recovery.XXXXXXXX)
cid=
cleanup() {
  if [[ $cid =~ ^[0-9a-f]{64}$ ]]; then docker stop "$cid" >/dev/null; fi
  rm -f "$tmp"/{key,copy.age}
  rmdir "$tmp"
}
trap cleanup EXIT
trap 'exit 130' INT TERM HUP
age-keygen -o "$tmp/key" 2>/dev/null
cid=$(docker run --rm --pull never --network none --memory 512m --memory-swap 512m \
  --tmpfs /var/lib/postgresql/data:rw,size=256m -d -e POSTGRES_HOST_AUTH_METHOD=trust postgres:17.12-alpine)
db() { docker exec -i -u postgres "$cid" "$@"; }
sql() { db psql -XAtq -v ON_ERROR_STOP=1 -d "$1" -c "$2"; }
for _ in {1..30}; do
  if db pg_isready -h 127.0.0.1 -U postgres >/dev/null; then break; fi
  sleep 1
done
db createdb source
db createdb recovered
cat "$HOME"/event-registration-release/backend/migrations/*.sql | db psql -Xq -v ON_ERROR_STOP=1 source
sql source "INSERT INTO registrations(event_id,name,email) VALUES(1,'Before','before@example.invalid')"
last=$(sql source "SELECT extract(epoch FROM clock_timestamp())")
fingerprint() {
  sql "$1" "SELECT row_to_json(t) FROM events t ORDER BY id; SELECT row_to_json(t) FROM registrations t ORDER BY id" | sha256sum | cut -d' ' -f1
}
expected=$(fingerprint source)
db pg_dump -Fc source | age -r "$(age-keygen -y "$tmp/key")" >"$tmp/copy.age"
checksum=$(sha256sum "$tmp/copy.age")
sql source "INSERT INTO registrations(event_id,name,email) VALUES(2,'After','after@example.invalid')"
incident=$(sql source "SELECT extract(epoch FROM clock_timestamp())")
[[ $(sql source 'SELECT count(*) FROM registrations') == 2 ]]
[[ $(sha256sum "$tmp/copy.age") == "$checksum" ]]
age -d -i "$tmp/key" "$tmp/copy.age" | db pg_restore --exit-on-error --no-owner --no-acl -d recovered
[[ $(fingerprint recovered) == "$expected" ]]
[[ $(sql recovered 'SELECT count(*) FROM registrations') == 1 ]]
done_at=$(sql recovered "SELECT extract(epoch FROM clock_timestamp())")
python3 - "$last" "$incident" "$done_at" "$expected" <<'PY'
import json,sys,time
from decimal import Decimal
last, incident, done = map(Decimal,sys.argv[1:4])
assert last < incident < done
e=dict(scope="isolated PostgreSQL 17.12 logical dump, controlled registrations",
       committed_before_observed=str(last),incident=str(incident),verified=str(done),
       observed_gap_seconds=str(incident-last),restore_verify_seconds=str(done-incident),
       source_rows=2,recovered_rows=1,missing_after_dump=1,snapshot_sha256=sys.argv[4])
with open(f'.git/openstack/postgresql-gap-{time.time_ns()}.json','x') as f:
    json.dump(e,f)
print(e)
PY

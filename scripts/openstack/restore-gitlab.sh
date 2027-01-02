#!/usr/bin/env bash
# Local operator drill only. Never load the live gitlab.rb into the sandbox.
set -Eeuo pipefail
umask 077
cd "$(dirname "$0")/../.."
image=gitlab/gitlab-ce:19.6.4-ce.0
stamp=20270101T192445Z
key=$HOME/.local/share/gitlab-devsecops-openstack/openstack-lab.age
source_dir=/mnt/d/OpenStackLabBackups/gitlab/$stamp
docker image inspect "$image" >/dev/null
[[ $(docker context show) =~ ^(default|desktop-linux)$ && -z ${DOCKER_HOST:-} ]]
[[ $(docker context inspect --format '{{.Endpoints.docker.Host}}') == unix://* ]]
trap 'echo "Restore stopped at line $LINENO" >&2' ERR
mode=${1:-}
[[ $# == 0 && -t 0 || $# == 1 && ( $mode == --preflight || $mode == --check-startup ) ]] || exit 2
runtime=/var/opt/gitlab/gitaly/run
flags=(--rm --pull never --network none --memory 5g --memory-swap 5g --log-driver none
  --tmpfs "/etc/gitlab:size=64m,nosuid,nodev,noexec,mode=0755"
  --tmpfs "/var/log/gitlab:size=128m,nosuid,nodev,noexec,mode=0755"
  --tmpfs "/var/opt/gitlab:size=3g,nosuid,nodev,noexec,mode=0755"
  --tmpfs "$runtime:size=512m,nosuid,nodev,exec,uid=998,gid=998,mode=0700"
  --shm-size 256m --hostname restore.invalid)
cid=
cleanup() {
  local rc=$?
  trap - EXIT
  trap '' INT TERM HUP
  if [[ $cid =~ ^[0-9a-f]{64}$ ]]; then
    docker stop -t 10 "$cid" >/dev/null 2>&1 || true
    # Docker --rm may still be removing tmpfs after stop returns.
    local ids attempt
    for attempt in {1..15}; do
      if ids=$(docker ps -aq --no-trunc --filter "id=$cid") && [[ -z $ids ]]; then
        exit "$rc"
      fi
      if (( attempt < 15 )); then sleep 1; fi
    done
    echo "Cleanup unconfirmed for $cid" >&2
    exit 1
  fi
  exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP

mount_check() {
  docker exec -i "$cid" bash -se <<'CHECK'
set -eu
check() {
  local path=$1 options
  [[ $(findmnt -bn -M "$path" -o FSTYPE) == tmpfs ]]
  [[ $(findmnt -bn -M "$path" -o SIZE) -eq $2 ]]
  options=",$(findmnt -bn -M "$path" -o OPTIONS),"
  [[ $options == *,rw,* && $options == *,nosuid,* && $options == *,nodev,* ]]
  if [[ $3 == exec ]]; then
    [[ $options != *,noexec,* ]]
  else
    [[ $options == *,noexec,* ]]
  fi
  echo "$path $2 bytes $3 nosuid nodev"
}
check /etc/gitlab 67108864 noexec
check /var/log/gitlab 134217728 noexec
check /var/opt/gitlab 3221225472 noexec
dir=/var/opt/gitlab/gitaly/run
check "$dir" 536870912 exec
[[ $(stat -c %U:%a "$dir") == git:700 ]]
runuser -u git -- bash -ec '
  file=$(mktemp /var/opt/gitlab/gitaly/run/probe.XXXXXXXX)
  trap "rm -f -- $file" EXIT
  install -m 0700 /bin/true "$file"
  "$file"
'
CHECK
}

grpc_ready() {
  docker exec -u git "$cid" /opt/gitlab/embedded/bin/ruby -rgrpc/health/v1/health_services_pb -e '
    stub = Grpc::Health::V1::Health::Stub.new("unix:/var/opt/gitlab/gitaly/gitaly.socket", :this_channel_is_insecure)
    result = stub.check(Grpc::Health::V1::HealthCheckRequest.new(service: ""), deadline: Time.now + 3)
    abort unless result.status == :SERVING
  ' 2>/dev/null
}

if [[ $mode == --preflight ]]; then
  cid=$(docker run -d "${flags[@]}" --init --entrypoint sleep "$image" 120)
  mount_check
  docker exec -i "$cid" sh -s <<'CONFIG'
set -eu
base=/var/opt/gitlab/gitaly
mkdir -p /var/opt/gitlab/repos
chown git /var/opt/gitlab/repos "$base"
cd "$base"
cat >probe.toml <<'END'
runtime_dir = "/var/opt/gitlab/gitaly/run"
socket_path = "/var/opt/gitlab/gitaly/gitaly.socket"
bin_dir = "/opt/gitlab/embedded/bin"
[git]
use_bundled_binaries = true
[[storage]]
name = "default"
path = "/var/opt/gitlab/repos"
[gitlab]
url = "http://127.0.0.1"
secret_file = "/var/opt/gitlab/gitaly/probe-secret"
END
head -c 32 /dev/urandom | base64 >probe-secret
chown git probe-secret
chmod 600 probe-secret
CONFIG
  docker exec -d -u git "$cid" /opt/gitlab/embedded/bin/gitaly serve /var/opt/gitlab/gitaly/probe.toml
  for _ in {1..10}; do
    if grpc_ready; then
      echo 'Isolated Gitaly gRPC SERVING'
      exit 0
    fi
    sleep 1
  done
  echo 'Gitaly probe failed' >&2
  exit 1
fi

[[ $(awk '/MemAvailable/{print $2}' /proc/meminfo) -gt 5242880 ]]
PYTHONPATH=scripts/openstack python3 -B - <<'PY'
import backup_destination as b
import json
b.check_destination()
stamp='20270101T192445Z'
receipt=json.loads((b.CATALOG/'gitlab'/(stamp+'.json')).read_text())
b.require(receipt['sha256']=='a98a941f565282406be8687e74ade3b57a9e83e1a57a723b01728dd6f9fb6ebf')
b.bundle.verify('gitlab',b.DEST/'gitlab'/stamp,receipt['sha256'])
PY
SECONDS=0
# No ports, mounts from the host, Docker socket or outbound connectivity.
cid=$(docker run -d "${flags[@]}"   -e "GITLAB_OMNIBUS_CONFIG=external_url 'http://restore.invalid'; prometheus_monitoring['enable']=false; puma['worker_processes']=0; sidekiq['concurrency']=5; registry_external_url 'http://restore.invalid:5050'; registry['database']={'enabled'=>false}; gitlab_rails['smtp_enable']=false; gitlab_rails['gitlab_email_enabled']=false" "$image")
[[ $cid =~ ^[0-9a-f]{64}$ ]]
mount_check
run() { docker exec "$cid" "$@" >/dev/null 2>&1; }
ready() {
  local state pid last='' changes=0 misses=0 stable=0
  for _ in {1..100}; do
    [[ $(docker inspect -f '{{.State.Running}}' "$cid") == true ]] || return 1
    state=$(docker exec "$cid" gitlab-ctl status gitaly 2>/dev/null || :)
    if [[ $state =~ ^run:\ gitaly:[[:space:]]*\(pid\ ([0-9]+)\) ]]; then
      pid=${BASH_REMATCH[1]}
      if [[ -n $last && $pid != "$last" ]]; then
        changes=$((changes+1))
        stable=0
      fi
      last=$pid
      if grpc_ready; then
        misses=0
        stable=$((stable+1))
        if (( stable >= 2 )); then
          if [[ ${1:-} == gitaly ]] || run curl -fsS --max-time 4 -H 'Host: restore.invalid' http://127.0.0.1/-/readiness; then
            mount_check
            echo "Gitaly stable, gRPC SERVING"
            return 0
          fi
        fi
      else
        misses=$((misses+1))
        stable=0
      fi
    elif [[ -n $last || $state == down:* ]]; then
      misses=$((misses+1))
      stable=0
    fi
    if (( changes >= 3 || misses >= 6 )); then
      echo "Unstable Gitaly: PID changes=$changes, failed probes=$misses" >&2
      return 1
    fi
    sleep 4
  done
  echo 'GitLab startup timed out' >&2
  return 1
}
echo 'Waiting for isolated GitLab'
ready
if [[ $mode == --check-startup ]]; then exit 0; fi
run gitlab-ctl stop puma
run gitlab-ctl stop sidekiq
age -d -i "$key" "$source_dir/gitlab-secrets.json.age" | docker exec -i "$cid" sh -ec 'umask 077; cat > /etc/gitlab/gitlab-secrets.json'
run gitlab-ctl reconfigure
run gitlab-ctl stop puma
run gitlab-ctl stop sidekiq
ready gitaly
docker exec "$cid" mkdir -p /var/opt/gitlab/backups
docker exec "$cid" chown git:git /var/opt/gitlab/backups
age -d -i "$key" "$source_dir/data.tar.age" |
  docker exec -i "$cid" sh -ec '
    cd /var/opt/gitlab/backups
    umask 077
    cat > "$1"
    chown git:git "$1"
  ' restore "${stamp}_gitlab_backup.tar"
ready gitaly
echo 'Restoring isolated instance'
run gitlab-backup restore "BACKUP=$stamp" force=yes
run gitlab-ctl restart
ready
run gitlab-rake gitlab:doctor:secrets
docker exec -i "$cid" gitlab-rails runner - >/dev/null 2>&1 <<'RUBY'
project = Project.find_by_full_path('platform/event-registration')
abort unless project && project.ci_pipelines.exists? && project.container_repositories.exists?
abort unless project.repository.commit('main')&.id == 'b96375aef5070d0b91f53087b3cfab5dcf232581'
artifact = Ci::Build.find(8).artifacts_file
abort unless artifact && Digest::SHA256.file(artifact.path).hexdigest == '679f510e857e738d1cecdbe05631ab91b38a92c3f9b86fc6063567101fa96a6a'
# This is the disposable offline instance only. No credentials leave Rails.
require 'net/http'
require 'base64'
require 'json'
require 'digest'
def fetch_local(port, path, headers)
  http = Net::HTTP.new('127.0.0.1', port, nil)
  http.read_timeout = 60
  request = Net::HTTP::Get.new(path, headers.merge('Host' => "restore.invalid:#{port}"))
  response = http.request(request)
  raise "local response #{response.code}" unless response.code == '200'
  response.body
end
abort unless Gitlab.config.gitlab.host == 'restore.invalid'
owner = project.group.owners.first
abort unless owner
pat = owner.personal_access_tokens.create!(name: "isolated-check-#{SecureRandom.hex(5)}",
  scopes: %w[read_api read_registry], expires_at: Date.current + 1.day)
begin
  token = pat.token
  data = fetch_local(80, "/api/v4/projects/#{project.id}/jobs/8/artifacts", {'PRIVATE-TOKEN' => token})
  abort unless Digest::SHA256.hexdigest(data) == Digest::SHA256.file(artifact.path).hexdigest
  basic = Base64.strict_encode64("#{owner.username}:#{token}")
  {
    'backend' => 'bf3434436549649aa7e9a588b08fcc8947abd866497ba130cf918428f757aa10',
    'frontend' => 'f16dc9e3c494dc4e1c03b09da02332c07a90ae22707e8a41399a896db6c97697'
  }.each do |component, expected|
    repo = "platform/event-registration/#{component}"
    args = URI.encode_www_form(service: 'container_registry', scope: "repository:#{repo}:pull")
    jwt = JSON.parse(fetch_local(80, "/jwt/auth?#{args}", {'Authorization' => "Basic #{basic}"})).fetch('token')
    auth = {'Authorization' => "Bearer #{jwt}"}
    accept = 'application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json'
    raw = fetch_local(5050, "/v2/#{repo}/manifests/sha256:#{expected}", auth.merge('Accept'=>accept))
    abort unless Digest::SHA256.hexdigest(raw) == expected
    manifest = JSON.parse(raw)
    (manifest.fetch('layers') + [manifest.fetch('config')]).each do |entry|
      digest = entry.fetch('digest')
      abort unless digest.match?(/\Asha256:[0-9a-f]{64}\z/)
      blob = fetch_local(5050, "/v2/#{repo}/blobs/#{digest}", auth)
      abort unless "sha256:#{Digest::SHA256.hexdigest(blob)}" == digest
    end
  end
ensure
  pat.revoke!
end
RUBY
# Filesystem registry of this pinned CE backup. No credentials or network.
docker exec -i "$cid" /opt/gitlab/embedded/bin/ruby -rjson -rdigest - >/dev/null 2>&1 <<'BLOBS'
def checked_blob(digest)
  abort unless digest.match?(/\A[a-f0-9]{64}\z/)
  root = '/var/opt/gitlab/gitlab-rails/shared/registry/docker/registry/v2/blobs/sha256'
  path = File.join(root, digest[0,2], digest, 'data')
  abort unless Digest::SHA256.file(path).hexdigest == digest
  path
end
%w[bf3434436549649aa7e9a588b08fcc8947abd866497ba130cf918428f757aa10
   f16dc9e3c494dc4e1c03b09da02332c07a90ae22707e8a41399a896db6c97697].each do |digest|
  manifest = JSON.parse(File.read(checked_blob(digest)))
  (manifest.fetch('layers') + [manifest.fetch('config')]).each do |item|
    checked_blob(item.fetch('digest').delete_prefix('sha256:'))
  end
end
BLOBS
printf 'GitLab isolated restore, readiness, repository HEAD, HTTP artifact and Registry pulls verified backup=%s seconds=%s\n' "$stamp" "$SECONDS" | tee ".git/openstack/gitlab-dr-$(date +%s).log"

#!/usr/bin/env python3
"""Nghiệm thu bước 2: GitLab, Registry, khóa main, backup trên S3."""

import io
import json
import pathlib
import sys
import tarfile
import tempfile
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "lib"))
from checks import Checks  # noqa: E402
from git_repo import git_env, run, url  # noqa: E402
from gitlab import DOMAIN, GitLab, REPO, quote, request, vm_address  # noqa: E402
from registry import Registry  # noqa: E402
from vm import vm  # noqa: E402

PROJECT = "platform/smoke-test"
checks = Checks(2)
gl = GitLab()
stamp = str(time.time_ns())


def signup_disabled():
    assert gl.get("/application/settings")["signup_enabled"] is False
    status, headers, _ = request(f"gitlab.{DOMAIN}", vm_address("gitlab"), "GET", "/users/sign_up")
    assert status == 302 and headers["Location"].endswith("/users/sign_in"), f"{status} {headers.get('Location')}"
    return "trang đăng ký chuyển về đăng nhập"


def push_code():
    """Push nhánh phải được, push thẳng main phải bị từ chối vì nhánh được bảo vệ."""
    env = git_env(gl.token)
    with tempfile.TemporaryDirectory() as folder:
        run(["git", "clone", "-q", "--depth=1", url(PROJECT), folder], env=env)
        pathlib.Path(folder, "verify.txt").write_text(stamp)
        run(["git", "add", "."], folder, env)
        run(["git", "commit", "-qm", "test: verify push"], folder, env)
        run(["git", "push", "-q", "origin", f"HEAD:verify-{stamp}"], folder, env)
        head = run(["git", "rev-parse", "HEAD"], folder).stdout.strip()
        assert gl.get(f"/projects/{quote(PROJECT)}/repository/branches/verify-{stamp}")["commit"]["id"] == head
        yield "nhánh thường push được"
        for name, arguments in {"push": [], "force push": ["--force"]}.items():
            result = run(["git", "push", *arguments, "origin", "HEAD:main"], folder, env, check=False)
            assert result.returncode != 0, f"{name} thẳng vào main lại thành công"
            assert "protected branch" in result.stderr, result.stderr
        yield "bị từ chối: protected branch"


def merge_needs_pipeline():
    path = f"/projects/{quote(PROJECT)}/merge_requests"
    mr = gl.post(path, source_branch=f"verify-{stamp}", target_branch="main", title=f"verify {stamp}")
    try:
        for _ in range(20):
            state = gl.get(f"{path}/{mr['iid']}")["detailed_merge_status"]
            if state not in ("checking", "unchecked", "preparing"):
                break
            time.sleep(1)
        # Từ bước 3 có runner nên pipeline có thể đang chạy; điều cần đúng là lệnh merge bị từ chối.
        assert state in ("ci_must_pass", "ci_still_running"), state
        gl.call("PUT", f"{path}/{mr['iid']}/merge", {}, ok=(405, 422))
        return f"{state}, API merge bị từ chối"
    finally:
        gl.put(f"{path}/{mr['iid']}", state_event="close")
        gl.delete(f"/projects/{quote(PROJECT)}/repository/branches/verify-{stamp}")


def push_image():
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as archive:
        entry = tarfile.TarInfo("verify")
        entry.size = len(stamp)
        archive.addfile(entry, io.BytesIO(stamp.encode()))
    registry = Registry(gl.token)
    pushed = registry.push_image(f"{PROJECT}/verify", "latest", buffer.getvalue())
    status, pulled, _ = registry.manifest(f"{PROJECT}/verify", "latest")
    assert (status, pulled) == (200, pushed), f"{status} {pulled} khác {pushed}"
    return pushed[:19]


def anonymous_pull():
    status, _, _ = Registry().manifest(f"{PROJECT}/verify", "latest")
    assert status in (401, 403), status
    return f"HTTP {status}"


def setup_is_idempotent():
    output = run([sys.executable, str(REPO / "scripts/gitlab-setup.py")]).stdout
    assert output.strip().endswith("GitLab: changed=0"), output
    return "changed=0"


def backup():
    """Bản mới nhất trên S3 phải có manifest và đủ ba phần đã mã hóa."""
    result = vm("gitlab", r"""
set -eu
. /etc/gitlab-backup/env; export AWS_DEFAULT_REGION
latest=$(aws s3 ls "s3://$BACKUP_BUCKET/gitlab-config/" | awk '{print $2}' | sort | tail -n 1)
aws s3 cp --only-show-errors "s3://$BACKUP_BUCKET/gitlab-config/${latest}manifest.json" /tmp/verify-manifest.json
for key in $(jq -r '.sha256 | keys[]' /tmp/verify-manifest.json); do
  size=$(aws s3api head-object --bucket "$BACKUP_BUCKET" --key "$key" --query ContentLength --output text)
  head=$(aws s3api get-object --bucket "$BACKUP_BUCKET" --key "$key" --range bytes=0-20 /dev/stdout | head -c 21 | tr -d '\0')
  echo "$key $size $head"
done
echo "$(jq -r .host /tmp/verify-manifest.json) $(hostname -s)"
""")
    *lines, origin = result.strip().splitlines()
    creator, active = origin.split()
    assert creator == active, f"bản mới nhất do {creator} tạo, máy đang phục vụ là {active}"
    names = sorted(line.split()[0].rsplit("/", 1)[1] for line in lines)
    assert names == ["data.tar.age", "gitlab-secrets.json.age", "gitlab.rb.age"], lines
    assert all("age-encryption.org/v1" in line for line in lines), lines
    folders = {line.split("/", 1)[0] for line in lines}
    assert folders == {"gitlab-data", "gitlab-config"}, folders
    return f"{lines[0].split('/')[1]} do {creator} tạo, ba phần đã mã hóa"


def backup_timer():
    result = vm("gitlab", """
systemctl is-enabled gitlab-s3-backup.timer; systemctl is-active gitlab-s3-backup.timer
systemctl show gitlab-s3-backup.timer -p Persistent --value
systemctl show gitlab-s3-backup.service -p Result --value
jq -r .id /var/lib/gitlab-backup/last-success.json
""")
    lines = result.split()
    assert lines[:4] == ["enabled", "active", "yes", "success"], result
    age = time.time() - time.mktime(time.strptime(lines[4], "%Y%m%dT%H%M%SZ")) + time.timezone
    assert age < 26 * 3600, f"bản cuối đã {age / 3600:.1f} giờ"
    return f"bản cuối cách đây {age / 3600:.1f} giờ"


def no_private_key():
    result = vm("gitlab", "grep -rlI 'AGE-SECRET-KEY' /etc /root /home /var/lib/gitlab-backup /usr/local/sbin /usr/local/bin 2>/dev/null; echo done")
    assert result.strip() == "done", result


def only_gitlab_has_aws():
    for host in ("build-runner", "k3s-1"):
        result = vm(host, """
t=$(curl -s -X PUT -H 'X-aws-ec2-metadata-token-ttl-seconds: 60' http://169.254.169.254/latest/api/token)
curl -s -o /dev/null -w '%{http_code}' -H "X-aws-ec2-metadata-token: $t" http://169.254.169.254/latest/meta-data/iam/security-credentials/""")
        assert result == "404", f"{host}: {result}"
    return "build-runner và k3s-1 không có role"


checks.run("tắt đăng ký tự do", signup_disabled)
steps = push_code()
checks.run("push được code", lambda: next(steps))
checks.run("không push thẳng được main, kể cả quản trị", lambda: next(steps))
steps.close()
checks.run("MR không có pipeline đạt thì không merge được", merge_needs_pipeline)
checks.run("push và pull được image, đúng digest", push_image)
checks.run("không đăng nhập thì không pull được image", anonymous_pull)
checks.run("cấu hình GitLab chạy lại không đổi gì", setup_is_idempotent)
checks.run("S3 có đủ dữ liệu, gitlab-secrets.json, gitlab.rb", backup)
checks.run("backup hằng ngày có chạy bù", backup_timer)
checks.run("VM gitlab không giữ khóa giải mã backup", no_private_key)
checks.run("chỉ VM gitlab có quyền AWS", only_gitlab_has_aws)
checks.finish()

#!/usr/bin/env python3
"""GitLab chết đúng lúc backup database: giữ lại, gửi bù, và vẫn khôi phục được từ S3."""

import json
import pathlib
import subprocess
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "lib"))
from checks import Checks  # noqa: E402
from gitlab import REPO  # noqa: E402
from release import PRODUCTION, call  # noqa: E402
from vm import vm  # noqa: E402

checks = Checks("5b")
FOLDER = "/var/lib/db-backup"
queued = []


def files():
    """(các bản dump, các bản đã gửi) trên k3s-1."""
    names = vm("k3s-1", f"cd {FOLDER}; ls").split()
    return ({n.split(".")[0] for n in names if n.endswith(".dump.age")},
            {n.split(".")[0] for n in names if n.endswith(".sent")})


def dump():
    before = files()[0]
    vm("k3s-1", "systemctl start db-backup.service", check=False)
    return (files()[0] - before).pop()


def kept_while_down():
    """Bốn bản liên tiếp khi GitLab chết: không bản nào được xóa dù giới hạn là 3."""
    for _ in range(4):
        queued.append(dump())
    dumps, sent = files()
    assert set(queued) <= dumps and not set(queued) & sent, (queued, dumps, sent)
    assert call(PRODUCTION, "GET", "/api/events")[0] == 200
    return f"{len(queued)} bản chưa gửi đều được giữ, production vẫn chạy"


def restore_without_gitlab():
    name = f"drill_restore_{int(time.time())}"
    started = time.monotonic()
    psql = 'cd /; runuser -u postgres -- psql -XAtd {} -c "{}"'
    try:
        result = subprocess.run([REPO / "scripts/restore-db.sh", "latest", name], capture_output=True, text=True)
        assert result.returncode == 0, result.stdout + result.stderr
        rows = vm("k3s-1", psql.format(name, "select count(*) from events")).strip()
        assert int(rows) >= 3, rows
    finally:
        # Database tạm do chính bài thử này tạo.
        vm("k3s-1", psql.format("postgres", f"drop database if exists {name}"))
    return f"{time.monotonic() - started:.0f} giây"


def sent_after_recovery():
    """Không gọi tay: chờ timer tự gửi bù và tự chuyển lên S3."""
    started = time.monotonic()
    while time.monotonic() - started < 1500:
        done = vm("gitlab", "ls /var/lib/db-backup-relay/done", check=False).split()
        if set(queued) <= set(done):
            break
        time.sleep(10)
    else:
        raise AssertionError(f"chưa tới S3: {set(queued) - set(done)}")
    seconds = time.monotonic() - started
    objects = vm("gitlab", "set -a; . /etc/db-backup-relay/env; aws s3 ls s3://$BACKUP_BUCKET/production-db/")
    assert all(f"{item}.json" in objects and f"{item}.dump.age" in objects for item in queued), objects
    dumps, sent = files()
    assert len(dumps) == 3 and dumps == sent and max(queued) in dumps, (dumps, sent)
    last = json.loads(vm("gitlab", "cat /var/lib/db-backup-relay/last-success.json"))
    assert last["id"] == max(queued), last
    return f"cả {len(queued)} bản tới S3 sau {seconds:.0f} giây kể từ khi GitLab sẵn sàng; k3s-1 còn đúng 3 bản"


def wait_gitlab():
    started = time.monotonic()
    while "200" not in vm("gitlab", "curl -s -o /dev/null -w '%{http_code}' --max-time 5 "
                                    "'https://gitlab.devsecops.internal/-/readiness?all=1'", check=False):
        assert time.monotonic() - started < 400, "GitLab không sẵn sàng"
        time.sleep(3)


try:
    vm("gitlab", "gitlab-ctl stop", check=False)
    checks.run("GitLab chết: bản backup được giữ lại", kept_while_down)
    checks.run("GitLab chết: vẫn khôi phục được từ S3", restore_without_gitlab)
finally:
    vm("gitlab", "gitlab-ctl start", check=False)
wait_gitlab()
checks.run("GitLab sống lại: tự gửi bù", sent_after_recovery)
checks.finish()

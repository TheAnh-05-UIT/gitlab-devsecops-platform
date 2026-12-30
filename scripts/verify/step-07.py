#!/usr/bin/env python3
"""Nghiệm thu bước 7: GitLab đang chạy trên máy khôi phục, máy cũ tắt nhưng còn nguyên."""

import datetime
import json
import pathlib
import re
import subprocess
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "lib"))
from checks import Checks  # noqa: E402
from gitlab import REPO, GitLab  # noqa: E402
from release import PRODUCTION, register  # noqa: E402
from vm import vm  # noqa: E402

checks = Checks(7)
OLD, NEW_IP = "gitlab", "10.20.10.20"


def aws(*arguments):
    result = subprocess.run(["aws", *arguments, "--profile", "aws-academy", "--region", "us-east-1", "--output", "json"],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def psql(query, database="event_registration"):
    return vm("k3s-1", f"cd /; runuser -u postgres -- psql -XAtd {database} -c \"{query}\"").strip()


def active_machine():
    assert vm("gitlab", "hostname -I").split()[0] == NEW_IP
    for host in ("build-runner", "k3s-1"):
        assert vm(host, "getent ahostsv4 gitlab.devsecops.internal | awk 'NR==1{print $1}'").strip() == NEW_IP, host
    return f"mọi VM trỏ gitlab về {NEW_IP}"


def old_machine():
    found = aws("ec2", "describe-instances", "--filters", f"Name=tag:Name,Values=gitlab-devsecops-platform-{OLD}",
                "Name=private-ip-address,Values=10.20.10.10")
    instances = [i for r in found["Reservations"] for i in r["Instances"]]
    assert len(instances) == 1 and instances[0]["State"]["Name"] == "stopped", instances
    volumes = aws("ec2", "describe-volumes", "--filters",
                  f"Name=attachment.instance-id,Values={instances[0]['InstanceId']}")["Volumes"]
    assert sorted(v["Size"] for v in volumes) == [30, 50], volumes
    return "đã tắt, còn đủ 2 đĩa"


def secrets_readable():
    output = vm("gitlab", "gitlab-rake gitlab:doctor:secrets VERBOSE=1 2>/dev/null")
    bad = [line for line in output.splitlines() if re.search(r"failures?: [1-9]", line)]
    assert "failures" in output and not bad, bad or output[-500:]
    return "gitlab-secrets.json khớp với database"


def pipeline_on_new():
    # Database khôi phục mang theo job cũ, nên job phải xong SAU lần khôi phục.
    restored = int(vm("gitlab", "stat -c %W /var/log/gitlab-restore.log"))
    jobs = GitLab().get("/projects/platform%2Fsmoke-test/jobs", scope="success", per_page=1)
    finished = jobs[0]["finished_at"]
    age = datetime.datetime.fromisoformat(finished).timestamp() - restored
    assert restored > 0 and age > 0, (restored, finished)
    return f"job {jobs[0]['name']} xong lúc {finished[:16]}, sau lần khôi phục {age / 60:.0f} phút"


def database_rows():
    """Khôi phục bản mới nhất vào database tạm rồi so từng dòng của mọi bảng."""
    # Có dữ liệu thật để so, tạo qua API như người dùng.
    status, created = register(PRODUCTION)
    assert status == 201, created
    vm("k3s-1", "systemctl start db-backup.service")
    vm("gitlab", "systemctl start db-backup-relay.service")
    name = f"verify_rows_{int(time.time())}"
    tables = psql("select tablename from pg_tables where schemaname = 'public' order by 1").split()
    try:
        result = subprocess.run([REPO / "scripts/restore-db.sh", "latest", name], capture_output=True, text=True)
        assert result.returncode == 0, result.stdout + result.stderr
        assert psql(f"select email from registrations where id = {created['id']}", name) == created["email"]
        total = 0
        for table in tables:
            query = f"select count(*), md5(coalesce(string_agg(t::text, '|' order by t::text), '')) from {table} t"
            production, restored = psql(query), psql(query, name)
            assert production == restored, (table, production, restored)
            total += int(production.split("|")[0])
    finally:
        # Database tạm và dòng đăng ký đều do chính test này tạo.
        psql(f"drop database if exists {name}", "postgres")
        psql(f"delete from registrations where id = {created['id']}")
    return f"{len(tables)} bảng, {total} dòng khớp hoàn toàn"


checks.run("GitLab phục vụ từ máy khôi phục", active_machine)
checks.run("máy GitLab cũ tắt nhưng không bị xóa", old_machine)
checks.run("mọi secret trong database giải mã được", secrets_readable)
checks.run("pipeline chạy được trên máy mới", pipeline_on_new)
checks.run("database production khôi phục vào database tạm, so từng dòng", database_rows)
checks.finish()

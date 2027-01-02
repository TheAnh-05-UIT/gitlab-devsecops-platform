#!/usr/bin/env python3
"""Nghiệm thu bước 5: production, duyệt tay, backup database.

Hai kiểu rollback cần nhiều pipeline nên nằm ở scripts/drills/production-rollback.py.
"""

import json
import pathlib
import subprocess
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "lib"))
from checks import Checks  # noqa: E402
from flow import Project  # noqa: E402
from gitlab import CONFIG, DOMAIN, REPO, ApiError, GitLab, quote, request, secret, vm_address  # noqa: E402
from vm import kubectl, vm  # noqa: E402

PATH = "platform/event-registration"
HOST = f"event-registration.apps.{DOMAIN}"
BACKUP = f"/projects/{quote('platform/db-backup')}"
checks = Checks(5)
gl = GitLab()
project = Project(gl, PATH)
state = {}


def app(path):
    status, _, body = request(HOST, vm_address("k3s-1"), "GET", path)
    assert status == 200, f"{path}: {status}"
    return json.loads(body)


def psql(query, database="event_registration"):
    return vm("k3s-1", f"cd /; runuser -u postgres -- psql -XAtd {database} -c \"{query}\"").strip()


def latest_main_pipeline():
    head = gl.get(f"{project.api}/repository/branches/main")["commit"]["id"]
    return project.main_pipeline(head, 900, {"success", "failed", "canceled", "manual"})


def approval_required():
    pipeline = latest_main_pipeline()
    job = project.jobs(pipeline["id"])["production"]
    assert not job["allow_failure"], "job production không chặn pipeline"
    developer = GitLab(secret("USER_TOKEN_DEV_TEST", "gitlab-tokens.env"))
    try:
        developer.post(f"{project.api}/jobs/{job['id']}/{'play' if job['status'] == 'manual' else 'retry'}")
    except ApiError as error:
        assert error.status == 403, error
        return "developer bấm chạy bị từ chối 403"
    raise AssertionError("developer chạy được job production")


def production_digests():
    """Image đang chạy phải là digest do pipeline của main đẩy lên, và trùng staging đã từng chạy."""
    images = set(kubectl("-n production get deploy -l app.kubernetes.io/instance=event-registration "
                         "-o jsonpath='{range .items[*].spec.template.spec.containers[*]}{.image}{\"\\n\"}{end}'").split())
    version = app("/api/version")["version"]
    sha = gl.get(f"{project.api}/repository/commits/{version}")["id"]
    refs = gl.get(f"{project.api}/repository/commits/{sha}/refs", type="branch")
    assert "main" in {ref["name"] for ref in refs}, refs
    pipeline = gl.get(f"{project.api}/pipelines", sha=sha, ref="main")[0]
    log = project.log(project.jobs(pipeline["id"])["publish"]["id"])
    assert len(images) == 2 and all("@sha256:" in image and image in log for image in images), images
    return f"commit {version}, digest do pipeline #{pipeline['id']} đẩy lên"


def production_database():
    assert vm("k3s-1", "findmnt -no SOURCE /var/lib/postgresql").strip() != vm("k3s-1", "findmnt -no SOURCE /").strip()
    clients = psql("select count(*) from pg_stat_ssl s join pg_stat_activity a using (pid) "
                   "where a.usename = 'event_registration' and s.ssl")
    assert int(clients) >= 1, clients
    assert psql("select rolsuper or rolcreatedb or rolcreaterole from pg_roles where rolname='event_registration'") == "f"
    assert not [p for p in kubectl("-n production get pods -o name").split() if "-db-" in p]
    return "đĩa riêng, kết nối TLS, user không có quyền quản trị"


def staging_cannot_reach_database():
    pod = kubectl("-n staging get pod -l app=event-registration-backend -o name").split()[0]
    code = ("import socket; s=socket.socket(); s.settimeout(3); "
            "print('OPEN' if s.connect_ex(('10.20.30.10',5432)) == 0 else 'BLOCKED')")
    assert kubectl(f'-n staging exec {pod} -c backend -- python -c "{code}"').strip() == "BLOCKED"
    pod = kubectl("-n production get pod -l app=event-registration-backend -o name").split()[0]
    assert kubectl(f'-n production exec {pod} -c backend -- python -c "{code}"').strip() == "OPEN"
    return "production tới được, staging bị chặn"


def no_private_key():
    """Điều kiện 1."""
    found = vm("k3s-1", "grep -rlsI 'AGE-SECRET-KEY' /etc /root /home /var/lib/db-backup /usr/local /opt || true").strip()
    assert not found, found
    result = vm("k3s-1", "f=$(ls /var/lib/db-backup/*.dump.age | tail -1); head -c 21 $f; echo; "
                         "age -d -i /etc/db-backup/backup-age.pub $f >/dev/null 2>&1 && echo DECRYPTED || echo CANNOT_DECRYPT")
    assert result.split("\n")[:2] == ["age-encryption.org/v1", "CANNOT_DECRYPT"], result
    return "k3s-1 không giải mã được"


def token_scope():
    """Điều kiện 2: gọi thẳng từ k3s-1 bằng chính token của nó."""
    call = 'curl -sS -o /dev/null -w "%{http_code} " --header @/etc/db-backup/token '
    api = f"https://gitlab.{DOMAIN}/api/v4"
    other = f"{api}/projects/{quote(PATH)}"
    output = vm("k3s-1", f"echo x > /tmp/verify.txt\n"
                         f"{call} --upload-file /tmp/verify.txt {other}/packages/generic/verify/1/x.txt\n"
                         f"{call} {other}/repository/files/README.md/raw?ref=main\n"
                         f"{call} {other}\n"
                         f"{call} {api}{BACKUP}/repository/tree\n"
                         f"{call} -X DELETE {api}{BACKUP}/packages/1\nrm -f /tmp/verify.txt").split()
    assert len(output) == 5 and all(code in ("401", "403", "404") for code in output), output
    return "ghi, đọc project app và xóa backup đều bị từ chối: " + " ".join(output)


def run_backup():
    """Điều kiện 3 và 6. Chạy backup thật rồi chuyển lên S3."""
    started = time.monotonic()
    vm("k3s-1", "systemctl start db-backup.service")
    local = vm("k3s-1", "cd /var/lib/db-backup; ls *.dump.age; ls *.sent | wc -l").split()
    newest = sorted(local[:-1])[-1].split(".")[0]
    vm("gitlab", "systemctl start db-backup-relay.service")
    last = json.loads(vm("gitlab", "cat /var/lib/db-backup-relay/last-success.json"))
    assert last["id"] == newest, (last, newest)
    state["last"] = last
    remote = gl.get(f"{BACKUP}/packages", package_name="production-db", per_page=100)
    assert len(local) - 1 <= 3 and int(local[-1]) == len(local) - 1, local
    assert len(remote) <= 3, len(remote)
    return f"{newest} tới S3 sau {time.monotonic() - started:.0f} giây; k3s-1 giữ {len(local) - 1}, GitLab giữ {len(remote)}"


def checksum_detects_change():
    """Điều kiện 5: sửa một byte của file trên S3 (bản sao để test), bước kiểm phải báo sai."""
    output = vm("gitlab", f"""
set -a; . /etc/db-backup-relay/env; set +a
f=$(mktemp); aws s3 cp --only-show-errors s3://$BACKUP_BUCKET/production-db/{state['last']['id']}.dump.age $f
db-backup-relay verify production-db/{state['last']['id']}.dump.age {state['last']['sha256']} && echo ORIGINAL_OK
printf X | dd of=$f bs=1 seek=100 conv=notrunc 2>/dev/null
aws s3 cp --only-show-errors $f s3://$BACKUP_BUCKET/verify/tampered.age; rm -f $f
db-backup-relay verify verify/tampered.age {state['last']['sha256']} 2>&1 && echo TAMPERED_ACCEPTED || true
""")
    assert "ORIGINAL_OK" in output and "SAI CHECKSUM" in output and "TAMPERED_ACCEPTED" not in output, output
    return "bản gốc đạt, bản bị sửa báo sai"


def restore():
    """Khôi phục bản mới nhất từ S3 vào database tạm rồi so số dòng. Database tạm do test tạo."""
    name = f"verify_restore_{int(time.time())}"
    started = time.monotonic()
    try:
        result = subprocess.run([REPO / "scripts/restore-db.sh", "latest", name], capture_output=True, text=True)
        assert result.returncode == 0, result.stdout + result.stderr
        assert state["last"]["id"] in result.stdout, result.stdout
        query = "select (select count(*) from events), (select count(*) from schema_migrations)"
        assert psql(query, name) == psql(query), "số dòng khác nhau"
    finally:
        psql(f"drop database if exists {name}", "postgres")
    return f"{time.monotonic() - started:.0f} giây"


def timers():
    lines = vm("k3s-1", "systemctl is-active db-backup.timer db-backup-send.timer").split()
    lines += vm("gitlab", "systemctl is-active db-backup-relay.timer").split()
    assert lines == ["active"] * 3, lines


assert CONFIG.exists()
checks.run("production cần duyệt tay, developer không bấm được", approval_required)
checks.run("production chạy đúng digest từ main", production_digests)
checks.run("PostgreSQL production", production_database)
checks.run("chỉ pod production tới được database production", staging_cannot_reach_database)
checks.run("backup chạy thật tới S3, tự dọn bản cũ", run_backup)
checks.run("k3s-1 không giữ khóa giải mã backup", no_private_key)
checks.run("token backup chỉ ghi được vào project backup", token_scope)
checks.run("kiểm checksum phát hiện file bị sửa", checksum_detects_change)
checks.run("khôi phục database từ S3 vào database tạm", restore)
checks.run("lịch backup và gửi bù đang bật", timers)
checks.finish()

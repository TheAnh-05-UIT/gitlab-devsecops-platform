#!/usr/bin/env python3
"""Thử hai kiểu rollback production bằng bản phát hành lỗi thật, có đo giờ.

    scripts/drills/production-rollback.py

1. Pod không sẵn sàng: Helm tự quay lại, người dùng không bị gián đoạn.
2. App chạy nhưng trả lỗi 500, kèm migration mới: maintainer bấm quay lại; bản cũ chạy
   với schema mới.
Cuối cùng đưa cấu hình đúng trở lại production.
"""

import datetime
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "lib"))
from checks import Checks  # noqa: E402
from release import (PRODUCTION, VALUES, Probe, approve, call, merge_change, production_env, project,  # noqa: E402
                     register, say, version)
from vm import kubectl, vm  # noqa: E402

checks = Checks("5r")


def seconds(job):
    return round(job["duration"])


def migrations():
    return vm("k3s-1", "cd /; runuser -u postgres -- psql -XAtd event_registration "
                       "-c 'select name from schema_migrations order by 1'").split()


def event_time(reason):
    """Thời điểm sự kiện gần nhất trên Deployment, theo giờ UTC."""
    return datetime.datetime.fromisoformat(reason.replace("Z", "+00:00"))


def helm_history():
    return kubectl("-n production get secrets -l owner=helm,name=event-registration --sort-by=.metadata.creationTimestamp "
                   "-o jsonpath='{range .items[*]}{.metadata.labels.version} {.metadata.labels.status} "
                   "{.metadata.creationTimestamp}{\"\\n\"}{end}'").splitlines()


def not_ready(good):
    say("Bản lỗi 1: production cấu hình sai cổng, pod không bao giờ sẵn sàng")
    pipeline = merge_change("bad-port", {VALUES: production_env({"PORT": "9090"})})
    with Probe() as probe:
        job = approve(pipeline["id"])
    log = project.log(job["id"])
    assert job["status"] == "failed", "job deploy phải báo hỏng"
    assert "rollback" in log.lower() or "rolled back" in log.lower(), log[-1500:]
    assert set(probe.results) == {good}, f"người dùng thấy: {sorted(set(probe.results))}"
    history = [line.split() for line in helm_history()[-2:]]
    assert [line[1] for line in history] == ["failed", "deployed"], history
    started, rolled = (event_time(line[2]) for line in history)
    assert version(PRODUCTION) == good
    return (f"job {seconds(job)} giây; Helm phát hiện lỗi sau {(rolled - started).seconds} giây rồi tự quay lại; "
            f"{len(probe.results)} lần gọi đều do bản cũ {good} trả lời")


def app_errors(good):
    say("Bản lỗi 2: cấu hình sai làm đăng ký trả 500, kèm một migration mới")
    before = migrations()
    number = f"{len(before) + 1:03d}"
    pipeline = merge_change("bad-limit", {
        VALUES: production_env({"MAX_REGISTRATIONS_PER_EMAIL": "năm"}),
        f"backend/migrations/{number}_registration_note.sql":
            f"ALTER TABLE registrations ADD COLUMN IF NOT EXISTS note_{number} text;\n"})
    job = approve(pipeline["id"])
    assert job["status"] == "success", project.failed_logs(pipeline["id"])
    bad = version(PRODUCTION)
    status, _ = register(PRODUCTION)
    assert bad != good and status == 500, (bad, status)
    say(f"Production chạy {bad}, đăng ký trả {status}. Bắt đầu quay lại")
    started = time.monotonic()
    job = approve(pipeline["id"], "rollback-production")
    assert job["status"] == "success", project.log(job["id"])[-1500:]
    status, _ = register(PRODUCTION)
    elapsed = time.monotonic() - started
    assert version(PRODUCTION) == good and status == 201, (version(PRODUCTION), status)
    added = set(migrations()) - set(before)
    assert added == {f"{number}_registration_note.sql"}, added
    return (f"{elapsed:.0f} giây từ lúc bấm tới lúc đăng ký lại được, riêng job {seconds(job)} giây; "
            f"bản cũ {good} chạy với schema đã có {number}")


def recover():
    pipeline = merge_change("fix-config", {VALUES: production_env({})})
    job = approve(pipeline["id"])
    assert job["status"] == "success", project.failed_logs(pipeline["id"])
    status, _ = register(PRODUCTION)
    assert status == 201 and pipeline["sha"].startswith(version(PRODUCTION)), status
    # Dữ liệu do chính bài thử này tạo ra.
    vm("k3s-1", "cd /; runuser -u postgres -- psql -Xd event_registration "
                "-c \"delete from registrations where name = 'Kiểm thử' and email like 'test-%@example.com'\"")
    return f"production chạy {version(PRODUCTION)}, triển khai mất {seconds(job)} giây"


if __name__ == "__main__":
    current = version(PRODUCTION)
    say(f"Production đang chạy {current}")
    assert call(PRODUCTION, "GET", "/api/events")[0] == 200
    checks.run("pod không sẵn sàng thì tự quay lại", lambda: not_ready(current))
    checks.run("app trả lỗi thì quay lại bằng tay, bản cũ chạy với schema mới", lambda: app_errors(current))
    checks.run("phát hành bản sửa", recover)
    checks.finish()

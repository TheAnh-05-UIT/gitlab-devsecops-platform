#!/usr/bin/env python3
"""Kịch bản demo, chạy thật từ đầu tới cuối, in kết quả từng cảnh.

1. MR có secret giả bị chặn
2. Sửa MR đó, có review app riêng
3. Merge, staging tự cập nhật
4. Duyệt production
5. Bản lỗi lên production, quay lại
"""

import pathlib
import secrets
import string
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).parent / "lib"))
from checks import Checks  # noqa: E402
from gitlab import DOMAIN, ApiError  # noqa: E402
from release import (PRODUCTION, STAGING, VALUES, approve, call, developer, maintainer, merge_change,  # noqa: E402
                     production_env, project, register, say, version)
from vm import vm  # noqa: E402

checks = Checks("demo")
stamp = time.time_ns()
branch = f"demo-{stamp}"
state = {}


def leaked_secret():
    value = "glpat-" + "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(20))
    state["leak"] = developer.commit(branch, "feat: thêm cấu hình", {"backend/app/leak.py": f'TOKEN = "{value}"\n'})
    state["mr"] = mr = developer.open_mr(branch, "Demo: tính năng mới")
    pipeline = project.mr_pipeline(mr["iid"], state["leak"]["id"])
    jobs = project.jobs(pipeline["id"])
    assert jobs["gitleaks"]["status"] == "failed" and jobs["publish"]["status"] == "skipped", jobs
    try:
        maintainer.gl.put(f"{project.api}/merge_requests/{mr['iid']}/merge")
    except ApiError as error:
        return f"MR !{mr['iid']}: gitleaks hỏng, publish không chạy, bấm merge bị từ chối {error.status}"
    raise AssertionError("merge được MR có secret")


def review_app():
    """Secret đã vào lịch sử nhánh nên phải làm lại nhánh, không chỉ xóa file."""
    developer.gl.delete(f"{project.api}/repository/branches/{branch}")
    clean = f"{branch}-clean"
    commit = developer.commit(clean, "feat: ghi chú phiên bản demo", {
        "docs/demo.md": f"Demo {stamp}\n",
        # Lần demo trước có thể dừng giữa cảnh 5 và để lại cấu hình lỗi trên main.
        VALUES: production_env({})})
    state["mr"] = mr = developer.open_mr(clean, "Demo: tính năng mới, đã bỏ secret")
    state["sha"] = commit["id"]
    pipeline = project.mr_pipeline(mr["iid"], commit["id"])
    assert pipeline["status"] == "success", project.failed_logs(pipeline["id"])
    host = f"mr-{mr['iid']}.apps.{DOMAIN}"
    assert commit["id"].startswith(version(host)) and register(host)[0] == 201
    return f"MR !{mr['iid']} đạt, chạy ở https://{host}"


def staging():
    host = f"mr-{state['mr']['iid']}.apps.{DOMAIN}"
    merged = maintainer.merge(state["mr"]["iid"], state["sha"])
    started = time.monotonic()
    sha = merged["merge_commit_sha"] or merged["sha"]
    state["pipeline"] = pipeline = project.main_pipeline(sha, until={"success", "failed", "canceled", "manual"})
    assert project.jobs(pipeline["id"])["staging"]["status"] == "success", project.failed_logs(pipeline["id"])
    assert sha.startswith(version(STAGING))
    while call(host, "GET", "/api/version")[0] != 404:
        assert time.monotonic() - started < 600, "review app chưa bị xóa"
        time.sleep(3)
    return f"staging chạy {version(STAGING)} sau {time.monotonic() - started:.0f} giây, review app đã tự xóa"


def production():
    before = version(PRODUCTION)
    job = approve(state["pipeline"]["id"])
    assert job["status"] == "success", project.failed_logs(state["pipeline"]["id"])
    state["good"] = version(PRODUCTION)
    assert state["pipeline"]["sha"].startswith(state["good"]) and register(PRODUCTION)[0] == 201
    return f"{before} thành {state['good']}, job {job['duration']:.0f} giây, duyệt để test"


def broken_release():
    pipeline = merge_change("demo-loi", {VALUES: production_env({"MAX_REGISTRATIONS_PER_EMAIL": "năm"})})
    assert approve(pipeline["id"])["status"] == "success"
    bad, status = version(PRODUCTION), register(PRODUCTION)[0]
    assert status == 500, status
    say(f"Production chạy {bad}, đăng ký trả {status}")
    started = time.monotonic()
    assert approve(pipeline["id"], "rollback-production")["status"] == "success"
    assert register(PRODUCTION)[0] == 201 and version(PRODUCTION) == state["good"]
    return f"{bad} trả 500, quay lại {state['good']} sau {time.monotonic() - started:.0f} giây"


def cleanup():
    """Trả cấu hình đúng về main để lần deploy sau không lỗi lại."""
    pipeline = merge_change("demo-sua", {VALUES: production_env({})})
    assert approve(pipeline["id"])["status"] == "success"
    assert register(PRODUCTION)[0] == 201
    # Dữ liệu do chính demo này tạo ra.
    vm("k3s-1", "cd /; runuser -u postgres -- psql -Xd event_registration "
                "-c \"delete from registrations where name = 'Kiểm thử' and email like 'test-%@example.com'\"")
    return f"production chạy {version(PRODUCTION)}"


for title, scene in (
    ("Cảnh 1: MR có secret giả bị chặn", leaked_secret),
    ("Cảnh 2: sửa, có review app", review_app),
    ("Cảnh 3: merge, staging cập nhật", staging),
    ("Cảnh 4: duyệt production", production),
    ("Cảnh 5: bản lỗi, rollback", broken_release),
    ("Kết: phát hành bản sửa", cleanup),
):
    say(title)
    checks.run(title, scene)
    if checks.failures:
        break
checks.finish()

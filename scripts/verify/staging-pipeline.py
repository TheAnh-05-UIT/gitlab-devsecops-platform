#!/usr/bin/env python3
"""Nghiệm thu bước 4: pipeline tới staging. Mở MR thật, gồm hai MR phải bị chặn."""

import concurrent.futures
import json
import pathlib
import secrets
import string
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "lib"))
from checks import Checks  # noqa: E402
from flow import Project  # noqa: E402
from gitlab import DOMAIN, GitLab, request, secret, vm_address  # noqa: E402
from registry import Registry  # noqa: E402
from vm import kubectl  # noqa: E402

PATH = "platform/event-registration"
HOST = f"event-registration-staging.apps.{DOMAIN}"
checks = Checks(4)
admin = GitLab()
project = Project(admin, PATH)
developer_token = secret("USER_TOKEN_DEV_TEST", "gitlab-tokens.env")
developer = Project(GitLab(developer_token), PATH)
stamp = str(time.time_ns())
opened = []


def app(path):
    status, _, body = request(HOST, vm_address("k3s-1"), "GET", path)
    assert status == 200, f"{path}: {status}"
    return json.loads(body)


def open_mr(name, files):
    """MR do developer mở, như người dùng thật."""
    branch = f"verify-{name}-{stamp}"
    commit = developer.commit(branch, f"test: {name}", files)
    opened.append(branch)
    return developer.open_mr(branch, f"Nghiệm thu: {name}"), commit["id"]


def tags(repository):
    return {tag["name"] for repo in admin.get(f"{project.api}/registry/repositories", per_page=100)
            if repo["path"] == f"{PATH}/{repository}"
            for tag in admin.get(f"{project.api}/registry/repositories/{repo['id']}/tags", per_page=100)}


def blocked(mr, sha, job, evidence):
    """Pipeline hỏng đúng ở job cần hỏng, và không job nào từ publish trở đi được chạy."""
    pipeline = project.mr_pipeline(mr["iid"], sha, 1200)
    jobs = project.jobs(pipeline["id"])
    assert pipeline["status"] == "failed", pipeline["status"]
    failed = [name for name, item in jobs.items() if item["status"] == "failed"]
    assert failed == [job], (failed, project.failed_logs(pipeline["id"]))
    log = project.log(jobs[job]["id"])
    assert evidence in log, log[-800:]
    assert jobs["publish"]["status"] == "skipped", jobs["publish"]["status"]
    for component in ("backend", "frontend"):
        assert sha not in tags(f"mr-{mr["iid"]}/{component}") | tags(component), "image đã bị đẩy lên"
    state = admin.get(f"{project.api}/merge_requests/{mr['iid']}")
    assert state["detailed_merge_status"] == "ci_must_pass", state["detailed_merge_status"]
    return f"hỏng ở {job}, publish không chạy, không merge được"


def leaked_secret():
    # Sinh lúc chạy để file test này không tự chứa secret.
    value = "glpat-" + "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(20))
    mr, sha = open_mr("secret", {"backend/app/leak.py": f'TOKEN = "{value}"\n'})
    result = blocked(mr, sha, "gitleaks", "leaks found: 1")
    log = project.log(project.jobs(project.mr_pipeline(mr["iid"], sha)["id"])["gitleaks"]["id"])
    assert value not in log, "log in ra secret"
    return result


def vulnerable_image():
    requirements = project.read("backend/requirements.txt").decode()
    mr, sha = open_mr("vulnerable", {"backend/requirements.txt": requirements + "urllib3==1.26.4\n"})
    return blocked(mr, sha, "trivy-backend", "urllib3")


def good_mr():
    mr, sha = open_mr("good", {"docs/verify.md": stamp})
    pipeline = project.mr_pipeline(mr["iid"], sha, 1200)
    assert pipeline["status"] == "success", project.failed_logs(pipeline["id"])
    jobs = project.jobs(pipeline["id"])
    assert not {"staging", "production"} & set(jobs), sorted(jobs)
    assert sha in tags(f"mr-{mr["iid"]}/backend"), "thiếu image MR"
    assert sha not in tags("backend"), "image MR nằm ở đường dẫn chính"
    return f"image ở mr-{mr["iid"]}/, không có job deploy"


def developer_cannot_push_official_image():
    try:
        Registry(developer_token, "dev-test").push_image(f"{PATH}/backend", f"evil-{stamp}", b"x")
    except AssertionError as error:
        assert "403" in str(error) or "401" in str(error), error
        return "Registry từ chối"
    raise AssertionError("developer đẩy được image vào đường dẫn chính")


def staging_follows_main():
    head = admin.get(f"{project.api}/repository/branches/main")["commit"]["id"]
    pipeline = project.main_pipeline(head, 900, {"success", "failed", "canceled", "manual"})
    jobs = project.jobs(pipeline["id"])
    assert jobs["staging"]["status"] == "success", project.failed_logs(pipeline["id"])
    assert "SMOKE_OK" in project.log(jobs["staging"]["id"])
    version = app("/api/version")["version"]
    assert head.startswith(version), f"staging chạy {version}, main là {head[:8]}"
    assert len(app("/api/events")) >= 3
    return f"đang chạy {version}"


def staging_uses_digest():
    images = kubectl("-n staging get pods -l app.kubernetes.io/instance=event-registration "
                     "-o jsonpath='{range .items[*].spec.containers[*]}{.image}{\"\\n\"}{end}'").split()
    own = [image for image in images if PATH in image]
    assert len(own) >= 2 and all(f"registry.{DOMAIN}/{PATH}/" in i and "@sha256:" in i for i in own), images
    assert not any("/mr-" in image for image in own), images
    return f"{len(own)} image theo digest"


def metrics_hidden():
    status, _, body = request(HOST, vm_address("k3s-1"), "GET", "/metrics")
    assert b"app_requests_total" not in body, status


try:
    with concurrent.futures.ThreadPoolExecutor() as pool:
        tests = {
            "MR chứa secret giả bị chặn": pool.submit(leaked_secret),
            "MR có image lỗ hổng nghiêm trọng bị chặn": pool.submit(vulnerable_image),
            "MR sạch đạt, image ở đường dẫn riêng": pool.submit(good_mr),
        }
    for text, future in tests.items():
        checks.run(text, future.result)
    checks.run("developer không đẩy được image vào đường dẫn chính", developer_cannot_push_official_image)
    checks.run("staging chạy đúng commit mới nhất của main", staging_follows_main)
    checks.run("staging dùng image theo digest từ main", staging_uses_digest)
    checks.run("/metrics của app không lộ ra ngoài", metrics_hidden)
finally:
    for branch in opened:
        for mr in admin.get(f"{project.api}/merge_requests", source_branch=branch, state="opened"):
            project.close_mr(mr["iid"])
        admin.call("DELETE", f"{project.api}/repository/branches/{branch}")
checks.finish()

"""Đưa thay đổi của event-registration qua MR, main, staging rồi production, có đo giờ."""

import json
import threading
import time

import yaml

from flow import Project
from gitlab import DOMAIN, GitLab, request, secret, vm_address

PATH = "platform/event-registration"
PRODUCTION = f"event-registration.apps.{DOMAIN}"
STAGING = f"event-registration-staging.apps.{DOMAIN}"
VALUES = "chart/values-production.yaml"

gl = GitLab()
project = Project(gl, PATH)
# Duyệt để TEST bằng tài khoản thử nghiệm, không phải người thật duyệt.
maintainer = Project(GitLab(secret("USER_TOKEN_MAINTAINER_TEST", "gitlab-tokens.env")), PATH)
developer = Project(GitLab(secret("USER_TOKEN_DEV_TEST", "gitlab-tokens.env")), PATH)


def say(text):
    print(f"{time.strftime('%H:%M:%S')}  {text}", flush=True)


def call(host, method, path, data=None):
    headers = {"Content-Type": "application/json"} if data else {}
    status, _, body = request(host, vm_address("k3s-1"), method, path, headers, json.dumps(data) if data else None)
    try:
        return status, json.loads(body)
    except ValueError:
        return status, body


def version(host):
    status, body = call(host, "GET", "/api/version")
    return body["version"] if status == 200 else f"HTTP {status}"


def register(host, event=2):
    """Đăng ký thử một chỗ. Email @example.com để phân biệt với dữ liệu thật."""
    return call(host, "POST", f"/api/events/{event}/registrations",
                {"name": "Kiểm thử", "email": f"test-{time.time_ns()}@example.com"})


def production_env(values):
    """Nội dung values-production.yaml với phần env thay bằng values."""
    document = yaml.safe_load(project.read(VALUES))
    document.pop("env", None)
    if values:
        document["env"] = values
    return yaml.safe_dump(document, sort_keys=False, allow_unicode=True)


def merge_change(name, files, delete=()):
    """Developer mở MR, maintainer merge khi pipeline đạt. Trả về pipeline main, staging đã xong."""
    branch = f"{name}-{time.time_ns()}"
    commit = developer.commit(branch, f"{name}: thay đổi để kiểm thử", files, delete=delete)
    started = time.monotonic()
    mr = developer.open_mr(branch, f"Kiểm thử: {name}")
    pipeline = project.mr_pipeline(mr["iid"], commit["id"])
    assert pipeline["status"] == "success", project.failed_logs(pipeline["id"])
    say(f"MR !{mr['iid']} đạt pipeline sau {time.monotonic() - started:.0f} giây")
    started = time.monotonic()
    merged = maintainer.merge(mr["iid"], commit["id"])
    pipeline = project.main_pipeline(merged["merge_commit_sha"] or merged["sha"],
                                     until={"success", "failed", "canceled", "manual"})
    assert project.jobs(pipeline["id"])["staging"]["status"] == "success", project.failed_logs(pipeline["id"])
    say(f"Staging chạy {version(STAGING)} sau {time.monotonic() - started:.0f} giây kể từ lúc merge")
    return pipeline


def approve(pipeline_id, job="production"):
    """Maintainer thử nghiệm bấm job chạy tay qua API. Trả về job khi chạy xong."""
    job_id = project.jobs(pipeline_id)[job]["id"]
    maintainer.gl.post(f"{project.api}/jobs/{job_id}/play")
    say(f"maintainer-test duyệt job {job} (duyệt để TEST)")
    return project.wait_job(pipeline_id, job, {"success", "failed"})


class Probe(threading.Thread):
    """Gọi production liên tục để đo gián đoạn trong lúc deploy."""

    def __init__(self):
        super().__init__(daemon=True)
        self.results = []
        self.stopped = threading.Event()

    def run(self):
        while not self.stopped.wait(0.5):
            try:
                self.results.append(version(PRODUCTION))
            except OSError as error:
                self.results.append(type(error).__name__)

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *_):
        self.stopped.set()
        self.join(30)

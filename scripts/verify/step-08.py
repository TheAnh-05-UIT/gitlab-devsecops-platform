#!/usr/bin/env python3
"""Nghiệm thu bước 8: review app. Mở hai MR thật, đóng một, cho một hết hạn."""

import concurrent.futures
import datetime
import json
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "lib"))
from checks import Checks  # noqa: E402
from gitlab import DOMAIN  # noqa: E402
from release import call, developer, gl, project, register  # noqa: E402
from vm import kubectl, vm  # noqa: E402

checks = Checks(8)
stamp = time.time_ns()
mrs = {}
ACCOUNT = "system:serviceaccount:review-runner:deployer"


def host(mr):
    return f"mr-{mr['iid']}.apps.{DOMAIN}"


def open_mr(name):
    files = {"docs/verify.md": f"{name} {stamp}\n"}
    if name == "expire":
        # Hạn ngắn để thử tự xóa mà không phải chờ hai ngày.
        files[".gitlab-ci.yml"] = project.read(".gitlab-ci.yml").decode().replace(
            "REVIEW_TTL: 2 days", "REVIEW_TTL: 1 minute")
    branch = f"review-{name}-{stamp}"
    commit = developer.commit(branch, f"test: review {name}", files)
    mrs[name] = mr = developer.open_mr(branch, f"Nghiệm thu review app: {name}")
    pipeline = project.mr_pipeline(mr["iid"], commit["id"], 1200)
    assert pipeline["status"] == "success", project.failed_logs(pipeline["id"])
    mr["sha"] = commit["id"]
    return mr


def leftovers(mr):
    """Mọi thứ còn lại của một release: pod, đĩa, Secret, Service, Ingress."""
    release = f"mr-{mr['iid']}"
    names = kubectl("-n review get deploy,statefulset,pods,pvc,secrets,services,ingress -o name").split()
    return [name for name in names if f"/{release}-" in name or name.endswith(f"/{release}")
            or f"-{release}-" in name or f".{release}." in name]


def wait_removed(mr, timeout=300):
    started = time.monotonic()
    while leftovers(mr):
        assert time.monotonic() - started < timeout, leftovers(mr)
        time.sleep(3)
    assert call(host(mr), "GET", "/api/version")[0] == 404
    return round(time.monotonic() - started)


def two_links():
    with concurrent.futures.ThreadPoolExecutor() as pool:
        first, second = pool.map(open_mr, ("close", "expire"))
    for mr in (first, second):
        assert mr["sha"].startswith(call(host(mr), "GET", "/api/version")[1]["version"])
        environment = gl.get(f"{project.api}/environments", name=f"review/mr-{mr['iid']}")[0]
        assert environment["external_url"] == f"https://{host(mr)}", environment
    return f"https://{host(first)} và https://{host(second)}"


def separate_databases():
    first, second = mrs["close"], mrs["expire"]

    def seats(mr):
        return call(host(mr), "GET", "/api/events/1")[1]["available"]
    before = seats(second)
    assert register(host(first), 1)[0] == 201
    assert seats(first) == before - 1 and seats(second) == before, (seats(first), seats(second), before)
    return "đăng ký ở MR này không hiện ở MR kia"


def limits():
    quota = json.loads(kubectl("-n review get resourcequota review -o json"))["status"]
    assert {"pods", "limits.memory", "requests.storage"} <= set(quota["hard"]), quota
    pods = json.loads(kubectl("-n review get pods -o json"))["items"]
    assert pods and all(c["resources"]["limits"].get("memory") and c["resources"]["limits"].get("cpu")
                        for pod in pods for c in pod["spec"]["containers"])
    return f"đang dùng {quota['used']['limits.memory']} trên {quota['hard']['limits.memory']} RAM"


def runner_permissions():
    """Hỏi API server bằng danh tính của job review, rồi thử một lệnh thật."""
    script = "\n".join(
        f'echo "{namespace} {verb} {resource} $(k3s kubectl auth can-i {verb} {resource} -n {namespace} --as={ACCOUNT})"'
        for namespace in ("staging", "production", "kube-system", "monitoring", "deploy-runner")
        for verb, resource in (("get", "secrets"), ("create", "deployments"), ("get", "pods"), ("delete", "services")))
    script += f'\necho "review create networkpolicies $(k3s kubectl auth can-i create networkpolicies -n review --as={ACCOUNT})"'
    script += f'\necho "review create rolebindings $(k3s kubectl auth can-i create rolebindings -n review --as={ACCOUNT})"'
    lines = vm("k3s-1", script).splitlines()
    assert len(lines) == 22 and all(line.endswith(" no") for line in lines), "\n".join(lines)
    assert vm("k3s-1", f"k3s kubectl auth can-i create deployments -n review --as={ACCOUNT}").strip() == "yes"
    real = kubectl(f"-n production delete deployment event-registration-backend --as={ACCOUNT} 2>&1", check=False)
    assert "forbidden" in real, real
    return f"{len(lines)} quyền bị từ chối, xóa thử production: Forbidden"


def network():
    code = ("import socket\n"
            "for name, port in (('10.20.30.10', 5432), ('event-registration-db.staging.svc.cluster.local', 5432), "
            "('event-registration-backend.production.svc.cluster.local', 8080), ('github.com', 443), "
            "('169.254.169.254', 80)):\n"
            "    s = socket.socket(); s.settimeout(3)\n"
            "    try: print('BLOCKED' if s.connect_ex((name, port)) else 'OPEN', name)\n"
            "    except OSError: print('BLOCKED', name)\n")
    output = kubectl(f"-n review exec deploy/mr-{mrs['close']['iid']}-backend -c backend -- python -c \"{code}\"").splitlines()
    assert len(output) == 5 and all(line.startswith("BLOCKED") for line in output), output
    return "không tới được database production, staging, internet, IMDS"


def expire():
    mr = mrs["expire"]
    environment = gl.get(f"{project.api}/environments", name=f"review/mr-{mr['iid']}")[0]
    detail = gl.get(f"{project.api}/environments/{environment['id']}")
    assert detail["auto_stop_at"], detail
    # GitLab quét mỗi giờ một lần; chạy ngay đúng tác vụ đó để không phải chờ.
    while time.time() < datetime.datetime.fromisoformat(detail["auto_stop_at"]).timestamp() + 2:
        time.sleep(2)
    vm("gitlab", "gitlab-rails runner 'Environments::AutoStopCronWorker.new.perform'")
    seconds = wait_removed(mr)
    assert gl.get(f"{project.api}/merge_requests/{mr['iid']}")["state"] == "opened"
    return f"release và database bị xóa sau {seconds} giây, MR vẫn mở"


def close():
    mr = mrs["close"]
    others = leftovers(mrs["expire"])
    developer.close_mr(mr["iid"])
    seconds = wait_removed(mr)
    assert set(leftovers(mrs["expire"])) == set(others), "đóng MR này lại đụng tới MR kia"
    return f"release và database bị xóa sau {seconds} giây, MR kia còn nguyên"


try:
    checks.run("hai MR có hai link riêng", two_links)
    checks.run("mỗi MR một database", separate_databases)
    checks.run("review app có giới hạn tài nguyên", limits)
    checks.run("Review Runner không chạm được staging và production", runner_permissions)
    checks.run("review app bị chặn mạng", network)
    checks.run("đóng MR thì release và database bị xóa", close)
    checks.run("hết hạn thì release và database bị xóa", expire)
finally:
    for opened in mrs.values():
        project.close_mr(opened["iid"])
        gl.call("DELETE", f"{project.api}/repository/branches/{opened['source_branch']}", ok=(204, 404))
checks.finish()

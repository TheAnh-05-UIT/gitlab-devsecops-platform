#!/usr/bin/env python3
"""Nghiệm thu bước 3: runner, K3s, phân quyền. Chạy pipeline thật trong smoke-test."""

import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "lib"))
from checks import Checks  # noqa: E402
from flow import Project  # noqa: E402
from gitlab import DOMAIN, GitLab  # noqa: E402
from registry import Registry  # noqa: E402
from vm import kubectl, vm  # noqa: E402

checks = Checks(3)
gl = GitLab()
project = Project(gl, "platform/smoke-test")
branch = f"runner-{time.time_ns()}"
state = {}

# Mở cả hai pipeline cùng lúc cho nhanh.
commit = project.commit(branch, "test: runner checks", {"runner-check.txt": branch})
mr = project.open_mr(branch, f"Kiểm tra runner {branch}")
main_pipeline = gl.post(f"{project.api}/pipeline", ref="main")


def mr_pipeline():
    pipeline = project.mr_pipeline(mr["iid"], commit["id"], 600)
    assert pipeline["status"] == "success", project.failed_logs(pipeline["id"])
    jobs = project.jobs(pipeline["id"])
    assert set(jobs) == {"check-mr", "image-mr"}, sorted(jobs)
    assert "MR_CANNOT_READ_PROTECTED_VARIABLE" in project.log(jobs["check-mr"]["id"])
    runners = {name: job["runner"]["description"] for name, job in jobs.items()}
    assert runners == {"check-mr": "build-mr", "image-mr": "image-mr"}, runners
    return "không đọc được biến protected, không có Docker socket, AWS hay cache cũ"


def forbidden_runners():
    """Nhánh thường xin runner protected: job phải nằm chờ, không runner nào nhận."""
    pipeline = gl.post(f"{project.api}/pipeline", ref=branch,
                       variables=[{"key": "TRY_DEPLOY_RUNNER", "value": "1"}])
    names = ("steal-deploy-runner", "steal-protected-builder")
    # Runner rảnh hỏi việc mỗi 3 giây; 45 giây là đủ để nhận nếu được phép.
    time.sleep(45)
    jobs = project.jobs(pipeline["id"])
    try:
        for name in names:
            assert jobs[name]["status"] == "pending" and jobs[name]["runner"] is None, jobs[name]["status"]
            detail = gl.get(f"/projects/{project.id}/jobs/{jobs[name]['id']}")
            assert detail["started_at"] is None
        online = {r["description"]: r["status"] for r in gl.get("/runners/all", per_page=100)}
        assert online["deploy"] == online["build-protected"] == "online", online
        return "nằm chờ 45 giây dù runner đang rảnh"
    finally:
        gl.post(f"{project.api}/pipelines/{pipeline['id']}/cancel")


def protected_pipeline():
    pipeline = project.wait_pipeline(main_pipeline["id"], 600)
    assert pipeline["status"] == "success", project.failed_logs(pipeline["id"])
    jobs = project.jobs(pipeline["id"])
    runners = {name: job["runner"]["description"] for name, job in jobs.items()}
    assert runners == {"check-protected": "build-protected", "image-protected": "image-protected",
                       "deploy-permissions": "deploy"}, runners
    state["permissions"] = project.log(jobs["deploy-permissions"]["id"])
    return "đọc được biến protected, build và deploy đúng runner"


def deploy_permissions():
    lines = [line for line in state["permissions"].splitlines() if ": kubectl" in line]
    denied = sum("no no: kubectl" in line for line in lines)
    allowed = sum("yes yes: kubectl" in line for line in lines)
    assert allowed == 4 and denied == 15, "\n".join(lines)
    assert "is forbidden" in state["permissions"], "lệnh thật không bị từ chối"
    return f"{allowed} quyền được, {denied} quyền bị từ chối"


def pull_from_registry():
    """Pod trong staging chạy image vừa build, theo digest, kéo từ Registry nội bộ."""
    repository = "platform/smoke-test/main"
    status, digest, _ = Registry(gl.token).manifest(repository, "latest")
    assert status == 200, status
    pod = f"""
apiVersion: v1
kind: Pod
metadata: {{ name: verify-pull, namespace: staging }}
spec:
  restartPolicy: Never
  automountServiceAccountToken: false
  imagePullSecrets: [{{ name: registry-pull }}]
  securityContext: {{ runAsNonRoot: true, seccompProfile: {{ type: RuntimeDefault }} }}
  containers:
    - name: main
      image: registry.{DOMAIN}/{repository}@{digest}
      imagePullPolicy: Always
      securityContext: {{ allowPrivilegeEscalation: false, capabilities: {{ drop: [ALL] }} }}
"""
    kubectl("-n staging delete pod verify-pull --ignore-not-found")
    try:
        kubectl("apply -f -", pod)
        kubectl("-n staging wait --for=jsonpath='{.status.phase}'=Succeeded pod/verify-pull --timeout=90s")
        output = kubectl("-n staging logs verify-pull").split()
    finally:
        state["events"] = kubectl("-n staging describe pod verify-pull", check=False)[-600:]
        kubectl("-n staging delete pod verify-pull --ignore-not-found")
    assert output == ["image-from-internal-registry", "10001"], (output, state["events"])
    return digest[:19]


def pod_dns():
    pod = """
apiVersion: v1
kind: Pod
metadata: { name: verify-dns, namespace: staging }
spec:
  restartPolicy: Never
  automountServiceAccountToken: false
  securityContext: { runAsNonRoot: true, runAsUser: 10001, seccompProfile: { type: RuntimeDefault } }
  containers:
    - name: main
      image: alpine:3.25.1
      securityContext: { allowPrivilegeEscalation: false, capabilities: { drop: [ALL] } }
      command: [sh, -c]
      args:
        - |
          nslookup gitlab.devsecops.internal | grep -q 10.20.10 && echo internal
          nslookup github.com >/dev/null && echo internet
          wget -q -T 5 -O /dev/null https://github.com 2>/dev/null || echo egress-blocked
          wget -q -T 5 -O /dev/null http://169.254.169.254/ 2>/dev/null || echo imds-blocked
"""
    kubectl("-n staging delete pod verify-dns --ignore-not-found")
    try:
        kubectl("apply -f -", pod)
        kubectl("-n staging wait --for=jsonpath='{.status.phase}'=Succeeded pod/verify-dns --timeout=90s")
        output = kubectl("-n staging logs verify-dns").split()
    finally:
        kubectl("-n staging delete pod verify-dns --ignore-not-found")
    assert output == ["internal", "internet", "egress-blocked", "imds-blocked"], output
    return "tên nội bộ và internet phân giải được, NetworkPolicy chặn đi ra"


def privileged_pod():
    pod = """
apiVersion: v1
kind: Pod
metadata: { name: verify-privileged, namespace: production }
spec:
  containers:
    - { name: main, image: "alpine:3.25.1", securityContext: { privileged: true } }
"""
    output = kubectl("apply -f - 2>&1", pod, check=False)
    assert "violates PodSecurity" in output, output
    return "Pod Security restricted"


def runner_configuration():
    config = vm("build-runner", "grep -E 'privileged|docker.sock|disable_cache' /etc/gitlab-runner/config.toml | sort | uniq -c")
    assert "privileged = true" not in config and "docker.sock" not in config, config
    assert "4     disable_cache = true" in config, config
    return "không privileged, không socket, không cache"


try:
    checks.run("job MR chạy trên runner riêng và bị giới hạn", mr_pipeline)
    checks.run("job nhánh thường không dùng được Deploy Runner và runner protected", forbidden_runners)
    checks.run("job nhánh bảo vệ chạy trên runner protected", protected_pipeline)
    checks.run("Deploy Runner không có quyền ngoài namespace được giao", deploy_permissions)
    checks.run("K3s kéo được image từ Registry theo digest", pull_from_registry)
    checks.run("pod phân giải được DNS, không ra được internet", pod_dns)
    checks.run("namespace production từ chối pod privileged", privileged_pod)
    checks.run("cấu hình Build Runner", runner_configuration)
finally:
    project.close_mr(mr["iid"])
    gl.delete(f"{project.api}/repository/branches/{branch}")
checks.finish()

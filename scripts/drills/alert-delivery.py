#!/usr/bin/env python3
"""Dừng GitLab, rồi dừng production: cảnh báo phải bật; bật lại thì cảnh báo phải tắt."""

import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "lib"))
from checks import Checks  # noqa: E402
from gitlab import DOMAIN, request, vm_address  # noqa: E402
from prometheus import firing, wait_alert  # noqa: E402
from vm import kubectl, vm  # noqa: E402

checks = Checks("6d")


def answers(name, path, host):
    return request(f"{name}.{DOMAIN}", vm_address(host), "GET", path)[0] == 200


def outage(alert, stop, start, serving):
    assert not firing(alert), f"{alert} đang bật từ trước"
    try:
        stop()
        started = time.monotonic()
        raised = wait_alert(alert, True)
        down = time.monotonic() - started
    finally:
        start()
    cleared = wait_alert(alert, False, 600)
    assert serving(), "báo hết khi dịch vụ chưa trả lời"
    return f"báo sau {raised} giây, dừng {down:.0f} giây, bật lại thì hết báo sau {cleared} giây"


def production():
    names = "deployment/event-registration-backend deployment/event-registration-frontend"
    return outage("ProductionDown",
                  lambda: kubectl(f"-n production scale --replicas=0 {names}"),
                  lambda: kubectl(f"-n production scale --replicas=2 {names}"),
                  lambda: answers("event-registration.apps", "/api/events", "k3s-1"))


def gitlab():
    return outage("GitLabDown",
                  lambda: vm("gitlab", "gitlab-ctl stop", check=False),
                  lambda: vm("gitlab", "gitlab-ctl start", check=False),
                  lambda: answers("gitlab", "/users/sign_in", "gitlab"))


checks.run("dừng production: có cảnh báo, bật lại thì hết", production)
checks.run("dừng GitLab: có cảnh báo, bật lại thì hết", gitlab)
checks.finish()

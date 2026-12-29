"""Chạy git qua HTTPS tới GitLab nội bộ, không cần sửa file hosts hay lộ token."""

import base64
import os
import subprocess

from gitlab import CONFIG, DOMAIN, vm_address


def run(command, cwd=None, env=None, check=True):
    result = subprocess.run(command, cwd=cwd, env=env, capture_output=True, text=True, timeout=300)
    if check and result.returncode != 0:
        raise AssertionError(f"{' '.join(map(str, command))}\n{result.stdout}{result.stderr}")
    return result


def git_env(token, user="oauth2", host="gitlab"):
    """Token đi qua biến môi trường nên không hiện trong tham số tiến trình hay .git/config."""
    basic = base64.b64encode(f"{user}:{token}".encode()).decode()
    settings = {
        "http.sslCAInfo": str(CONFIG / "ca/root-ca.crt"),
        "http.curloptResolve": f"gitlab.{DOMAIN}:443:{vm_address(host)}",
        "http.extraHeader": f"Authorization: Basic {basic}",
        "credential.helper": "",
        "user.name": "Platform Automation",
        "user.email": "automation@devsecops.internal",
    }
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_CONFIG_COUNT=str(len(settings)))
    for index, (key, value) in enumerate(settings.items()):
        env[f"GIT_CONFIG_KEY_{index}"] = key
        env[f"GIT_CONFIG_VALUE_{index}"] = value
    return env


def url(project):
    return f"https://gitlab.{DOMAIN}/{project}.git"

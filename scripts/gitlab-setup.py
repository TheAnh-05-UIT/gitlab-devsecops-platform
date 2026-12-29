#!/usr/bin/env python3
"""Đưa cấu hình bên trong GitLab về trạng thái khai báo ở đây. Chạy lại được.

Chỉ gọi API ghi khi giá trị đang khác, và in số thay đổi ở cuối.
"""

import datetime
import pathlib
import secrets
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent / "lib"))
from gitlab import ApiError, GitLab, quote, save_secret, secret  # noqa: E402

GROUP = "platform"
NO_ONE, MAINTAINER = 0, 40

INSTANCE = {
    "signup_enabled": False,
    "default_project_visibility": "private",
    "default_group_visibility": "private",
    "restricted_visibility_levels": ["public"],
    "auto_devops_enabled": False,
    "usage_ping_enabled": False,
    "prometheus_metrics_enabled": False,
    "default_branch_name": "main",
}

PROJECT = {
    "visibility": "private",
    "only_allow_merge_if_pipeline_succeeds": True,
    "allow_merge_on_skipped_pipeline": False,
    "remove_source_branch_after_merge": True,
    "auto_devops_enabled": False,
}

# tên => cấu hình riêng, ghi đè PROJECT
PROJECTS = {
    # Dùng cho make verify: thử push code, push image, khóa main.
    "smoke-test": {},
    "event-registration": {
        # Artifact là file image vài chục MB, không cần giữ ngoài hạn của job.
        "keep_latest_artifact": False,
        "ci_pipeline_variables_minimum_override_role": "maintainer",
    },
    # Chỉ chứa bản backup database đã mã hóa, chờ chuyển lên S3.
    "db-backup": {"builds_access_level": "disabled"},
}

# Token do GitLab cấp, chỉ hiện một lần lúc tạo nên phải lưu lại.
TOKENS = "gitlab-tokens.env"

# tên (cũng là thẻ) => chỉ chạy cho nhánh được bảo vệ hay không
RUNNERS = {
    "build-mr": False,
    "image-mr": False,
    "build-protected": True,
    "image-protected": True,
    "deploy": True,
    "review": False,
}

# Biến CI của từng project: tên => (giá trị, protected)
VARIABLES = {
    # Không phải bí mật, chỉ để test rằng job MR không đọc được biến protected.
    "smoke-test": {"PROTECTED_CHECK": ("only-on-protected-refs", True)},
}

# Đường dẫn image chỉ maintainer trở lên được đẩy. Job của MR chạy với quyền người mở
# MR nên developer không ghi đè được image chính thức.
PROTECTED_IMAGES = {"event-registration": ["platform/event-registration/backend",
                                           "platform/event-registration/frontend"]}

# Tài khoản thử nghiệm: tên => quyền trong group. Dùng cho test và kịch bản demo.
DEVELOPER = 30
USERS = {"dev-test": DEVELOPER, "maintainer-test": MAINTAINER}

changes = []


def changed(message):
    changes.append(message)
    print(f"  đổi: {message}")


def ensure_settings(current, wanted, update, label):
    different = {key: value for key, value in wanted.items() if current.get(key) != value}
    if different:
        update(**different)
        changed(f"{label}: {', '.join(different)}")


def ensure_group(gl, path):
    group = gl.find(f"/groups/{quote(path)}")
    if group is None:
        group = gl.post("/groups", name=path, path=path, visibility="private")
        changed(f"tạo group {path}")
    return group


def ensure_project(gl, group, name, overrides):
    full = quote(f"{group['full_path']}/{name}")
    project = gl.find(f"/projects/{full}")
    if project is None:
        # Có commit đầu tiên thì mới khóa được main ngay từ đầu.
        project = gl.post(
            "/projects", name=name, path=name, namespace_id=group["id"],
            visibility="private", initialize_with_readme=True, default_branch="main",
        )
        changed(f"tạo project {name}")
    ensure_settings(project, PROJECT | overrides, lambda **data: gl.put(f"/projects/{full}", **data), name)
    ensure_protected_branch(gl, project["id"], name, "main")
    return project


def ensure_protected_branch(gl, project_id, label, branch):
    """Không ai push thẳng, chỉ maintainer được merge qua MR."""
    path = f"/projects/{project_id}/protected_branches"
    current = gl.find(f"{path}/{quote(branch)}")
    if current is not None:
        levels = lambda key: [rule["access_level"] for rule in current[key]]  # noqa: E731
        if (levels("push_access_levels"), levels("merge_access_levels"), current["allow_force_push"]) == (
            [NO_ONE], [MAINTAINER], False,
        ):
            return
        gl.delete(f"{path}/{quote(branch)}")
    gl.post(path, name=branch, push_access_level=NO_ONE, merge_access_level=MAINTAINER, allow_force_push=False)
    changed(f"{label}: khóa nhánh {branch}")


def ensure_runner(gl, group, name, protected):
    key = "RUNNER_TOKEN_" + name.upper().replace("-", "_")
    wanted = {
        "access_level": "ref_protected" if protected else "not_protected",
        "run_untagged": False,
        "tag_list": [name],
        "maximum_timeout": 3600,
    }
    existing = [r for r in gl.get(f"/groups/{group['id']}/runners", type="group_type", per_page=100)
                if r["description"] == name]
    token = secret(key, TOKENS, required=False)
    if len(existing) == 1 and token and token_works(gl, token):
        runner = gl.get(f"/runners/{existing[0]['id']}")
        ensure_settings(runner, wanted, lambda **data: gl.put(f"/runners/{runner['id']}", **data), f"runner {name}")
        return
    for runner in existing:
        gl.delete(f"/runners/{runner['id']}")
    created = gl.post("/user/runners", runner_type="group_type", group_id=group["id"], description=name,
                      **(wanted | {"tag_list": ",".join(wanted["tag_list"])}))
    save_secret(key, created["token"], TOKENS)
    changed(f"tạo runner {name}")


def token_works(gl, token):
    try:
        gl.post("/runners/verify", token=token)
        return True
    except ApiError as error:
        if error.status in (401, 403):
            return False
        raise


def ensure_deploy_token(gl, path, name, scopes, key):
    """Token chỉ dùng được cho đúng scopes, trong group hoặc project ở path."""
    active = [t for t in gl.get(f"{path}/deploy_tokens", per_page=100)
              if t["name"] == name and not t["revoked"] and not t["expired"]]
    if len(active) == 1 and secret(key, TOKENS, required=False):
        return
    for token in active:
        gl.delete(f"{path}/deploy_tokens/{token['id']}")
    created = gl.post(f"{path}/deploy_tokens", name=name, scopes=scopes)
    save_secret(f"{key}_USER", created["username"], TOKENS)
    save_secret(key, created["token"], TOKENS)
    changed(f"tạo deploy token {name}")


def ensure_project_token(gl, project, name, scopes, key):
    """Token quyền maintainer, chỉ trong một project. Hết hạn sau 180 ngày."""
    path = f"/projects/{project['id']}/access_tokens"
    active = [t for t in gl.get(path) if t["name"] == name and t["active"] and not t["revoked"]]
    if len(active) == 1 and secret(key, TOKENS, required=False):
        return
    for token in active:
        gl.delete(f"{path}/{token['id']}")
    created = gl.post(path, name=name, scopes=scopes, access_level=MAINTAINER,
                      expires_at=(datetime.date.today() + datetime.timedelta(days=180)).isoformat())
    save_secret(key, created["token"], TOKENS)
    changed(f"tạo project token {name}")


def ensure_variables(gl, project, variables):
    for key, (value, protected) in variables.items():
        path = f"/projects/{project['id']}/variables"
        wanted = {"value": value, "protected": protected, "masked": False, "raw": True}
        current = gl.find(f"{path}/{key}")
        if current is None:
            gl.post(path, key=key, **wanted)
            changed(f"{project['name']}: thêm biến {key}")
        else:
            ensure_settings(current, wanted, lambda **data: gl.put(f"{path}/{key}", **data),
                            f"{project['name']}: biến {key}")


def ensure_protected_images(gl, project, patterns):
    path = f"/projects/{project['id']}/registry/protection/repository/rules"
    current = {rule["repository_path_pattern"]: rule for rule in gl.get(path)}
    wanted = {"minimum_access_level_for_push": "maintainer", "minimum_access_level_for_delete": "maintainer"}
    for pattern in patterns:
        if pattern not in current:
            gl.post(path, repository_path_pattern=pattern, **wanted)
            changed(f"{project['name']}: bảo vệ image {pattern}")
        else:
            rule = current[pattern]
            ensure_settings(rule, wanted, lambda rule=rule, **data: gl.call("PATCH", f"{path}/{rule['id']}", data),
                            f"image {pattern}")


def ensure_user(gl, group, name, level):
    found = gl.get("/users", username=name)
    user = found[0] if found else None
    if user is None:
        user = gl.post("/users", username=name, name=name, email=f"{name}@devsecops.internal",
                       password=secrets.token_urlsafe(24), skip_confirmation=True)
        changed(f"tạo tài khoản {name}")
    member = gl.find(f"/groups/{group['id']}/members/{user['id']}")
    if member is None:
        gl.post(f"/groups/{group['id']}/members", user_id=user["id"], access_level=level)
        changed(f"thêm {name} vào group")
    elif member["access_level"] != level:
        gl.put(f"/groups/{group['id']}/members/{user['id']}", access_level=level)
        changed(f"đổi quyền {name}")
    key = "USER_TOKEN_" + name.upper().replace("-", "_")
    token = secret(key, TOKENS, required=False)
    if token and user_token_works(gl, token):
        return
    created = gl.post(f"/users/{user['id']}/personal_access_tokens", name="platform-test", scopes=["api"],
                      expires_at=(datetime.date.today() + datetime.timedelta(days=180)).isoformat())
    save_secret(key, created["token"], TOKENS)
    changed(f"tạo token cho {name}")


def user_token_works(gl, token):
    try:
        GitLab(token).get("/user")
        return True
    except ApiError as error:
        if error.status == 401:
            return False
        raise


def main():
    gl = GitLab()
    ensure_settings(
        gl.get("/application/settings"), INSTANCE,
        lambda **data: gl.put("/application/settings", **data), "cấu hình chung",
    )
    group = ensure_group(gl, GROUP)
    projects = {}
    for name, overrides in PROJECTS.items():
        project = projects[name] = ensure_project(gl, group, name, overrides)
        ensure_variables(gl, project, VARIABLES.get(name, {}))
        ensure_protected_images(gl, project, PROTECTED_IMAGES.get(name, []))
    for name, level in USERS.items():
        ensure_user(gl, group, name, level)
    for name, protected in RUNNERS.items():
        ensure_runner(gl, group, name, protected)
    # K3s chỉ cần kéo image.
    ensure_deploy_token(gl, f"/groups/{group['id']}", "k3s-pull", ["read_registry"], "REGISTRY_PULL_TOKEN")
    # Mã của MR đọc được token này trong namespace review, nên chỉ cho kéo image của app.
    ensure_deploy_token(gl, f"/projects/{projects['event-registration']['id']}", "review-pull", ["read_registry"],
                        "REVIEW_PULL_TOKEN")
    # k3s-1 chỉ ghi được package vào db-backup. VM gitlab đọc rồi dọn bản cũ.
    backup = projects["db-backup"]
    ensure_deploy_token(gl, f"/projects/{backup['id']}", "k3s-1-upload", ["write_package_registry"],
                        "DB_BACKUP_WRITE_TOKEN")
    ensure_project_token(gl, backup, "s3-relay", ["api"], "DB_BACKUP_RELAY_TOKEN")
    print(f"GitLab: changed={len(changes)}")


if __name__ == "__main__":
    main()

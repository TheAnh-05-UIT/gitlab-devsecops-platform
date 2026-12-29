#!/usr/bin/env python3
"""So dữ liệu của hai máy GitLab qua API: repo, commit, user, MR, image, biến CI/CD.

    scripts/compare-gitlab.py <VM cũ> <VM mới>
"""

import hashlib
import pathlib
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, str(pathlib.Path(__file__).parent / "lib"))
from checks import Checks  # noqa: E402
from gitlab import GitLab  # noqa: E402
from registry import Registry  # noqa: E402


def everything(gl, path, **params):
    items, page = [], 1
    while batch := gl.get(path, per_page=100, page=page, **params):
        items += batch
        page += 1
    return items


def snapshot(host):
    gl = GitLab(host=f"vm:{host}")
    registry = Registry(gl.token, host=f"vm:{host}")
    data = {name: {} for name in ("repo", "commit", "nhánh và tag", "user", "thành viên", "MR", "image",
                                  "biến CI/CD", "pipeline", "runner")}
    data["user"] = {u["username"]: (u["state"], u["is_admin"]) for u in everything(gl, "/users") if not u.get("bot")}
    data["runner"] = {r["description"]: r["id"] for r in everything(gl, "/runners/all")}
    for group in everything(gl, "/groups"):
        for member in everything(gl, f"/groups/{group['id']}/members"):
            data["thành viên"][group["full_path"], member["username"]] = member["access_level"]
    for project in everything(gl, "/projects"):
        name, api = project["path_with_namespace"], f"/projects/{project['id']}"
        data["repo"][name] = project["default_branch"]
        for commit in everything(gl, f"{api}/repository/commits", all="true"):
            data["commit"][name, commit["id"]] = commit["title"]
        for kind in ("branches", "tags"):
            for ref in everything(gl, f"{api}/repository/{kind}"):
                data["nhánh và tag"][name, kind, ref["name"]] = ref["commit"]["id"]
        for mr in everything(gl, f"{api}/merge_requests", state="all"):
            data["MR"][name, mr["iid"]] = (mr["state"], mr["sha"], mr["title"])
        # Project tắt CI thì không có pipeline và biến.
        if project["builds_access_level"] != "disabled":
            for pipeline in everything(gl, f"{api}/pipelines"):
                data["pipeline"][name, pipeline["id"]] = (pipeline["status"], pipeline["sha"])
            for variable in everything(gl, f"{api}/variables"):
                # So giá trị bằng hàm băm để không bao giờ in ra.
                value = hashlib.sha256((variable["value"] or "").encode()).hexdigest()
                data["biến CI/CD"][name, variable["key"]] = (value, variable["protected"], variable["masked"])
        for repository in everything(gl, f"{api}/registry/repositories"):
            for tag in everything(gl, f"{api}/registry/repositories/{repository['id']}/tags"):
                # Đọc manifest thật từ Registry, không chỉ danh sách trong database.
                status, digest, _ = registry.manifest(repository["path"], tag["name"])
                assert status == 200, (repository["path"], tag["name"], status)
                data["image"][repository["path"], tag["name"]] = digest
    return data


def main(old, new):
    checks = Checks(7)
    with ThreadPoolExecutor() as pool:
        before, after = pool.map(snapshot, (old, new))
    for name, expected in before.items():
        actual = after[name]
        different = [key for key in expected.keys() | actual.keys() if expected.get(key) != actual.get(key)]
        checks.report(not different and bool(expected), f"{name}: {len(expected)} trên {old}, {len(actual)} trên {new}",
                      f"khác nhau: {different[:5]}")
    checks.finish()


if __name__ == "__main__":
    main(*sys.argv[1:3])

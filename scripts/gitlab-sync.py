#!/usr/bin/env python3
"""Đưa nội dung thư mục gitlab/<tên> lên project platform/<tên> qua MR, như người dùng.

main đã khóa nên không push thẳng: mở MR, chờ pipeline đạt, rồi merge.
"""

import hashlib
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).parent / "lib"))
from flow import Project  # noqa: E402
from gitlab import GitLab, REPO  # noqa: E402


def sync(gl, name):
    root = REPO / "gitlab" / name
    project = Project(gl, f"platform/{name}")
    local = {str(p.relative_to(root)): p.read_text() for p in sorted(root.rglob("*")) if p.is_file()}
    different = {file: text for file, text in local.items() if project.read(file) != text.encode()}
    if not different:
        print(f"{name}: changed=0")
        return
    version = hashlib.sha256(repr(sorted(local.items())).encode()).hexdigest()[:10]
    commit = project.commit(f"sync-{version}", "chore: sync from the infrastructure repository", different)
    mr = project.open_mr(f"sync-{version}", "Đồng bộ từ repo hạ tầng")
    pipeline = project.mr_pipeline(mr["iid"], commit["id"])
    if pipeline["status"] != "success":
        project.close_mr(mr["iid"])
        raise SystemExit(f"{name}: pipeline {pipeline['status']} {pipeline['web_url']}\n"
                         + project.failed_logs(pipeline["id"]))
    project.merge(mr["iid"], commit["id"])
    print(f"{name}: changed={len(different)} ({', '.join(different)})")


if __name__ == "__main__":
    client = GitLab()
    for project_name in sys.argv[1:]:
        sync(client, project_name)

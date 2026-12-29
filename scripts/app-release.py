#!/usr/bin/env python3
"""Đưa commit đang có ở ~/event-registration vào main trên GitLab, qua MR.

    scripts/app-release.py "Tiêu đề MR"

Commit nằm ở nhánh nào cũng được. MR đạt pipeline thì merge, rồi chờ staging cập nhật.
"""

import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).parent / "lib"))
from flow import Project  # noqa: E402
from git_repo import git_env, run, url  # noqa: E402
from gitlab import GitLab, secret  # noqa: E402

APP = pathlib.Path.home() / "event-registration"
PATH = "platform/event-registration"


def main(title):
    token = secret("USER_TOKEN_MAINTAINER_TEST", "gitlab-tokens.env")
    env = git_env(token)
    project = Project(GitLab(token), PATH)

    def git(*arguments):
        return run(["git", *arguments], APP, env).stdout.strip()

    assert not git("status", "--porcelain"), "còn thay đổi chưa commit"
    git("fetch", "-q", url(PATH), "+main:refs/remotes/gitlab/main")
    sha = git("rev-parse", "HEAD")
    branch = f"release-{sha[:10]}"
    git("push", "-q", url(PATH), f"HEAD:refs/heads/{branch}")
    started = time.monotonic()
    mr = project.open_mr(branch, title)
    pipeline = project.mr_pipeline(mr["iid"], sha)
    print(f"Pipeline MR !{mr['iid']}: {pipeline['status']} sau {time.monotonic() - started:.0f} giây", flush=True)
    if pipeline["status"] != "success":
        project.close_mr(mr["iid"])
        sys.exit(project.failed_logs(pipeline["id"], 30))
    started = time.monotonic()
    merged = project.merge(mr["iid"], sha)
    main_sha = merged["merge_commit_sha"] or merged["sha"]
    git("fetch", "-q", url(PATH), "+main:refs/remotes/gitlab/main")
    git("merge", "-q", "--ff-only", "refs/remotes/gitlab/main")
    pipeline = project.main_pipeline(main_sha, until={"success", "failed", "canceled", "manual"})
    staging = project.jobs(pipeline["id"]).get("staging", {}).get("status")
    print(f"Pipeline main: {pipeline['status']}, staging: {staging} sau {time.monotonic() - started:.0f} giây")
    if staging != "success":
        sys.exit(project.failed_logs(pipeline["id"], 30))


if __name__ == "__main__":
    main(sys.argv[1])

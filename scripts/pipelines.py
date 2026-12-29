#!/usr/bin/env python3
"""In các pipeline gần nhất của một project, kèm thời gian từng job và log job hỏng.

    scripts/pipelines.py <project> [số pipeline]
"""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent / "lib"))
from flow import Project  # noqa: E402
from gitlab import GitLab  # noqa: E402

project = Project(GitLab(), f"platform/{sys.argv[1]}")
for pipeline in project.gl.get(f"{project.api}/pipelines", per_page=int((sys.argv[2:] or [2])[0])):
    print(f"#{pipeline['id']} {pipeline['ref']} {pipeline['sha'][:8]} {pipeline['status']}")
    for job in sorted(project.jobs(pipeline["id"]).values(), key=lambda job: job["id"]):
        print(f"    {job['name']:<22} {job['status']:<9} {job['duration'] or 0:.0f} giây")
    print(project.failed_logs(pipeline["id"], 25))

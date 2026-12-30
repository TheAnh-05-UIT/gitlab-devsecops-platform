#!/usr/bin/env python3
"""Quay các cảnh demo trên hệ thống thật. Dựng video: edit.py.

    record.py            quay hết
    record.py 5 6        quay lại vài cảnh, dùng MR và pipeline đã lưu ở ~/demo-output/raw/state.json
    record.py --restore  đưa main và production về cấu hình tốt, không quay
"""

import json
import pathlib
import re
import secrets
import string
import subprocess
import sys
import time

import pages
from browser import DOMAIN, OUTPUT, launch, login_gitlab, login_grafana, new_page
from playwright.sync_api import expect, sync_playwright
from recorder import Recorder
from release import (PRODUCTION, STAGING, VALUES, approve, developer, gl, merge_change, production_env, project,
                     register, version)
from vm import kubectl, vm

PROJECT = f"https://gitlab.{DOMAIN}/platform/event-registration"
STATE = OUTPUT / "raw/state.json"
VISITOR = "Khách Demo"
EMAIL_SHOT = pathlib.Path.home() / "demo-assets/email-down.png"
state = json.loads(STATE.read_text()) if STATE.exists() else {}
view = {}


def save(**values):
    state.update(values)
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state))


def aws(*arguments):
    result = subprocess.run(["aws", *arguments, "--profile", "aws-academy", "--region", "us-east-1"],
                            capture_output=True, check=True)
    return result.stdout


def job(pipeline, name):
    return project.jobs(pipeline)[name]


def sign_up(rec, page):
    """Đăng ký qua giao diện như người dùng. Trả về thông báo app hiện ra."""
    rec.click(page.get_by_role("button", name="Chọn").first)
    rec.type(page.locator("input[name=name]"), VISITOR)
    rec.type(page.locator("input[name=email]"), f"demo-{int(time.time())}@example.com")
    page.evaluate("document.querySelector('#message').textContent = ''")
    rec.click(page.get_by_role("button", name="Đăng ký"))
    # CSP của app chặn wait_for_function nên đọc phần tử trực tiếp.
    rec.wait(lambda: page.locator("#message").inner_text(), 20, 0.2)
    page.evaluate("scrollTo({top: 0, behavior: 'smooth'})")
    rec.move(page.locator("#message"))
    return page.locator("#message").inner_text()


def open_app(rec, page, host):
    page.goto(f"https://{host}/")
    expect(page.locator("#version")).to_have_text(re.compile(r"^[0-9a-f]{8}$"), timeout=20000)
    rec.show(page)


def job_link(page, name):
    """Khớp trọn tên: tìm "production" không được trúng "rollback-production"."""
    links = page.locator("[data-testid=job-with-link], [data-testid=ci-job-item] a").filter(has_text=name)
    return links if name.startswith("rollback") else links.filter(has_not_text=f"rollback-{name}")


def run_job(rec, page, pipeline, name, before, during, fit=None):
    """Từ trang pipeline mở job chạy tay, bấm Run, chờ kết quả thật."""
    page.goto(f"{PROJECT}/-/pipelines/{pipeline}")
    link = job_link(page, name)
    link.wait_for()
    rec.show(page)
    rec.caption(before)
    rec.move(link)
    rec.pause(2.5)
    page.goto(f"{PROJECT}/-/jobs/{job(pipeline, name)['id']}")
    button = page.get_by_role("button", name="Run job")
    button.wait_for()
    rec.pause(1.5)
    rec.click(button)
    rec.caption(during, fit)
    done = rec.wait(lambda: (j := job(pipeline, name))["status"] in ("success", "failed") and j, 300)
    assert done["status"] == "success", project.failed_logs(pipeline)
    rec.pause(4)


def scene_0(rec):
    page = view["local"]
    page.set_content(pages.title(
        "Nền tảng DevSecOps tự dựng", "GitLab, runner cách ly, K3s, quét bảo mật, duyệt tay, rollback, backup mã hóa",
        "Kiến trúc và quyết định: TheAnh-05-UIT. Phần lớn code: Claude Code.",
        warning="Môi trường lab, thao tác tự động bằng script"))
    rec.show(page)
    rec.caption("Mọi kết quả trong video là thật, đoạn chờ được tua nhanh và có ghi giờ thật")
    rec.pause(6.5)


def scene_1(rec):
    page = view["local"]
    page.set_content(pages.ARCHITECTURE)
    rec.show(page)
    rec.caption("Ba máy tách theo mức tin cậy: máy build chạy mã lạ nên không có đường tới K3s")
    rec.pause(13)
    found = json.loads(aws("ec2", "describe-instances", "--filters", "Name=tag:Project,Values=gitlab-devsecops-platform",
                           "--output", "json"))
    role = {"gitlab-2": "GitLab và Registry, máy đang phục vụ", "build-runner": "Job build, không tin cậy",
            "k3s-1": "K3s và PostgreSQL production", "gitlab": "Máy cũ, giữ lại sau diễn tập khôi phục"}
    rows = []
    for vm_ in (i for r in found["Reservations"] for i in r["Instances"]):
        name = next(t["Value"] for t in vm_["Tags"] if t["Key"] == "Name").removeprefix("gitlab-devsecops-platform-")
        rows.append([name, vm_["PrivateIpAddress"], vm_["InstanceType"], vm_["State"]["Name"], role[name]])
    rows.sort(key=lambda row: (row[3] != "running", row[0]))
    page.set_content(pages.table("Danh sách VM, đọc trực tiếp từ AWS", ["VM", "IP riêng", "Loại", "Trạng thái", "Vai trò"],
                                 rows, f"aws ec2 describe-instances, lúc {time.strftime('%H:%M %d/%m/%Y')}"))
    rec.caption("Danh sách VM lấy từ AWS lúc quay; máy GitLab cũ đã tắt sau lần diễn tập khôi phục")
    rec.pause(9)


def scene_2(rec):
    page = view["developer"]
    branch = f"video-{int(time.time())}"
    fake = "glpat-" + "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(20))
    commit = developer.commit(branch, "feat: thêm cấu hình", {"backend/app/leak.py": f'TOKEN = "{fake}"\n'})
    mr = developer.open_mr(branch, "Demo: ghi chú phiên bản mới")
    save(leak_branch=branch, leak_mr=mr["iid"])
    page.goto(f"{PROJECT}/-/merge_requests/{mr['iid']}")
    page.get_by_text("Merge request pipeline").first.wait_for()
    rec.show(page)
    rec.caption("Developer mở MR, trong code có một token giả")
    rec.pause(5)
    rec.caption("Pipeline chạy, bước đầu tiên là Gitleaks", fit=5)
    pipeline = project.mr_pipeline(mr["iid"], commit["id"])
    assert job(pipeline["id"], "gitleaks")["status"] == "failed"
    page.reload()
    blocked = page.get_by_text("Merge blocked").first
    blocked.wait_for()
    rec.caption("Gitleaks hỏng nên các bước sau không chạy, và GitLab khóa nút merge")
    rec.pause(2.5)
    rec.move(blocked)
    rec.pause(5)
    page.goto(f"{PROJECT}/-/jobs/{job(pipeline['id'], 'gitleaks')['id']}")
    page.get_by_text("leaks found").first.wait_for()
    rec.caption("Log chỉ ra file và dòng chứa secret; giá trị được Gitleaks che đi")
    rec.move(page.get_by_text("leaks found").first)
    rec.pause(8)


def scene_3(rec):
    if state.get("leak_branch"):  # nhánh có secret trong lịch sử thì bỏ hẳn, MR tự đóng
        developer.gl.delete(f"{project.api}/repository/branches/{state['leak_branch']}")
        save(leak_branch=None)
    page = view["developer"]
    branch = f"video-{int(time.time())}-sach"
    commit = developer.commit(branch, "docs: ghi chú phiên bản demo", {
        "docs/demo.md": f"Demo {time.strftime('%Y-%m-%d %H:%M:%S')}\n", VALUES: production_env({})})
    mr = developer.open_mr(branch, "Demo: ghi chú phiên bản mới, đã bỏ secret")
    save(mr=mr["iid"], sha=commit["id"])
    page.goto(f"{PROJECT}/-/merge_requests/{mr['iid']}")
    page.get_by_text("Merge request pipeline").first.wait_for()
    rec.show(page)
    rec.caption("Secret đã nằm trong lịch sử nhánh, nên làm lại nhánh sạch và mở MR mới")
    rec.pause(6)
    pipeline = project.gl.get(f"{project.api}/merge_requests/{mr['iid']}/pipelines")[0]["id"]
    page.goto(f"{PROJECT}/-/pipelines/{pipeline}")
    page.get_by_text("gitleaks").first.wait_for()
    rec.caption("Gitleaks, unit test, build image, quét Trivy, publish, rồi dựng review app", fit=12)
    done = rec.wait(lambda: (p := gl.get(f"{project.api}/pipelines/{pipeline}"))["status"] in ("success", "failed") and p, 600, 3)
    assert done["status"] == "success", project.failed_logs(pipeline)
    rec.pause(2)
    page.goto(f"{PROJECT}/-/merge_requests/{mr['iid']}")
    link = page.get_by_role("link", name=f"review/mr-{mr['iid']}").first
    link.wait_for()
    rec.caption("Pipeline đạt: MR này có một bản chạy thử riêng, database riêng")
    rec.move(link)
    rec.pause(4)
    app = view["app"]
    open_app(rec, app, f"mr-{mr['iid']}.apps.{DOMAIN}")
    rec.caption("Mở review app và đăng ký thử một sự kiện")
    rec.pause(1.5)
    message = sign_up(rec, app)
    assert "thành công" in message, message
    rec.caption("Đăng ký thành công, số chỗ còn lại giảm đi một")
    rec.pause(5)


def scene_4(rec):
    page = view["maintainer"]
    page.goto(f"{PROJECT}/-/merge_requests/{state['mr']}")
    button = page.locator("[data-testid=merge-button]")
    button.wait_for()
    rec.show(page)
    rec.caption("Maintainer xem MR đã đạt pipeline và bấm Merge")
    rec.pause(2.5)
    rec.click(button)
    merged = rec.wait(lambda: (m := gl.get(f"{project.api}/merge_requests/{state['mr']}"))["state"] == "merged" and m, 90)
    rec.pause(3)
    sha = merged["merge_commit_sha"]
    pipeline = rec.wait(lambda: gl.get(f"{project.api}/pipelines", sha=sha, ref="main"), 60)[0]["id"]
    save(pipeline=pipeline, good=sha[:8])
    page.goto(f"{PROJECT}/-/pipelines/{pipeline}")
    page.get_by_text("gitleaks").first.wait_for()
    rec.caption("Pipeline của main kiểm lại từ đầu, rồi tự deploy lên staging", fit=12)
    rec.wait(lambda: job(pipeline, "staging")["status"] in ("success", "failed"), 600, 3)
    assert job(pipeline, "staging")["status"] == "success", project.failed_logs(pipeline)
    rec.pause(3)
    app = view["app"]
    open_app(rec, app, STAGING)
    shown = app.locator("#version").inner_text()
    assert sha.startswith(shown), (sha, shown)
    rec.caption(f"Staging đã tự cập nhật: phiên bản {shown} đúng là commit vừa merge")
    rec.move(app.locator("#version"))
    rec.pause(6)


def scene_5(rec):
    page = view["maintainer"]
    run_job(rec, page, state["pipeline"], "production",
            "Production không tự chạy: phải có maintainer duyệt bằng tay",
            "Bấm duyệt. Production nhận đúng digest đã chạy ở staging", fit=9)
    app = view["app"]
    open_app(rec, app, PRODUCTION)
    shown = app.locator("#version").inner_text()
    assert shown == state["good"], shown
    rec.caption(f"Production chạy phiên bản {shown}")
    rec.move(app.locator("#version"))
    rec.pause(5)


def scene_6(rec):
    page, app = view["maintainer"], view["app"]
    page.goto(f"{PROJECT}/-/pipelines")
    page.get_by_text("Passed").first.wait_for()
    rec.show(page)
    rec.caption("Một bản lỗi cố ý đi qua cùng quy trình: MR, merge, staging. Test không bắt được lỗi cấu hình này", fit=11)
    save(broken=True)
    worker = subprocess.Popen([sys.executable, __file__, "--break"], stdout=subprocess.PIPE, text=True)
    rec.wait(lambda: worker.poll() is not None, 900, 3)
    output = worker.stdout.read()
    assert worker.returncode == 0, output
    pipeline = int(output.split()[-1])
    run_job(rec, page, pipeline, "production", "Bản lỗi vẫn được duyệt lên production",
            "Pod khỏe nên Helm không tự quay lại", fit=7)
    open_app(rec, app, PRODUCTION)
    rec.caption("Người dùng đăng ký thì gặp lỗi 500")
    message = sign_up(rec, app)
    assert "thành công" not in message, message
    rec.pause(4)
    run_job(rec, page, pipeline, "rollback-production", "Maintainer mở job rollback-production của pipeline này",
            "Bấm rollback: Helm đưa production về bản trước", fit=8)
    open_app(rec, app, PRODUCTION)
    shown = app.locator("#version").inner_text()
    assert shown == state["good"], shown
    rec.caption(f"Production quay về {shown}, đăng ký lại được")
    message = sign_up(rec, app)
    assert "thành công" in message, message
    rec.pause(4)


def scene_7(rec):
    page = view["grafana"]
    page.goto(f"https://grafana.apps.{DOMAIN}/d/platform?kiosk&from=now-1h&to=now")
    page.get_by_text("Request mỗi giây").wait_for()
    page.wait_for_timeout(3000)
    rec.show(page)
    rec.caption("Grafana: tình trạng GitLab, production và tuổi của bản backup gần nhất")
    rec.pause(8)
    rec.caption("Request, tỉ lệ lỗi, thời gian xử lý, RAM và đĩa của từng máy")
    page.mouse.move(640, 400)
    for _ in range(12):
        page.mouse.wheel(0, 60)
        rec.pause(0.25)
    rec.pause(6)


def scene_8(rec):
    page = view["local"]
    page.set_content(pages.terminal("Backup trên S3, đọc trực tiếp lúc quay"))
    rec.show(page)
    rec.caption("Backup GitLab và database nằm trên S3, tên bucket đã được che")
    bucket = next(b for b in aws("s3api", "list-buckets", "--query", "Buckets[].Name", "--output", "text").decode().split()
                  if b.startswith("gitlab-devsecops-platform-backup-"))
    for prefix, count in (("gitlab-data/", 2), ("production-db/", 4)):
        pages.write(page, f"$ aws s3 ls --recursive s3://<đã che>/{prefix} | tail -{count}", "b")
        for line in aws("s3", "ls", "--recursive", f"s3://{bucket}/{prefix}").decode().splitlines()[-count:]:
            pages.write(page, line)
            rec.pause(0.25)
        rec.pause(1)
    rec.pause(2.5)
    key = [line.split()[-1] for line in aws("s3", "ls", f"s3://{bucket}/production-db/").decode().splitlines()
           if line.endswith(".age")][-1]
    rec.caption("Mở file ra chỉ thấy dữ liệu đã mã hóa bằng age. Khóa giải mã không nằm trên máy chủ nào")
    pages.write(page, f"\n$ aws s3 cp s3://<đã che>/production-db/{key} - | head -c 160", "b")
    data = aws("s3", "cp", f"s3://{bucket}/production-db/{key}", "-")[:160]
    assert data.startswith(b"age-encryption.org/v1"), key
    pages.write(page, "".join(chr(c) if 32 <= c < 127 or c == 10 else "·" for c in data), "i")
    rec.pause(8)
    page.set_content(pages.table("Diễn tập khôi phục GitLab sang máy mới", ["Số đo của lần diễn tập TRƯỚC, 30/12/2026", "Kết quả"], [
        ["Khôi phục từ S3 tới khi GitLab sẵn sàng", "251 giây"],
        ["RTO, tới khi pipeline đầu tiên trên máy mới đạt (VM đã cài sẵn GitLab)", "19 phút 49 giây"],
        ["Dữ liệu so với máy cũ: 54 commit, 22 MR, 41 image, 36 pipeline", "khớp hết"],
        ["RPO của lần diễn tập, vì có backup cuối trước khi chuyển", "0"],
        ["RPO khi mất máy đột ngột", "tối đa 24 giờ"]], "Không quay lại trong video này. Nguồn: docs/evidence/step-07.md"))
    rec.caption("Số đo này là của lần diễn tập trước, không phải trong video")
    rec.pause(12)


def scene_9(rec):
    page = view["local"]
    page.set_content(pages.title(
        "Hết", "Code, bằng chứng và giới hạn còn lại: github.com/TheAnh-05-UIT/gitlab-devsecops-platform",
        warning="Môi trường lab, không phục vụ người dùng thật"))
    rec.show(page)
    rec.caption("Sau khi quay, production được đưa về bản tốt")
    rec.pause(5.5)


SCENES = [
    ("Mở đầu", scene_0), ("Kiến trúc", scene_1), ("MR có secret bị chặn", scene_2), ("MR sạch và review app", scene_3),
    ("Merge, staging tự cập nhật", scene_4), ("Duyệt production", scene_5), ("Bản lỗi và rollback", scene_6),
    ("Giám sát", scene_7), ("Backup và khôi phục", scene_8), ("Kết", scene_9),
]


def restore():
    """main và production về cấu hình tốt, xóa dữ liệu đăng ký do video tạo."""
    if state.get("broken") or "env" in production_env_now():
        pipeline = merge_change("video-sua", {VALUES: production_env({})})
        assert approve(pipeline["id"])["status"] == "success"
        save(broken=False, good=version(PRODUCTION))
    assert register(PRODUCTION)[0] == 201
    vm("k3s-1", "cd /; runuser -u postgres -- psql -Xqd event_registration -c \"delete from registrations where "
                "(name = 'Khách Demo' and email like 'demo-%@example.com') or (name = 'Kiểm thử' and email like 'test-%@example.com')\"")
    print("Production:", version(PRODUCTION), kubectl("-n production get deploy --no-headers").split("\n")[0], flush=True)


def production_env_now():
    content = project.read(VALUES)
    return [line.split(":")[0] for line in content.decode().splitlines() if line and not line.startswith((" ", "#"))]


def main(chosen):
    with sync_playwright() as playwright:
        browser = launch(playwright)
        view.update(local=new_page(browser), app=new_page(browser))
        remove_viewer = None
        try:
            # Đăng nhập trước khi quay. Đặt lại mật khẩu làm token của tài khoản tạm hỏng, nên phải xong hết đã.
            if chosen & {2, 3}:
                view["developer"] = new_page(browser)
                login_gitlab(view["developer"], "dev-test")
            if chosen & {4, 5, 6}:
                view["maintainer"] = new_page(browser)
                login_gitlab(view["maintainer"], "maintainer-test")
            for page in (view.get("developer"), view.get("maintainer")):
                if page:
                    page.get_by_role("button", name="Collapse sidebar").click()
            if 7 in chosen:
                view["grafana"] = new_page(browser)
                remove_viewer = login_grafana(view["grafana"])
            for number, (title, scene) in enumerate(SCENES):
                if number in chosen:
                    recorder = Recorder(f"{number:02d}", title)
                    scene(recorder)
                    recorder.finish()
        finally:
            if remove_viewer:
                remove_viewer()
            browser.close()
            if 6 in chosen:
                restore()
    if not EMAIL_SHOT.exists():
        print("Không có ~/demo-assets/email-down.png: bỏ cảnh email")


if __name__ == "__main__":
    if sys.argv[1:] == ["--break"]:
        print(merge_change("video-loi", {VALUES: production_env({"MAX_REGISTRATIONS_PER_EMAIL": "năm"})})["id"])
    elif sys.argv[1:] == ["--restore"]:
        restore()
    else:
        main({int(n) for n in sys.argv[1:]} or set(range(len(SCENES))))

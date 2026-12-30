"""Trình duyệt để quay: tin CA nội bộ, tự phân giải tên miền, che thông tin riêng ngay khi hiện ra."""

import base64
import json
import os
import pathlib
import secrets
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "lib"))
from gitlab import CONFIG, DOMAIN, GitLab, request, secret, vm_address  # noqa: E402

TOOLS = pathlib.Path.home() / ".local/share/demo-video-tools"
OUTPUT = pathlib.Path.home() / "demo-output"
# Khung trang 1280x640 phóng 1,5 lần thành 1920x960; 120 điểm còn lại dành cho thanh trên và phụ đề.
SCALE, WIDTH, HEIGHT, BROWSER_BAR = 1.5, 1280, 640, 87
ACCOUNTS = ("dev-test", "maintainer-test")

# Chạy trước mọi script của trang. MutationObserver được gọi trước khi vẽ nên giá trị không kịp hiện.
MASK = r"""
(() => {
  const secret = new RegExp([
    '[\\w.+-]+@(?!example\\.com)[\\w-]+(\\.[\\w-]+)+',                      // email
    '\\b(?!10\\.|127\\.|0\\.)(\\d{1,3}\\.){3}\\d{1,3}\\b',                  // IP công khai
    '\\b\\d{12}\\b', 'arn:aws', 'hc-ping', 'gl(pat|rt|dt)-\\w', 'platform-(backup|tfstate)-\\w'].join('|'));
  const check = node => {
    if (node.nodeType === 3) {
      if (secret.test(node.data) && node.parentElement) node.parentElement.style.filter = 'blur(7px)';
    } else if (node.nodeType === 1 && !['SCRIPT', 'STYLE'].includes(node.tagName)) node.childNodes.forEach(check);
  };
  new MutationObserver(list => list.forEach(m => m.type === 'characterData' ? check(m.target) : m.addedNodes.forEach(check)))
    .observe(document, {childList: true, subtree: true, characterData: true});
  // Trình duyệt không hiện con trỏ khi quay nên vẽ một con trỏ theo đúng vị trí chuột.
  addEventListener('DOMContentLoaded', () => {
    const dot = document.createElement('div');
    Object.assign(dot.style, {position: 'fixed', width: '22px', height: '22px', borderRadius: '50%', zIndex: 2147483647,
      background: 'rgba(255,140,0,.45)', border: '2px solid #ff8c00', pointerEvents: 'none', left: '-50px', top: '-50px',
      transform: 'translate(-50%,-50%)', transition: 'width .15s, height .15s'});
    document.documentElement.append(dot);
    const last = JSON.parse(sessionStorage.getItem('demoCursor') || 'null');
    if (last) { dot.style.left = last[0] + 'px'; dot.style.top = last[1] + 'px'; }
    addEventListener('mousemove', e => { dot.style.left = e.clientX + 'px'; dot.style.top = e.clientY + 'px';
      try { sessionStorage.setItem('demoCursor', JSON.stringify([e.clientX, e.clientY])); } catch {} }, true);
    addEventListener('mousedown', () => { dot.style.width = dot.style.height = '40px'; }, true);
    addEventListener('mouseup', () => { setTimeout(() => { dot.style.width = dot.style.height = '22px'; }, 200); }, true);
  });
})();
"""


def tool(name):
    """Đường dẫn và biến môi trường của công cụ đã giải nén, xem README.md."""
    libraries = sorted({str(path.parent) for path in (TOOLS / "root/usr/lib").rglob("*.so*")})
    return str(TOOLS / "root/usr/bin" / name), {**os.environ, "LD_LIBRARY_PATH": ":".join(libraries)}


def trusted_home():
    """Thư mục HOME tạm có kho chứng chỉ chứa đúng CA nội bộ. Không đụng kho của người dùng."""
    home = tempfile.mkdtemp(prefix="demo-video-")
    store = pathlib.Path(home, ".pki/nssdb")
    store.mkdir(parents=True)
    # Font chữ và emoji nằm trong thư mục công cụ, không cài vào hệ thống.
    pathlib.Path(home, ".fonts").symlink_to(TOOLS / "root/usr/share/fonts")
    certutil, env = tool("certutil")
    subprocess.run([certutil, "-N", "-d", f"sql:{store}", "--empty-password"], env=env, check=True)
    subprocess.run([certutil, "-A", "-d", f"sql:{store}", "-t", "C,,", "-n", "lab", "-i", str(CONFIG / "ca/root-ca.crt")],
                   env=env, check=True)
    return home


def launch(playwright):
    gitlab, k3s = vm_address("gitlab"), vm_address("k3s-1")
    rules = f"MAP gitlab.{DOMAIN} {gitlab},MAP *.apps.{DOMAIN} {k3s}"
    return playwright.chromium.launch(
        channel="chromium", env={**os.environ, "HOME": trusted_home()},
        args=[f"--host-resolver-rules={rules}", f"--force-device-scale-factor={SCALE}",
              f"--window-size={WIDTH},{HEIGHT + BROWSER_BAR}", "--hide-scrollbars"])


def new_page(browser):
    context = browser.new_context(no_viewport=True, locale="vi-VN", timezone_id="Asia/Ho_Chi_Minh")
    context.add_init_script(MASK)
    return context.new_page()


def login_gitlab(page, username):
    """Đặt mật khẩu ngẫu nhiên cho tài khoản thử nghiệm rồi đăng nhập. Mật khẩu chỉ nằm trong RAM."""
    assert username in ACCOUNTS, username
    admin = GitLab()
    user = admin.get("/users", username=username)[0]
    first, second = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
    admin.put(f"/users/{user['id']}", password=first)
    page.goto(f"https://gitlab.{DOMAIN}/users/sign_in")
    page.fill("#user_login", username)
    page.fill("#user_password", first)
    page.click("[data-testid=sign-in-button]")
    page.wait_for_load_state()
    if "password/new" in page.url:  # GitLab bắt đổi mật khẩu do quản trị đặt
        page.fill("#user_password", first)
        page.fill("#user_new_password", second)
        page.fill("#user_password_confirmation", second)
        page.click("[type=submit]")
        page.wait_for_load_state()
        if "sign_in" in page.url:
            page.fill("#user_login", username)
            page.fill("#user_password", second)
            page.click("[data-testid=sign-in-button]")
            page.wait_for_load_state()
    page.goto(f"https://gitlab.{DOMAIN}/platform/event-registration")
    assert "sign_in" not in page.url, page.url


def grafana(method, path, data=None):
    auth = base64.b64encode(f"admin:{secret('GRAFANA_ADMIN_PASSWORD')}".encode()).decode()
    status, _, body = request(f"grafana.apps.{DOMAIN}", vm_address("k3s-1"), method, path,
                              {"Authorization": f"Basic {auth}", "Content-Type": "application/json"},
                              json.dumps(data) if data is not None else None)
    return status, json.loads(body)


def login_grafana(page):
    """Tạo tài khoản chỉ xem để quay. Trả về hàm xóa tài khoản đó."""
    name, password = f"demo-{int(time.time())}", secrets.token_urlsafe(24)
    status, created = grafana("POST", "/api/admin/users", {"name": name, "login": name, "password": password})
    assert status == 200, (status, created)
    page.goto(f"https://grafana.apps.{DOMAIN}/login")
    page.fill("input[name=user]", name)
    page.fill("input[name=password]", password)
    page.click("button[type=submit]")
    page.wait_for_url(lambda url: "/login" not in url)
    return lambda: grafana("DELETE", f"/api/admin/users/{created['id']}")


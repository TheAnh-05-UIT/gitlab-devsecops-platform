"""Trang tự vẽ cho phần không có giao diện web: tiêu đề, kiến trúc, và terminal in output thật."""

import html

STYLE = """
<style>
 *{box-sizing:border-box;margin:0} html{background:#0f172a;color:#e2e8f0;font:20px/1.45 'Noto Sans','Ubuntu Sans',sans-serif}
 body{padding:28px 48px;height:640px;overflow:hidden} h1{font-size:44px;line-height:1.2} h2{font-size:28px;margin-bottom:14px}
 .center{display:flex;flex-direction:column;justify-content:center;gap:18px;height:100%} .warn{color:#fbbf24;font-size:26px}
 .muted{color:#94a3b8} table{border-collapse:collapse;width:100%;font-size:21px} td,th{padding:9px 14px;border-bottom:1px solid #334155;text-align:left}
 th{color:#94a3b8;font-weight:500} .on{color:#4ade80} .off{color:#94a3b8}
 pre{background:#020617;border:1px solid #334155;border-radius:10px;padding:16px 20px;font:17px/1.5 'Noto Sans Mono','Ubuntu Mono',monospace;white-space:pre-wrap;height:510px;overflow:hidden}
 pre b{color:#4ade80;font-weight:400} pre i{color:#fbbf24;font-style:normal}
 .map{display:grid;grid-template-columns:1fr 1fr 1.35fr;gap:22px;margin-top:6px} .vm{border:2px solid #475569;border-radius:12px;padding:14px 18px;min-height:250px}
 .vm h3{font-size:23px} .vm small{color:#94a3b8;font-size:16px} .vm p{background:#1e293b;border-radius:7px;padding:5px 11px;margin-top:8px;font-size:18px}
 .danger{border-color:#f59e0b} .flow{margin-top:20px;font-size:19px;background:#1e293b;border-radius:10px;padding:12px 18px} .flow b{color:#38bdf8;font-weight:600}
</style>"""


def page(body):
    return f"<!doctype html><html lang=vi><meta charset=utf-8>{STYLE}<body>{body}</body></html>"


def title(heading, *lines, warning=""):
    text = "".join(f"<p class=muted style='font-size:25px'>{html.escape(line)}</p>" for line in lines)
    note = f"<p class=warn>{html.escape(warning)}</p>" if warning else ""
    return page(f"<div class=center><h1>{html.escape(heading)}</h1>{text}{note}</div>")


ARCHITECTURE = page("""
<h2>Kiến trúc: mỗi ô là một VM trên AWS</h2>
<div class=map>
 <div class=vm><h3>gitlab-2</h3><small>10.20.10.20</small><p>GitLab CE</p><p>Container Registry</p><p>Gửi backup mã hóa lên S3</p></div>
 <div class="vm danger"><h3>build-runner</h3><small>10.20.20.10, chạy mã không tin cậy</small><p>Gitleaks, Unit test</p><p>Build image, Trivy</p><p>Không có đường tới K3s</p></div>
 <div class=vm><h3>k3s-1</h3><small>10.20.30.10</small><p>staging, production, review app</p><p>Deploy Runner, Review Runner</p><p>Prometheus, Grafana</p><p>PostgreSQL production, ngoài K3s</p></div>
</div>
<div class=flow><b>MR:</b> Gitleaks → Test → Build → Trivy → Publish → Review app<br><b>main:</b> như trên → Staging → <b>duyệt tay</b> → Production</div>""")


def table(heading, headers, rows, note=""):
    head = "".join(f"<th>{html.escape(cell)}</th>" for cell in headers)
    body = "".join("<tr>" + "".join(
        f"<td class={'on' if cell == 'running' else 'off' if cell == 'stopped' else '_'}>{html.escape(cell)}</td>" for cell in row)
        + "</tr>" for row in rows)
    return page(f"<h2>{html.escape(heading)}</h2><table><tr>{head}</tr>{body}</table>"
                f"<p class=muted style='margin-top:18px'>{html.escape(note)}</p>")


def terminal(heading):
    return page(f"<h2>{html.escape(heading)}</h2><pre id=out></pre>")


def write(browser_page, text, kind=""):
    """Thêm một dòng vào terminal. kind: 'b' lệnh, 'i' nhấn mạnh."""
    browser_page.evaluate("""([text, kind]) => {
      const line = document.createElement(kind || 'span'); line.textContent = text + '\\n';
      document.querySelector('#out').append(line); }""", [text, kind])

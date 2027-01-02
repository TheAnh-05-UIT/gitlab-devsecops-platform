#!/usr/bin/env python3
"""Nghiệm thu bước 6: giám sát. Dừng dịch vụ thật nằm ở scripts/drills/alert-delivery.py."""

import json
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "lib"))
from checks import Checks  # noqa: E402
from gitlab import DOMAIN, request, secret, vm_address  # noqa: E402
from prometheus import query  # noqa: E402
from vm import kubectl, vm  # noqa: E402

checks = Checks(6)


def targets():
    up = {}
    for metric, value in query("up"):
        up.setdefault(metric["job"], []).append(value)
    assert set(up) == {"gitlab", "k3s-1", "event-registration"}, up
    assert all(value == 1 for values in up.values() for value in values), up
    return ", ".join(f"{job}: {len(values)}" for job, values in sorted(up.items()))


def self_checks():
    results = {metric["check"]: value for metric, value in query("self_check_ok")}
    assert {"gitlab", "registry", "production"} <= set(results), results
    assert all(value == 1 for value in results.values()), results
    age = max(value for _, value in query("time() - self_check_timestamp_seconds"))
    assert age < 150, age
    return f"{len(results)} mục đạt, mới nhất cách đây {age:.0f} giây"


def backup_age():
    ages = {metric["backup"]: value / 3600 for metric, value in query("time() - self_check_backup_last_success_seconds")}
    assert set(ages) == {"database", "gitlab"} and all(value < 26 for value in ages.values()), ages
    return ", ".join(f"{name} {value:.1f} giờ" for name, value in sorted(ages.items()))


def rules():
    output = json.loads(kubectl("-n monitoring exec prometheus-0 -- wget -qO- http://localhost:9090/api/v1/rules"))
    alerts = {rule["name"]: rule for group in output["data"]["groups"] for rule in group["rules"]}
    assert {"GitLabDown", "ProductionDown", "SelfCheckStale", "BackupTooOld"} <= set(alerts), sorted(alerts)
    assert all(rule["health"] == "ok" for rule in alerts.values()), alerts
    active = [name for name, rule in alerts.items() if rule["state"] == "firing"]
    assert not active, f"đang báo động: {active}"
    return f"{len(alerts)} luật, không có báo động"


def grafana():
    host, address = f"grafana.apps.{DOMAIN}", vm_address("k3s-1")
    status, _, _ = request(host, address, "GET", "/api/dashboards/uid/platform")
    assert status == 401, f"không đăng nhập vẫn xem được: {status}"
    login = json.dumps({"user": "admin", "password": secret("GRAFANA_ADMIN_PASSWORD", "generated.env")})
    status, headers, _ = request(host, address, "POST", "/login", {"Content-Type": "application/json"}, login)
    assert status == 200, f"đăng nhập: {status}"
    cookies = "; ".join(value.split(";")[0] for value in headers.get_all("Set-Cookie"))
    status, _, body = request(host, address, "GET", "/api/dashboards/uid/platform", {"Cookie": cookies})
    assert status == 200, status
    return f"{len(json.loads(body)['dashboard']['panels'])} biểu đồ, bắt buộc đăng nhập"


def exporters_private():
    status, _, _ = request(f"gitlab.{DOMAIN}", vm_address("gitlab"), "GET", "/-/platform/node-metrics")
    assert status == 403, status
    listening = vm("gitlab", "ss -Hltn 'sport = :9100' | awk '{print $4}'").split()
    assert listening == ["127.0.0.1:9100"], listening
    return "từ máy nhà bị 403, cổng 9100 không mở"


def heartbeat():
    """Dùng máy nhận giả ngay trên VM: đạt thì gửi, hỏng thì im lặng."""
    output = vm("k3s-1", """
work=$(mktemp -d); cd $work
cat > server.py <<'PY'
import http.server
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        open('hits', 'a').write(self.path + '\\n'); self.send_response(200); self.end_headers()
        self.wfile.write(b'OK (not found)' if self.path == '/missing' else b'OK')
    def log_message(self, *a): pass
http.server.HTTPServer(('127.0.0.1', 18999), H).serve_forever()
PY
python3 server.py & server=$!
trap 'kill $server; rm -rf $work' EXIT
sleep 1
echo 'url = "http://127.0.0.1:18999/ping"' > heartbeat-production
export HEARTBEAT_DIR=$work
DOMAIN=devsecops.example /usr/local/sbin/self-check production
echo "healthy=$(grep -c ping hits 2>/dev/null)"
DOMAIN=khong-ton-tai.devsecops.example /usr/local/sbin/self-check production
echo "broken=$(grep -c ping hits)"
echo 'url = "http://127.0.0.1:18999/missing"' > heartbeat-production
/usr/local/sbin/heartbeat production 2>&1 && echo missing=accepted || echo missing=rejected
unset HEARTBEAT_DIR
systemctl start self-check.service
""")
    assert "healthy=1" in output and "broken=1" in output and "KHÔNG ĐẠT: production" in output, output
    assert "missing=rejected" in output, output
    return "đạt thì gửi, hỏng thì không gửi, URL không ai nhận thì báo lỗi"


def heartbeat_outside(host, name):
    """Chạy đúng dịch vụ tự kiểm rồi đọc log của nó. Không gửi thẳng: như vậy sẽ bỏ qua phần kiểm dịch vụ."""
    log = vm(host, """
since=$(date +%s); systemctl start self-check.service; journalctl --sync
journalctl -u self-check --since "@$since" -o cat --no-pager""")
    assert f"heartbeat {name}: đã gửi" in log and "gửi không được" not in log, log
    return "tự kiểm đạt và bên nhận đã xác nhận"


def heartbeat_backup():
    """Heartbeat của lần chuyển backup gần nhất, đọc từ log. Tự gửi ở đây sẽ báo khống là vừa có backup."""
    script = """
id=$(jq -r .id /var/lib/db-backup-relay/last-success.json); journalctl --sync
run=$(journalctl -u db-backup-relay --since "-27h" -o json --no-pager |
  jq -r --arg m "Đã chuyển $id" 'select(.MESSAGE == $m) | ._SYSTEMD_INVOCATION_ID' | tail -1)
echo "$id"; [ -z "$run" ] || journalctl "_SYSTEMD_INVOCATION_ID=$run" -o cat --no-pager"""
    # Bước 5 chạy song song có thể đang chuyển dở một bản.
    for _ in range(6):
        log = vm("gitlab", script)
        if "heartbeat db-backup: đã gửi" in log:
            return f"bản {log.split()[0]}, gửi sau khi đã kiểm checksum trên S3"
        time.sleep(5)
    raise AssertionError(log)


checks.run("Prometheus lấy được số liệu từ mọi nguồn", targets)
checks.run("VM tự kiểm dịch vụ", self_checks)
checks.run("theo dõi tuổi backup, giới hạn 26 giờ", backup_age)
checks.run("luật cảnh báo", rules)
checks.run("Grafana", grafana)
checks.run("số liệu của VM không lộ ra ngoài", exporters_private)
checks.run("heartbeat chỉ gửi khi dịch vụ ổn, thử bằng máy nhận giả", heartbeat)
for machine, service in (("gitlab", "gitlab"), ("k3s-1", "production")):
    checks.run(f"heartbeat {service} tới được dịch vụ bên ngoài",
               lambda machine=machine, service=service: heartbeat_outside(machine, service))
checks.run("heartbeat db-backup tới được dịch vụ bên ngoài", heartbeat_backup)
checks.finish()

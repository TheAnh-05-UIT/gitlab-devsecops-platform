"""Hỏi Prometheus trong K3s."""

import json
import time
import urllib.parse

from vm import kubectl


def query(expression):
    """Trả về {nhãn: giá trị} của một biểu thức."""
    path = "/api/v1/query?" + urllib.parse.urlencode({"query": expression})
    output = kubectl(f"-n monitoring exec prometheus-0 -- wget -qO- 'http://localhost:9090{path}'")
    return [(item["metric"], float(item["value"][1])) for item in json.loads(output)["data"]["result"]]


def firing(name):
    return bool(query(f'ALERTS{{alertname="{name}",alertstate="firing"}}'))


def wait_alert(name, wanted, timeout=300):
    """Chờ cảnh báo bật hoặc tắt, trả về số giây đã chờ."""
    started = time.monotonic()
    while firing(name) != wanted:
        if time.monotonic() - started > timeout:
            raise AssertionError(f"{name} không {'bật' if wanted else 'tắt'} trong {timeout} giây")
        time.sleep(3)
    return round(time.monotonic() - started)

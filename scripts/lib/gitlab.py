"""Client API GitLab, chỉ dùng thư viện chuẩn. Token và CA đọc từ ngoài repo."""

import http.client
import json
import pathlib
import ssl
import urllib.parse

REPO = pathlib.Path(__file__).resolve().parents[2]
CONFIG = pathlib.Path.home() / ".config/gitlab-devsecops-platform"
DOMAIN = "devsecops.internal"


def secret(name, filename="generated.env", required=True):
    path = CONFIG / filename
    for line in path.read_text().splitlines() if path.exists() else []:
        key, _, value = line.partition("=")
        if key == name:
            return value
    if not required:
        return None
    raise SystemExit(f"Thiếu {name}. Hãy chạy scripts/generate-secrets.sh")


def vm_address(host):
    inventory = json.loads((REPO / "ansible/inventory/hosts.json").read_text())
    # "gitlab" nghĩa là máy GitLab đang phục vụ. Muốn chỉ đích danh một VM: "vm:<tên>".
    if host == "gitlab":
        host = next(iter(inventory["all"]["children"]["gitlab_active"]["hosts"]))
    return inventory["all"]["hosts"][host.removeprefix("vm:")]["ansible_host"]


def save_secret(name, value, filename):
    """Ghi hoặc thay một dòng TÊN=giá trị, file luôn có quyền 0600."""
    path = CONFIG / filename
    lines = path.read_text().splitlines() if path.exists() else []
    lines = [line for line in lines if not line.startswith(f"{name}=")] + [f"{name}={value}"]
    temporary = path.with_suffix(".tmp")
    temporary.touch(mode=0o600)
    temporary.write_text("\n".join(lines) + "\n")
    temporary.replace(path)


class ApiError(Exception):
    def __init__(self, status, method, path, body):
        super().__init__(f"{method} {path}: {status} {body}")
        self.status = status
        self.body = body


class _Connection(http.client.HTTPSConnection):
    """Nối tới IP cho trước nhưng vẫn kiểm chứng chỉ theo tên miền."""

    def __init__(self, name, address):
        context = ssl.create_default_context(cafile=str(CONFIG / "ca/root-ca.crt"))
        super().__init__(name, timeout=60, context=context)
        self._address = address

    def connect(self):
        import socket

        raw = socket.create_connection((self._address, 443), self.timeout)
        self.sock = self._context.wrap_socket(raw, server_hostname=self.host)


def request(name, address, method, path, headers=None, body=None):
    """Trả về (mã HTTP, header, nội dung dạng bytes)."""
    connection = _Connection(name, address)
    try:
        connection.request(method, path, body=body, headers=headers or {})
        response = connection.getresponse()
        return response.status, response.headers, response.read()
    finally:
        connection.close()


class GitLab:
    def __init__(self, token=None, host="gitlab"):
        self.address = vm_address(host)
        self.token = token or secret("GITLAB_ADMIN_TOKEN")

    def call(self, method, path, data=None, ok=(200, 201, 202, 204)):
        headers = {"PRIVATE-TOKEN": self.token}
        body = None
        if data is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(data)
        status, response_headers, content = request(
            f"gitlab.{DOMAIN}", self.address, method, f"/api/v4{path}", headers, body
        )
        if status not in ok:
            raise ApiError(status, method, path, content.decode(errors="replace")[:500])
        self.headers = response_headers
        if "json" in response_headers.get("Content-Type", ""):
            return json.loads(content) if content else b""
        return content

    def get(self, path, /, **params):
        return self.call("GET", path + ("?" + urllib.parse.urlencode(params) if params else ""))

    def find(self, path, /, **params):
        """Như get, nhưng trả về None khi không tồn tại."""
        try:
            return self.get(path, **params)
        except ApiError as error:
            if error.status == 404:
                return None
            raise

    def post(self, path, /, **data):
        return self.call("POST", path, data)

    def put(self, path, /, **data):
        return self.call("PUT", path, data)

    def delete(self, path):
        return self.call("DELETE", path)


def quote(path):
    return urllib.parse.quote(path, safe="")

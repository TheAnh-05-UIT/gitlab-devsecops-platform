"""Client tối giản cho Registry API v2, để test push và pull mà không cần Docker."""

import base64
import hashlib
import json
import urllib.parse

from gitlab import DOMAIN, request, vm_address

MANIFEST = "application/vnd.oci.image.manifest.v1+json"
ACCEPT = f"{MANIFEST}, application/vnd.oci.image.index.v1+json, " \
    "application/vnd.docker.distribution.manifest.v2+json, " \
    "application/vnd.docker.distribution.manifest.list.v2+json"


def digest(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


class Registry:
    def __init__(self, token=None, user="oauth2", host="gitlab"):
        self.address = vm_address(host)
        self.credentials = (user, token) if token else None

    def bearer(self, repository, actions):
        headers = {}
        if self.credentials:
            headers["Authorization"] = "Basic " + base64.b64encode(":".join(self.credentials).encode()).decode()
        query = urllib.parse.urlencode({"service": "container_registry", "scope": f"repository:{repository}:{actions}"})
        status, _, body = request(f"gitlab.{DOMAIN}", self.address, "GET", f"/jwt/auth?{query}", headers)
        return json.loads(body)["token"] if status == 200 else None

    def call(self, method, repository, path, actions="pull", headers=None, body=None):
        headers = dict(headers or {})
        token = self.bearer(repository, actions)
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return request(f"registry.{DOMAIN}", self.address, method, f"/v2/{repository}{path}", headers, body)

    def push_blob(self, repository, data):
        status, headers, body = self.call("POST", repository, "/blobs/uploads/", "pull,push")
        assert status == 202, f"bắt đầu upload: {status} {body[:200]}"
        location = urllib.parse.urlsplit(headers["Location"])
        path = location.path.removeprefix(f"/v2/{repository}")
        query = location.query + ("&" if location.query else "") + "digest=" + digest(data)
        status, _, body = self.call("PUT", repository, f"{path}?{query}", "pull,push",
                                    {"Content-Type": "application/octet-stream"}, data)
        assert status == 201, f"upload blob: {status} {body[:200]}"
        return {"digest": digest(data), "size": len(data)}

    def push_image(self, repository, tag, layer):
        config = json.dumps({"architecture": "amd64", "os": "linux", "config": {},
                             "rootfs": {"type": "layers", "diff_ids": [digest(layer)]}}).encode()
        manifest = json.dumps({
            "schemaVersion": 2, "mediaType": MANIFEST,
            "config": {"mediaType": "application/vnd.oci.image.config.v1+json", **self.push_blob(repository, config)},
            "layers": [{"mediaType": "application/vnd.oci.image.layer.v1.tar", **self.push_blob(repository, layer)}],
        }).encode()
        status, _, body = self.call("PUT", repository, f"/manifests/{tag}", "pull,push",
                                    {"Content-Type": MANIFEST}, manifest)
        assert status == 201, f"đẩy manifest: {status} {body[:200]}"
        return digest(manifest)

    def manifest(self, repository, reference):
        """Trả về (mã HTTP, digest, nội dung)."""
        status, _, body = self.call("GET", repository, f"/manifests/{reference}", headers={"Accept": ACCEPT})
        return status, digest(body), body

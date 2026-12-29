"""Các thao tác MR và pipeline dùng chung cho cấu hình, test và kịch bản demo."""

import time

from gitlab import ApiError, quote

DONE = {"success", "failed", "canceled", "skipped"}


class Project:
    def __init__(self, gl, path):
        self.gl = gl
        self.path = path
        self.api = f"/projects/{quote(path)}"
        self.id = gl.get(self.api)["id"]

    # --- file và nhánh ---

    def read(self, file, ref="main"):
        content = self.gl.find(f"{self.api}/repository/files/{quote(file)}/raw", ref=ref)
        return content if content is None or isinstance(content, bytes) else _to_bytes(content)

    def commit(self, branch, message, files, start="main", delete=()):
        """files: {đường dẫn: nội dung dạng str}. Tạo nhánh từ start nếu chưa có."""
        exists = self.gl.find(f"{self.api}/repository/branches/{quote(branch)}") is not None
        base = branch if exists else start
        actions = [{"action": "update" if self._exists(name, base) else "create", "file_path": name, "content": text}
                   for name, text in files.items()]
        actions += [{"action": "delete", "file_path": name} for name in delete]
        data = {"branch": branch, "commit_message": message, "actions": actions}
        if not exists:
            data["start_branch"] = start
        return self.gl.post(f"{self.api}/repository/commits", **data)

    def _exists(self, file, ref):
        try:
            self.gl.call("HEAD", f"{self.api}/repository/files/{quote(file)}?ref={quote(ref)}")
            return True
        except ApiError as error:
            if error.status == 404:
                return False
            raise

    # --- MR ---

    def open_mr(self, branch, title):
        return self.gl.post(f"{self.api}/merge_requests", source_branch=branch, target_branch="main", title=title,
                            remove_source_branch=True)

    def close_mr(self, iid):
        return self.gl.put(f"{self.api}/merge_requests/{iid}", state_event="close")

    def mr_pipeline(self, iid, sha, timeout=1200):
        """Chờ pipeline MR của đúng commit sha chạy xong."""
        pipeline = self._wait(lambda: next(
            (p for p in self.gl.get(f"{self.api}/merge_requests/{iid}/pipelines") if p["sha"] == sha), None), 60)
        return self.wait_pipeline(pipeline["id"], timeout)

    def merge(self, iid, sha):
        def attempt():
            try:
                return self.gl.put(f"{self.api}/merge_requests/{iid}/merge", sha=sha, should_remove_source_branch=True)
            except ApiError as error:
                # GitLab cần vài giây để tính lại trạng thái merge sau khi pipeline xong.
                if error.status in (405, 409, 422):
                    return None
                raise
        return self._wait(attempt, 60)

    # --- pipeline ---

    def main_pipeline(self, sha, timeout=1200, until=DONE):
        pipeline = self._wait(lambda: next(iter(
            self.gl.get(f"{self.api}/pipelines", sha=sha, ref="main")), None), 60)
        return self.wait_pipeline(pipeline["id"], timeout, until)

    def wait_pipeline(self, pipeline_id, timeout=1200, until=DONE):
        def check():
            pipeline = self.gl.get(f"{self.api}/pipelines/{pipeline_id}")
            return pipeline if pipeline["status"] in until else None
        return self._wait(check, timeout, 3)

    def jobs(self, pipeline_id):
        return {job["name"]: job for job in self.gl.get(f"{self.api}/pipelines/{pipeline_id}/jobs", per_page=100)}

    def wait_job(self, pipeline_id, name, until=DONE, timeout=900):
        def check():
            job = self.jobs(pipeline_id).get(name)
            return job if job and job["status"] in until else None
        return self._wait(check, timeout, 3)

    def log(self, job_id):
        return _to_bytes(self.gl.get(f"{self.api}/jobs/{job_id}/trace")).decode(errors="replace")

    def failed_logs(self, pipeline_id, lines=15):
        """Đuôi log của các job hỏng, để in khi test không đạt."""
        text = []
        for job in self.jobs(pipeline_id).values():
            if job["status"] == "failed" and not job["allow_failure"]:
                text.append(f"--- {job['name']}: {job.get('failure_reason')}")
                text += self.log(job["id"]).splitlines()[-lines:]
        return "\n".join(text)

    @staticmethod
    def _wait(check, timeout, interval=2):
        deadline = time.monotonic() + timeout
        while True:
            result = check()
            if result is not None:
                return result
            if time.monotonic() > deadline:
                raise AssertionError(f"chờ quá {timeout} giây")
            time.sleep(interval)


def _to_bytes(content):
    return content if isinstance(content, bytes) else str(content).encode()

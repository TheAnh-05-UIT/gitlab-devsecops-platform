"""Ghi khung hình kèm giờ thật. Dựng video là việc của edit.py."""

import base64
import json
import shutil
import time

from browser import OUTPUT


class Recorder:
    """Mỗi đoạn (segment) có một phụ đề. Đoạn chờ đặt fit=<giây> thì edit.py tua nhanh cho vừa."""

    def __init__(self, scene, title):
        self.folder = OUTPUT / "raw" / scene
        shutil.rmtree(self.folder, ignore_errors=True)
        self.folder.mkdir(parents=True)
        self.data = {"scene": scene, "title": title, "frames": [], "segments": []}
        self.page = self.session = None

    def show(self, page):
        """Chuyển máy quay sang trang khác."""
        if self.session:
            self.session.send("Page.stopScreencast")
            self.session.detach()
        self.page = page
        page.bring_to_front()
        self.session = page.context.new_cdp_session(page)
        self.session.on("Page.screencastFrame", self._frame)
        self.session.send("Page.startScreencast", {"format": "jpeg", "quality": 92})

    def _frame(self, event):
        session = self.session
        name = f"{len(self.data['frames']):06d}.jpg"
        (self.folder / name).write_bytes(base64.b64decode(event["data"]))
        self.data["frames"].append({"t": time.time(), "file": name, "url": self.page.url})
        try:
            session.send("Page.screencastFrameAck", {"sessionId": event["sessionId"]})
        except Exception:  # noqa: BLE001  phiên vừa đóng khi chuyển trang
            pass

    def caption(self, text, fit=None):
        """Mở đoạn mới. fit: đoạn chờ, tua nhanh xuống còn chừng đó giây."""
        now = time.time()
        if self.data["segments"]:
            self.data["segments"][-1]["end"] = now
        self.data["segments"].append({"start": now, "text": text, "fit": fit})

    def pause(self, seconds):
        self.page.wait_for_timeout(seconds * 1000)

    def move(self, locator):
        """Đưa chuột tới giữa phần tử, đủ chậm để người xem theo kịp."""
        locator.scroll_into_view_if_needed()
        self.pause(0.3)
        box = locator.bounding_box()
        self.page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, steps=25)
        self.pause(0.4)

    def click(self, locator):
        self.move(locator)
        locator.click()

    def type(self, locator, text):
        self.click(locator)
        locator.press_sequentially(text, delay=45)

    def wait(self, check, timeout, every=2):
        """Chờ điều kiện thật, trong lúc đó vẫn nhận khung hình."""
        deadline = time.time() + timeout
        while not (result := check()):
            assert time.time() < deadline, f"chờ quá {timeout} giây"
            self.pause(every)
        return result

    def finish(self):
        self.data["segments"][-1]["end"] = time.time()
        self.session.send("Page.stopScreencast")
        self.session.detach()
        (self.folder / "timeline.json").write_text(json.dumps(self.data, ensure_ascii=False, indent=1))
        seconds = self.data["segments"][-1]["end"] - self.data["segments"][0]["start"]
        print(f"{time.strftime('%H:%M:%S')}  {self.data['scene']}: {len(self.data['frames'])} khung, {seconds:.0f} giây thật",
              flush=True)

"""Ghi kết quả PASS, FAIL, CHỜ cho các test trong scripts/verify."""

import sys
import traceback


class Checks:
    def __init__(self, step):
        self.step = step
        self.failures = 0

    def report(self, passed, text, detail=""):
        print(f"{'PASS' if passed else 'FAIL'}  {self.step:<3} {text}", flush=True)
        if not passed:
            self.failures += 1
            for line in str(detail).splitlines()[-8:]:
                print(f"            {line}", flush=True)

    def pending(self, text):
        print(f"CHỜ   {self.step:<3} {text}", flush=True)

    def run(self, text, function):
        """function trả về chuỗi chi tiết khi đạt, ném lỗi khi hỏng."""
        try:
            detail = function()
        except AssertionError as error:
            self.report(False, text, error or traceback.format_exc())
        except Exception:  # noqa: BLE001  test phải báo FAIL thay vì chết giữa chừng
            self.report(False, text, traceback.format_exc())
        else:
            self.report(True, f"{text}{f' ({detail})' if detail else ''}")

    def finish(self):
        sys.exit(1 if self.failures else 0)

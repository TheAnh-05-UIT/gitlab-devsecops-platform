"""Check local inline links and images in tracked Markdown."""
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

failed = False
for name in subprocess.check_output(["git", "ls-files", "*.md"], text=True).splitlines():
    page = Path(name)
    for link in re.findall(r"\]\(([^\s)]+)", page.read_text()):
        url = urlsplit(link)
        if url.scheme or url.netloc or not url.path:
            continue
        target = (page.parent / unquote(url.path)).resolve()
        if not target.is_relative_to(Path.cwd()) or not target.exists():
            print(f"{page}: broken link {link}")
            failed = True
sys.exit(failed)

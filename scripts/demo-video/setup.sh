#!/usr/bin/env bash
# Cài công cụ quay video vào ~/.local/share/demo-video-tools, không cần sudo.
# Gói lấy từ kho Ubuntu, giải nén vào thư mục riêng chứ không cài vào hệ thống.
set -euo pipefail

tools="$HOME/.local/share/demo-video-tools"
mkdir -p "$tools/debs" "$tools/root"
cd "$tools/debs"
mapfile -t urls < <(apt-get install --print-uris --reinstall -y --no-install-recommends \
  ffmpeg libnss3-tools fonts-noto-core fonts-noto-color-emoji | grep "^'" | cut -d"'" -f2)
printf '%s\n' "${urls[@]}" | xargs -P 6 -n 8 curl -fsSL --remote-name-all
for package in *.deb; do dpkg -x "$package" "$tools/root"; done
[[ -x "$tools/venv/bin/python" ]] || python3 -m venv "$tools/venv"
"$tools/venv/bin/pip" -q install playwright==1.66.1 pyyaml
"$tools/venv/bin/playwright" install chromium
echo "Xong: $tools"

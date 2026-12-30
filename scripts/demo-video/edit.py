#!/usr/bin/env python3
"""Dựng ~/demo-output/demo.mp4 từ khung hình của record.py: thanh trên, phụ đề, nhãn tua nhanh.

Khung hình không bị sửa. Đoạn tua nhanh luôn có nhãn và thời gian thật.
"""

import json
import subprocess
import sys
import urllib.parse

from browser import OUTPUT, TOOLS, tool

RAW = OUTPUT / "raw"
TOP, FRAME, TOTAL, FPS = 44, 960, 1080, 30
STYLES = """[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV
Style: Caption,Noto Sans,35,&H00FFFFFF,&H00000000,&H00000000,1,1,0,0,2,30,30,16
Style: Title,Noto Sans,25,&H00F8BD38,&H00000000,&H00000000,1,1,0,0,7,24,20,5
Style: Url,Noto Sans,23,&H00CBD5E1,&H00000000,&H00000000,0,1,0,0,9,20,24,6
Style: Fast,Noto Sans,34,&H00000000,&H0024BFFB,&H0024BFFB,1,3,10,0,9,20,30,64

[Events]
Format: Layer, Start, End, Style, MarginL, MarginR, MarginV, Text
"""


def stamp(seconds):
    whole = int(seconds * 100)
    return f"{whole // 360000}:{whole // 6000 % 60:02d}:{whole // 100 % 60:02d}.{whole % 100:02d}"


def spoken(seconds):
    minutes, rest = divmod(round(seconds), 60)
    return f"{minutes} phút {rest} giây" if minutes else f"{rest} giây"


def address(url):
    parts = urllib.parse.urlsplit(url)
    return f"{parts.hostname}{parts.path}" if parts.scheme == "https" else ""


def plan(scene):
    """Trả về (danh sách khung kèm thời lượng, sự kiện chữ, độ dài)."""
    frames, clock, shots, events = scene["frames"], 0.0, [], []
    for segment in scene["segments"]:
        real = segment["end"] - segment["start"]
        fast = segment["fit"] and real > segment["fit"] * 1.2
        length = segment["fit"] if fast else real
        rate = real / length
        begin = clock
        inside = [f for f in frames if segment["start"] < f["t"] < segment["end"]]
        before = [f for f in frames if f["t"] <= segment["start"]]
        current = before[-1] if before else inside.pop(0)
        cursor = 0.0
        for frame in inside:
            at = (frame["t"] - segment["start"]) / rate
            if at - cursor >= 1 / FPS:  # khung dày hơn 30 hình/giây thì chỉ giữ khung sau cùng
                shots.append((current, at - cursor))
                cursor = at
            current = frame
        shots.append((current, max(length - cursor, 1 / FPS)))
        clock = begin + max(length, cursor + 1 / FPS)
        events.append(("Caption", begin, clock, segment["text"]))
        if fast:
            events.append(("Fast", begin, clock, f"▶▶ tua nhanh, thời gian thật {spoken(real)}"))
    moment, start, url = 0.0, 0.0, address(shots[0][0]["url"])
    for frame, length in shots:
        if (now := address(frame["url"])) != url:
            events.append(("Url", start, moment, url))
            start, url = moment, now
        moment += length
    events += [("Url", start, moment, url), ("Title", 0, moment, scene["title"])]
    return shots, [e for e in events if e[3]], moment


def render(name):
    scene = json.loads((RAW / name / "timeline.json").read_text())
    shots, events, length = plan(scene)
    listing = "".join(f"file '{frame['file']}'\nduration {seconds:.4f}\n" for frame, seconds in shots)
    (RAW / name / "list.txt").write_text(listing + f"file '{shots[-1][0]['file']}'\n")
    (RAW / name / "text.ass").write_text(STYLES + "".join(
        f"Dialogue: 0,{stamp(a)},{stamp(b)},{style},0,0,0,{text}\n" for style, a, b, text in events))
    ffmpeg, env = tool("ffmpeg")
    fonts = TOOLS / "root/usr/share/fonts/truetype/noto"
    chain = (f"fps={FPS},scale=1920:{FRAME}:flags=lanczos:out_range=tv,pad=1920:{TOTAL}:0:{TOP}:color=0x0b1220,"
             f"ass=text.ass:fontsdir={fonts},format=yuv420p")
    subprocess.run([ffmpeg, "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", "list.txt", "-vf", chain,
                    "-t", f"{length:.3f}", "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-color_range", "tv", "-r", str(FPS),
                    str(RAW / f"{name}.mp4")], cwd=RAW / name, env=env, check=True)
    print(f"{name}  {scene['title']}: {length:.0f} giây", flush=True)
    return length


def main(chosen):
    names = sorted(path.parent.name for path in RAW.glob("*/timeline.json"))
    total = sum(render(name) for name in names if not chosen or name in chosen)
    if chosen:
        return
    (RAW / "all.txt").write_text("".join(f"file '{name}.mp4'\n" for name in names))
    ffmpeg, env = tool("ffmpeg")
    subprocess.run([ffmpeg, "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(RAW / "all.txt"), "-c", "copy",
                    "-movflags", "+faststart", str(OUTPUT / "demo.mp4")], env=env, check=True)
    print(f"{OUTPUT / 'demo.mp4'}: {total:.0f} giây")


if __name__ == "__main__":
    main(sys.argv[1:])

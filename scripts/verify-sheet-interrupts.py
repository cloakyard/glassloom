#!/usr/bin/env python3
"""Check interrupted Regular glass sheets against paired SwiftUI recordings."""
import argparse
import json
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from sheet_recording import frames

# Cumulative opens, cancellations, focus (1 opener, 2 Cancel, 4 Layers), Layers actions.
EXPECTED = {
    "early": (1, 1, 1, 0), "open": (2, 1, 2, 0), "rapid": (3, 2, 2, 0),
    "close": (3, 3, 1, 0), "again": (4, 3, 2, 0), "remove": (4, 3, 2, 0),
    "restore": (4, 4, 4, 0), "activate": (4, 4, 4, 1),
}
SAMPLES = np.arange(0, 701, 10)


class Run:
    def __init__(self, path, theme, pack):
        info = json.loads((path/"timeline.json").read_text())
        assert info["scale"] == 2 and info["key"] and info["dark"] == (theme == "dark")
        assert not any(info[k] for k in ("reduceMotion", "increaseContrast", "reduceTransparency"))
        self.os = info["os"]
        self.times = np.array(info["frames_ms"])
        assert np.all(np.diff(self.times) > 0)
        self.events = {e["name"]: e for e in info["events"]}
        assert [e["name"] for e in info["events"]] == list(EXPECTED)
        self.ids, self.pixels = frames(path, info, pack)
        self.report = {}
        for name, e in self.events.items():
            assert (e["opens"], e["cancelled"], e["focus"], e["fallbackActions"]) == EXPECTED[name], e
            assert e["applied"] == 0 and e["open"] == (e["focus"] == 2), e
            assert e["changes"][-1]["focus"] == e["focus"]
            assert self.times[0] < e["ms"] < self.times[-1]
            if name in ("early", "rapid"):
                assert 70 <= e["followup_ms"] <= 160, e
                middle = 2 if name == "early" else 1
                assert any(c["focus"] == middle and c["ms"] > e["followup_ms"] for c in e["changes"]), e
            if name in ("early", "rapid", "restore"):
                item = dict(focus_ms=round(e["changes"][-1]["ms"], 1))
                if "followup_ms" in e:
                    item["second_key_ms"] = round(e["followup_ms"], 1)
                self.report[name] = item
            if not e["open"]:
                frame = self.pixels[self.index(name, 650)]
                r, _, b = frame[478, 548 if e["focus"] == 4 else 320].astype(int)
                assert b > 186 and b-r > 100, (path, name, "missing focus ring")
                if e["focus"] == 4:
                    assert np.ptp(frame[492:538, 255:385], axis=(0, 1)).max() <= 2, "opener still visible"
        self.report["layers_actions"] = self.events["activate"]["fallbackActions"]
        red = self.pixels[:, 20, 320, 0].astype(float)
        rest, shown = red[self.index("close", 600)], red[self.index("open", 600)]
        assert abs(shown-rest) > 30
        self.level = (red-rest)/(shown-rest)
        for name in ("early", "rapid"):
            progress = self.progress(name)
            if name == "rapid":
                progress = 1-progress
            # Each interruption must finish both legs, even after the second key.
            assert progress[0] < .1 and progress[-1] < .1 and progress[20:41].max() > .9, (path, name)
            self.report[name]["return_ms"] = int(SAMPLES[np.flatnonzero(progress > .1)[-1]+1])

    def index(self, name, ms):
        return self.ids[self.times.searchsorted(self.events[name]["ms"]+ms, side="right")-1]

    def progress(self, name):
        return self.level[self.index(name, SAMPLES)]


def video(path, pair):
    args = ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
            "-s", "664x366", "-r", "30", "-i", "-", "-an", "-c:v", "libx264", "-crf", "15",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(path.with_suffix(".mp4"))]
    font = ImageFont.load_default(size=23)
    with subprocess.Popen(args, stdin=subprocess.PIPE) as writer:
        for name, label in (("early", "Escape during opening"), ("rapid", "Space during dismissal"),
                            ("remove", "Remove Map options"), ("restore", "Escape returns focus to Layers")):
            for i in range(48):
                board = Image.new("RGB", (664, 366), "#faf9f6")
                pen = ImageDraw.Draw(board)
                pen.text((332, 22), label, anchor="mm", font=font, fill="#202321")
                for j, (app, run) in enumerate(zip(("SwiftUI", "GPUI"), pair)):
                    x = 8+328*j
                    pen.text((x+160, 59), app, anchor="mm", font=font, fill="#202321")
                    frame = run.pixels[run.index(name, i*1000/60-100)]
                    board.paste(Image.fromarray(frame).resize((320, 280), Image.Resampling.LANCZOS), (x, 78))
                if name == "early" and i == 25:
                    board.save(path.with_suffix(".png"))
                writer.stdin.write(board.tobytes())
        writer.stdin.close()
        assert writer.wait() == 0


def compare(root, theme, pack, movie):
    a, b = [Run(root/theme/app, theme, pack/theme/app if pack else None) for app in ("swiftui", "gpui")]
    assert a.os == b.os
    error = {n: round(float(np.abs(a.progress(n)-b.progress(n)).mean())*100, 2) for n in ("early", "rapid")}
    assert max(error.values()) < 10, error
    if movie:
        video((pack or root)/theme, (a, b))
    return dict(os=a.os, checkpoints=len(EXPECTED), swiftui=a.report, gpui=b.report, backdrop_mae_pp=error)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--pack", type=Path, help="Save raw captures as lossless atlases")
    parser.add_argument("--video", action="store_true", help="Rebuild the half-speed comparison clips")
    args = parser.parse_args()
    result = {theme: compare(args.root, theme, args.pack, args.video) for theme in ("light", "dark")}
    ((args.pack or args.root)/"results.json").write_text(json.dumps(result, indent=2)+"\n")
    print("Sheet interruption checks passed", args.root)

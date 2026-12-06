#!/usr/bin/env python3
"""Compare presented sheet frames against local key timestamps and observed focus."""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

NAMES = ("open", "escape", "reopen", "return", "glass", "cancel")
ENTER = NAMES[::2]
SAMPLES = np.arange(0, 401, 10)


def frames(path, info, pack):
    """Deduplicate identical frames, retaining every original presentation timestamp."""
    raw = path/"frames.bgra"
    if raw.exists():
        data = np.memmap(raw, np.uint8, "r").reshape(-1, 560, 640, 4)
        unique = {}
        ids = [unique.setdefault(hashlib.sha256(im).digest(), len(unique)) for im in data]
        rgb = data[np.unique(ids, return_index=True)[1], :, :, 2::-1]
        if pack:
            pack.mkdir(parents=True, exist_ok=True)
            for k in range(0, len(rgb), 80):
                group = rgb[k:k+80]
                tiles = np.zeros(((len(group)+7)//8*8, 560, 640, 3), np.uint8)
                tiles[:len(group)] = group
                sheet = tiles.reshape(-1, 8, 560, 640, 3).transpose(0, 2, 1, 3, 4)
                Image.fromarray(sheet.reshape(-1, 5120, 3)).save(
                    pack/f"frames-{k//80}.webp", lossless=True, method=2)
            (pack/"timeline.json").write_text(json.dumps(dict(info, frame_index=ids), indent=2)+"\n")
    else:
        ids = info["frame_index"]
        rgb = np.empty((max(ids)+1, 560, 640, 3), np.uint8)
        for k in range(0, len(rgb), 80):
            with Image.open(path/f"frames-{k//80}.webp") as image:
                sheet = np.asarray(image).reshape(-1, 560, 8, 640, 3)
                tiles = sheet.transpose(0, 2, 1, 3, 4).reshape(-1, 560, 640, 3)
                rgb[k:k+80] = tiles[:len(rgb)-k]
    assert len(ids) == len(info["frames_ms"]) and min(ids) == 0
    return np.array(ids), rgb


class Run:
    def __init__(self, path, theme, reduced, pack=None, previous=False):
        info = json.loads((path/"timeline.json").read_text())
        assert info["scale"] == 2 and info["key"] and info["dark"] == (theme == "dark")
        assert info["reduceMotion"] == reduced and not info["increaseContrast"] and not info["reduceTransparency"]
        self.os = info["os"]
        self.times = np.array(info["frames_ms"])
        assert np.all(np.diff(self.times) > 0)
        self.ids, self.pixels = frames(path, info, pack)
        assert [e["name"] for e in info["events"]] == list(NAMES)
        self.events = {e["name"]: e for e in info["events"]}
        self.focus = {}
        for index, (n, event) in enumerate(self.events.items()):
            opening = n in ENTER
            assert event["open"] == opening and event["focus"] == (2 if opening else 1), event
            assert (event["opens"], event["applied"], event["cancelled"]) == (
                index//2+1, int(index >= 3), int(index >= 1)+int(index == 5)), event
            assert event["changes"][-1]["focus"] == event["focus"]
            assert self.times[0] < event["ms"]
            if opening and not reduced and not previous:
                # The trigger is already blocked, but the focus cue survives the handoff.
                for ms in (120, 150, 210):
                    pixels = self.pixels[self.index(n, ms)]
                    assert int(pixels[478, 320, 2])-int(pixels[478, 60, 2]) > 15, (path, n, ms)
            # Observe the first sustained destination ring separately from main-loop polling.
            times = self.times-event["ms"]
            subset = np.flatnonzero((times >= 0) & (times <= 550))
            assert len(subset), (path, n)
            if opening:
                colors = self.pixels[:, 341, 360].astype(int)
                visible = (colors[:, 2]-colors[:, 1] > 29) & (colors[:, 2]-colors[:, 0] > 65)
            else:
                colors = self.pixels[:, 478, 320].astype(int)
                visible = (colors[:, 2] > 186) & (colors[:, 2]-colors[:, 0] > 100)
            missing = np.flatnonzero(~visible[self.ids[subset]])
            first = missing[-1]+1 if len(missing) else 0
            assert first < len(subset), (path, n, "missing focus ring")
            self.focus[n] = dict(observed_ms=round(event["changes"][-1]["ms"], 1),
                                 ring_ms=round(float(times[subset[first]]), 1))

        # Match signed glyph edges in two dimensions. A row sum alone confuses the
        # message with the title when the sheet is near its highest position.
        intensity = self.pixels[:, 103:205, 74:270:2, 1].astype(np.float32)
        edges = np.diff(intensity, axis=2)
        template = edges[self.index("open", 500), 68:102]
        windows = np.lib.stride_tricks.sliding_window_view(edges, 34, axis=1)
        match = np.einsum("ntxk,kx->nt", windows, template)
        self.rise = (68-match.argmax(axis=1))/2
        self.ink = match.max(axis=1)/np.sum(template**2)
        self.background = self.pixels[:, 20, 320, :].astype(float)
        # This blank patch stays inside the sheet and clear of the buttons during travel.
        self.face = self.pixels[:, 270:305, 80:145, :].mean(axis=(1, 2))
        for n in NAMES:
            ids = self.index(n, SAMPLES)
            shown = self.ink[ids] > .35
            assert bool(shown[-1]) == (n in ENTER), (path, n)
            if reduced:
                assert np.all(self.rise[ids][shown] <= 1), (path, n, "unexpected travel")
            elif not previous:
                assert shown.any() and self.rise[ids][shown].max() >= 15, (path, n, "no travel")

    def index(self, name, ms):
        return self.ids[np.searchsorted(self.times, self.events[name]["ms"]+ms, side="right")-1]


def compare(a, b, reduced, previous=False):
    assert a.os == b.os
    metrics = {}
    for n in NAMES:
        x, y = [run.index(n, SAMPLES) for run in (a, b)]
        visible = (a.ink[x] > .35) & (b.ink[y] > .35)
        assert visible.any()
        travel = abs(a.rise[x][visible]-b.rise[y][visible]).mean()
        backdrop = abs(a.background[x]-b.background[y]).mean()
        face = abs(a.face[x]-b.face[y]).mean()
        ink = abs(a.ink[x]-b.ink[y]).mean()
        ring = abs(a.focus[n]["ring_ms"]-b.focus[n]["ring_ms"])
        metrics[n] = dict(travel_mae_pt=round(float(travel), 3), face_mae=round(float(face), 3), backdrop_mae=round(float(backdrop), 3),
                          title_contrast_mae=round(float(ink), 3), ring_error_ms=round(ring, 1),
                          swiftui=a.focus[n], gpui=b.focus[n])
    result = {key: round(float(np.mean([m[key] for m in metrics.values()])), 3)
              for key in ("travel_mae_pt", "face_mae", "backdrop_mae", "title_contrast_mae", "ring_error_ms")}
    if not previous:
        assert result["travel_mae_pt"] < (1 if reduced else 4), result
        assert result["backdrop_mae"] < 5 and result["title_contrast_mae"] < .18, result
        assert result["ring_error_ms"] < (80 if reduced else 50), result
    return dict(**result, stops=metrics)


def verify(path, theme, reduced, pack):
    a, b = [Run(path/theme/app, theme, reduced, pack/theme/app if pack else None)
            for app in ("swiftui", "gpui")]
    result = dict(os=a.os, **compare(a, b, reduced))
    baseline = path.parent/"baseline"/theme/"gpui"
    if not reduced and (baseline/"timeline.json").exists():
        result["previous"] = compare(a, Run(baseline, theme, False, previous=True), False, True)
        for key in ("travel_mae_pt", "face_mae", "backdrop_mae", "title_contrast_mae", "ring_error_ms"):
            assert result[key] < result["previous"][key], (key, result[key])
    return result, (a, b)


def video(path, pairs):
    """Show the original captures at half speed, aligned to each keyboard event."""
    command = ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", "664x720", "-r", "30", "-i", "-", "-an", "-c:v", "libx264", "-crf", "15",
               "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(path.with_suffix(".mp4"))]
    title = ImageFont.load_default(size=23)
    caption = ImageFont.load_default(size=20)
    with subprocess.Popen(command, stdin=subprocess.PIPE) as writer:
        for name, label in (("open", "Standard sheet  /  Open"), ("escape", "Standard sheet  /  Escape"),
                            ("glass", "Regular glass  /  Open"), ("cancel", "Regular glass  /  Escape")):
            for i in range(42):
                board = Image.new("RGB", (664, 720), "#faf9f6")
                pen = ImageDraw.Draw(board)
                pen.text((332, 20), label, anchor="mm", font=title, fill="#202321")
                for row, pair in enumerate(pairs):
                    top = 76 + 322*row
                    for col, run in enumerate(pair):
                        x = 8+328*col
                        if not row:
                            pen.text((x+160, 55), ("SwiftUI", "GPUI")[col], anchor="mm", font=title, fill="#202321")
                        index = run.index(name, i*1000/60-100)
                        image = Image.fromarray(run.pixels[index])
                        board.paste(image.resize((320, 280), Image.Resampling.LANCZOS), (x, top))
                    pen.text((332, top+300), ("Standard motion", "Reduce Motion")[row], anchor="mm",
                             font=caption, fill="#202321")
                if name == "glass" and i == 15:
                    board.save(path.with_suffix(".png"))
                writer.stdin.write(board.tobytes())
        writer.stdin.close()
        assert writer.wait() == 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--pack", type=Path, help="Write lossless atlases from a new capture")
    parser.add_argument("--video", action="store_true", help="Rebuild both half-speed clips with --paired")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--system-reduced", action="store_true")
    mode.add_argument("--paired", action="store_true")
    args = parser.parse_args()
    if args.video and not args.paired:
        parser.error("--video requires --paired")
    output = {}
    for theme in ("light", "dark"):
        if args.paired:
            output[theme] = {}
            pairs = []
            for name in ("standard", "reduced"):
                result, pair = verify(args.root/name, theme, name == "reduced", args.pack/name if args.pack else None)
                output[theme][name] = result
                pairs.append(pair)
            if args.video:
                video(args.root/theme, pairs)
        else:
            output[theme], _ = verify(args.root, theme, args.system_reduced, args.pack)
    (args.root/"results.json").write_text(json.dumps(output, indent=2)+"\n")
    print("Sheet motion checks passed", args.root)

#!/usr/bin/env python3
"""Grade the public switch in real windows and compare presented thumb trajectories."""
import argparse
import json
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from switch_recording import Recording, rim

PHASES = """off switch-rest press short before-center middle right cross-back reversed returned
press-again drag-on on on-press on-middle drag-off off-again outside-press outside outside-release
far-press beyond beyond-release click-down click focused space switch-press disabled disabled-down
disabled-up disabled-space switch-disabled alternate alternate-press alternate-up""".split()
CHANGES = {"on", "off-again", "beyond-release", "click", "space", "switch-press", "alternate-up"}
HELD = """press short before-center middle right cross-back reversed press-again drag-on on-press
on-middle drag-off outside-press outside far-press beyond alternate-press""".split()
PREVIEW_ON = {"middle", "right", "drag-on", "on-press", "on-middle", "beyond"}


def read(path):
    return json.loads(path.read_text())


def linux(root, theme):
    results = {}
    for scale in (1, 2):
        panels = []
        for backend in ("x11", "wayland"):
            folder = root/f"{backend}-{scale}"
            actions = [read(folder/(name+".json")) for name in ("enable", "disable")]
            assert [(r["before"], r["after"]) for r in actions] == [(False, True), (True, False)]
            assert all(r["name"] == "Soundings" and r["role"] == "toggle button" for r in actions)
            frames = []
            for name in ("off", "on", "restored"):
                with Image.open(folder/(name+".png")) as im:
                    a = np.asarray(im.convert("RGB"))
                h, w = a.shape[:2]
                crop = a[h//2-24*scale:h//2+24*scale, w//2-40*scale:w//2+40*scale]
                white = np.flatnonzero(crop[24*scale].min(axis=1) > 235)
                assert len(white) == 32*scale, (folder, name, len(white))
                center = (white[0]+white[-1]+1)/(2*scale)-40
                assert center == (9 if name == "on" else -9), center
                if name == "off":
                    assert (int(crop[24*scale, 58*scale, 0]) > 56) == (theme == "dark")
                frames.append(crop)
            assert np.array_equal(frames[0], frames[2])
            panels.append(np.stack(frames))
            results[folder.name] = actions
        assert np.array_equal(*panels), "Compositor pixels differ"
    return dict(appearance=theme, actions=results)


class Run(Recording):
    def __init__(self, folder, theme):
        super().__init__(folder, theme, PHASES)
        self.stops, self.geometry = {}, {}
        count, last = 0, 0
        held = False
        for name, event in self.events.items():
            count += name in CHANGES
            assert (event["changes"], event["value"]) == (count, count % 2), (folder, event)
            assert last <= event["ms"] < event["end"]
            last = event["end"]
            image = self.stop(name, require_update=name in HELD and not held)
            held = name in HELD
            self.stops[name] = image
            if held:
                center, span = rim(image)
                assert abs(center-(9 if name in PREVIEW_ON else -9)) < 2 and 48 <= span <= 53, (name, center, span)
                self.geometry[name] = dict(center_pt=center, rim_span_pt=span)
            elif name != "click-down":
                white = np.flatnonzero(image[52].min(axis=1) > 235)
                center = float((white[0]+white[-1]+1-160)/4)
                assert abs(center-(9 if count % 2 else -9)) <= 1.25 and 62 <= len(white) <= 66, (name, center, len(white))
                self.geometry[name] = dict(center_pt=center, white_width_pt=len(white)/2)
                ring = abs(image[25, 80].astype(float)-image[0, 0]).max() > 28
                assert ring == (name in ("focused", "space", "switch-press")), (name, ring)
        for phase, value, enabled in (("rest", 0, True), ("press", 1, True), ("disabled", 0, False)):
            nodes = read(folder/f"switch-{phase}-ax.json")
            switches = [n for n in nodes if n["role"] == "AXCheckBox" and n.get("subrole") == "AXToggle"]
            assert len(switches) == 1 and switches[0]["name"] == "Soundings"
            assert switches[0]["enabled"] == enabled and switches[0]["value"] == value

    def release(self, name):
        # The resting white core reappears after the lens collapses.
        event = self.events[name]
        ids = np.flatnonzero((self.times >= event["ms"]) & (self.times <= event["end"]))
        widths = (self.frames[ids, 52].min(axis=2) > 235).sum(axis=1)/2
        assert widths[0] < 10 and abs(widths[-1]-32) <= 1
        elapsed = self.times[ids[np.flatnonzero(widths >= 31)[0]]] - event["ms"]
        assert 120 < elapsed < 300, (name, elapsed)
        return round(float(elapsed), 1)

    def settling(self, name, direction):
        # The next drag sample stays on the same side, extending this hold to 700 ms.
        dt = self.times-self.events[name]["ms"]
        ids = np.flatnonzero((dt >= 0) & (dt <= 700))
        offset = np.array([direction*rim(self.frames[i])[0]-9 for i in ids])
        last = int(np.flatnonzero(abs(offset) > 0.5)[-1])
        assert last+1 < len(ids) and max(offset) > 0.5 and max(offset) <= 2.0
        settled = dt[ids[last+1]]
        assert 300 < settled < 650, (name, settled)
        return dict(settled_ms=round(float(settled), 1), peak_overshoot_pt=float(max(offset)))

    def motion(self, name, direction):
        dt = self.times-self.events[name]["ms"]
        ids = np.flatnonzero((dt >= 0) & (dt <= 350))
        assert len(ids) >= 8
        centers, spans = np.array([rim(self.frames[i]) for i in ids]).T
        assert min(centers) < -7 and max(centers) > 7
        crossing = dt[ids[np.flatnonzero(centers*direction >= 0)[0]]]
        held = self.geometry["press"]["rim_span_pt"]
        assert max(spans) > held and max(spans) < held+4
        return dict(crossing_ms=round(float(crossing), 1), peak_rim_span_pt=float(max(spans)),
                    overshoot_pt=round(float(max(centers*direction)-9), 2))


def travel_error(a, b, name):
    pairs = np.array([[rim(r.at(name, t)) for r in (a, b)] for t in range(0, 351, 10)])
    return abs(pairs[:, 0]-pairs[:, 1]).mean(axis=0)


def drag_repeat(root):
    # Preserve the failed dark drag and its repeat without duplicating the
    # entire session. Each excerpt includes the frames bracketing 0–350 ms.
    results = {}
    for trial in ("first", "repeat"):
        pair = [Recording(root/trial/app, "dark", ["drag-on"]) for app in ("swiftui", "gpui")]
        assert pair[0].os == pair[1].os
        crossings = []
        for run in pair:
            times = run.times-run.events["drag-on"]["ms"]
            assert times[0] <= 0 and times[-1] >= 350 and len(times) >= 10
            centers = np.array([rim(frame)[0] for frame in run.frames])
            assert centers[0] < -7 and centers[-1] > 7
            crossings.append(round(float(times[np.flatnonzero(centers >= 0)[0]]), 1))
        center, span = travel_error(*pair, "drag-on")
        results[trial] = dict(os=pair[0].os, swiftui_crossing_ms=crossings[0], gpui_crossing_ms=crossings[1],
                              center_mae_pt=round(float(center), 3), span_mae_pt=round(float(span), 3),
                              passed=bool(center < 2 and span < 1.5))
    assert not results["first"]["passed"] and results["repeat"]["passed"]
    return results


def compare(root, theme, video):
    a, b = [Run(root/theme/app, theme) for app in ("swiftui", "gpui")]
    assert a.os == b.os
    result = {"phases": len(PHASES), "changes": len(CHANGES), "motion": {}, "stops": {}}
    for app, run in (("swiftui", a), ("gpui", b)):
        result[app] = dict(
            white_return_ms={name: run.release(name) for name in ("returned", "on", "off-again", "beyond-release")},
            settling={name: run.settling(name, sign) for name, sign in (("middle", 1), ("cross-back", -1))})
    for name in PHASES:
        diff = abs(a.stops[name].astype(float)-b.stops[name])
        assert diff[:, :6].mean() < 1
        result["stops"][name] = dict(swiftui=a.geometry.get(name), gpui=b.geometry.get(name),
                                    crop_mae=round(float(diff[16:88, 10:150].mean()), 3))
    for name, direction in (("middle", 1), ("cross-back", -1), ("drag-on", 1), ("drag-off", -1)):
        native, current = [r.motion(name, direction) for r in (a, b)]
        center, span = travel_error(a, b, name)
        assert center < 2 and span < 1.5, (name, center, span)
        result["motion"][name] = dict(swiftui=native, gpui=current,
                                     center_mae_pt=round(float(center), 3), span_mae_pt=round(float(span), 3))
    for key, phases in [("held", HELD), ("rest", ["off", "on", "off-again", "alternate", "alternate-up"])]:
        error = np.mean([result["stops"][name]["crop_mae"] for name in phases])
        assert error < (12 if key == "held" else 4), (key, error)
        result[key+"_mae"] = round(float(error), 3)
    if video:
        movie(root/theme, a, b)
    return result


def movie(path, a, b):
    # Align each command, then replay actual presentations at half speed.
    font = ImageFont.load_default(size=25)
    caption = ImageFont.load_default(size=21)
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "664x312",
           "-r", "30", "-i", "-", "-c:v", "libx264", "-crf", "14", "-pix_fmt", "yuv420p",
           "-movflags", "+faststart", str(path.with_suffix(".mp4"))]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as writer:
        for phase, label in (("off", "Off"), ("press", "Press and hold"), ("middle", "Drag to the midpoint"),
                             ("right", "Hold"), ("cross-back", "Reverse"), ("reversed", "Hold"),
                             ("returned", "Release on the left"), ("press-again", "Press again"),
                             ("drag-on", "Drag right"), ("on", "Release on the right")):
            for t in np.arange(0, 360, 1000/60):
                sheet = Image.new("RGB", (664, 312), "#faf9f6")
                pen = ImageDraw.Draw(sheet)
                for i, (app, rec) in enumerate((("SwiftUI", a), ("GPUI", b))):
                    x = 8+328*i
                    pen.text((x+160, 23), app, font=font, anchor="mm", fill="#202321")
                    sheet.paste(Image.fromarray(rec.at(phase, t)).resize((320, 208), Image.Resampling.LANCZOS), (x, 72))
                pen.text((332, 53), label, font=caption, anchor="mm", fill="#202321")
                if phase == "middle" and 145 < t < 160:
                    sheet.save(path.with_suffix(".png"))
                writer.stdin.write(sheet.tobytes())
        writer.stdin.close()
        assert writer.wait() == 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--video", action="store_true")
    parser.add_argument("--linux", choices=("light", "dark"))
    parser.add_argument("--drag-repeat", action="store_true")
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    if args.drag_repeat:
        results = drag_repeat(args.root)
    elif args.linux:
        results = linux(args.root, args.linux)
    else:
        results = {theme: compare(args.root, theme, args.video) for theme in ("light", "dark")}
    if args.check_recorded:
        assert results == read(args.root/"results.json")
    else:
        (args.root/"results.json").write_text(json.dumps(results, indent=2)+"\n")
    print("Switch checks passed", args.root)

#!/usr/bin/env python3
"""Recheck foreground windows, visible content and AT-SPI in the Writing Desk replay."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence/interaction/studio"
STEPS = [line.split(":") for line in (ROOT / "ports/studio.steps").read_text().splitlines()]
DESK, TOOLS, REVIEW, CLEAR = "Writing Desk", "Desk Tools", "Review drafts", "Clear reviews"
SIZES = {DESK: (540, 340), TOOLS: (360, 222), REVIEW: (420, 260), CLEAR: (420, 260)}
TITLE = {"cut": "", "first": "", "second": "Lake", "replace": "Lake", "undo": "Lake"}
STRENGTH = dict(panel=.5, raised=.5, maximum=1, minimum=0, tuned=1, shown=1)


def read(path):
    return json.loads(path.read_text())


def observations(folder, host, scale):
    if host == "mac":
        settings = read(folder / "conditions.json")
        rows = []
        for line in (folder / "windows.tsv").read_text().splitlines():
            step, title, count, window = line.split("\t")
            conditions = settings[step + ".png"]
            assert conditions["applicationActive"] and conditions["keyWindow"], step
            assert conditions["scale"] == scale, step
            rows.append(dict(state=step, title=title, windows=int(count), window=window))
        return rows
    data = read(folder / "observations.json")
    if host == "windows":
        for row in data["states"]:
            assert row["dpi"] == scale * 96, row
            assert tuple(row["size"]) == SIZES.get(row["title"], (480, 300)), row
        return data["states"]
    return data


def check_tree(row):
    step, title, controls = row["state"], row["title"], row["controls"]
    focused = [c for c in controls if c["focused"]]
    assert len(focused) == 1, (step, focused)
    control = focused[0]
    buttons = [c["name"] for c in controls if c["role"] == "button" and c["enabled"]]
    assert [b for b in buttons if b in ("Show Tools", "Hide Tools")] == [
        "Hide Tools" if title == TOOLS else "Show Tools"], (step, buttons)
    if title == DESK:
        expected = ("button", "New Draft")
    elif title == TOOLS:
        expected = ("slider", "Glass strength")
        assert control["value"] == STRENGTH[step], (step, control)
    elif title in (REVIEW, CLEAR):
        expected = ("alert" if title == REVIEW else "dialog", title)
        assert buttons.count("Cancel") == 1
        assert buttons.count("Review" if title == REVIEW else "Clear") == (2 if title == REVIEW else 1)
    else:
        expected = ("entry", "Title")
        assert control["value"] == TITLE.get(step, "North"), (step, control)
        if step in ("select", "replace", "undo", "restore"):
            assert control["selection"] == [0, len(control["value"])], (step, control)
    assert (control["role"], control["name"]) == expected, (step, control)


def replay(folder, host, scale):
    print(host, scale, flush=True)
    rows = observations(folder, host, scale)
    assert [(r["state"], r["title"], r["windows"]) for r in rows] == [
        (s, t, int(n)) for s, t, n, _ in STEPS], folder
    ids = {r["state"]: r["window"] for r in rows}
    groups = [[r["state"] for r in rows if r["title"] == t] for t in (DESK, "Draft 1")]
    groups.extend(group.split() for group in (
        "second replace paste undo redo save back", "reopen clean",
        "panel raised maximum minimum tuned", "review once", "destructive blocked"))
    for group in groups:
        assert len({ids[s] for s in group}) == 1, (folder, group)
    for s in ("second", "reopen"):
        assert len({ids["start"], ids["draft"], ids[s]}) == 3
    # HWNDs may be recycled after destruction. Counts above must still drop.
    if host != "windows":
        for a, b in (("second", "reopen"), ("panel", "shown"), ("review", "prompt")):
            assert ids[a] != ids[b], (a, b)

    assisted, previews, counters, fills = {}, {}, {}, {}
    for row in rows:
        step, title = row["state"], row["title"]
        if host not in ("mac", "windows"):
            check_tree(row)
            if grant := row["assisted"]:
                assert grant["requested"] == title and grant["previous"] != title, row
                assisted[step] = grant
        width, height = SIZES.get(title, (480, 300))
        with Image.open(folder / (step + ".png")) as image:
            frame = np.asarray(image.convert("RGB"), dtype=np.int16)
        top = (32 if host == "mac" else 0) * scale
        frame = frame[top:]
        assert frame.shape == (height * scale, width * scale, 3), (step, frame.shape)

        def region(left, y, right, end):
            return frame[y*scale:end*scale, left*scale:right*scale]

        def pixel(x, y, rgb):
            actual = frame[y*scale, x*scale]
            assert np.max(abs(actual - list(bytes.fromhex(rgb)))) <= 2, (step, actual, rgb)

        if title == DESK:
            pixel(12, 18, "214b57")
            for x in (140, 390):
                pixel(x, 140, "dce3e5" if step in ("start", "again") else "d0e7e3")
            if step in ("dismissed", "cancel", "confirm", "escape"):
                counters[step] = region(22, 270, 222, 298).copy()
        elif title == TOOLS:
            pixel(12, 18, "484869")
            line = region(30, 130, 330, 131)
            fill = int((line[:, :, 2] - line[:, :, 0] > 90).sum())
            fills[step] = round(fill / scale**2, 1)
            assert abs(fills[step] - max(0, 282 * STRENGTH[step] - 10)) < 5, (step, fills)
        elif title in (REVIEW, CLEAR):
            pixel(10, 10, "898f96")
            red, _, blue = region(88, 128, 332, 194).transpose(2, 0, 1)
            primary = ((blue - red > 90) & (blue > 150)).sum() / scale**2
            destructive = ((red - blue > 50) & (red > 165)).sum() / scale**2
            if title == REVIEW:
                assert primary > 1500 and destructive < 150, step
            else:
                assert destructive > 1500 and primary < 150, step
        else:
            pixel(12, 18, "9a502c" if step in ("cut", "paste", "redo", "first") else "256358")
            previews[step] = region(31, 167, 234, 202).copy()

    # Compare the rendered preview, outside the blinking caret and selection.
    def diff(a, b):
        return int((np.max(abs(a-b), axis=2) > 18).sum()) / scale**2

    anchors = {"North": previews["draft"], "Lake": previews["second"], "": previews["cut"]}
    for step, preview in previews.items():
        for value, anchor in anchors.items():
            delta = diff(preview, anchor)
            assert delta == 0 if value == TITLE.get(step, "North") else delta > 60, (step, value, delta)
    # Proportional digits can shift everything after the first counter.
    for before, after, accepted in (("dismissed", "cancel", False), ("cancel", "confirm", True),
                                    ("confirm", "escape", False)):
        a, b = counters[before], counters[after]
        change = diff(a[:, :86*scale], b[:, :86*scale])
        if accepted:
            assert change > 12, after
        else:
            assert change == 0 and diff(a[:, 110*scale:], b[:, 110*scale:]) > 12, after

    if host == "urgent":
        assert set(assisted) == {"first", "back", "close", "remaining"}, assisted
    else:
        assert not assisted, assisted
    return dict(frames=len(rows), scale=scale, titlePreviews=len(previews),
                maximumWindows=max(r["windows"] for r in rows), strengthFillPt=fills,
                focusGrants=assisted, accessibilityTrees=len(rows) if "controls" in rows[0] else 0)


def verify(folder, platform):
    if platform == "linux":
        return {f"{host}/{scale}": replay(folder / host / str(scale), host, scale)
                for host in ("x11", "wayland", "urgent") for scale in (1, 2)}
    scale = read(folder / "conditions.json")["start.png"]["scale"] if platform == "mac" else 1
    return replay(folder, platform, scale)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--desktop", type=Path)
    mode.add_argument("--linux", type=Path)
    mode.add_argument("--write", action="store_true")
    args = parser.parse_args()
    if args.desktop:
        verify(args.desktop, "mac" if (args.desktop / "conditions.json").exists() else "windows")
    elif args.linux:
        verify(args.linux, "linux")
    else:
        for name in ("linux", "mac", "windows"):
            folder = EVIDENCE / name
            results = verify(folder, name)
            if args.write:
                (folder / "results.json").write_text(json.dumps(results, indent=2) + "\n")
            else:
                assert read(folder / "results.json") == results, name

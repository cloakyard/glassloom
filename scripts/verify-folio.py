#!/usr/bin/env python3
"""Regrade Folio against independent disk snapshots, client pixels and Linux AT-SPI."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence/interaction/folio"
STEPS = [line.split(":") for line in (ROOT / "ports/folio.steps").read_text().splitlines()]
INBOX = {"Inbox/River.txt": b"Follow the water north.", "Inbox/Ridge.md": b"Watch for the stone marker.",
         "Inbox/Map.csv": b"x,y\n1,2"}
PLAN = b"Route, timing and supplies"
SELECT = "import mixed text invalid choose river ridge".split()
PICKER = SELECT + "export again repeat move relocate clip".split()
EDIT = ["edit", "mark", "forget"]
RENAME = ["rename", "retry", "typed"]
CANCEL = ["cancel", "escape", "stay", "abort"]


def read(path):
    return json.loads(path.read_text())


def disk_snapshots(path):
    observed = {}
    for line in (path / "disk.tsv").read_text().splitlines():
        step, key, data = line.split("\t")
        current = observed.setdefault(step, {})
        assert key not in current, (step, key)
        current[key] = bytes.fromhex(data)
    assert list(observed) == [step for step, *_ in STEPS]
    expected = dict(INBOX)
    changes = {}
    for step, files in observed.items():
        if step == "saved":
            expected["Shelf/Plan.txt"] = PLAN
        elif step == "renamed":
            expected["Shelf/2.txt"] = expected.pop("Shelf/Plan.txt")
        elif step == "archived":
            expected["Archive/2.txt"] = expected.pop("Shelf/2.txt")
        elif step == "clipped":
            expected["Shelf/Clipping.txt"] = INBOX["Inbox/Ridge.md"]
        assert files == expected, (step, files, expected)
        if step in ("saved", "renamed", "archived", "clipped"):
            changes[step] = sorted(k for k in files if k not in INBOX)
    return changes


def check_controls(row):
    step, controls = row["state"], row["controls"]
    assert not row["assisted"]
    focused = [c for c in controls if c["focused"]]
    assert len(focused) == 1 and focused[0]["enabled"], (step, focused)
    focus = focused[0]
    expected = "Notes"
    if step in PICKER:
        expected = "Cancel"
    if step in RENAME:
        expected = "File name"
        assert focus["role"] == "entry"
        assert focus["value"] == ("2" if step == "typed" else "Plan"), focus
        if step != "typed":
            assert focus["selection"] == [0, 4]
    if step in ("escape", "renamed"):
        expected = "Rename"
    if step == "reader":
        expected = "Close"
    if step in EDIT:
        expected = "Done"
    assert focus["name"] == expected, (step, focus)
    names = [c["name"] for c in controls if c["enabled"]]
    toggles = [c["name"] for c in controls if c.get("checked")]
    assert toggles == {"text": ["River.txt"], "invalid": ["River.txt", "Map.csv"],
                       "river": ["River.txt"], "ridge": ["River.txt", "Ridge.md"],
                       "mark": ["River.txt"]}.get(step, []), (step, toggles)
    if step in SELECT:
        assert ("Import files" in names) == bool(toggles), step
    if step in EDIT:
        assert ("Forget selected" in names) == (step == "mark"), step
    if step in ("recent", "copy"):
        assert ("Paste" in names) == (step == "copy")
    if step in ("saved", "archived", "imported"):
        assert ("Move" in names) == (step == "saved")
        assert ("Rename" in names) == (step != "imported")
    if step in ("imported", "done", "restore"):
        assert ("River.txt" in names) == (step == "imported")
        assert "Ridge.md" in names and "2.txt" in names
        assert ("Clipping.txt" in names) == (step == "restore")


def rows_for(folder, host):
    if host == "mac":
        rows = []
        conditions = read(folder / "conditions.json")
        for line in (folder / "windows.tsv").read_text().splitlines():
            step, title, count, wid = line.split("\t")
            state = conditions[step + ".png"]
            assert state["keyWindow"] and state["applicationActive"] and state["scale"] == 1
            rows.append(dict(state=step, title=title, windows=int(count), window=wid))
        return rows
    info = read(folder / "observations.json")
    return info["states"] if host == "windows" else info


def replay(folder, host, scale):
    print(host, scale, flush=True)
    rows = rows_for(folder, host)
    assert [(r["state"], r["title"], r["windows"]) for r in rows] == [
        (s, t, int(n)) for s, t, n, _ in STEPS]
    windows = {r["window"] for r in rows if r["title"] == "Folio"}
    assert len(windows) == 1
    changes = disk_snapshots(folder)
    images = {}
    for row in rows:
        step = row["state"]
        reader = step == "reader"
        assert (row["window"] not in windows) == reader
        if host in ("x11", "wayland"):
            check_controls(row)
        size = (480, 300) if reader else (696, 430)
        if host == "windows":
            assert row["dpi"] == 96 and tuple(row["size"]) == size
        with Image.open(folder / (step + ".png")) as image:
            frame = np.asarray(image.convert("RGB"))[32 if host == "mac" else 0:]
        images[step] = frame
        assert frame.shape == (size[1]*scale, size[0]*scale, 3), (step, frame.shape)

        def pixel(x, y, color):
            rgb = frame[y*scale, x*scale].astype(int)
            assert max(abs(rgb - list(bytes.fromhex(color)))) <= 2, (step, rgb, color)

        pixel(14, 14, "214b57")
        if reader:
            body = frame[72*scale:132*scale, 16*scale:440*scale]
            assert (body[:, :, 0] < 120).sum() > 80 * scale**2
            continue
        status = "256358"
        if step in CANCEL + ["start"]:
            status = "526371"
        elif step in PICKER + RENAME + ["edit", "mark", "done"]:
            status = "434f78"
        elif step in ("conflict", "rejected"):
            status = "994729"
        pixel(12, 395, status)
        draft = step in "start plan export cancel again paste clip notes".split()
        pixel(270, 135, "e8dfca" if draft else "d0e7e3")

    def delta(a, b, x, y, right, bottom):
        def crop(name):
            return images[name][y*scale:bottom*scale, x*scale:right*scale].astype(int)
        return round(float((abs(crop(a)-crop(b)).max(2) > 32).sum()) / scale**2, 1)

    # Ignore the caret. Compare the permanent preview, action labels and list
    # independently of the filesystem and of the status banner.
    title = (243, 135, 562, 186)
    text = (243, 192, 595, 222)
    for a, b in [("start", "notes"), ("plan", "saved"), ("saved", "conflict"),
                 ("saved", "escape"), ("renamed", "stay"), ("stay", "archived"),
                 ("returned", "rejected"), ("clipped", "restore")]:
        assert delta(a, b, *title) == 0, (a, b)
    for step in ("paste", "clipped", "restore"):
        assert delta("recent", step, *text) == 0, step
    measurements = dict(
        template=delta("start", "plan", *title),
        rename=delta("saved", "renamed", *title),
        move=delta("stay", "archived", 554, 256, 670, 295),
        multiSelect=delta("river", "ridge", 397, 151, 505, 208),
        selectedRow=delta("edit", "mark", 10, 116, 174, 157),
        forget=delta("mark", "forget", 10, 205, 154, 245),
        pasteEnabled=delta("recent", "copy", 356, 312, 435, 367),
        pastedTitle=delta("recent", "paste", *title),
    )
    assert min(measurements.values()) > 20, measurements
    return dict(frames=len(rows), scale=scale, fileChanges=changes, cancellations=CANCEL,
                rejected=["conflict", "rejected"], changedAreaPt2=measurements,
                accessibilityTrees=len(rows) if "controls" in rows[0] else 0)


def verify(folder, platform):
    if platform == "linux":
        return {f"{host}/{scale}": replay(folder / host / str(scale), host, scale)
                for host in ("x11", "wayland") for scale in (1, 2)}
    return replay(folder, platform, 1)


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
        for name in ("linux", "windows", "mac"):
            folder = EVIDENCE / name
            result = verify(folder, name)
            summary = folder / "results.json"
            if args.write:
                summary.write_text(json.dumps(result, indent=2) + "\n")
            else:
                assert read(summary) == result, name

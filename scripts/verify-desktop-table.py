#!/usr/bin/env python3
"""Compare a hidden GPUI Metal table with native row geometry, groups and column order."""
import argparse
import json
from pathlib import Path
import runpy
import subprocess
import sys

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "evidence/interaction/table"
ARCHIVE = ROOT / "evidence/verification/table-reflow/mac"
CHECKS = runpy.run_path(str(ROOT / "scripts/verify-table.py"))
THEMES = ("light", "dark")
SCENARIOS = ("core", "columns", "groups", "single", "pair", "reversed",
             "reject", "reject-edge", "escape", "change", "replaced")
COLUMNS = ["title", "genre", "tracks"]
START = [2, 3, 1, *range(4, 14)]
GENRES = ("- Folder Ambient Jazz Acoustic Ambient Folk Acoustic Jazz Electronic "
          "Folk Ambient Electronic Jazz Jazz Ambient").split()
TRACKS = "- 18 12 8 15 4 11 7 10 14 3 9 6 5 11 7".split()


def capture(out):
    import fcntl

    out.mkdir(parents=True)
    native = ROOT / "reference/interaction"
    inspector = runpy.run_path(str(ROOT / "scripts/inspect-macos.py"))
    cache = inspector["CACHE"]
    cache.mkdir(exist_ok=True)
    with (cache / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        example = "crates/glassloom/examples/table_replay.rs"
        _, files = inspector["sources"]({
            example: native / "TableReplay.rs",
            "crates/glassloom/examples/table/scene.rs": ROOT / "crates/glassloom/examples/table/scene.rs",
        })
        files["crates/glassloom/src/button_access.m"] += b"\n" + (native / "EdgeAppearance.m").read_bytes()
        files["crates/glassloom/src/outline_access.m"] += b"\n" + (native / "TablePeers.m").read_bytes()
        for source in ("reference/interaction/table.steps", "ports/table_columns.steps"):
            files["crates/glassloom/examples/" + Path(source).name] = (ROOT / source).read_bytes()
        inspector["prepare"](files, sys.stderr)
        command = ["cargo", "build", "--locked", "--quiet", "-p", "glassloom", "--example",
                   "table_replay", "--message-format=json-render-diagnostics"]
        messages = subprocess.check_output(command, text=True, cwd=cache / "workspace").splitlines()
        binary, = [m["executable"] for m in map(json.loads, messages)
                   if m.get("executable") and m["target"]["name"] == "table_replay"]
        (out / "host.txt").write_bytes(subprocess.check_output(["sw_vers"])
                                       + subprocess.check_output(["xcodebuild", "-version"]))
        for theme in THEMES:
            folder = out / theme
            folder.mkdir()
            for scenario in SCENARIOS:
                data = subprocess.check_output([binary, theme, scenario], cwd=folder, timeout=90)
                (folder / f"{scenario}.json").write_bytes(data)


def load(path):
    return json.loads(path.read_text())


def check_peer(frame, *, original=False):
    # Compare the host state with the real NSAccessibility peer after paint.
    ax, model = frame["ax"], frame["state"]
    assert ax["role"] == "AXOutline" and ax["label"] == "Releases"
    selected = model["members"]
    ids = model["ids"]
    assert ax["selected"] == [i for i, row in enumerate(ids) if row in selected]
    visible = {i for i, _, _ in ax["visible"]}
    focus = CHECKS["cursor_id"](model["selection"], ids, original=original) if model["focused"] else None
    names = CHECKS["NAMES"]
    for i, (row, item) in enumerate(zip(ids, ax["rows"], strict=True)):
        assert item == [names[row], i, row in selected, row == focus and i in visible,
                        row == 1 and 14 in ids, int(row in (14, 15))], (frame["step"], item)
    for i, height, cells in ax["visible"]:
        assert 0 < height <= 24.001
        row = ids[i]
        values = {"title": names[row], "genre": GENRES[row], "tracks": TRACKS[row]}
        assert cells == [values[key] for key in model["columns"]], (frame["step"], row, cells)
    for i, (column, width, peer) in enumerate(zip(model["columns"], model["widths"],
                                                  ax["columns"], strict=True)):
        title = column.title()
        if model["sort"] and model["sort"][0] == column:
            title += ", descending" if model["sort"][1] else ", ascending"
        if peer[2]:
            title += f", column {i+1} of 3, {width:g} points wide"
        assert peer == [title, i, peer[2], width], (frame["step"], peer)


def check_core(folder, frames):
    reference = load(BASE / "mac" / folder.name / "swiftui/states.json")
    assert len(frames) == 24
    for frame, native in zip(frames, reference, strict=True):
        step, model = frame["step"], frame["state"]
        assert step == native["state"] and native["active"]
        assert model["focused"] == (step != "initial")
        assert model["sort"] == [native["column"], native["descending"]]
        assert model["selection"] == native["selection"]
        assert model["members"] == ([native["selection"]] if native["selection"] else [])
        assert model["ids"] == CHECKS["order"](step) and len(model["ids"]) == native["rows"]
        assert (10 + np.cumsum(model["widths"])).tolist() == native["columns"]
        shown, _ = CHECKS["pixels"](folder, "core-" + step, native, 2, folder.name == "dark",
                                     model["members"], rows=model["ids"])
        assert shown == [model["ids"][i] for i, _, _ in frame["ax"]["visible"]], step


def check_columns(folder, frames):
    data = load(BASE / "columns.json")
    keys = [line.split(":")[0] for line in (ROOT / data["inputs"]).read_text().splitlines()]
    assert [r["step"] for r in frames] == keys[:21]
    start, end = data["reference"][folder.name]
    assert end["widths"] == [start["widths"][i] for i in end["slots"]]
    before = frames[0]["state"]["widths"]
    focus = {"header": 2, "middle": 1, "tracks": 2, "first": 0, "limit": 0, "numeric": 0}
    for i, frame in enumerate(frames):
        step, model, ax = frame["step"], frame["state"], frame["ax"]
        # AppKit supplies the permutation. The example uses wider columns.
        order = (start["slots"] if i < 5 else end["slots"] if i < 7
                 else [1, 0, 2] if i < 9 else [2, 1, 0])
        assert model["columns"] == [COLUMNS[j] for j in order]
        widths = [before[j] for j in order]
        if step == "wider":
            widths = data["desktop"][f"mac/{folder.name}"]["resize"]
        assert model["widths"] == widths
        assert model["focused"] == (step not in focus and i > 0)
        focused = [j for _, j, on, _ in ax["columns"] if on]
        assert focused == ([focus[step]] if step in focus else [])
        if step != "preview":
            with Image.open(folder / f"columns-{step}.png") as image:
                strip = np.asarray(image.convert("RGB"), dtype=int)[151:158, :, 0]
            for edge in 10 + np.cumsum(widths):
                x = round(edge * 2)
                assert (np.abs(strip[:, x-2:x]-strip[:, 300:301]) >= 12).all(), (step, x)


def measure_drop(frame):
    selected = set(frame["ax"]["selected"])
    rows = {i: height for i, height, _ in frame["ax"]["visible"] if i in selected}
    assert rows.keys() == selected and rows
    return min(rows.values())


def check_moves(folder, mode, frames):
    rows = {r["step"]: r for r in frames}
    expected = {
        "groups": "group-first group-pair group-drag group-up group-down group-top hold group-append",
        "reject-edge": "select range hold refused",
        "single": "select drop",
        "escape": "select range preview cancel",
        "change": "select range preview new late",
        "replaced": "select range preview replace late",
    }.get(mode, "select range drop")
    assert [r["step"] for r in frames] == expected.split(), mode
    for step in ("hold", "preview"):
        if step not in rows:
            continue
        # Confirm an actual insertion line before asserting cancellation.
        with Image.open(folder / f"{mode}-{step}.png") as image:
            stripe = np.asarray(image.convert("RGB"), dtype=int)[:, 30:1040]
        ink = np.abs(stripe - [0, 122, 255]).max(axis=2) <= 3
        start = 634 if step == "hold" else 480
        assert np.flatnonzero(ink.all(axis=1)).tolist() == list(range(start, start + 4))
    if mode == "groups":
        native = load(BASE / "groups.json")["table"]["swiftui"]
        assert len(native) == 6
        for r in native:
            frame = rows[r["state"]]
            model = frame["state"]
            assert model["ids"] == r["ids"] and model["members"] == r["members"]
            assert [model["ids"][i] for i in frame["ax"]["selected"]] == r["selected"]
            assert abs(measure_drop(frame)-24) < .001
        assert [r["state"]["moved"] for r in frames] == [0, 0, 1, 2, 3, 3, 3, 4]
    else:
        final = frames[-1]
        accepted = mode in {"single", "pair", "reversed"}
        assert final["state"]["moved"] == int(accepted)
        members = [2] if mode in ("single", "change") else [2, 3]
        assert final["state"]["members"] == members
        ids = START.copy()
        if accepted:
            ids = ids[len(members):]
            ids[10-len(members):10-len(members)] = members
            # The first readback after mouse-up must already show all 24 pt
            # of the dropped selection, even when its cursor is the first row.
            assert abs(measure_drop(final)-24) < .001
        assert final["state"]["ids"] == ids
        assert final["state"]["focused"]
    if mode in ("groups", "reject-edge"):
        assert not ({i for i, *_ in rows["hold"]["ax"]["visible"]} & {0, 1})
        if mode == "reject-edge":
            assert rows["range"]["ax"] == rows["refused"]["ax"]
    if mode in ("change", "replaced"):
        assert frames[-2]["state"] == frames[-1]["state"]
        assert frames[-2]["ax"] == frames[-1]["ax"]
    if mode == "escape":
        assert rows["range"]["ax"] == rows["cancel"]["ax"]
    # The first painted row, highlights and custom markers must agree
    # with AppKit and the host after the release.
    step = frames[-1]["step"]
    first = 18 if mode == "groups" else 100 if mode in ("single", "pair", "reversed") else 109
    model = frames[-1]["state"]
    ref = {"columns": [252, 424, 533], "pitch": 24, "firstCenter": first}
    CHECKS["pixels"](folder, f"{mode}-{step}", ref, 2, folder.name == "dark",
                     model["members"], rows=model["ids"])


def verify(out):
    report = {}
    # The checked-in Metal replay predates the visible ancestor cursor.
    original = out.resolve() == ARCHIVE
    for theme in THEMES:
        folder = out / theme
        states = {}
        for mode in SCENARIOS:
            data = load(folder / f"{mode}.json")
            settings = data["settings"]
            assert settings["scale"] == 2 and settings["appearance"].lower() == theme
            assert not settings["increaseContrast"] and not settings["reducedTransparency"]
            frames = data["states"]
            for frame in frames:
                check_peer(frame, original=original)
            if mode == "core":
                check_core(folder, frames)
            elif mode == "columns":
                check_columns(folder, frames)
            else:
                check_moves(folder, mode, frames)
            states[mode] = len(frames)
        def heights(path):
            return {mode: round(measure_drop(load(path / f"{mode}.json")["states"][-1]), 3)
                    for mode in ("single", "pair", "reversed")}

        report[theme] = {"states": states, "peerChecks": sum(states.values()),
                         "beforeHeightPt": heights(ARCHIVE / "before" / theme),
                         "dropHeightPt": heights(folder)}
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, help="Record a fresh directory on a 2x Mac")
    parser.add_argument("--recorded", type=Path, default=ARCHIVE)
    args = parser.parse_args()
    if args.capture:
        capture(args.capture)
    print(json.dumps(verify(args.capture or args.recorded), indent=2))

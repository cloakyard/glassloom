#!/usr/bin/env python3
"""Check the first GPUI draw, late portal delivery and theme changes under open menus."""
import argparse
from hashlib import sha256
from itertools import groupby, product
import json
from pathlib import Path

from PIL import Image

MENU = Path(__file__).resolve().parents[1]/"evidence/interaction/menu"
DESKTOPS = ("x11-1", "x11-2", "wayland-1", "wayland-2")
CASES = ("light", "dark", "late", "absent")
SURFACES = ("live", "opaque")


def read(path):
    return json.loads(path.read_text())


def stages(case):
    initial = "dark" if case == "dark" else "light"
    yield "initial", initial
    if case == "absent":
        return
    theme = "dark" if case == "late" else initial
    if case == "late":
        yield "recovered", theme
    yield "opened", theme
    yield "changed", "light" if theme == "dark" else "dark"
    yield "restored", theme
    yield "selected", theme


def digest(path, scale):
    with Image.open(path) as frame:
        assert frame.size == (640*scale, 340*scale), (path, frame.size)
        return sha256(frame.convert("RGB").tobytes()).hexdigest()


def collect(folder, case, desktop):
    scale = int(desktop[-1])
    log = (folder/"window.log").read_text().splitlines()
    def values(prefix):
        return [line.removeprefix(prefix) for line in log if line.startswith(prefix)]

    appearances = values("menu appearance ")
    states = values("menu state ")
    assert len(appearances) == len(states), folder
    assert "llvmpipe" in (folder/"vulkan.txt").read_text(), folder
    row = dict(mapped=digest(folder/"mapped.png", scale), steps={})
    previous = 0
    for stage, _ in stages(case):
        trace = (folder/f"{stage}.trace").read_text().splitlines()
        end = len(trace)
        assert previous <= end and trace == appearances[:end], (folder, stage, "truncated trace")
        step = dict(renders=trace[previous:], states=states[previous:end])
        if stage != "selected":
            step["rgb"] = digest(folder/f"{stage}.png", scale)
        row["steps"][stage] = step
        previous = end
    assert end == len(appearances), (folder, "unaccounted render")
    if case != "absent":
        tree = read(folder/"tree.json")["grandchild"]
        row["menus"] = tree["menus"]
        row["focused"] = [k for k, item in tree["items"].items() if item["focused"]]
    return row


def grade(row, surface, case, desktop):
    # The pointer device is detached at each checkpoint. Both backends must
    # match the same cursor-free, full-window RGB snapshots at this scale.
    atlas = "linux" if surface == "opaque" else "translucent"
    def reference(theme, opened):
        baseline = MENU/"finish"/atlas/theme/f"x11-{desktop[-1]}.json"
        return read(baseline)["hashes"][5 if opened else 0]  # grandchild or rest

    assert list(row["steps"]) == [name for name, _ in stages(case)], "missing checkpoint"
    if case != "absent":
        assert row["menus"] == ["Layers", "Style", "Weight"] and row["focused"] == ["Fine"], "focus"
    history, expected = [], []
    for stage, theme in stages(case):
        step = row["steps"][stage]
        history.extend(step["renders"])
        if not expected or expected[-1] != theme:
            expected.append(theme)
        # Check every draw, even when the first non-black capture already looks right.
        assert [key for key, _ in groupby(history)] == expected, (stage, "appearance sequence", history)
        selected = stage == "selected"
        assert len(step["states"]) == len(step["renders"])
        assert all(s == ("Fine / 1" if selected else "None / 0") for s in step["states"]), (stage, "command")
        if selected:
            assert step["states"], "missing command"
            continue
        if stage == "initial":
            assert row["mapped"] == step["rgb"], "first visible sample"
        opened = stage in ("opened", "changed", "restored")
        assert step["rgb"] == reference(theme, opened), (stage, "window pixels", theme)


def verify(source, recorded=False):
    results = read(source/"results.json") if recorded else {}
    for surface, case, desktop in product(SURFACES, CASES, DESKTOPS):
        name = f"{surface}/{case}/{desktop}"
        if not recorded:
            results[name] = collect(source/name, case, desktop)
        try:
            grade(results[name], surface, case, desktop)
        except AssertionError as error:
            raise AssertionError((name, *error.args)) from error
    assert len(results) == len(SURFACES)*len(CASES)*len(DESKTOPS)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    results = verify(args.source, args.check_recorded)
    if not args.check_recorded:
        output = args.output or args.source
        output.mkdir(parents=True, exist_ok=True)
        (output/"results.json").write_text(json.dumps(results, indent=2) + "\n")
    print("Verified", len(results), "Linux launches, including late and unavailable settings")

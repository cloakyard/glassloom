#!/usr/bin/env python3
"""Compare Search and recovery actions with SwiftUI and inspect live AppKit peers."""
import argparse
import json
from pathlib import Path
import runpy
import subprocess
import sys

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "evidence/verification/search-comparison"
ARCHIVE = BASE / "mac"
THEMES = ("light", "dark")
SCENARIOS = ("plain", "water")
EMPTY = ROOT / "evidence/verification/unavailable/swiftui.json"


def capture(out):
    import fcntl

    out.mkdir(parents=True)
    native = ROOT / "reference/interaction"
    inspector = runpy.run_path(str(ROOT / "scripts/inspect-macos.py"))
    cache = inspector["CACHE"]
    cache.mkdir(exist_ok=True)
    with (cache / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        example = "crates/glassloom/examples/search_replay.rs"
        _, files = inspector["sources"]({
            example: native / "SearchReplay.rs",
            "crates/glassloom/examples/search/study.rs": ROOT / "crates/glassloom/examples/search/study.rs",
            "crates/glassloom/examples/search/scene.rs": ROOT / "crates/glassloom/examples/search/scene.rs",
        })
        files["crates/glassloom/src/button_access.m"] += b"\n" + (native / "EdgeAppearance.m").read_bytes()
        files["crates/glassloom/src/button_access.m"] += b"\n" + (native / "SearchPeers.m").read_bytes()
        files["crates/glassloom/examples/search.steps"] = (native / "search.steps").read_bytes()
        inspector["prepare"](files, sys.stderr)
        command = ["cargo", "build", "--locked", "--quiet", "-p", "glassloom", "--example",
                   "search_replay", "--message-format=json-render-diagnostics"]
        messages = subprocess.check_output(command, text=True, cwd=cache / "workspace").splitlines()
        binary, = [m["executable"] for m in map(json.loads, messages)
                   if m.get("executable") and m["target"]["name"] == "search_replay"]
        (out / "host.txt").write_bytes(subprocess.check_output(["sw_vers"])
                                       + subprocess.check_output(["xcodebuild", "-version"]))
        for theme in THEMES:
            folder = out / theme
            folder.mkdir()

            def record(name, *args):
                data = subprocess.check_output([binary, theme, name, *args], cwd=folder, timeout=90)
                (folder / f"{name}.json").write_bytes(data)

            for scenario in SCENARIOS:
                record(scenario)
            for item in json.loads(EMPTY.read_text())["states"]:
                if item["dark"] != (theme == "dark"):
                    continue
                name = f"{item['lang']}-{item['width']}"
                text = json.dumps(item["text"])
                record(f"empty-{name}", text)
                if item["width"] == 320:
                    for kind in ("large", "key"):
                        record(f"empty-{kind}-{name}", text)


def read(path):
    return json.loads(path.read_text())


def picture(path, settings, dark, size):
    assert settings["device"] and settings["scale"] == 2
    assert not (settings["contrast"] or settings["reduced"])
    assert settings["appearance"] == ("Dark" if dark else "Light")
    with Image.open(path) as frame:
        assert frame.size == (2 * size[0], 2 * size[1]), path
        return np.asarray(frame.convert("RGB"), dtype=np.int16)


def span(mask, start):
    band = np.flatnonzero(mask)
    return ((start + int(band[0])) / 2, (start + int(band[-1]) + 1) / 2) if len(band) else ()


def selection(frame):
    r, g, b = np.moveaxis(frame, -1, 0)
    blue = (b - r > 100) & (b - g > 50)
    vertical = span(blue[96:264, 1020], 96)
    if not vertical:
        return ()
    return (*span(blue[int(sum(vertical)), 600:1200], 600), *vertical)


def scopes(frame):
    return [span((np.abs(frame[106:174, x] - frame[140, 320]) > 14).any(axis=1), 106)
            for x in (26, 174)]


def contrast(pixel):
    srgb = pixel / 255
    linear = np.where(srgb <= .04045, srgb / 12.92, ((srgb + .055) / 1.055) ** 2.4)
    return 1.05 / (linear @ [.2126, .7152, .0722] + .05)


# Extra operations after the eight native Water steps. Each tuple is
# (query, scope, number of submissions, presented).
EXTRA = {
    "unchanged": ("la", 1, 0, True), "invalid": ("la", 1, 0, True),
    "all": ("la", 0, 0, True), "reverse": ("la", 1, 0, True),
    "custom": ("Lake", 1, 1, True), "clear": ("", 1, 1, True),
    "prefixAgain": ("l", 1, 1, True), "take": ("Lagoon", 1, 2, True),
    "clearAgain": ("", 1, 2, True), "find": ("l", 1, 2, True),
    "outside": ("l", 0, 2, True), "up": ("l", 0, 2, True),
    "dismiss": ("l", 0, 2, True), "exit": ("", 0, 2, False),
    "restart": ("", 0, 2, True), "query": ("l", 0, 2, True), "hold": ("l", 0, 2, True),
    "replace": ("la", 0, 2, True), "narrowRows": ("lar", 0, 2, True),
    "late": ("lar", 0, 2, True), "fresh": ("Larch", 0, 3, True),
}
HIGHLIGHT = {"next": 0, "second": 1, "previous": 0, "again": 1,
             "unchanged": 1, "invalid": 1, "up": 2}
OPTIONS = {"first", "prefix", "filtered", "narrow", "delete", "all", "reverse",
           "prefixAgain", "find", "outside", "query", "hold", "replace",
           "narrowRows", "late", *HIGHLIGHT}
PLACES = ["Lake", "Lagoon", "Larch", "Pine"]
SWATCH = [[0, 195, 208], [255, 141, 40], [203, 48, 224], [52, 199, 89]]


def check_search(folder, theme, mode):
    custom = mode == "water"
    reference = BASE / "native" / theme / ("water" if custom else "swiftui")
    settings = read(reference / "conditions.json")
    assert settings["scale"] == 2 and settings["keyWindow"]
    assert not any(settings[k] for k in ("reduceTransparency", "increaseContrast", "reduceMotion"))
    native = (reference / "states.txt").read_text().splitlines()
    assert len(native) == (8 if custom else 19)
    states = read(folder / f"{mode}.json")
    assert len(states) == len(native) + (len(EXTRA) if custom else 0)
    fills, highlights, ratios = [], [], []
    for i, row in enumerate(states):
        name, *parts = row["status"].split()
        model = dict(part.split("=") for part in parts)
        scope = int(model["scope"])
        shown = model["presented"] == "true"
        results = [p for p in PLACES[:2 if scope else 4] if model["query"].lower() in p.lower()]
        assert len(results) == int(model["count"]), name
        if i < len(native):
            # One callback per intentional completion. SwiftUI sends two.
            check = row["status"]
            if not custom and i >= 8:
                check = check.replace(f"submits={model['submits']}", f"submits={int(model['submits']) + 1}")
            assert check == native[i], (name, check, native[i])
        else:
            assert name == list(EXTRA)[i-len(native)]
            assert (model["query"], scope, int(model["submits"]), shown) == EXTRA[name]
        image = picture(folder / f"{mode}-{name}.png", row, theme == "dark", (600, 448))
        fields = [n for n in row["ax"] if n["role"] == "AXTextField"]
        assert len(fields) == 1 and fields[0]["label"] == "Find places"
        assert fields[0]["value"] == model["query"]
        radios = sorted((n for n in row["ax"] if n["role"] == "AXRadioButton"),
                        key=lambda n: n["frame"][0])
        assert [n["label"] for n in radios] == (["All", "Water"] if shown else [])
        assert scopes(image) == [(60, 80) if shown and j == scope else () for j in range(2)], name
        for j, radio in enumerate(radios):
            assert radio["selected"] == radio["value"] == (j == scope)
            assert radio["frame"][1::2] == [60, 20]
        if name in ("focus", "water"):
            # Compare the selected scope with the corresponding native launch.
            launch = "water" if scope else "swiftui"
            with Image.open(reference.parent / launch / "focus.png") as png:
                target = np.asarray(png.convert("RGB"), dtype=np.int16)
            assert scopes(image) == scopes(target)
            fills.append(int(np.abs(image[140, [26, 174]] - target[140, [26, 174]]).max()))
        rows = sorted((n for n in row["ax"] if n["role"] == "AXRow"), key=lambda n: n["frame"][1])
        assert [r["label"] for r in rows] == (results if name in OPTIONS else []), name
        cursor = HIGHLIGHT.get(name)
        for j, item in enumerate(rows):
            assert item["frame"] == [310, 52+24*j, 284, 24]
            assert item["selected"] == item["focused"] == (j == cursor)
            if custom:
                color = np.array(SWATCH[PLACES.index(item["label"])])
                column = image[2*(52+24*j):2*(76+24*j), 646]
                assert np.sum((np.abs(column-color) <= 1).all(axis=1)) == (24 if j == cursor else 20), name
        focus = "Find places"
        if name in ("water", "reverse", "outside"):
            focus = radios[scope]["label"]
        if cursor is not None:
            focus = results[cursor]
            limits = selection(image)
            assert limits == (310, 594, 52 + 24*cursor, 76 + 24*cursor), (name, limits)
            ratios.append(float(contrast(image[128+cursor*48, 1020])))
            if name in ("next", "second", "previous", "again"):
                with Image.open(reference / ("next.png" if cursor == 0 else "second.png")) as png:
                    target = selection(np.array(png.convert("RGB"), dtype=np.int16))
                highlights.append(max(abs(a-b) for a, b in zip(limits, target, strict=True)))
        else:
            assert not selection(image), name
        assert [n["label"] for n in row["ax"] if n["focused"]] == ([focus] if shown else []), name
        labels = [n["value"] for n in row["ax"] if n["role"] == "AXStaticText"]
        assert labels == (["No Results for “laz”", "Check the spelling or try a new search."]
                          if name == "miss" else [])
        # Inspect the visible result markers independently of accessibility and state.
        markers = image[160:, 80]
        ys = np.flatnonzero(np.ptp(markers, axis=1) > 70)
        runs = np.split(ys, np.flatnonzero(np.diff(ys) > 1)+1) if len(ys) else []
        for j, (place, band) in enumerate(zip(results, runs, strict=True)):
            assert (band[0]+band[-1]+1)/4+80 == 102+36*shown+52*j
            assert np.abs(markers[band[30]] - SWATCH[PLACES.index(place)]).max() <= 1
    assert max(fills) <= 2 and max(highlights) <= 1 and min(ratios) >= 4.5
    return dict(native=len(native), extra=len(states)-len(native), scope_fill=max(fills),
                highlight_edges_pt=max(highlights), minimum_contrast=round(min(ratios), 3))


def check_recovery(folder, reference, theme):
    errors = []
    for case in reference["states"]:
        if case["dark"] != (theme == "dark"):
            continue
        width = case["width"]
        lang = case["lang"]
        for kind in (["", "large-", "key-"] if width == 320 else [""]):
            name = f"empty-{kind}{lang}-{width}"
            data = read(folder / f"{name}.json")
            size = width, 142 if kind else 376
            image = picture(folder / f"{name}.png", data, case["dark"], size)
            assert case["scale"] == 2 and case["calls"] == data["calls"] == 1
            field, = data["after"]
            assert field["role"] == "AXTextField" and field["focused"] and field["label"] == "Find places"
            visible = [n for n in case["items"] if n["role"] != "AXGroup"]
            if kind:
                title, desc = data["ax"]
                assert [title["value"], desc["value"]] == case["text"][:2]
                assert title["frame"][1] >= 0 and title["frame"][3] >= 40
                image = picture(folder / f"{name}-below.png", data["below"], case["dark"], size)
                action, = [n for n in data["below"]["ax"] if n["role"] == "AXButton"]
                assert action["focused"] == (kind == "key-") and action["label"] == case["text"][2]
                assert action["frame"][1::2] == [114, 24]
            else:
                for actual, target in zip(data["ax"], visible, strict=True):
                    assert actual["role"] == target["role"]
                    assert (actual["label"] or actual["value"]) == target["label"]
                    x, y, w, h = actual["frame"]
                    a, b, c, d = target["frame"]
                    errors.append(max(abs(a-x), abs(b-y), abs(a+c-x-w), abs(b+d-y-h)))
                    mask = image[int(y*2):int((y+h)*2), int(x*2):int((x+w)*2)]
                    assert np.ptp(mask) > 60, name
                action = data["ax"][-1]
            x, y, w, h = action["frame"]
            assert np.ptp(image[int(y*2):int((y+h)*2), int(x*2):int((x+w)*2)]) > 90
    assert len(errors) == 18 and max(errors) <= .5, errors
    return dict(ax_actions=6, wheel_clicks=3, focus_space=3, max_edge_error_pt=max(errors))


def grade(folder):
    reference = read(EMPTY)
    assert not any(reference[k] for k in ("reduceTransparency", "reduceMotion", "contrast"))
    report = {}
    for theme in THEMES:
        data = report[theme] = {}
        for mode in SCENARIOS:
            data[mode] = check_search(folder / theme, theme, mode)
        data["recovery"] = check_recovery(folder / theme, reference, theme)
    return report


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O to check the captures")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--frames", type=Path, default=ARCHIVE)
    args = parser.parse_args()
    if args.capture:
        capture(args.capture.resolve())
    print(json.dumps(grade(args.capture or args.frames), indent=2))

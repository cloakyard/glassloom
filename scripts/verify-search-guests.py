#!/usr/bin/env python3
"""Generate identical guest input and compare search, scope and recovery behavior."""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "evidence/verification"
EMPTY = BASE / "unavailable/swiftui.json"


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def plan():
    plain = (ROOT / "reference/interaction/search.steps").read_text().splitlines()
    water = plain[:8] + [
        "unchanged F2", "invalid F3", "all F4", "reverse ctrl-Page_Down",
        "custom 323 64", "clear 574 26", "prefixAgain l", "take invoke Lagoon",
        "clearAgain 574 26", "find l", "outside ctrl-Page_Up", "up up",
        "dismiss escape", "exit escape", "restart 480 26", "query l", "hold hold 323 64",
        "replace a", "narrowRows r", "late release", "fresh 323 64",
    ]
    for mode, steps in [("plain", plain), ("water", water)]:
        yield dict(mode=mode, steps=steps, width=600, height=448)
    for case in read(EMPTY)["states"]:
        if case["dark"]:
            continue
        width = case["width"]
        tag = f"{case['lang']}-{width}"
        for kind in ["normal", "key", "wheel"] if width == 320 else ["normal"]:
            steps = ["initial"]
            if kind == "key":
                steps.extend(["below Tab", "after space"])
            elif kind == "wheel":
                steps.extend(["below wheel", "after click"])
            else:
                steps.append("after invoke action")
            steps.append("edit l")
            yield dict(mode=f"{kind}-{tag}", width=width, height=376 if kind == "normal" else 142,
                       text=case["text"], steps=steps)


def verify(folder):
    # The guest that produces the input plan does not need the offline grading dependencies.
    import runpy

    import numpy as np
    from PIL import Image

    desktop = runpy.run_path(str(ROOT / "scripts/verify-desktop-search.py"))
    mac = desktop["ARCHIVE"] / "light"
    places, swatches = desktop["PLACES"], desktop["SWATCH"]
    host = read(folder / "host.json")
    windows = host["os"] == "Windows 11"
    if windows:
        assert host["dpi"] == 96
        edit, radio, item, text, button = "Edit", "RadioButton", "ListItem", "Text", "Button"
    else:
        assert host["machine"] == "aarch64" and host["scale"] == 1 and host["backend"] == "x11"
        edit, radio, item, text, button = "entry", "radio button", "list item", "label", "button"

    def picture(path, size):
        with Image.open(path) as frame:
            assert frame.size == size, path
            return np.asarray(frame.convert("RGB"), dtype=np.int16)

    def search(row, image, mode, reference):
        step = row["step"]
        status = reference["status"]
        assert row["status"] == "search state " + status.split(" ", 1)[1], (step, row["status"], status)
        assert status.split()[0] == step
        model = dict(p.split("=") for p in status.split()[1:])
        shown = model["presented"] == "true"
        scope = int(model["scope"])
        matches = [p for p in places[:2 if scope else 4] if model["query"].lower() in p.lower()]
        assert len(matches) == int(model["count"])
        nodes = row["peers"]
        assert [p["name"] for p in nodes if p["focused"]] == [
            p["label"] for p in reference["ax"] if p["focused"]], step
        field, = [p for p in nodes if p["role"] == edit]
        assert field["name"] == "Find places" and field["value"] == model["query"]
        assert field["bounds"] == [312, 8, 280, 36] and field["enabled"]
        radios = sorted((p for p in nodes if p["role"] == radio), key=lambda p: p["bounds"][0])
        assert [p["name"] for p in radios] == (["All", "Water"] if shown else [])
        for j, peer in enumerate(radios):
            assert peer["enabled"] and peer["selected"] == (scope == j)
            assert peer["bounds"][1::2] == [60, 20]
        # Use the same edge probes as the 2x Metal replay, without interpolating colors.
        doubled = image.repeat(2, axis=0).repeat(2, axis=1)
        # Sample the leading padding. The trailing r in Water reaches x=87 on Linux.
        for j, x in enumerate((8, 46)):
            if shown:
                assert radios[j]["bounds"][0] == x
            stripe = doubled[106:168, (x+5)*2]
            fill = desktop["span"]((np.abs(stripe - image[70, 160]) > 14).any(axis=1), 106)
            assert fill == ((60, 80) if shown and j == scope else ()), (step, fill)
            if fill:
                assert np.abs(image[70, x+5] - 223).max() <= 2, step
        options = sorted((p for p in nodes if p["role"] == item), key=lambda p: p["bounds"][1])
        assert [p["name"] for p in options] == (matches if step in desktop["OPTIONS"] else []), step
        cursor = desktop["HIGHLIGHT"].get(step)
        for j, peer in enumerate(options):
            assert peer["enabled"] and peer["focused"] == peer["selected"] == (j == cursor)
            assert peer["bounds"] == [310, 52 + j*24, 284, 24]
            if mode == "water":
                color = swatches[places.index(peer["name"])]
                pixels = image[52+j*24:76+j*24, 323]
                assert (np.abs(pixels-color) <= 1).all(axis=1).sum() == (12 if j == cursor else 10), step
        selected = desktop["selection"](doubled)
        if cursor is None:
            assert not selected, step
        else:
            assert selected == (310, 594, 52+cursor*24, 76+cursor*24), step
            ratios.append(float(desktop["contrast"](image[64+cursor*24, 510])))
        assert [p["name"] for p in nodes if p["role"] == text] == [
            p["value"] for p in reference["ax"] if p["role"] == "AXStaticText"], step
        column = image[80:, 40]
        ys = np.flatnonzero(np.ptp(column, axis=1) > 70)
        bands = np.split(ys, np.flatnonzero(np.diff(ys) > 1) + 1) if len(ys) else []
        for j, (place, band) in enumerate(zip(matches, bands, strict=True)):
            assert (band[0] + band[-1] + 1)/2 + 80 == 102 + 36*shown + 52*j, step
            assert np.abs(column[band[len(band)//2]] - swatches[places.index(place)]).max() <= 1

    def recovery(row, image, case):
        step, peers = row["step"], row["peers"]
        mode, lang, width = case["mode"].split("-")
        width = int(width)
        assert row["status"] == f"recovery calls {int(step in ('after', 'edit'))}"
        if step in ("after", "edit"):
            field, = peers
            assert field["role"] == edit and field["focused"] and field["enabled"]
            assert field["name"] == "Find places" and field["value"] == ("l" if step == "edit" else "")
            assert field["bounds"] == [width-288, 8, 280, 36]
            return
        if step == "initial":
            labels = [p for p in peers if p["role"] == text]
            assert [p["name"] for p in labels] == case["text"][:2]
            if mode != "normal":
                assert labels[0]["bounds"][3] >= 40 and labels[0]["bounds"][1] == 4
                # UIA clips offscreen nodes, AT-SPI exposes their full bounds.
                assert all(p["bounds"][1] >= case["height"] for p in peers if p["role"] == button)
                return
        action, = [p for p in peers if p["role"] == button]
        assert action["enabled"] and action["name"] == case["text"][2]
        assert action["focused"] == (mode == "key")
        x, y, w, h = action["bounds"]
        assert h == 24 and abs(2*x+w-width) <= 1
        assert np.ptp(image[y:y+h, x:x+w]) > 90
        if mode == "normal":
            native = refs[lang, width]
            last = 0
            for peer, target in zip([*labels, action], native, strict=True):
                x, y, w, h = peer["bounds"]
                assert x >= 0 and abs(2*x+w-width) <= 1 and last < y and y+h <= case["height"]
                assert np.ptp(image[y:y+h, x:x+w]) > 60
                last = y+h
                _, top, _, height = target["frame"]
                errors.append(max(abs(top-y), abs(top+height-last)))
        else:
            assert y == 114
            # Match the dark glyph pixels independently of the focus ring and button fill.
            ink = image[y+4:y+h-4, x+6:x+w-6].max(axis=2) < 100
            assert ink.sum() > 20
            if mode == "key":
                keys[lang] = (action["bounds"], ink)
            else:
                box, focused_ink = keys[lang]
                assert box == action["bounds"]
                assert np.array_equal(ink, focused_ink), lang

    refs = {(c["lang"], c["width"]): [p for p in c["items"] if p["role"] != "AXGroup"]
            for c in read(EMPTY)["states"] if not c["dark"]}
    ratios, errors, keys = [], [], {}
    frames = 0
    for case in plan():
        mode = case["mode"]
        data = read(folder / mode / "states.json")
        assert [r["step"] for r in data] == [s.split()[0] for s in case["steps"]], mode
        if "text" not in case:
            reference = read(mac / f"{mode}.json")
            assert len(data) == len(reference)
        for i, row in enumerate(data):
            path = folder / mode / (row["step"] + ".png")
            image = picture(path, (case["width"], case["height"]))
            try:
                if "text" in case:
                    recovery(row, image, case)
                else:
                    search(row, image, mode, reference[i])
            except (ValueError, AssertionError) as exc:
                raise AssertionError(f"{path}: {exc}") from exc
            frames += 1
    assert frames == 90 and min(ratios) >= 4.5 and len(errors) == 18 and max(errors) <= 2
    return dict(host=host, frames=frames, search_states=48, highlighted=len(ratios),
                minimum_contrast=round(min(ratios), 3), accessible_recoveries=6,
                keyboard_recoveries=3, wheel_recoveries=3, keyboard_wheel_ink_matches=len(keys),
                max_recovery_vertical_delta=max(errors))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--plan", type=Path)
    group.add_argument("--captures", type=Path)
    args = parser.parse_args()
    if args.plan:
        args.plan.write_text(json.dumps(list(plan()), indent=2) + "\n")
    else:
        if not __debug__:
            parser.error("Run without -O to check the saved evidence")
        print(json.dumps(verify(args.captures), indent=2))

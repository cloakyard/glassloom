#!/usr/bin/env python3
"""Compare mounted group boxes and labeled form editors with SwiftUI."""

import argparse
import itertools
import json
import runpy
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "evidence/verification"
LABEL = BASE / "labeled/web/swiftui"
GROUP = BASE / "group-box/swiftui"
ARCHIVE = BASE / "forms/mac"
THEMES = ("light", "dark")


def read(path):
    return json.loads(path.read_text())


def plan(theme):
    labels = ["Name", "", "City", ""]
    boxes = []
    for step, width, direction in [
        ("wide", 372, "ltr"),
        ("compact", 214, "ltr"),
        ("rtl", 214, "rtl"),
        ("restored", 372, "ltr"),
    ]:
        right = width - 11
        x, y = (right, 64) if direction == "rtl" else (64, right)
        boxes.extend(
            [
                f"{step} width {width} {direction}",
                f"{step}-nested click {x} 88",
                f"{step}-plain click {y} 163",
            ]
        )
    yield "boxes", labels, boxes
    yield (
        "fields",
        labels,
        [
            "initial",
            "focus-first click 146 57",
            "type-first edit a",
            "tab key tab",
            "type-second edit b",
            "backtab key shift-tab",
            "compact width 160 ltr",
            "heading large",
            "next key tab",
        ],
    )
    for ref in read(LABEL / "states.json")["states"]:
        lang = ref["lang"]
        if ref["key"] == f"{lang}-{theme}-0":
            direction = "rtl" if lang == "ar" else "ltr"
            yield (
                lang,
                ref["text"],
                [
                    "0",
                    f"focus click {406 if lang == 'ar' else 65} 44",
                    "edit edit Walk",
                    f"1 width 264 {direction}",
                    "tab key tab",
                    "edit-again edit Hill",
                    f"2 width 472 {direction}",
                    "backtab key shift-tab",
                    f"narrow width 264 {direction}",
                    "large large",
                ],
            )


def capture(out):
    import fcntl

    out.mkdir(parents=True)
    native = ROOT / "reference/interaction"
    inspector = runpy.run_path(str(ROOT / "scripts/inspect-macos.py"))
    cache = inspector["CACHE"]
    cache.mkdir(exist_ok=True)
    with (cache / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        trip = "crates/glassloom/examples/forms/trip.rs"
        study = "crates/glassloom/examples/forms/study.rs"
        _, files = inspector["sources"](
            {
                "crates/glassloom/examples/form_replay.rs": native / "FormReplay.rs",
                trip: ROOT / trip,
                study: ROOT / study,
            }
        )
        files["crates/glassloom/src/button_access.m"] += (
            b"\n" + (native / "EdgeAppearance.m").read_bytes()
        )
        files["crates/glassloom/src/button_access.m"] += (
            b"\n" + (native / "SearchPeers.m").read_bytes()
        )
        inspector["prepare"](files, sys.stderr)
        command = [
            "cargo",
            "build",
            "--locked",
            "--quiet",
            "-p",
            "glassloom",
            "--example",
            "form_replay",
            "--message-format=json-render-diagnostics",
        ]
        messages = subprocess.check_output(
            command, text=True, cwd=cache / "workspace"
        ).splitlines()
        (binary,) = [
            m["executable"]
            for m in map(json.loads, messages)
            if m.get("executable") and m["target"]["name"] == "form_replay"
        ]
        (out / "host.txt").write_bytes(
            subprocess.check_output(["sw_vers"])
            + subprocess.check_output(["xcodebuild", "-version"])
        )
        for theme in THEMES:
            folder = out / theme
            folder.mkdir()
            for mode, labels, steps in plan(theme):
                data = subprocess.check_output(
                    [binary, theme, mode, json.dumps(labels), json.dumps(steps)],
                    cwd=folder,
                    timeout=90,
                )
                (folder / f"{mode}.json").write_bytes(data)


def pixels(path):
    with Image.open(path) as image:
        return np.asarray(image.convert("RGB"), dtype=np.int16)


def group_masks(image):
    r, g, b = image.transpose(2, 0, 1)
    return [r > b + 70, g > r + 65, b > r + 80, (b > r) & (r > g + 60)]


def group_metric(folder, theme, step, enforce=True):
    # SwiftUI's Display P3 markers and GPUI's sRGB markers share geometry.
    # Compare each chromatic mask separately and grade every neutral pixel.
    real = pixels(GROUP / f"{theme}-{step}.png")[:380]
    test = pixels(folder / f"boxes-{step}.png")[:380]
    assert real.shape == test.shape == (380, 840, 3)

    changes = [int(np.count_nonzero(a != b)) for a, b in zip(group_masks(real), group_masks(test))]
    neutral = (np.ptp(test, axis=2) == 0) & (np.ptp(real, axis=2) == 0)
    diff = np.abs(test[:, :, 0] - real[:, :, 0])[neutral]
    stats = {
        "markerPixels": sum(changes),
        "neutralMAE": round(float(diff.mean()), 4),
        "neutralOverTwo": int((diff > 2).sum()),
        "neutralPeak": int(diff.max()),
    }
    if enforce:
        assert (
            not any(changes)
            and diff.mean() < 0.01
            and (diff > 2).sum() <= 80
            and diff.max() <= 4
        ), stats
    return stats


def editors(items):
    return [i for i in items if i["role"] == "AXTextField"]


def statics(items):
    return [i for i in items if i["role"] == "AXStaticText"]


def editor_bounds(item):
    # GlassTextField exposes the content inside its 1 pt border.
    x, y, w, h = item["frame"]
    return [x - 1, y - 1, w + 2, h + 2]


def field_metric(folder, enforce=True):
    source = read(GROUP / "fields.json")["states"]
    current = read(folder / "fields.json")
    errors = []
    for model, actual in zip(source, current[: len(source)], strict=True):
        assert actual["step"] == model["step"]
        assert [n["value"] for n in statics(actual["ax"])] == ["Destination"]
        for a, b in zip(model["controls"], editors(actual["ax"]), strict=True):
            assert (a["name"], a["value"], a["focused"]) == (
                b["label"],
                b["value"],
                b["focused"],
            )
            errors.extend(
                abs(u - v) for u, v in zip(a["bounds"], editor_bounds(b), strict=True)
            )
    if enforce:
        assert max(errors) == 0
        for row in current[len(source) :]:
            (title,) = statics(row["ax"])
            first, second = editors(row["ax"])
            assert (
                title["frame"][3] == 14
                if row["step"] == "compact"
                else title["frame"][3] >= 56
            )
            assert title["frame"][0] + title["frame"][2] <= 174
            assert title["frame"][1] + title["frame"][3] < first["frame"][1]
            assert [first["value"], second["value"]] == ["a", "b"]
            assert [first["focused"], second["focused"]] == [
                row["step"] != "next",
                row["step"] == "next",
            ]
            assert all(editor_bounds(n)[2:] == [150, 24] for n in [first, second])
            assert second["frame"][1] - first["frame"][1] == 50
    return max(errors)


def ink_gaps(image, items, dark):
    # Match lower ink edges. Ignore colored focus/caret ink, retain descenders.
    edges = []
    for item in statics(items) + editors(items):
        x, y, w, h = item["frame"]
        inset = 4 if item["role"] == "AXTextField" else 0
        l, t, r, b = [
            round(2 * k) for k in (x + inset, y + inset, x + w - inset, y + h - inset)
        ]
        region = image[t:b, l:r]
        ink = region[:, :, 0] > 82 if dark else region[:, :, 0] < 178
        if inset:
            ink &= np.ptp(region, axis=2) < 40
        lines = np.flatnonzero(ink.any(axis=1))
        assert len(lines), item
        edges.append((t + int(lines[-1]) + 1) / 2)
    return [edges[a] - edges[b] for a, b in ((0, 5), (2, 6), (3, 4))]


def trip_metric(folder, ref, enforce=True):
    lang = ref["lang"]
    step = ref["key"][-1]
    current = next(r["ax"] for r in read(folder / f"{lang}.json") if r["step"] == step)
    native = ref["items"]
    for group in (statics, editors):
        assert [(n["label"], n["value"]) for n in group(native)] == [
            (n["label"], n["value"]) for n in group(current)
        ]
    expected = ink_gaps(pixels(LABEL / f"{ref['key']}.png"), native, ref["dark"])
    actual = ink_gaps(pixels(folder / f"{lang}-{step}.png"), current, ref["dark"])
    gaps = [abs(x - y) for x, y in zip(expected, actual, strict=True)]
    frame_error = max(
        abs(x - y)
        for a, b in zip(editors(native), editors(current), strict=True)
        for x, y in zip(a["frame"], editor_bounds(b), strict=True)
    )
    if enforce:
        assert max(gaps) <= 0.5 and frame_error <= 2, (ref["key"], gaps, frame_error)
        assert [n["frame"][3] for n in statics(current)] == [
            n["frame"][3] for n in statics(native)
        ]
    return {"inkGapErrors": gaps, "editorBoundsError": frame_error}


def check_trip(data, labels, rtl):
    checks = [
        (-1, "Lake", "Bay"),
        (0, "Lake", "Bay"),
        (0, "Walk", "Bay"),
        (0, "Walk", "Bay"),
        (1, "Walk", "Bay"),
        (1, "Walk", "Hill"),
        (1, "Walk", "Hill"),
        (0, "Walk", "Hill"),
        (0, "Walk", "Hill"),
        (0, "Walk", "Hill"),
    ]
    for row, (focus, a, b) in zip(data, checks, strict=True):
        texts = statics(row["ax"])
        fields = editors(row["ax"])
        assert [text["value"] for text in texts] == labels + ["08:30"]
        assert [f["label"] for f in fields] == labels[::2]
        assert [f["value"] for f in fields] == [a, b]
        assert [f["focused"] for f in fields] == [focus == 0, focus == 1]
        width = (
            264 if row["step"] in ("1", "tab", "edit-again", "narrow", "large") else 472
        )
        for n in row["ax"]:
            x, y, w, h = n["frame"]
            assert 0 <= x < x + w <= width and 0 <= y < y + h <= 540, (width, n)
        if row["step"] == "large":
            # Text doubles. Each editor keeps its native height, below the label.
            assert [t["frame"][3] for t in texts] == [
                32,
                52 if labels[0] == "Name des Ortes" else 26,
                32,
                32,
                52,
            ]
            order = [
                texts[0],
                texts[1],
                fields[0],
                texts[2],
                fields[1],
                texts[3],
                texts[4],
            ]
            frames = [n["frame"] for n in order]
            assert all(a[1] + a[3] < b[1] for a, b in itertools.pairwise(frames))
            assert all(editor_bounds(n)[2:] == [232, 24] for n in fields)
        else:
            for i, n in enumerate(fields):
                x, _, w, _ = editor_bounds(n)
                lx, _, lw, _ = texts[i * 2]["frame"]
                assert x + w <= lx - 7 if rtl else lx + lw <= x - 7
    for i, j in ((0, 6), (3, 8)):
        assert [n["frame"] for n in data[i]["ax"]] == [
            n["frame"] for n in data[j]["ax"]
        ]


def check_rings(path, nodes):
    # Check a strip immediately above each border. Selection or a caret
    # inside an editor must not count as a visible keyboard focus ring.
    image = pixels(path)
    for n in editors(nodes):
        x, y, width, _ = editor_bounds(n)
        left, top, right = [round(2 * k) for k in (x, y, x + width)]
        strip = image[top - 8 : top, left:right]
        blue = strip[:, :, 2] - strip[:, :, 0] > 64
        if n["focused"]:
            assert blue.mean() > 0.5, (path, n)
        else:
            assert not blue.any(), (path, n)


def grade(out):
    reports = {}
    for theme in THEMES:
        folder = out / theme
        previous = ARCHIVE / "before" / theme
        count = 0
        for mode, labels, steps in plan(theme):
            data = read(folder / f"{mode}.json")
            assert [r["step"] for r in data] == [s.split()[0] for s in steps]
            for r in data:
                count += 1
                assert (
                    r["appearance"] == theme.title()
                    and r["scale"] == 2
                    and not (r["contrast"] or r["reduced"])
                )
                with Image.open(folder / f"{mode}-{r['step']}.png") as im:
                    assert im.size == (
                        (840, 576) if mode in ("boxes", "fields") else (944, 1080)
                    )
                    im.verify()
                if mode != "boxes":
                    check_rings(folder / f"{mode}-{r['step']}.png", r["ax"])
            if mode == "boxes":
                hits = read(GROUP / f"{theme}.json")["hits"][:8]
                for i, r in enumerate(data):
                    assert [f"tile-{v}" for v in r["hits"]] == hits[
                        : 2 * (i // 3) + i % 3
                    ]
                assert np.array_equal(
                    pixels(folder / "boxes-wide.png"),
                    pixels(folder / "boxes-restored.png"),
                )
            elif mode != "fields":
                check_trip(data, labels, mode == "ar")
        refs = [
            r
            for r in read(LABEL / "states.json")["states"]
            if r["dark"] == (theme == "dark")
        ]
        assert len(refs) == 9
        before = [trip_metric(previous, r, False) for r in refs]
        reports[theme] = {
            "frames": count,
            "before": {
                "box": group_metric(previous, theme, "wide", False),
                "fieldError": field_metric(previous, False),
                "headingOverflow": statics(read(previous / "heading.json")["ax"])[0][
                    "frame"
                ][2]
                - 140,
                "maxInkGapErrors": list(
                    map(max, zip(*(t["inkGapErrors"] for t in before), strict=True))
                ),
            },
            "boxes": {
                s: group_metric(folder, theme, s)
                for s in ("wide", "compact", "rtl", "restored")
            },
            "fieldError": field_metric(folder),
            "trip": {ref["key"]: trip_metric(folder, ref) for ref in refs},
        }
    return reports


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

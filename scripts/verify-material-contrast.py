#!/usr/bin/env python3
"""Grade the five material weights against standard and increased SwiftUI contrast."""

import argparse
import json
import runpy
import shutil
import tempfile
from hashlib import sha256
from pathlib import Path

import numpy as np
from PIL import Image
from studio_capture import rgb

WEB = runpy.run_path(str(Path(__file__).with_name("verify-web-material.py")))
CHART = WEB["chart"]
THEMES, ROWS = CHART["THEMES"], CHART["ROWS"]
sample, swatches, stripe_contrast = CHART["sample"], CHART["swatches"], CHART["stripe_contrast"]

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/verification/material-contrast"
FINISH = ARCHIVE.with_name("material-finish")
STEPS = [
    "normal",
    "shift s",
    "restored s",
    "bare b",
    "visible b",
    "sharp u",
    "reset r",
    "gray c",
    "gray-reset r",
    "tint t",
    "tint-reset r",
    "tone p",
    "tone-reset r",
    "contrast h",
    "contrast-shift s",
    "contrast-return s",
    "contrast-opaque o",
    "opaque h",
    "opaque-shift s",
    "opaque-return s",
    "live o",
]


def plan():
    steps = ["light-" + s for s in STEPS] + ["dark-normal d"] + ["dark-" + s for s in STEPS[1:]]
    return [{"mode": "material", "width": 640, "height": 480, "material": True, "steps": steps}]


def capture(folder):
    import control_replay

    lines = [s.replace(" ", ":") for s in STEPS]
    # The GPUI window follows the appearance set by the replay host.
    # The chart uses an explicit override, switched before its first dark sample.
    control_replay.capture(folder, "material", "\n".join(lines))


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n")


def compact(source, target, platform):
    """Save each distinct sRGB image once, preserving the original step trace."""
    target.mkdir(parents=True)
    if platform == "swiftui":
        conditions = read(source / "conditions.json")
        rows = [{"step": name[:-4], **info} for name, info in conditions.items()]
        # Keep normal captures canonical so that the Web chart can use
        # both the full-frame trace and the independent neutral swatches.
        rows.sort(key=lambda r: (r["step"].endswith("restored"), r["step"]))
    elif platform == "web":
        rows = [{"step": p.stem} for p in sorted(source.glob("*.png"))]
        save(target / "host.json", read(source / "host.json"))
    else:
        rows = read(source / "states.json")
    seen = {}
    for row in rows:
        name = row["step"] + ".png"
        raw = source / name
        pixels = rgb(raw)
        if platform == "swiftui":
            row["sourceSHA256"] = sha256(raw.read_bytes()).hexdigest()
        digest = sha256(pixels.tobytes()).hexdigest()
        row["image"] = seen.setdefault(digest, name)
        if row["image"] == name:
            Image.fromarray(pixels).save(target / name)
    save(target / "states.json", rows)


def archive(platform, source, root=ARCHIVE):
    target = root / platform
    if platform == "swiftui":
        compact(source, target, platform)
    if platform == "mac":
        for theme in THEMES:
            compact(source / theme, target / theme, platform)
        shutil.copyfile(source / "host.txt", target / "host.txt")
    if platform == "before":
        target.mkdir(parents=True)
        shutil.copyfile(source / "host.txt", target / "host.txt")
        for theme in THEMES:
            for state in ("normal", "shift"):
                Image.fromarray(rgb(source / theme / (state + ".png"))).save(
                    target / (theme + "-" + state + ".png")
                )
    if platform in ("windows", "ubuntu"):
        compact(source / "material", target, platform)
        save(target / "host.json", read(source / "host.json"))
    if platform == "web":
        for folder in sorted(p for p in source.iterdir() if p.is_dir()):
            compact(folder, target / folder.name, platform)


def frame(folder, row, scale):
    path = folder / row["image"]
    result = rgb(path)
    assert result.shape == (480 * scale, 640 * scale, 3), path
    CHART["check_backdrop"](result, row["step"].endswith("shift"))
    return result


def references(folder=ARCHIVE / "swiftui"):
    rows = read(folder / "states.json")
    expected = {
        theme + "-" + prefix + state
        for theme in THEMES
        for prefix in ("", "contrast-")
        for state in ("bare", "normal", "shift", "restored")
    }
    assert len(rows) == len(expected) and {row["step"] for row in rows} == expected
    frames = {t: {} for t in THEMES}
    for row in rows:
        theme, step = row["step"].split("-", 1)
        assert row["scale"] == 2 and row["keyWindow"]
        assert not row["reduceTransparency"] and not row["increaseContrast"]
        assert ("Dark" in row["appearance"]) == (theme == "dark")
        assert row["effectiveContrast"] == ("increased" if step.startswith("contrast") else "standard")
        assert row["os"] == "Version 27.3.1 (Build 26C91)"
        frames[theme][step] = frame(folder, row, 2)
    for theme, group in frames.items():
        for state in ("normal", "shift"):
            assert stripe_contrast(group[state]).min() > 0
            assert stripe_contrast(group["contrast-" + state]).max() == 0
        for prefix in ("", "contrast-"):
            assert np.array_equal(group[prefix + "normal"], group[prefix + "restored"])
        assert np.array_equal(group["bare"], group["contrast-bare"])
        assert np.array_equal(swatches(group["contrast-normal"]), swatches(group["contrast-shift"]))
    return frames


def faces(image):
    return np.array([[sample(image, x, y) for x in (133, 254, 344, 451)] for y in ROWS])


def scan(image):
    # Two 4 pt strips clear the labels and ink squares. Average each 1 pt
    # column before comparing 1x to 2x, including every color transition.
    scale = len(image) // 480
    return np.stack(
        [
            np.stack(
                [
                    image[(y + dy) * scale : (y + dy + 4) * scale, 40 * scale : 600 * scale]
                    .reshape(4 * scale, 560, scale, 3)
                    .mean((0, 2))
                    for dy in (-32, 28)
                ]
            )
            for y in ROWS
        ]
    )


def transition(strips, *, shifted=None):
    """10%, 50% and 90% crossings in points relative to the navy/cream boundary."""
    # Use identical reference bands for every renderer. The boundary is
    # at x=160. Local endpoints are averages over x=40:56 and x=230:246.
    # Signed division works in either direction when the colors swap.
    edges = []
    for line in strips.mean(1) @ [0.2126, 0.7152, 0.0722]:
        left, right = line[:16].mean(), line[190:206].mean()
        assert abs(right - left) > 5, "missing transition across navy/cream bands"
        if shifted is not None:
            assert (right < left) == shifted, "stale navy/cream transition"
        curve = (line[:206] - left) / (right - left)
        crossings = []
        for threshold in (0.1, 0.5, 0.9):
            positions = np.flatnonzero(curve >= threshold)
            assert len(positions) and 0 < positions[0] < 205
            k = positions[0]
            crossings.append(k - 1 + (threshold - curve[k - 1]) / (curve[k] - curve[k - 1]))
        # scan() begins with the column centered at x = 40.5 pt.
        edges.append(crossings)
    return np.array(edges) + (40.5 - 160)


def edge_widths(strips):
    edges = transition(strips)
    return edges[:, 2] - edges[:, 0]


def bar_signal(frame):
    """Separate the repeating bars from the broad coral/gray transition."""
    scale = len(frame) // 480
    stripes = np.array(
        [
            frame[(y - 8) * scale : (y + 8) * scale, 536 * scale : 600 * scale]
            .mean(axis=0)
            .reshape(64, scale, 3)
            .mean(1)
            for y in ROWS
        ]
    )
    # Four complete periods with a smooth trend and both phases of the
    # fundamental. Twice the amplitude is its peak-to-peak code value.
    x = np.arange(64) + 0.5
    design = np.stack([np.ones(64), x, x * x, np.sin(np.pi * x / 8), np.cos(np.pi * x / 8)], axis=1)
    samples = stripes.transpose(1, 0, 2).reshape(64, -1)
    fit = np.linalg.lstsq(design, samples, rcond=None)[0]
    return 2 * np.hypot(fit[-2], fit[-1]).reshape(5, 3).mean(1)


def live_errors(actual, native):
    face = abs(faces(actual) - faces(native))
    ink = abs(swatches(actual)[:, 1:] - swatches(native)[:, 1:])
    a, n = scan(actual), scan(native)
    difference = abs(a - n)
    bars = stripe_contrast(actual)
    signal, target = bar_signal(actual), bar_signal(native)
    widths, reference_widths = edge_widths(a), edge_widths(n)
    return {
        "faceMAE": round(float(face.mean()), 2),
        "faceByThickness": face.mean((1, 2)).round(2).tolist(),
        "faceMax": int(face.max()),
        "stripMAE": round(float(difference.mean()), 2),
        "stripByThickness": difference.mean((1, 2, 3)).round(2).tolist(),
        "stripChromaMAE": round(float(abs(np.ptp(a, axis=3) - np.ptp(n, axis=3)).mean()), 2),
        "primarySecondaryMAE": ink.mean((0, 2)).round(2).tolist(),
        "inkMax": int(ink.max()),
        "edgeWidthsPt": widths.round(2).tolist(),
        "edgeWidthMAEPt": round(float(abs(widths - reference_widths).mean()), 2),
        "barSignal": signal.round(2).tolist(),
        "barSignalMAE": round(float(abs(signal - target).mean()), 2),
        "stripeContrast": bars.tolist(),
        "stripeMAE": round(float(abs(bars - stripe_contrast(native)).mean()), 2),
    }


def compare_live(actual, native, baseline):
    scores = live_errors(actual, native)
    # Assess both arrangements independently. Regressing just one weight
    # must fail even when the mean improves across the five rows.
    for metric in ("faceByThickness", "stripByThickness"):
        assert all(a < b for a, b in zip(scores[metric], baseline[metric], strict=True)), scores
    assert scores["faceMAE"] < 10 and scores["faceMax"] <= 26, scores
    assert scores["stripMAE"] < 11 and scores["stripChromaMAE"] < 17, scores
    assert scores["stripeMAE"] < baseline["stripeMAE"], scores
    assert scores["barSignalMAE"] < baseline["barSignalMAE"], scores
    assert (np.diff(scores["barSignal"]) < 0).all(), scores
    assert scores["inkMax"] <= 47, scores
    assert (np.diff(scores["edgeWidthsPt"]) > 0).all(), scores
    return scores


def row_state(theme, step):
    return {
        "dark": theme == "dark",
        "bare": step == "bare",
        "shifted": step.endswith("shift"),
        "contrast": step.startswith("contrast"),
        "opaque": step.startswith("opaque") or step == "contrast-opaque",
    }


def desktop(platform, native, baseline, archive_root=ARCHIVE):
    root = archive_root / platform
    mac = platform == "mac"
    if mac:
        host = (root / "host.txt").read_text()
        assert "27.3.1" in host and "26C91" in host
        rows = [r for t in THEMES for r in read(root / t / "states.json")]
    else:
        host = read(root / "host.json")
        if platform == "windows":
            assert host["os"] == "Windows 11" and host["dpi"] == 96 and host["build"]
        else:
            assert "Ubuntu" in host["os"] and host["machine"] == "aarch64"
            assert host["backend"] == "x11" and host["scale"] == 1
        rows = read(root / "states.json")
    expected = [s.split()[0] for s in plan()[0]["steps"]]
    result = {"host": host, "states": len(rows)}
    for t, theme in enumerate(THEMES):
        group = {}
        for i in range(t * len(STEPS), (t + 1) * len(STEPS)):
            row = rows[i]
            step = expected[i].split("-", 1)[1]
            assert row["step"] == (step if mac else expected[i]), row
            if mac:
                assert row["device"] == "Apple M2 Max" and row["appearance"].lower() == theme
                assert row["scale"] == 2 and not row["reduced"] and not row["contrast"]
            assert row["state" if mac else "status"] == row_state(theme, step), row
            group[step] = frame(root / theme if mac else root, row, 2 if mac else 1)
        for state in ("restored", "visible", "reset", "gray-reset", "tint-reset", "tone-reset", "live"):
            assert np.array_equal(group[state], group["normal"]), (theme, state)
        assert np.array_equal(group["opaque"], group["opaque-return"])
        assert np.array_equal(group["contrast"], group["contrast-opaque"])
        errors = WEB["desktop_error"](theme, group)
        assert errors <= 3, (platform, theme, errors)
        result[theme] = {
            **CHART["measure_chart"](theme, group, False),
            "contrastMinRatio": WEB["increased"](theme, group),
            "contrastMaxError": int(
                abs(swatches(group["contrast"]) - swatches(native[theme]["contrast-normal"])).max()
            ),
            "metalMaxPatchChannelError": errors,
            **{
                step: compare_live(group[step], native[theme][step], baseline[theme][step])
                for step in ("normal", "shift")
            },
        }
    assert len(rows) == len(expected)
    return result


def web(native, baseline, archive_root=ARCHIVE):
    data = {}
    for engine, surface, scale in [
        ("chromium", surface, scale) for surface in ("WebGPU", "WebGL 2") for scale in (1, 2)
    ] + [("firefox", "Opaque", 1), ("webkit", "Opaque", 1)]:
        name = f"{engine}-{surface.lower().replace(' ', '')}-{scale}"
        folder = archive_root / "web" / name
        host = read(folder / "host.json")
        assert (host["browser"], host["surface"], host["scale"]) == (engine, surface, scale)
        assert host["build"] and host["version"].startswith("glassloom-")
        live = surface != "Opaque"
        rows = read(folder / "states.json")
        keys = [
            "normal",
            "bare",
            "visible",
            "shift",
            "restored",
            "contrast",
            "contrast-shift",
            "contrast-return",
            "contrast-reset",
        ]
        keys += ["developer", "developer-shift", "developer-reset"]
        if live:
            keys += [
                "gray",
                "other",
                "gray-back",
                "reset",
                "sharp",
                "blur-reset",
                "tint",
                "tint-reset",
                "tone",
                "tone-reset",
                "opaque",
                "opaque-shift",
                "opaque-restored",
                "live",
                "reduced",
                "reduced-shift",
                "reduced-reset",
            ]
        images = {row["step"]: row["image"] for row in rows}
        assert len(rows) == len(images) and set(images) == {t + "-" + s for t in THEMES for s in keys}
        scores = WEB["grade"](folder, scale, live, images)
        for theme in THEMES:
            for state in ("normal", "shift") if live else ():
                image = rgb(folder / images[theme + "-" + state])
                scores[theme][state] = compare_live(image, native[theme][state], baseline[theme][state])
            increased = rgb(folder / images[theme + "-contrast"])
            ref = native[theme]["contrast-normal"]
            scores[theme]["contrastMaxError"] = int(abs(swatches(increased) - swatches(ref)).max())
        data[name] = {"host": host, "states": len(rows), **scores}
    assert len({d["host"]["version"] for d in data.values()}) == 1
    return data


def before(native):
    assert (ARCHIVE / "before/host.txt").read_text() == (ARCHIVE / "mac/host.txt").read_text()
    return {
        theme: {
            state: live_errors(rgb(ARCHIVE / "before" / f"{theme}-{state}.png"), native[theme][state])
            for state in ("normal", "shift")
        }
        for theme in THEMES
    }


def check(platform, source, *, finish=False):
    """Apply the release limits to a fresh run without replacing evidence."""
    native = references()
    baseline = before(native)
    with tempfile.TemporaryDirectory() as path:
        folder = Path(path)
        archive(platform, source, folder)
        result = grade_platform(platform, native, baseline, folder, finish=finish)
        if platform == "web":
            return sum(item["states"] for item in result.values())
        return result["states"]


def check_finish(current, previous):
    """Check each live ink role and both blur measures against the preceding finish."""
    for theme in THEMES:
        for state in ("normal", "shift"):
            old = previous[theme][state]
            new = current[theme][state]
            for role in range(2):
                assert new["primarySecondaryMAE"][role] < old["primarySecondaryMAE"][role], (
                    theme,
                    state,
                    role,
                    new,
                )
            for metric in ("barSignalMAE", "edgeWidthMAEPt"):
                assert new[metric] < old[metric], (theme, state, metric, new)
            assert new["faceMax"] <= old["faceMax"], (theme, state, new)


def grade_platform(platform, native, baseline, root, *, finish):
    previous = read(ARCHIVE / "results.json")[platform] if finish else None
    if platform == "web":
        result = web(native, baseline, root)
        if finish:
            for name, report in result.items():
                if report["host"]["surface"] != "Opaque":
                    check_finish(report, previous[name])
    else:
        result = desktop(platform, native, baseline, root)
        if finish:
            check_finish(result, previous)
    return result


def grade_finish():
    native = references()
    baseline = before(native)
    results = {
        name: grade_platform(name, native, baseline, FINISH, finish=True)
        for name in ("mac", "windows", "ubuntu", "web")
    }
    # Equal weight for each live backend, display scale, appearance and chart.
    def live_scores(record):
        hosts = [record[k] for k in ("mac", "windows", "ubuntu")]
        hosts.extend(r for r in record["web"].values() if r["host"]["surface"] != "Opaque")
        return [r[t][s] for r in hosts for t in THEMES for s in ("normal", "shift")]

    earlier = live_scores(read(ARCHIVE / "results.json"))
    current = live_scores(results)
    assert len(earlier) == len(current) == 28
    results["summary"] = {
        key: {
            label: np.mean([s[key] for s in group], axis=0).round(3).tolist()
            for label, group in (("previous", earlier), ("revised", current))
        }
        for key in ("primarySecondaryMAE", "edgeWidthMAEPt", "barSignalMAE", "stripeMAE", "stripMAE")
    }
    # Compare each live ink square with the face directly between the two
    # squares. Sampling a distant band would mix in a different background.
    luminance = WEB["luminance"]
    for theme in THEMES:
        for state in ("normal", "shift"):
            image = rgb(FINISH / "mac" / theme / (state + ".png"))
            face = luminance(np.array([sample(image, 216, y) for y in ROWS]))[:, None]
            ink = luminance(swatches(image)[:, 1:])
            ratios = (np.maximum(face, ink) + 0.05) / (np.minimum(face, ink) + 0.05)
            results["mac"][theme][state]["inkContrast"] = ratios.round(2).tolist()
    return results


def grade():
    native = references()
    baseline = before(native)
    platforms = {p: desktop(p, native, baseline) for p in ("mac", "windows", "ubuntu")}
    browsers = web(native, baseline)
    return {
        "swiftui": {
            theme: {
                "contrast": swatches(group["contrast-normal"])[:, :, 0].tolist(),
                "normalEdgeWidthsPt": edge_widths(scan(group["normal"])).round(2).tolist(),
                "shiftEdgeWidthsPt": edge_widths(scan(group["shift"])).round(2).tolist(),
                "normalBarSignal": bar_signal(group["normal"]).round(2).tolist(),
                "shiftBarSignal": bar_signal(group["shift"]).round(2).tolist(),
                "normalStripes": stripe_contrast(group["normal"]).tolist(),
                "shiftStripes": stripe_contrast(group["shift"]).tolist(),
            }
            for theme, group in native.items()
        },
        "beforeMetal": baseline,
        **platforms,
        "web": browsers,
    }


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions must be enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--plan", type=Path)
    action.add_argument("--capture-mac", type=Path)
    action.add_argument("--archive", nargs=2, metavar=("PLATFORM", "SOURCE"))
    action.add_argument("--check", nargs=2, metavar=("PLATFORM", "SOURCE"))
    action.add_argument("--write", action="store_true")
    parser.add_argument("--finish", action="store_true", help="Use the follow-up live ink and blur study")
    args = parser.parse_args()
    if args.plan:
        save(args.plan, plan())
    elif args.capture_mac:
        capture(args.capture_mac)
    elif args.check:
        platform, source = args.check
        assert platform in ("mac", "windows", "ubuntu", "web")
        print(platform, check(platform, Path(source), finish=args.finish), "fresh states passed")
    elif args.archive:
        platform, source = args.archive
        assert platform in ("swiftui", "before", "mac", "windows", "ubuntu", "web")
        if args.finish and platform in ("swiftui", "before"):
            parser.error("The finish study reuses the original SwiftUI and baseline images")
        archive(platform, Path(source), FINISH if args.finish else ARCHIVE)
    else:
        report = grade_finish() if args.finish else grade()
        output = (FINISH if args.finish else ARCHIVE) / "results.json"
        if args.write:
            save(output, report)
        assert read(output) == report, "Stored material report differs from recorded pixels"
        print("Five thicknesses, two appearances, four colors, contrast and live blur passed")

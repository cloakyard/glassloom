#!/usr/bin/env python3
"""Check small text through transparent, solid and increased-contrast transitions."""

import argparse
import runpy
import shutil
import tempfile
from pathlib import Path

import numpy as np

chart = runpy.run_path(str(Path(__file__).with_name("verify-material-contrast.py")))
root = chart["ARCHIVE"].with_name("material-text")
read, save, sample = chart["read"], chart["save"], chart["sample"]
balance_root = root.with_name("material-balance")
themes = chart["THEMES"]
steps = [
    "normal",
    "protected g",
    "protected-shift s",
    "protected-return s",
    "opaque o",
    "plain-opaque g",
    "live o",
    "contrast h",
    "contrast-protected g",
    "restored h",
    "default g",
]
browsers = [
    ("chromium", backend, scale)
    for backend in ("WebGPU", "WebGL 2")
    for scale in (1, 2)
] + [("firefox", "Opaque", 1), ("webkit", "Opaque", 1)]


def plan():
    replay = chart["plan"]()
    replay[0]["steps"] = (
        ["light-" + s for s in steps]
        + ["dark-normal d"]
        + ["dark-" + s for s in steps[1:]]
    )
    return replay


def archive(platform, source, out):
    if platform != "web":
        chart["archive"](platform, source, out)
        return
    for browser, surface, scale in browsers:
        name = f"{browser}-{surface.lower().replace(' ', '')}-{scale}"
        directory = source / name
        # Keep the before and after frames from the same browser session.
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp)
            for path in (directory / "text").glob("*.png"):
                shutil.copyfile(path, stage / path.name)
            for theme in themes:
                for key, capture in [("normal", "normal"), ("contrast", "developer")]:
                    shutil.copyfile(
                        directory / f"{theme}-{capture}.png",
                        stage / f"{theme}-{key}.png",
                    )
            shutil.copyfile(directory / "host.json", stage / "host.json")
            chart["compact"](stage, out / "web" / name, "web")


def values(frame):
    # Both 24 x 12 ink rectangles are on a uniform band. Measure the
    # material directly between them, avoiding glyphs and rounded edges.
    return np.array(
        [
            [sample(frame, 216, y + offset) for offset in (0, -14, 14)]
            for y in chart["ROWS"]
        ]
    )


def ratios(frame):
    v = values(frame) / 255
    rgb = np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)
    light = rgb @ [0.2126, 0.7152, 0.0722] + 0.05
    ratio = light[:, :1] / light[:, 1:]
    return np.maximum(ratio, 1 / ratio)


def check_pair(theme, frames, native, live):
    assert np.array_equal(frames["normal"], frames["default"]), (theme, "reset")
    if live:
        assert np.array_equal(frames["contrast"], frames["contrast-protected"]), (
            theme,
            "contrast",
        )
        assert np.array_equal(frames["protected"], frames["protected-return"]), (
            theme,
            "return",
        )
        for key, original in (("live", "normal"), ("restored", "protected")):
            if key in frames:
                assert np.array_equal(frames[key], frames[original]), (theme, key)
        delta = abs(
            chart["faces"](frames["protected"])
            - chart["faces"](frames["protected-shift"])
        )
        assert (delta.max(axis=(1, 2)) > 0).all(), (theme, "lost backdrop")
    solid = frames["opaque" if live else "protected"]
    previous = frames["plain-opaque" if live else "normal"]
    assert np.array_equal(chart["scan"](solid), chart["scan"](previous))
    a, b = values(solid), values(previous)
    assert np.array_equal(a[:, :2], b[:, :2])
    if theme == "dark":
        assert np.array_equal(solid, previous)
    else:
        assert np.array_equal(a[:2], b[:2])
        assert np.all(a[2:, 2] < b[2:, 2])
    checked = ["protected", "contrast"]
    if live:
        checked += ["protected-shift", "opaque"]
    for key in checked:
        contrast = ratios(frames[key])
        assert contrast.min() >= 4.5, (theme, key, contrast)
        assert (contrast[:, 0] > contrast[:, 1]).all(), (
            theme,
            key,
            "lost ink distinction",
        )
    report = {
        "minimum": {
            key: ratios(frames[key]).min(axis=0).round(3).tolist()
            for key in ["normal", *checked]
        }
    }
    if live:
        reference = chart["faces"](native["normal"])
        report["faceMAE"] = [
            round(float(abs(chart["faces"](frames[key]) - reference).mean()), 3)
            for key in ("normal", "protected")
        ]
        report["ultraThin"] = [
            ratios(frames[key])[0].round(3).tolist() for key in ("normal", "protected")
        ]
    return report


def compare_balance(frames, previous, native, live):
    """Require both arrangements to improve without trading away ordinary pixels."""
    changes = {"protected": "normal", "protected-shift": "shift"} if live else {}
    repeats = {"restored", "protected-return"} if live else set()
    for key in frames.keys() - changes.keys() - repeats:
        assert np.array_equal(frames[key], previous[key]), ("changed baseline", key)
    report = {}
    for key, source in changes.items():
        scores = report[key] = {}
        for metric in ["faces", "scan"]:
            sample_region = chart[metric]
            reference = sample_region(native[source])
            old, new = [
                float(abs(sample_region(group[key]) - reference).mean())
                for group in (previous, frames)
            ]
            assert new < old, (key, metric, old, new)
            scores[metric] = [round(old, 3), round(new, 3)]
    return report


def check(platform, folder, native, balanced=False):
    base = folder / platform
    mac, web = platform == "mac", platform == "web"
    sources = browsers if web else [(platform, "desktop", 2 if mac else 1)]
    result = {}
    for engine, surface, scale in sources:
        name = f"{engine}-{surface.lower().replace(' ', '')}-{scale}" if web else engine
        directory = base / name if web else base
        live = surface != "Opaque"
        if web:
            host = read(directory / "host.json")
            assert (host["browser"], host["surface"], host["scale"]) == (
                engine,
                surface,
                scale,
            )
        elif mac:
            host = (base / "host.txt").read_text()
        else:
            host = read(base / "host.json")
            assert ("Windows" if platform == "windows" else "Ubuntu") in host["os"]
        entry = result[name] = {"host": host, "states": 0}
        for theme in themes:
            location = directory / theme if mac else directory
            rows = read(location / "states.json")
            if not mac:
                rows = [r for r in rows if r["step"].startswith(theme + "-")]
            expected = [step.split()[0] for step in steps]
            if web:
                expected = (
                    sorted(
                        set(expected) - {"restored", "live"},
                        key=lambda step: step + ".png",
                    )
                    if live
                    else ["contrast", "default", "normal", "protected"]
                )
            assert [r["step"].removeprefix(theme + "-") for r in rows] == expected, name
            frames = {}
            for key, row in zip(expected, rows, strict=True):
                if not web:
                    state = chart["row_state"](theme, key)
                    if key == "plain-opaque":
                        state["opaque"] = True
                    if key.startswith("protected") or key in (
                        "opaque",
                        "contrast-protected",
                        "restored",
                    ):
                        state["protectText"] = True
                    assert row["state" if mac else "status"] == state, row
                    if mac:
                        assert (
                            row["scale"] == scale and row["appearance"].lower() == theme
                        )
                        assert not row["contrast"] and not row["reduced"]
                frames[key] = chart["frame"](location, row, scale)
            entry["states"] += len(rows)
            entry[theme] = check_pair(theme, frames, native[theme], live)
            if balanced:
                original = root / location.relative_to(folder)
                old_rows = {row["step"]: row for row in read(original / "states.json")}
                previous = {
                    key: chart["frame"](original, old_rows[row["step"]], scale)
                    for key, row in zip(expected, rows, strict=True)
                }
                entry[theme]["balance"] = compare_balance(
                    frames, previous, native[theme], live
                )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--balanced",
        action="store_true",
        help="Require better live color and unchanged fallback frames against the first protection study",
    )
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--plan", type=Path)
    options.add_argument("--capture-mac", type=Path)
    options.add_argument("--archive", nargs=2, metavar=("PLATFORM", "DIR"))
    options.add_argument("--check", nargs=2, metavar=("PLATFORM", "DIR"))
    options.add_argument("--write", action="store_true")
    args = parser.parse_args()
    destination = balance_root if args.balanced else root
    if args.plan:
        return save(args.plan, plan())
    if args.capture_mac:
        import control_replay

        return control_replay.capture(
            args.capture_mac, "material", "\n".join(s.replace(" ", ":") for s in steps)
        )
    platforms = ["mac", "windows", "ubuntu", "web"]
    native = chart["references"]()
    if args.archive or args.check:
        platform, source = args.archive or args.check
        assert platform in platforms
        with tempfile.TemporaryDirectory() as tmp:
            directory = destination if args.archive else Path(tmp)
            archive(platform, Path(source), directory)
            report = check(platform, directory, native, args.balanced)
            print(
                platform,
                sum(item["states"] for item in report.values()),
                "states passed",
            )
        return
    report = {p: check(p, destination, native, args.balanced) for p in platforms}
    if args.write:
        save(destination / "results.json", report)
    assert report == read(destination / "results.json")
    print(
        sum(row["states"] for p in report.values() for row in p.values()),
        "material text states passed",
    )


if __name__ == "__main__":
    main()

"""Compare settled one-point stripe steps on SwiftUI Material and two WebGPU filters."""

import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE.with_name("material-deep")
sys.path.insert(0, str(HERE.parents[2] / "scripts"))
from studio_capture import rgb

ROWS = (48, 144, 240, 336, 432)
WEIGHTS = ("ultraThin", "thin", "regular", "thick", "ultraThick")
CASES = [("light", 8)] + [("dark", w) for w in range(3, 27)]
FILTERS = ("base", "deep")


def load(path):
    return json.loads(path.read_text())


def save(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")


def digest(data):
    return sha256(data).hexdigest()


def check_row(row, width, phase, scale):
    """The bare stripe must be registered even in the two unsampled side margins."""
    assert row.shape == (128 * scale, 3)
    x = np.arange(128 * scale) // scale
    expected = np.where(((x + phase) // width) % 2, 255, 16)
    assert np.all(abs(row.astype(int) - expected[:, None]) <= 2), ("registration", width, phase)


def columns(patches, scale):
    """Exact RGB sums in 1 × 16 pt cells, preserving all 64 measured positions per plate."""
    assert patches.shape == (5, 16 * scale, 128 * scale, 3)
    roi = patches[:, :, 24 * scale:88 * scale]
    cells = roi.reshape(5, 16 * scale, 64, scale, 3)
    return cells.sum((1, 3), dtype=np.uint16).reshape(5 * 64, 3)


def compress(image, scale):
    assert image.dtype == np.uint8 and image.shape == (480 * scale, 128 * scale, 3)
    patches = np.stack([image[(y - 8) * scale:(y + 8) * scale] for y in ROWS])
    return np.concatenate([image[0], columns(patches, scale)])


def sheet(path, frames, scale, n):
    # Three 16-bit rows per phase preserve the five cell bands without rounding.
    shape = (n * 3, 128 * scale + 5 * 64)
    if frames is not None:
        packed = np.stack(frames).transpose(0, 2, 1).reshape(shape)
        Image.fromarray(packed).save(path, optimize=True)
    with Image.open(path) as image:
        assert image.mode == "I;16" and image.size == shape[::-1]
        return np.asarray(image).reshape(n, 3, -1).transpose(0, 2, 1)


def samples(data, scale, width):
    """Check every exposed physical pixel, then recover the logical RGB column means."""
    assert data.shape == (2 * width + 1, 128 * scale + 5 * 64, 3)
    for phase, frame in enumerate(data):
        check_row(frame[:128 * scale], width, phase, scale)
    np.testing.assert_array_equal(data[0], data[-1], err_msg="return differs")
    region = data[:, 128 * scale:]
    assert region.max() <= 255 * 16 * scale**2
    return region.reshape(len(data), 5, 64, 3) / (16 * scale**2)


def capture(source, path):
    swift = source / "swiftui"
    web = source / "web"
    metadata = load(swift / "conditions.json")
    states, raw = {}, {}
    for theme, width in CASES:
        for direction in (["forward", "reverse"] if width == 8 else ["forward"]):
            frames = []
            for phase in range(2 * width + 1):
                name = f"{theme}-{direction}-{width}-{phase}.png"
                condition = metadata.pop(name)
                assert states.setdefault(theme, condition) == condition
                image = rgb(swift / name)
                assert image.shape == (960, 1280, 3)
                frames.append(compress(image[:, 1024:], 2))
                raw[name] = digest((swift / name).read_bytes())
            sheet(path / f"{theme}-{direction}-{width}.png", frames, 2, len(frames))
    assert not metadata
    for theme in ("light", "dark"):
        for variant in FILTERS:
            folder = web / "hardware" / variant
            prefix = "light-phase" if theme == "light" else "phase"
            for scale in (1, 2):
                frames = []
                for phase in range(17):
                    name = f"{prefix}-{scale}-{phase}.png"
                    image = rgb(folder / name)
                    frames.append(compress(image, scale))
                    raw[f"{variant}/{name}"] = digest((folder / name).read_bytes())
                    if phase == 0:
                        normal = rgb(folder / f"{theme}-normal-{scale}.png")
                        np.testing.assert_array_equal(image, normal[:, 512 * scale:])
                sheet(path / f"{theme}-{variant}-{scale}.png", frames, scale, 17)
    save(path / "capture.json", dict(
        swiftui=states, web=load(web / "capture.json"), rawFiles=len(raw),
        rawManifestSHA256=digest(json.dumps(raw, sort_keys=True).encode())))


def archived(variant, scale, width, prior):
    """Independently cross-check the historical per-pixel variation before reducing columns."""
    tag = "" if width == 8 else f"-w{width}"
    image = rgb(ARCHIVE / f"{variant}-{scale}{tag}-bars.png")
    assert image.shape == ((2 * width + 1) * 81 * scale, 128 * scale, 3)
    tiles = image.reshape(2 * width + 1, 81 * scale, 128 * scale, 3)
    patches = tiles[:, scale:].reshape(len(tiles), 5, 16 * scale, 128 * scale, 3)
    region = patches[:, :, :, 24 * scale:88 * scale]
    delta = abs(np.diff(region.astype(np.int16), axis=0)).mean((0, 2, 3, 4))
    expected = prior[variant]["byThickness"][str(scale)][str(width)]
    np.testing.assert_allclose(delta, expected, rtol=0, atol=5.1e-9)
    cells = np.stack([columns(p, scale) for p in patches])
    return np.concatenate([tiles[:, 0], cells], axis=1)


def validate(info):
    old = load(ARCHIVE / "capture.json")
    web = info["web"]
    assert info["rawFiles"] == sum(2 * w + 1 for _, w in CASES) + 2 * 17 + 8 * 17
    assert len(bytes.fromhex(info["rawManifestSHA256"])) == 32
    for theme, appearance in [("light", "Aqua"), ("dark", "DarkAqua")]:
        assert info["swiftui"][theme] == dict(
            appearance="NSAppearanceName" + appearance, keyWindow=True, scale=2, effectiveContrast="standard",
            os=f'Version {web["os"]} (Build {web["build"]})', increaseContrast=False, reduceTransparency=False)
    for record in (old, web):
        rows = record["observations"]
        assert len({(r["browser"], r["gpu"]) for r in rows}) == 1
        assert len(rows) == 4
        assert {(r["name"], r["scale"]) for r in rows} == {(v, s) for v in FILTERS for s in (1, 2)}
        for row in rows:
            assert row["adapter"] == "hardware" and row["device"]["vendor"] == "apple"
            assert row["device"]["isFallbackAdapter"] is False and "ANGLE Metal Renderer: Apple M" in row["gpu"]
            baseline, = [r for r in old["observations"] if (r["name"], r["scale"]) == (row["name"], row["scale"])]
            for key in ("finish", "shader", "footprints"):
                assert row[key] == baseline[key], key


def local(trace):
    """The six signed 4 pt centers and 8 pt neighbors used by the stationary bar study."""
    cores = trace.reshape(len(trace), 5, 8, 8, 3)[:, :, :, 2:6].mean(axis=(3, 4))
    return cores[:, :, 1:-1] - (cores[:, :, :-2] + cores[:, :, 2:]) / 2


def metrics(trace):
    # Last frame closes the cycle. Count the return step exactly once and
    # exclude the duplicated origin from all other phase averages.
    frame = trace[:-1]
    return {
        "rgb": frame,
        "excursion": frame - frame.mean(axis=0),
        "step": np.diff(trace, axis=0),
    }


def errors(rendered, reference):
    """Preserve phase and thickness. Subtract before taking magnitudes so reversed motion fails."""
    a, b = metrics(rendered), metrics(reference)
    return {key: abs(a[key] - b[key]).mean((2, 3)) for key in a}


def summary(before, after):
    before, after = np.asarray(before), np.asarray(after)
    assert before.shape == after.shape and before.shape[1] == 5
    difference = (after - before).round(8)
    return {
        "count": difference.size,
        "base": round(float(before.mean()), 6),
        "deep": round(float(after.mean()), 6),
        "better": int((difference < 0).sum()),
        "tie": int((difference == 0).sum()),
        "worse": int((difference > 0).sum()),
        "worstDelta": round(float(difference.max()), 6),
        "worseByThickness": (difference > 0).sum(axis=0).tolist(),
    }


def verify(folder, report=None):
    info = load(folder / "capture.json")
    validate(info)
    prior = load(ARCHIVE / "results.json")
    study, bars = {}, {}
    groups = {"all": [], "dark": [], "light": [], "heldOutDark": []}
    for theme, width in CASES:
        ref = sheet(folder / f"{theme}-forward-{width}.png", None, 2, 2 * width + 1)
        native = samples(ref, 2, width)
        # Check that the material treatment is present, in order, on every captured phase.
        sign = 1 if theme == "light" else -1
        assert (sign * np.diff(native.mean((2, 3)), axis=1) > 0).all()
        if width == 8:
            reverse = sheet(folder / f"{theme}-reverse-8.png", None, 2, 17)
            np.testing.assert_array_equal(reverse, ref, err_msg=f"{theme} traversal drift")
        for scale in (1, 2):
            traces = {}
            for variant in FILTERS:
                if theme == "dark":
                    data = archived(variant, scale, width, prior)
                if width == 8:
                    fresh = sheet(folder / f"{theme}-{variant}-{scale}.png", None, scale, 17)
                    if theme == "dark":
                        np.testing.assert_array_equal(fresh, data, err_msg=f"{variant} WebGPU archive drift")
                    data = fresh
                traces[variant] = samples(data, scale, width)
            a, b = (errors(traces[v], native) for v in FILTERS)
            label = f"{theme}-w{width}-{scale}x"
            study[label] = {k: [x[k].mean(0).round(6).tolist() for x in (a, b)] for k in a}
            for key in ("all", theme):
                groups[key].append((a, b))
            if theme == "dark" and width in (22, 24, 25, 26):
                groups["heldOutDark"].append((a, b))
            if report:
                for phase in range(2 * width):
                    for i, weight in enumerate(WEIGHTS):
                        report.writerow([theme, width, scale, phase, weight] + [
                            round(float(x[k][phase, i]), 8) for k in a for x in (a, b)])
            if width == 8:
                # Compare every center at every distinct phase. Range and peak
                # alone would conceal a time shift or a reversal of the trace.
                target = local(native)
                local_errors = [abs(local(traces[v])[:-1] - target[:-1]) for v in FILTERS]
                bars[label] = {
                    "centers": summary(*(x.transpose(0, 2, 1).reshape(-1, 5) for x in local_errors)),
                    "byPhase": [x.mean(2).round(5).tolist() for x in local_errors],
                    "peakStep": [abs(np.diff(local(x), axis=0)).max((0, 2)).round(5).tolist()
                                 for x in (native, *traces.values())],
                }
    totals = {group: {k: summary(*(np.concatenate([pair[j][k] for pair in rows]) for j in range(2)))
                      for k in ("rgb", "excursion", "step")} for group, rows in groups.items()}
    assert totals["all"]["step"]["count"] == 7120
    inputs = [folder / "capture.json", ARCHIVE / "capture.json", ARCHIVE / "results.json"]
    inputs += sorted(folder.glob("*.png")) + sorted(ARCHIVE.glob("*-bars.png"))
    fingerprint = digest("".join(digest(p.read_bytes()) for p in inputs).encode())
    return dict(inputsSHA256=fingerprint, totals=totals, weights=list(WEIGHTS), comparison=list(FILTERS),
                standardBars=bars, meanErrors=study)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=HERE)
    parser.add_argument("--pack", type=Path, help="Raw folder containing swiftui/ and web/")
    parser.add_argument("--csv", type=Path, help="Export all phase scores to a new file")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run with assertions enabled.")
    if args.pack:
        if args.folder.exists():
            parser.error("Choose a new --folder to avoid overwriting previous captures.")
        args.folder.mkdir(parents=True)
        capture(args.pack, args.folder)
    if args.csv:
        with args.csv.open("x", newline="") as stream:
            report = csv.writer(stream)
            report.writerow(["theme", "widthPt", "scale", "phasePt", "thickness", "baseRGB", "deepRGB",
                             "baseExcursion", "deepExcursion", "baseStep", "deepStep"])
            results = verify(args.folder, report)
    else:
        results = verify(args.folder)
    score = args.folder / "results.json"
    if args.pack:
        save(score, results)
    assert results == load(score), "Archive inputs or measurements changed"
    for name, row in results["totals"]["all"].items():
        print(f"{name} on {row['count']:,} phase samples, base {row['base']}, deep {row['deep']}, "
              f"{row['better']:,} closer, {row['tie']:,} tied, {row['worse']:,} worse")


if __name__ == "__main__":
    main()

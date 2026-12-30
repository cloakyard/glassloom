"""Compare the D3D11 backdrop schedule to Metal and grade full-window readback errors."""
import argparse
import json
from pathlib import Path
from statistics import median

EVIDENCE = Path(__file__).resolve().parents[1] / "evidence"


WINDOWS = EVIDENCE / "windows/warp/regions"
METAL = EVIDENCE / "macos/metal-motion/batches"
CLEAR = {"1920x1080-clear": "shallow-1920x1080-2x", "959x719-clear": "shallow-959x719-1.5x"}


def verify_shallow(metal, recording):
    cropped = json.loads((recording / "regions.json").read_text())
    cases = set(CLEAR.values()) | {"shallow-1920x1080-1x"}
    assert {k for k in metal if k.startswith("shallow-")} == cases
    for key in cases:
        row = metal[key]
        w, h = map(int, key.split("-")[1].split("x"))
        assert row["lenses"] == row["passes"] == 2, key
        assert row["full_pixels"] == w * h * 2, key
        assert 0 < 2 * row["copied_pixels"] < cropped[key]["copied_pixels"], key
        for prefix in ("", "previous_"):
            assert 0 <= row[prefix + "max_error"] <= 4, key
            assert 0 <= row[prefix + "mean_error"] < .1, key
        for mode in ("cropped", "planned"):
            times = row["gpu_ms"][mode]
            assert len(times) == 6 and min(times) > 0, key


def verify(path):
    rows = json.loads(path.read_text())
    # Only these historical captures predate the fractional Clear cases.
    legacy = path.resolve() in (WINDOWS / "snapshots.json", WINDOWS / "repeat/snapshots.json")
    clear = {} if legacy else CLEAR
    recording = METAL / "mips"
    if legacy:
        recording = METAL / "live"
    elif path.resolve() == WINDOWS / "shallow/snapshots.json":
        recording = METAL / "shallow"
    metal = json.loads((recording / "batches.json").read_text())
    if clear:
        verify_shallow(metal, recording)
    if path.resolve() == WINDOWS / "mips/snapshots.json":
        # Only compare the archived pair. Live captures may use other GPUs.
        win = json.loads((path.parent / "environment.json").read_text())
        mac = json.loads((recording / "environment.json").read_text())
        assert win["revision"] == mac["revision"]
        for root, filename, captures in [(WINDOWS, "snapshots.json", rows), (METAL, "batches.json", metal)]:
            before = json.loads((root / "shallow" / filename).read_text())
            assert captures.keys() == before.keys()
            for key, row in captures.items():
                for field in ("full_pixels", "copied_pixels", "max_error", "mean_error"):
                    assert row[field] == before[key][field], (filename, key, field)
    grids = {f"{size}-{count}" for size in ("960x540", "1920x1080", "3840x2160")
             for count in (1, 8, 24)}
    stacks = {f"{size}-{order}" for size in ("960x720", "959x719")
              for order in ("forward", "reverse")}
    expected = grids | stacks | set(clear)
    assert set(rows) == expected, set(rows) ^ expected
    for key, row in rows.items():
        size, scene = key.split("-")
        w, h = map(int, size.split("x"))
        count = 4 if key in stacks else 2 if key in clear else int(scene)
        full = w * h * count
        assert row["lenses"] == count and row["full_pixels"] == full, key
        assert 0 <= row["max_error"] <= 4 and 0 <= row["mean_error"] < .1, key
        # Older recordings transferred every texel of the planned texture.
        area = row.get("texture_pixels", row["copied_pixels"])
        assert 0 < row["copied_pixels"] <= area, key
        if key in stacks:
            # Every draw depends on previous paint. Odd dimensions prevent
            # cropping on either axis without shifting the mip samples.
            assert row["copies"] == 4, key
            if w % 16:
                assert area == full and row["max_error"] == row["mean_error"] == 0, key
            else:
                assert 0 < area < full, key
            continue
        ref = metal[clear.get(key, key)]
        assert row["copies"] == ref["passes"] and area == ref["copied_pixels"], key
        assert 0 < area < full / 5, key
        if key in clear:
            print(f"{key}: {row['copied_pixels']:,}/{full:,} pixels, maximum D3D11 error {row['max_error']}/255")
            continue
        # D3D11 wall time includes transfer costs. Only report the medians.
        times = []
        for source in ("full_us", "planned_us"):
            samples = row[source]
            assert len(samples) == 6 and all(t > 0 for t in samples), (key, source)
            times.append(median(samples) / 1000)
        print(f'{key}: {row["copies"]} copies, {row["copied_pixels"]:,}/{full:,} pixels, '
              f'D3D11 {times[0]:.2f} → {times[1]:.2f} ms')
    print(f"{len(grids)} D3D11 grids and {len(clear)} Clear pairs match Metal. Both paint orders passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshots", type=Path, nargs="?",
                        default=WINDOWS / "mips/snapshots.json")
    verify(parser.parse_args().snapshots)

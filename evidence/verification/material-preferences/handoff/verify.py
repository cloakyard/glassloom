"""Check paired preference records and regrade every moving-background label."""

import json
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parents[3] / "scripts"
STANDARD = ("light normal", "dark normal", "dark more", "light more")
# Solid face, primary and protected secondary sRGB gray codes.
PALETTES = (
    "222/67/95 228/69/101 234/71/104 240/72/108 246/74/112",
    "32/232/156 38/233/162 44/233/168 50/234/174 56/235/180",
    "0/255/178 10/255/181 20/255/184 30/255/187 40/255/190",
    "210/0/51 220/0/54 230/0/56 240/0/58 250/0/61",
)
PATHS = [("chromium", "Opaque"), ("firefox", "Opaque"), ("webkit", "Opaque")]
PATHS += [("chromium", "WebGPU"), ("chromium", "WebGL 2")] * 2


def check_record(filename, version, old):
    lines = (HERE / filename).read_text().splitlines()
    assert [s for s in lines if s.startswith("glassloom-")] == [version, version]
    assert any("vendor: 'apple'" in s and "isFallbackAdapter: false" in s for s in lines)
    assert any("ANGLE Metal Renderer: Apple M" in s for s in lines)
    assert any("SwiftShader" in s for s in lines)
    status = "as expected before the fix" if old else "passed"
    expected = [
        f"{engine} {backend} 44 browser preference changes {status} including 24 interrupted paints on five plates"
        for engine, backend in PATHS
    ]
    assert [s for s in lines if "browser preference changes" in s] == expected
    stale = []
    for mode in ("suspend", "revoke", "loss"):
        for i in (1, 2, 3, 0):
            stale.append(f"stale {mode} {STANDARD[i]} actual {PALETTES[i-1]} expected {PALETTES[i]}")
    assert [s for s in lines if s.startswith("stale ")] == (stale * len(PATHS) if old else [])


def contrast(palette):
    def luminance(value):
        channel = int(value) / 255
        linear = channel / 12.92 if channel <= .04045 else ((channel + .055) / 1.055) ** 2.4
        return linear + .05

    for row in palette.split():
        face, primary, secondary = map(luminance, row.split("/"))
        for ink in (primary, secondary):
            yield max(face, ink) / min(face, ink)


def main():
    before, after = "glassloom-84a05e662ce0ac94", "glassloom-f45bd1de55732ca7"
    check_record("before.txt", before, True)
    check_record("after.txt", after, False)
    print("84 stale transfers before, zero after. Seven paths with 24 interruptions and 20 stopped updates each.")
    for mode, palette in zip(STANDARD, PALETTES, strict=True):
        ratios = list(contrast(palette))
        assert len(ratios) == 10 and min(ratios) >= 4.5
        print(mode, "minimum solid ink contrast", round(min(ratios), 4))
    folder = HERE / "apple"
    assert json.loads((folder / "capture.json").read_text())["package"] == after
    motion = runpy.run_path(str(SCRIPTS / "verify-material-motion.py"))
    report = motion["grade"](folder, apple=True)
    assert report == json.loads((folder / "results.json").read_text())
    print(sum(row["labels"] for row in report.values()), "moving-background labels passed")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with Python assertions enabled.")
    main()

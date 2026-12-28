"""Regrade the checked-in Windows 11 ARM64 live windows and interactive desktop."""

import json
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
PORT = ROOT / "ports/windows"
EVIDENCE = ROOT / "evidence/windows/arm64"
DESKTOP = EVIDENCE / "desktop"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def check(script, *args):
    subprocess.run([sys.executable, "-B", script, *args], cwd=ROOT, check=True)


def renderers():
    folder = EVIDENCE / "live"
    probe = runpy.run_path(str(PORT / "verify-live-window.py"))
    for method, prefix, name in (("compare", "", "comparison"), ("stress_pair", "stress-", "stress")):
        measured = probe[method](folder / (prefix + "virtio"), folder / (prefix + "warp"))
        assert measured == read(folder / (name + ".json")), name
    for label, mode in (("virtio", "adapter"), ("warp", "warp")):
        bare = read(folder / f"device-{label}/report.json")
        live = read(folder / f"stress-{label}/report.json")
        assert bare["schema"] == 1 and bare["mode"] == "device-only"
        assert bare["requested"] == live["requested"] == mode and bare["adapter"] == live["adapter"]
        assert bare["architecture"] == live["architecture"] == "aarch64"
        assert [row["cycle"] for row in bare["cycles"]] == list(range(1, 101))
        assert bare["idleMs"] == 20 and bare["finalWaitMs"] == 1000
        first = bare["cycles"][0]["settled"]
        assert first == bare["firstSettledHandles"]
        delta = bare["finalHandles"] - first
        assert delta == bare["growthAfterWarmup"]
        full = [row["resources"]["handles"] for row in live["cycles"]]
        print(f"{label} handle change after warmup, device only {delta:+}, full recovery {full[-1]-full[0]:+}")
    for browser in ("virtio", "swiftshader"):
        check(PORT / "edge/verify-touch.py", EVIDENCE / f"edge/{browser}-touch")


def table():
    study = runpy.run_path(str(ROOT / "scripts/verify-table.py"))
    source = study["ROOT"] / "mac/light/swiftui"
    folder = DESKTOP / "table"
    states = study["verify"](folder, source, "windows")
    assert states == read(folder / "results.json")
    # The six group checkpoints were archived separately from the single-row edits.
    with TemporaryDirectory() as tmp:
        reference = Path(tmp)
        swift = read(study["ROOT"] / "groups.json")["table"]["swiftui"]
        (reference / "groups.json").write_text(json.dumps(swift), encoding="utf-8")
        shutil.copyfile(source / "edits.json", reference / "edits.json")
        groups = study["verify_groups"](folder, reference, "windows", 1, False)
    assert groups == read(folder / "group-results.json")
    print("Table", states["observations"], "states,", len(states["edits"]), "edits,", len(groups), "group states")


def controls():
    check(PORT / "verify-surface.py", DESKTOP / "surface", "--check-recorded")
    ranges = runpy.run_path(str(ROOT / "scripts/verify-ranges.py"))
    ranges["verify"](DESKTOP / "ranges")
    ranges["verify_touch"](DESKTOP / "touch")
    ranges["verify_pen"](DESKTOP / "pen")
    check(PORT / "edit_ime.py", DESKTOP / "ime")
    check(PORT / "direction_access.py", "--check-recorded", DESKTOP / "mixed-text")
    check(PORT / "direction_access.py", "--dpi", "--check-recorded", DESKTOP / "text-dpi")
    for study in ("navigation", "actions"):
        check("scripts/verify-windows-library.py", study, DESKTOP / study, "--check-recorded")
    check("scripts/verify-library-settings.py", DESKTOP / "library", "--windows", "--check-recorded")
    check("scripts/verify-library-accessibility.py", DESKTOP / "accessibility", "--check-recorded",
          "--navigation", DESKTOP / "navigation", "--actions", DESKTOP / "actions")
    check("scripts/verify-library-settings-access.py", DESKTOP / "settings-access", "--check-recorded")
    quick = runpy.run_path(str(ROOT / "scripts/verify-library-settings-fast-close.py"))
    folder = DESKTOP / "settings-fast-close"
    assert quick["grade"](folder, "windows", 1, "light") == read(folder / "results.json")
    check(PORT / "touch_checks.py", DESKTOP / "contacts")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without Python optimization so all evidence checks are active.")
    renderers()
    table()
    controls()

"""Compare Web Capture actions and frame handoffs with recorded Mac observations."""

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "evidence/verification"
SAVED = ROOT / "status-web"


def native(name):
    rows = json.loads((ROOT / f"status-mac/{name}.json").read_text())
    return {row["step"]: row for row in rows}


def verify(path, *, before=False, package_only=False):
    menu = native("menu")
    panel = native("panel")
    lightbox = native("glassloom")
    report = json.loads(path.read_text())
    assert report["module"].startswith("glassloom-") and len(report["module"]) == 26
    hosts = ["package"] if before or package_only else ["package", "Lightbox"]
    runs = report["runs"]
    assert [(r["engine"], r["host"], r["touch"]) for r in runs] == [
        (engine, host, touch)
        for engine in ("chromium", "firefox", "webkit")
        for host in hosts
        for touch in (False, True)
    ]
    assert "menu" not in lightbox["deactivate-menu"]
    assert "window" not in panel["deactivate-panel"] and "window" not in panel["close-panel"]
    for r in runs:
        assert r["commands"] == menu["skip"]["commands"] == lightbox["skip"]["commands"]
        assert r["enabled"] == menu["skip"]["enabled"] == lightbox["skip"]["enabled"]
        assert [r["highlighted"]] == menu["skip"]["selected"] == lightbox["skip"]["selected"]
        assert r["buttons"] == ["Next device", "Done"]
        for button in r["buttons"]:
            assert button in panel["panel"] and button in lightbox["panel"]
        assert r["edits"] == "xx" and r["departures"] >= 2
        assert r["menuLeftOpen"] is before and r["panelLeftOpen"] is before
        if r["host"] == "package":
            assert r["panelAfterToggle"] is before
        if not before:
            assert r["imports"] == 1
        if r["touch"]:
            assert r["commandHeight"] >= 44
            assert len(r["panelHeights"]) == 2 and min(r["panelHeights"]) >= 44
    return len(runs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, help="Also check an extracted ZIP replay")
    args = parser.parse_args()
    before = verify(SAVED / "before.json", before=True)
    after = verify(SAVED / "results.json")
    print(f"Verified {before} previous failures and {after} passing browser runs.")
    if args.package:
        count = verify(args.package, package_only=True)
        print(f"Verified {count} ZIP runs against the Mac actions.")

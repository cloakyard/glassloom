"""Regrade browser-routed button presses and the companion simulator receipts."""
import json
from pathlib import Path

from PIL import Image

PROOF = Path(__file__).resolve().parents[1] / "evidence/verification/button-ownership"
VALID = {"plain", "same", "fresh"}
REVOKED = {"disabled", "inert", "hidden", "aria", "escape", "pagehide", "cancel"}
HANDOFF = {"reentry", "outside", "return", "retry", "pointerTakesOver", "spaceTakesOver", "explicit", "fresh"}
NATIVE = ["native", "submit"]


def check_button(record):
    assert set(record) == VALID | REVOKED
    for key, row in record.items():
        accepted = key in VALID
        assert row["pressure"] == [1, int(accepted), 0], (key, row)
        assert row["actions"] == (NATIVE if accepted else []), (key, row)


def browser():
    before, after = [json.loads((PROOF / f"{name}.json").read_text()) for name in ("before", "after")]
    assert before.keys() == after.keys() == {"webkit", "firefox", "chromium"}
    for engine, data in after.items():
        assert data["version"] == before[engine]["version"]
        for variant in ("navigation", "standalone"):
            tests = data[variant]
            inputs = {"mouse", "space", "touch"} if engine == "chromium" else {"mouse", "space"}
            assert tests.keys() == inputs | {"handoff"}
            old = before[engine][variant]
            for kind in inputs:
                assert all(old[kind][k]["actions"] == NATIVE for k in REVOKED | VALID)
                check_button(tests[kind])
            assert old["handoff"]["return"] == NATIVE * 3
            assert tests["handoff"].keys() == HANDOFF
            for key, events in tests["handoff"].items():
                expected = [] if key == "outside" else ["explicit", "submit"] if key == "explicit" else NATIVE
                assert events == expected, (engine, variant, key, events)
    print("98 stale releases blocked, 42 valid submissions, 48 handoff and re-entry checks")


def simulator():
    cases = {"testContextMenu", "testDialogs", "testToolbar", "testGlassButton", "testToolbarSpacing", "testRowActions"}
    for model, platform, scale in (("iPhone", "iOS", 3), ("iPad", "iPadOS", 2)):
        root = PROOF / model
        data = json.loads((root / "interactions.json").read_text())
        captures = json.loads((root / "screenshots.json").read_text())
        for mode in ("light", "dark"):
            run = data["modes"][mode]
            assert run["matchingConditions"] and run["status"] == 0 and not run["automationWarnings"]
            assert run["tests"] == dict.fromkeys(cases, "Passed")
            for case in cases:
                info = run["conditions"][case]
                assert info["platform"] == platform and info["appearance"] == mode and info["scale"] == scale
                assert info["page"] == data["plan"][case]["page"] and info["os"] == "Version 27.3 (Build 24C64)"
                assert not any(info[key] for key in ("reduceMotion", "increaseContrast", "reduceTransparency"))
            assert len(set(captures[mode])) == len(captures[mode]) == 6
            for shot in captures[mode]:
                info = run["conditions"][shot.split()[0]]
                with Image.open(root / mode / shot) as frame:
                    assert frame.size == (info["width"] * scale, info["height"] * scale), shot
                    frame.verify()
    print("24 matched SwiftUI XCTest runs and 24 full-size attachments")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable Python assertions")
    browser()
    simulator()

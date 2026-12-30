#!/usr/bin/env python3
"""Verify real Windows notification clicks against the resulting Lightbox actions."""
import argparse
import json
from pathlib import Path
import re

ARCHIVE = Path(__file__).resolve().parents[1] / "evidence/verification/status-windows"


def check(session, actions):
    if not re.fullmatch(r"[0-9]{5}\.[0-9]+", session["build"]) or session["dpi"] != 96:
        raise ValueError("Expected Windows at 96 DPI")
    off = [False, False]
    enabled = [True, False]
    focus = [True, True]
    closed = {"Capture": focus}
    scanner = {**closed, "Take Photo": off, "Scan Document": enabled, "Add Sketch": off}
    tablet = {**closed, "Take Photo": enabled, "Scan Document": off, "Add Sketch": enabled}
    panel = {"Capture": enabled, "Next device": focus, "Done": enabled}
    offline = {**closed, "Take Photo": off, "Scan Document": off, "Add Sketch": off}
    expected = [
        ("start", closed),
        ("left", scanner),
        ("scan-focus", {**scanner, "Capture": enabled, "Scan Document": focus}),
        ("scan", closed),
        ("right", panel),
        ("device", panel),
        ("escape", closed),
        ("right-menu", tablet),
        ("sketch-focus", {**tablet, "Capture": enabled, "Add Sketch": focus}),
        ("sketch", closed),
        ("offline", offline),
        ("offline-return", offline),
        ("offline-escape", closed),
        ("teardown", offline),
    ]
    steps = [dict(step=name, controls=controls) for name, controls in expected]
    if json.dumps(session["steps"], sort_keys=True) != json.dumps(steps, sort_keys=True):
        raise ValueError("Unexpected command availability, focus or dismissal")
    if session["removed"] is not True:
        raise ValueError("Icon survived notification owner")
    if actions.splitlines() != [
        "registered\tScanner\tStandard\t0",
        "Field record\tScanner\tStandard\t1",
        "style\tScanner\tStandard\t1",
        "device\tTablet\tStandard\t1",
        "style\tTablet\tStandard\t1",
        "Contour study\tTablet\tStandard\t2",
        "device\tOffline\tStandard\t2",
    ]:
        raise ValueError("Registration, imports or source changes differ")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?", default=ARCHIVE)
    folder = parser.parse_args().folder
    check(json.loads((folder / "session.json").read_bytes()),
          (folder / "actions.tsv").read_text(encoding="utf-8-sig"))
    print("Verified five Windows tray clicks, 14 focus states, two local imports and icon removal.")

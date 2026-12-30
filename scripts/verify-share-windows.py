#!/usr/bin/env python3
"""Check native flyout ownership, local URL copy, callback timing and focus."""
import argparse
import json
from pathlib import Path
import re

ARCHIVE = Path(__file__).resolve().parents[1] / "evidence/verification/share-windows"
URL = "https://example.org/trails?bay=west&stop=jetty#sunset"


def check(report):
    if not re.fullmatch(r"[0-9]{5}\.[0-9]+", report["build"]) or report["dpi"] != 96:
        raise ValueError("Expected the Windows 11 study at 96 DPI")
    expected = []
    events = []
    for mode in ("l", "t", "copy", "t", "escape-link", "escape-text"):
        index = 2 if mode in ("t", "escape-text") else 3
        events.append(f"postcard {index} Cancelled")
        expected.append(dict(
            mode=mode, opened=True, flyout="SharePickerCloseButton",
            openAfterEscape=2 if mode.startswith("escape-") else 0, dismissal="Close",
            preview=URL if index == 3 else None,
            copied=URL if mode == "copy" else None,
            beforeCount=len(events) - 1, returned=True, enabled=True,
            events=list(events),
        ))
    if json.dumps(report["cases"], sort_keys=True) != json.dumps(expected, sort_keys=True):
        raise ValueError("Wrong preview, early completion, missed copy or failed focus return")
    if report["events"] != events:
        raise ValueError("Unexpected callback after the last close")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session", type=Path, nargs="?", default=ARCHIVE / "session.json")
    args = parser.parse_args()
    check(json.loads(args.session.read_text(encoding="utf-8-sig")))
    print("Verified six Windows Close cancellations, exact copy and focus returns. Escape left both flyouts open.")

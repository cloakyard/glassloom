#!/usr/bin/env python3
"""Check Windows flyout ownership, local copy, receiver payload, callbacks and focus."""
import argparse
import json
from pathlib import Path
import re

ARCHIVE = Path(__file__).resolve().parents[1] / "evidence/verification/share-windows"
URL = "https://example.org/trails?bay=west&stop=jetty#sunset"
TEXT = "Meet at the jetty at 7 • bring tea & a map."
STUDIES = {
    "session": ("l", "t", "copy", "t", "escape-link", "escape-text"),
    "keyboard": ("escape-link", "escape-text"),
    "delivery": ("receive-link", "receive-text", "l", "receive-text", "receive-link", "t"),
}


def check_motion(report, study):
    if report["animations"] is not (study != "reduced") or report["restored"] is not True:
        raise ValueError("Unexpected Windows client animation setting")
    moving = study == "motion"
    closed = [242, 242, 460]
    opened = [155, 71, 276]
    callbacks = []
    samples = []
    settled = []
    if len(report["cases"]) != 4:
        raise ValueError("Expected two cycles each for text and URL")
    for case, mode in zip(report["cases"], "tltl"):
        callbacks.append(f"postcard {2 if mode == 't' else 3} Cancelled")
        if case["mode"] != mode or case["returned"] is not True or case["events"] != callbacks:
            raise ValueError("Unexpected cancellation, focus or review")
        for direction, first, last in (("opened", closed, opened), ("closed", opened, closed)):
            frames = case[direction]
            if (len(frames) < 3 or frames[0] != [0, *first] or frames[-1][0] < 950
                    or frames[-2][1:] != last or frames[-1][1:] != last):
                raise ValueError(f"{direction} missed a resting frame")
            for left, right in zip(frames, frames[1:]):
                if (len(right) != 4 or right[0] <= left[0]
                        or any(type(x) is not int for x in right)
                        or not 0 <= right[2] <= 255):
                    raise ValueError("Invalid screen sample or time")
                for column in (1, 3):
                    if (right[column] - left[column]) * (last[column-1] - first[column-1]) < 0:
                        raise ValueError("Reversed backdrop or sheet edge")
            count = len({frame[3] for frame in frames}) - 2
            if moving:
                if (count < 6 or len({frame[1] for frame in frames}) < 8
                        or not 200 <= frames[-2][0] <= 550):
                    raise ValueError("Sheet jumped, stalled or failed to animate the backdrop")
            elif len(frames) != 3:
                raise ValueError("Unexpected travel in a stationary replay")
            samples.append(count)
            settled.append(frames[-2][0])
    if report["events"] != callbacks:
        raise ValueError("Extra completion")
    return f"{min(samples)}–{max(samples)} intermediate positions, settled in {min(settled)}–{max(settled)} ms"


def check(report, study="session"):
    if not re.fullmatch(r"[0-9]{5}\.[0-9]+", report["build"]) or report["dpi"] != 96:
        raise ValueError("Expected the Windows 11 study at 96 DPI")
    if study in ("motion", "reduced", "before"):
        return check_motion(report, study)
    expected = []
    events = []
    for mode in STUDIES[study]:
        index = 2 if mode == "t" or mode.endswith("-text") else 3
        received = mode.startswith("receive-")
        outcome = "HandedOff" if received else "Cancelled"
        events.append(f"postcard {index} {outcome}")
        expected.append(dict(
            mode=mode, opened=True, flyout="SharePickerCloseButton",
            openAfterEscape=2 if mode.startswith("escape-") else 0,
            dismissal="Postcard Receipt" if received else "Close",
            preview=URL if index == 3 else None,
            copied=URL if mode == "copy" else None,
            beforeCount=len(events) - 1, returned=True, enabled=True,
            events=list(events),
        ))
        if study == "delivery":
            expected[-1]["reenabled"] = len(events)
        if study == "keyboard":
            expected[-1]["keyCycles"] = 2
        if received:
            expected[-1].update(receivedText=URL if index == 3 else TEXT,
                                receivedLink=URL if index == 3 else "")
    if json.dumps(report["cases"], sort_keys=True) != json.dumps(expected, sort_keys=True):
        raise ValueError("Unexpected preview, payload, callback or focus state")
    if report["events"] != events:
        raise ValueError("Unexpected callback after the last close")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session", type=Path, nargs="?")
    parser.add_argument("--delivery", type=Path)
    parser.add_argument("--keyboard", type=Path)
    for name in ("motion", "reduced", "before"):
        parser.add_argument("--" + name, type=Path)
    args = parser.parse_args()
    paths = vars(args)
    if not any(paths.values()):
        paths = {name: ARCHIVE / f"{name}.json" for name in paths}
    for name, path in paths.items():
        if path:
            result = check(json.loads(path.read_text(encoding="utf-8-sig")), name)
            if result:
                print(f"Windows {name} · {result}")
            else:
                print(f"Verified {len(STUDIES[name])} Windows {name} cases, including callbacks and focus returns.")

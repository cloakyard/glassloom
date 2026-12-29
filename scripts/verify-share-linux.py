#!/usr/bin/env python3
"""Verify Postcard's reader, portal chooser, handoff and focus on Linux."""

import argparse
import json
import re
from pathlib import Path

RECORD = Path(__file__).resolve().parents[1] / "evidence/verification/share-linux"
READY = {"focused": True, "enabled": True, "role": "button"}
BUSY = {"focused": False, "enabled": False, "role": "button"}
DRAFTS = {
    "t": ("Text", "Meet at the jetty at 7 • bring tea & a map."),
    "l": ("example.org", "https://example.org/trails?bay=west&stop=jetty#sunset"),
}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def check(rows, *, denied=False, parent=True):
    plan = (
        [("t", None), ("l", None)]
        if denied
        else [("t", None), ("t", "A"), ("l", "B"), ("l", None)]
    )
    if len(rows) != len(plan):
        raise ValueError(f"Expected {len(plan)} reviews, got {len(rows)}")
    received = []
    for i, (row, (item, handler)) in enumerate(zip(rows, plan)):
        outcome = "Unavailable" if denied else "Cancelled"
        expected = {
            "item": item,
            "handler": handler,
            "active": "Postcard",
            "returned": READY,
        }
        if not denied:
            expected.update(
                waiting=BUSY,
                transient=parent,
                choices=["Glassloom Draft A", "Glassloom Draft B"],
            )
            row = dict(row, choices=sorted(row["choices"]))
        if handler:
            outcome = "HandedOff"
            expected["external"] = "Local draft " + handler
            subject, body = DRAFTS[item]
            received.append(
                {"id": handler, "fields": {"subject": [subject], "body": [body]}}
            )
        expected.update(
            received=received, outcome=f"postcard {2 if item == 't' else 3} {outcome}"
        )
        if json.dumps(row, sort_keys=True) != json.dumps(expected, sort_keys=True):
            raise ValueError(f"Review {i + 1}: expected {expected}, received {row}")


def refusals(log):
    # A missing portal also yields Unavailable. Require evidence that the
    # desktop actually rejected the calls, without recording host PIDs or paths.
    fields = ("type", "interface", "member", "destination")
    result = []
    for line in log.splitlines():
        if not line.startswith("dbus-daemon[") or "Rejected send message" not in line:
            continue
        values = dict(re.findall(r'(\w+)="([^"]*)"', line))
        if values.get("interface") == "org.freedesktop.portal.OpenURI":
            result.append({key: values[key] for key in fields})
    return result


def check_bus(events):
    expected = {
        "type": "method_call",
        "interface": "org.freedesktop.portal.OpenURI",
        "member": "OpenURI",
        "destination": "org.freedesktop.portal.Desktop",
    }
    if events != {"normal": [], "denied": [expected, expected]}:
        raise ValueError(
            "Expected two OpenURI policy refusals only on the restricted bus"
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--captures", type=Path, help="output of scripts/check-share-linux"
    )
    live = parser.parse_args().captures
    check(read(RECORD / "before.json"), parent=False)
    host = read(live / "normal/host.json" if live else RECORD / "host.json")
    if not live and (host["os"], host["machine"]) != ("Ubuntu 26.10", "aarch64"):
        raise ValueError("Unexpected reference machine")
    for key, value in {
        "backend": "X11",
        "display": "Xvfb",
        "input": "xdotool",
        "accessibility": "AT-SPI",
    }.items():
        if host[key] != value:
            raise ValueError(f"Expected {key}={value}")
    if not (
        host["portal"]
        and host["gtk"]
        and "lvp_icd" in host["driver"]
        and re.fullmatch("[0-9a-f]{64}", host["binary"])
    ):
        raise ValueError("Missing portal, software driver or binary provenance")
    events = {}
    for mode in ("normal", "denied"):
        rows = read(live / mode / "result.json" if live else RECORD / f"{mode}.json")
        check(rows, denied=mode == "denied")
        if live:
            if read(live / mode / "host.json") != host:
                raise ValueError("Both runs must use the same binary and environment")
            events[mode] = refusals((live / mode / "session.log").read_text())
            log = (live / mode / "app.log").read_text().splitlines()
            if [line for line in log if line.startswith("postcard ")] != [
                row["outcome"] for row in rows
            ]:
                raise ValueError("Each request must complete exactly once")
            if (
                "Failed to associate portal window"
                in (live / mode / "gtk.log").read_text()
            ):
                raise ValueError("Chooser lost its parent")
    check_bus(events if live else read(RECORD / "bus.json"))
    print(
        "Linux ShareLink passed 4 chooser parents, 2 drafts, 2 cancellations, 2 denials and 6 focus returns"
    )


if __name__ == "__main__":
    main()

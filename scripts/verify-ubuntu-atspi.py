#!/usr/bin/env python3
"""Verify saved check-ubuntu-atspi.py results without a guest, D-Bus or PyGObject."""
import argparse
import json
from pathlib import Path
import re


CONTROLS = {"switch": ("Soundings", "toggle button"), "slider": ("Glass strength", "slider")}
CLIENTS = ("wayland", "xwayland")
CHANGES = [(None, 50), (73, 75), (0, 0), (5, 5), (100, 100), (95, 95), (50, 50)]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique_fields(pairs):
    record = {}
    for key, value in pairs:
        require(key not in record, f"duplicate field {key!r}")
        record[key] = value
    return record


def verify_control(row, name):
    control = row["control"]
    require(row.get("status") == "passed" and "error" not in row, f"{name} failed or incomplete")
    require((row.get("label"), row.get("role")) == CONTROLS[control], f"{name} unexpected label or role")
    require(type(row.get("initiallyFocused")) is bool and row.get("focused") is True, f"{name} missing focus")
    if control == "switch":
        require(row.get("actions") == ["click"], f"{name} invalid switch action")
        for key, expected in (("states", [False, True, False]), ("callbacks", [True, False])):
            actual = row.get(key)
            require(actual == expected and all(type(x) is bool for x in actual), f"{name} incorrect {key}")
    else:
        limits = row.get("limits")
        require(limits == [0, 100, 5] and all(type(x) in (int, float) for x in limits), f"{name} invalid limits")
        changes = row.get("changes")
        require(isinstance(changes, list) and len(changes) == len(CHANGES), f"{name} incomplete slider trace")
        for i, (step, (request, value)) in enumerate(zip(changes, CHANGES)):
            # None marks the initial read. Preserve a real zero request and
            # reject JSON booleans even though Python treats False as zero.
            require(isinstance(step, dict) and step == {"request": request, "value": value}
                    and type(step["request"]) is type(request) and type(step["value"]) in (float, int),
                    f"{name} unexpected slider change at index {i}")


def verify(path):
    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_fields)
    require(isinstance(data, dict) and data.get("status") == "passed" and "error" not in data,
            "AT-SPI run failed or incomplete")
    require(isinstance(data.get("system"), str) and data["system"].startswith("Ubuntu ")
            and data.get("machine") == "aarch64" and data.get("session") == "wayland"
            and isinstance(data.get("desktop"), str) and "GNOME" in data["desktop"].split(":"),
            "expected an Ubuntu ARM64 GNOME Wayland session")
    drivers = data.get("driverFiles")
    require(data.get("softwareVulkanRequested") is True and isinstance(drivers, list) and drivers
            and all(isinstance(d, str) and d.endswith(".json") and d == Path(d).name for d in drivers),
            "missing software Vulkan request or driver filenames")
    hashes = data.get("binarySha256")
    require(isinstance(hashes, dict) and hashes.keys() == CONTROLS.keys()
            and all(isinstance(h, str) and re.fullmatch("[0-9a-f]{64}", h) for h in hashes.values())
            and len(set(hashes.values())) == 2, "expected distinct switch and slider binary hashes")
    pending = {(client, control) for client in CLIENTS for control in CONTROLS}
    require(isinstance(data.get("results"), list), "missing AT-SPI results")
    for row in data["results"]:
        require(isinstance(row, dict) and row.get("client") in CLIENTS and row.get("control") in tuple(CONTROLS),
                "unknown client or control")
        pair = row["client"], row["control"]
        require(pair in pending, f"duplicate AT-SPI result {pair}")
        pending.remove(pair)
        verify_control(row, " ".join(pair))
    require(not pending, f"missing AT-SPI results {sorted(pending)}")
    return dict(status="passed", clients=CLIENTS, focusedControls=len(data["results"]),
                switchCallbacks=2 * len(CLIENTS), sliderWrites=(len(CHANGES) - 1) * len(CLIENTS))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(verify(args.report), indent=2))
    except (OSError, ValueError) as error:
        raise SystemExit(f"AT-SPI verification failed — {error}") from error


if __name__ == "__main__":
    main()

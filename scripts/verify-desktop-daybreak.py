#!/usr/bin/env python3
"""Check mounted macOS Daybreak captures or collect a new hidden-window comparison."""

import argparse
import json
import runpy
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
native = ROOT / "reference/interaction"
guest = runpy.run_path(str(ROOT / "scripts/verify-daybreak-guests.py"))


CLOCK = {
    "mode": "daybreak",
    "steps": [
        "dawn",
        "play 396 334",
        "paused 484 334",
        "held wait 750",
        "resume 396 334",
        "settled wait 1450",
        "restart 396 334",
        "reduce 660 334",
        "manual 132 334",
    ],
}


def clock(folder, theme, native):
    frames = guest["read"](folder / "states.json")
    assert [r["step"] for r in frames] == [line.split()[0] for line in CLOCK["steps"]]
    times = {}
    locations = {}
    held = None
    for row in frames:
        guest["buttons"](row, "mac")
        assert row["scale"] == 2 and row["appearance"].lower() == theme
        assert not row["contrast"] and not row["reduced"]
        name = row["step"]
        status = row["status"]
        elapsed = status["elapsed"]
        times[name] = elapsed
        assert status["label"] == (
            "First light"
            if elapsed < 450
            else "High noon"
            if elapsed < 900
            else "Afterglow"
        )
        assert status["reduce"] == (name in ("reduce", "manual"))
        picture = guest["BASE"]["pixels"](folder / row["image"], 2)
        value = native["samples"][elapsed][0]
        x, y = guest["BASE"]["center"](picture, 2, name)
        assert (
            abs(x - 112 - value * 240) < 0.8 and abs(y - 80 - abs(1 - value) * 78) < 0.8
        ), (name, elapsed, x, y, value)
        locations[name] = [x, y]
        if name == "paused":
            held = picture[:608]
        if name == "held":
            assert held is not None and (picture[:608] == held).all()
    assert (
        times["dawn"]
        == 0
        < times["play"]
        < times["paused"]
        == times["held"]
        < times["resume"]
        < times["settled"]
        == 1200
    )
    assert 0 < times["restart"] < 1200 == times["reduce"] and times["manual"] == 600
    return {"elapsed": times, "centers": locations, "buttons": 16 * len(frames)}


def capture(out, tmp):
    import fcntl

    inspector = runpy.run_path(str(ROOT / "scripts/inspect-macos.py"))
    out.mkdir(parents=True)
    swift = tmp / "reference"
    subprocess.run(
        [
            "swiftc",
            "-parse-as-library",
            "-D",
            "DAYBREAK_OFFSCREEN",
            native / "DaybreakReference.swift",
            "-o",
            swift,
        ],
        check=True,
    )
    subprocess.run([swift, out / "swiftui"], check=True)
    cache = inspector["CACHE"]
    cache.mkdir(exist_ok=True)
    with (cache / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        folder = "crates/glassloom/examples/"
        _, files = inspector["sources"](
            {
                folder + "daybreak_replay.rs": native / "DaybreakReplay.rs",
                folder + "control_replay.rs": native / "ControlReplay.rs",
                folder + "daybreak/scene.rs": ROOT / folder / "daybreak/scene.rs",
            }
        )
        for file in ("EdgeAppearance.m", "ControlPeers.m"):
            files["crates/glassloom/src/button_access.m"] += (
                b"\n" + (native / file).read_bytes()
            )
        inspector["prepare"](files, sys.stderr)
        messages = subprocess.check_output(
            [
                "cargo",
                "build",
                "--locked",
                "--quiet",
                "-p",
                "glassloom",
                "--example",
                "daybreak_replay",
                "--message-format=json-render-diagnostics",
            ],
            cwd=cache / "workspace",
            text=True,
        ).splitlines()
        (binary,) = [
            m["executable"]
            for m in map(json.loads, messages)
            if m.get("executable") and m["target"]["name"] == "daybreak_replay"
        ]
        copy = tmp / "mac-binary"
        shutil.copy(binary, copy)
    for theme in ("light", "dark"):
        for case in guest["plan"]():
            record(copy, theme, case, tmp / theme / case["mode"])
        record(copy, theme, CLOCK, tmp / theme / "clock")
        guest["compact"](tmp / theme, out / theme, ("daybreak", "elastic", "clock"))


def record(binary, theme, case, folder):
    folder.mkdir(parents=True)
    position = None
    lines = []
    for step in case["steps"]:
        name, *args = step.split()
        if args:
            if args[0] == "invoke":
                args[0] = "ax"
            if args[0] == "release":
                assert position is not None
                args.extend(position)
                position = None
            if args[0] in ("move", "hold"):
                position = args[1:]
            if args[0] != "wait":
                args += ["wait", "210"]
        lines.append(":".join([name, *args]))
    prefix = case["mode"] + " state "
    cmd = [binary, theme, "\n".join(lines), "--daybreak-study"]
    if case["mode"] == "elastic":
        cmd.append("--elastic")
    data = subprocess.check_output(cmd, cwd=folder, text=True, timeout=90)
    output = data.splitlines()
    (folder / "app.log").write_text(data)
    states = []
    for line in output:
        if line.startswith(prefix):
            current = json.loads(line[len(prefix) :])
        elif line == "daybreak observed":
            states.append(current)
    frames = json.loads(output[-1])
    for row, state in zip(frames, states, strict=True):
        row["status"] = state
        del row["state"]
    (folder / "states.json").write_text(json.dumps(frames, indent=2) + "\n")


def verify(folder):
    reference = guest["read"](folder / "swiftui/motion.json")
    assert reference["scale"] == 2
    assert not any(
        reference[k] for k in ("reduceTransparency", "reduceMotion", "increaseContrast")
    )
    results = {"os": reference["os"], "references": guest["references"]()}
    for theme in ("light", "dark"):
        results[theme] = guest["verify"](
            folder / theme, "mac", theme, folder / "swiftui"
        )
        results[theme]["clock"] = clock(folder / theme / "clock", theme, reference)
    return results


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions must be enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--capture",
        type=Path,
        help="Collect new captures on macOS into a new directory",
    )
    args = parser.parse_args()
    if args.capture:
        with tempfile.TemporaryDirectory() as tmp:
            capture(args.capture.resolve(), Path(tmp))
    print(json.dumps(verify(args.capture or guest["ARCHIVE"] / "mac"), indent=2))

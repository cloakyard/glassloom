#!/usr/bin/env python3
"""Run the existing Linux contact fixtures on both clients of a live GNOME Wayland session."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import time

SCRIPTS = Path(__file__).resolve().parent
STUDIES = ("splits", "nested", "menu", "navigation", "table", "targets", "rows", "edit")


def capture(binary, dest, study, backend):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GLASS_TOUCH_")}
    env["RUST_LOG"] = "gpui_renderer_wgpu=info"
    env["RUST_LOG_STYLE"] = "never"
    args = [str(binary), "--desktop"]
    if backend == "wayland":
        del env["DISPLAY"]
    else:
        del env["WAYLAND_DISPLAY"]
        args.append("--x11")
    if study != "splits":
        value = "1"
        if study in ("targets", "rows", "edit"):
            value = subprocess.check_output(
                [sys.executable, "-B", SCRIPTS / f"{study}_touch.py"], text=True).strip()
        env["GLASS_TOUCH_" + study.upper()] = value
    stem = backend + ("" if study == "splits" else "-" + study)
    print("Running", stem, flush=True)
    log = dest / (stem + ".log")
    with log.open("wb") as err:
        run = subprocess.run(args, env=env, stdout=subprocess.PIPE, stderr=err, timeout=180)
    run.check_returncode()
    report = json.loads(run.stdout)
    adapter = re.findall(r'Selected GPU adapter: "(.+)" \((\w+)\)', log.read_text())
    if not adapter or len(set(adapter)) != 1:
        raise ValueError(f"unconfirmed adapter for {stem}, see {log}")
    path = dest / (stem + ".json")
    path.write_bytes(run.stdout)
    return dict(file=path.name, sha256=hashlib.sha256(run.stdout).hexdigest(),
                client=backend, scale=report["scale"], adapter=adapter[0][0],
                graphics=adapter[0][1])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path, help="path to the fixture_touch executable")
    parser.add_argument("out", type=Path, help="a new directory for reports and diagnostic logs")
    parser.add_argument("--studies", nargs="+", choices=STUDIES, default=STUDIES)
    args = parser.parse_args()
    if (os.getenv("XDG_SESSION_TYPE") != "wayland" or "GNOME" not in os.getenv("XDG_CURRENT_DESKTOP", "").split(":")
            or not os.getenv("WAYLAND_DISPLAY") or not os.getenv("DISPLAY")
            or "ZED_HEADLESS" in os.environ or "WAYLAND_SOCKET" in os.environ):
        parser.error("Run in a GNOME Wayland terminal with Wayland and XWayland available.")
    if os.getenv("GLASSLOOM_SOFTWARE_VULKAN") != "1" or not os.getenv("VK_DRIVER_FILES"):
        parser.error("Run with scripts/ubuntu-software-vulkan and a freshly prepared Linux build.")
    if len(set(args.studies)) != len(args.studies):
        parser.error("Specify each study once.")
    binary = args.binary.resolve(strict=True)
    args.out.mkdir(parents=True)
    session = dict(system=platform.freedesktop_os_release()["PRETTY_NAME"], kernel=platform.release(),
                   machine=platform.machine(), desktop=os.environ["XDG_CURRENT_DESKTOP"],
                   session=os.environ["XDG_SESSION_TYPE"],
                   binarySha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                   studies=list(args.studies), captures=[], failures=[])
    for study in args.studies:
        for backend in ("wayland", "xwayland"):
            # GNOME can deny focus if a new XWayland window maps while
            # the previous window is closing. This pause is outside replay.
            if session["captures"] or session["failures"]:
                time.sleep(0.75)
            try:
                session["captures"].append(capture(binary, args.out, study, backend))
            except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
                print(f"{backend} {study} failed: {exc}", file=sys.stderr, flush=True)
                failure = dict(client=backend, study=study, error=type(exc).__name__)
                if isinstance(exc, subprocess.CalledProcessError):
                    failure["returncode"] = exc.returncode
                session["failures"].append(failure)
            (args.out / "session.json").write_text(json.dumps(session, indent=2) + "\n")
    if session["failures"]:
        raise SystemExit("Some fixtures failed. Inspect session.json and the matching logs.")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Exercise the switch and slider through AT-SPI on GNOME Wayland and XWayland.

Use the desktop user's /usr/bin/python3 with python3-gi and gir1.2-atspi-2.0.
The standalone guest copy needs ports/linux/atspi_fixture.py alongside it.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile


if not Path(__file__).with_name("atspi_fixture.py").is_file():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ports/linux"))
from atspi_fixture import Atspi, GLib, click_state, descendants, eventually, example_application, read_snapshot


def require(ok, message):
    if not ok:
        raise ValueError(message)


def flush():
    context = GLib.MainContext.default()
    while context.pending():
        context.iteration(False)


def state(node, flag):
    flush()
    node.clear_cache()
    return node.get_state_set().contains(flag)


def focus(process, label, role, record):
    flush()
    app = read_snapshot(lambda: example_application(process.pid))

    def find():
        flush()
        require(process.poll() is None, f"example exited with {process.returncode}")
        nodes = [n for n in descendants(app) if n.get_name() == label and n.get_role() == role]
        require(len(nodes) <= 1, f"duplicate {label} controls")
        return nodes[0] if nodes else None

    node = eventually(lambda: read_snapshot(find), f"missing {label} in AT-SPI")
    record.update(label=node.get_name(), role=node.get_role_name(),
                  initiallyFocused=state(node, Atspi.StateType.FOCUSED))
    component = node.get_component_iface()
    require(component and component.grab_focus(), f"{label} rejected focus")
    eventually(lambda: state(node, Atspi.StateType.FOCUSED), f"{label} never received focus")
    record["focused"] = True
    return node


def switch(process, record):
    node = focus(process, "Soundings", Atspi.Role.TOGGLE_BUTTON, record)
    record["states"] = []
    for expected in (False, True, False):
        flags = click_state(node)
        names = flags["actions"]
        require(flags["enabled"] and flags["sensitive"] and names.count("click") == 1,
                "Soundings has no unique enabled click action")
        record["actions"] = names
        if record["states"]:
            require(node.get_action_iface().do_action(names.index("click")), "Soundings rejected click")
        eventually(lambda: state(node, Atspi.StateType.PRESSED) == expected,
                   f"Soundings did not report pressed={expected}")
        require(state(node, Atspi.StateType.FOCUSED), "Soundings lost focus")
        record["states"].append(expected)


def slider(process, record):
    node = focus(process, "Glass strength", Atspi.Role.SLIDER, record)
    value = node.get_value_iface()
    require(value, "Glass strength missing Value interface")
    limits = [value.get_minimum_value(), value.get_maximum_value(), value.get_minimum_increment()]
    record.update(limits=limits, changes=[])
    require(limits == [0, 100, 5], f"unexpected slider range or step {limits}")
    for request, expected in ((None, 50), (73, 75), (0, 0), (5, 5), (100, 100), (95, 95), (50, 50)):
        if request is not None:
            require(value.set_current_value(float(request)), f"slider rejected {request}")
        eventually(lambda: value.get_current_value() == expected, f"slider did not report {expected}")
        require(state(node, Atspi.StateType.FOCUSED), "Glass strength lost focus")
        current = value.get_current_value()
        require(current == expected, f"slider changed again to {current}")
        record["changes"].append(dict(request=request, value=current))


def run(binary, record):
    env = dict(os.environ)
    del env["DISPLAY" if record["client"] == "wayland" else "WAYLAND_DISPLAY"]
    is_switch = record["control"] == "switch"
    args = [binary, "--study"] if is_switch else [binary]
    # These interactive examples have no automatic exit. Stop only the process
    # launched here and check host callbacks after its stdout is complete.
    with tempfile.TemporaryFile() as output, subprocess.Popen(args, env=env, stdout=output) as process:
        try:
            (switch if is_switch else slider)(process, record)
            require(process.poll() is None, f"example exited with {process.returncode}")
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
        if is_switch:
            output.seek(0)
            changes = [line for line in output.read().decode().splitlines() if line.startswith("switch change ")]
            require(changes == ["switch change true", "switch change false"],
                    f"switch --study callbacks differ from AT-SPI states {changes}")
            record["callbacks"] = [line.endswith(" true") for line in changes]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("switch", type=Path)
    parser.add_argument("slider", type=Path)
    args = parser.parse_args()
    if (os.getenv("XDG_SESSION_TYPE") != "wayland" or "GNOME" not in os.getenv("XDG_CURRENT_DESKTOP", "").split(":")
            or not os.getenv("DISPLAY") or not os.getenv("WAYLAND_DISPLAY")
            or "WAYLAND_SOCKET" in os.environ or "ZED_HEADLESS" in os.environ):
        parser.error("Run under GNOME Wayland with both Wayland and XWayland displays.")
    if os.getenv("GLASSLOOM_SOFTWARE_VULKAN") != "1" or not os.getenv("VK_DRIVER_FILES"):
        parser.error("Set GLASSLOOM_SOFTWARE_VULKAN=1 and VK_DRIVER_FILES to the software Vulkan ICD.")
    binaries = {k: v.resolve(strict=True) for k, v in vars(args).items()}
    results = []
    report = dict(system=platform.freedesktop_os_release()["PRETTY_NAME"], machine=platform.machine(),
                  desktop=os.environ["XDG_CURRENT_DESKTOP"], session=os.environ["XDG_SESSION_TYPE"],
                  softwareVulkanRequested=True, driverFiles=[Path(p).name for p in os.environ["VK_DRIVER_FILES"].split(":")],
                  binarySha256={k: hashlib.sha256(v.read_bytes()).hexdigest() for k, v in binaries.items()},
                  results=results)
    # Direct reads can succeed while libatspi discards malformed cache signals.
    # The private desktop bus contains only these test applications.
    cache_errors = []

    def warning(domain, level, message, *_):
        if "unknown signature" in message and ("AddAccessible" in message or "RemoveAccessible" in message):
            cache_errors.append(message)
        GLib.log_default_handler(domain, level, message, None)

    GLib.log_set_handler("atspi", GLib.LogLevelFlags.LEVEL_WARNING, warning)
    Atspi.get_desktop(0)
    for client in ("wayland", "xwayland"):
        for control, binary in binaries.items():
            print(f"Checking {client} {control}", file=sys.stderr, flush=True)
            record = dict(client=client, control=control)
            results.append(record)
            try:
                run(binary, record)
                flush()
                require(not cache_errors, "Invalid AT-SPI cache signal")
                record["status"] = "passed"
            except (AssertionError, GLib.Error, OSError, RuntimeError, ValueError) as exc:
                record.update(status="failed", error=str(exc))
                print(f"{client} {control} failed — {exc}", file=sys.stderr, flush=True)
            cache_errors.clear()
    passed = all(r["status"] == "passed" for r in results)
    report["status"] = "passed" if passed else "failed"
    print(json.dumps(report, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())

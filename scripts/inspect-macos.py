#!/usr/bin/env python3
"""Replay Glassloom controls on macOS or query a saved native report offline."""
import argparse
from collections import Counter
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import re
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "target/inspect-macos"
CARGO = ROOT / "target/inspect-rust"
NATIVE = "reference/inspection"
RAPID_TOGGLES = [
    "mouse-rapid-double", "mouse-rapid-triple", "mouse-rapid-next", "mouse-rapid-away",
    "mouse-rapid-far-click", "mouse-rapid-reject", "key-rapid-reject",
    "key-rapid-double", "key-rapid-click", "mouse-rapid-space",
    "touch-rapid-click", "mouse-rapid-tap", "touch-rapid-double",
]
CATALOG = {
    "native/context": dict(name="Point menu", source=f"{NATIVE}/context.rs",
                           implementation="crates/glassloom/src/menu.rs",
                           scenarios=["mouse-select", "touch-select", "mouse-drag-select",
                                      "mouse-transfer", "touch-transfer", "mouse-transfer-burst",
                                      "touch-drag-transfer-burst", "mouse-key-takeover",
                                      "mouse-key-before-paint", "touch-key-takeover",
                                      "mouse-lost-row", "mouse-lost-outside", "mouse-gap-restart", "touch-cancel-row",
                                      "mouse-drag-return", "mouse-held-release",
                                      "mouse-hidden", "touch-hidden",
                                      "mouse-escape-row", "touch-escape-row",
                                      "mouse-deactivate-row", "touch-deactivate-row"]),
    "native/menu": dict(name="Layers", source=f"{NATIVE}/menu.rs",
                        implementation="crates/glassloom/src/menu.rs",
                        scenarios=["touch-reveal", "touch-reveal-hold", "touch-during-reveal", "touch-instant", "touch-branch",
                                   "mouse-reveal", "mouse-reveal-hold", "mouse-instant", "mouse-branch",
                                   "mouse-drag", "mouse-drag-hidden", "mouse-drag-shown", "keyboard",
                                   "mouse-row-disabled", "touch-row-disabled",
                                   "mouse-row-replace", "touch-row-replace",
                                   "mouse-row-restore", "touch-row-restore",
                                   "mouse-incidental-tap", "mouse-incidental-outside",
                                   "touch-incidental-tap", "touch-incidental-outside",
                                   "touch-incidental-same", "touch-incidental-cancel",
                                   "touch-trigger-escape", "touch-trigger-key",
                                   "touch-deactivate", "touch-trigger-relocate",
                                   "touch-opening-escape", "mouse-opening-escape",
                                   "mouse-reverse-branch", "touch-reverse-branch",
                                   "mouse-replace-branch", "touch-replace-branch",
                                   "mouse-restore-branch", "touch-restore-branch",
                                   "mouse-row-reenable", "touch-row-reenable",
                                   "mouse-row-navigate", "touch-row-navigate", "mouse-row-cross"]),
    "native/split": dict(name="Resizable panes", source=f"{NATIVE}/split.rs",
                         implementation="crates/glassloom/src/split.rs",
                         scenarios=["mouse-resize", "touch-resize", "touch-vertical-resize", "mouse-rtl-resize",
                                    "mouse-drag-transfer", "mouse-drag-transfer-burst",
                                    "touch-drag-transfer", "touch-drag-transfer-burst",
                                    "mouse-drag-rtl-transfer-burst", "touch-drag-vertical-transfer-burst",
                                    "touch-transfer", "touch-transfer-burst", "touch-claim-transfer-burst",
                                    "mouse-hold-away", "mouse-hold-tap", "touch-drag-escape",
                                    "touch-drag-key", "touch-cancel", "mouse-lost-release",
                                    "touch-jitter", "touch-jitter-escape"]),
    "native/scroll": dict(name="Scroll behind glass", source=f"{NATIVE}/scroll.rs",
                          implementation="patches/zed-linux-touch-momentum.patch",
                          scenarios=["wheel-return", "touch-scroll", "touch-cancel", "touch-hold-scroll"]),
    "native/stepper": dict(name="Copies", source=f"{NATIVE}/stepper.rs",
                           implementation="crates/glassloom/src/stepper.rs",
                           scenarios=["touch-escape", "touch-key", "touch-deactivate", "touch-blur",
                                      "touch-drag-escape", "touch-drag-key", "touch-drag-deactivate",
                                      "touch-drag-blur", "touch-reverse", "touch-drag-cancel", "touch-drag-stray-up",
                                      "mouse-away", "mouse-owner", "mouse-takeover", "mouse-blur",
                                      "mouse-key", "mouse-escape", "lost-button", "restart-outside",
                                      "touch-blur-burst", "touch-drag-blur-burst",
                                      "touch-repeat-key", "touch-repeat-escape", "touch-repeat-deactivate",
                                      "touch-repeat-blur", "touch-repeat-cancel",
                                      "mouse-relocate", "mouse-down-relocate", "touch-relocate",
                                      "touch-drag-relocate", "touch-repeat-relocate"]),
    "native/range": dict(name="Range", source=f"{NATIVE}/scenes.rs",
                         implementation="crates/glassloom/src/picker.rs",
                         scenarios=["drag-far", "escape-burst", "lost-button", "key-commit",
                                    "mouse-space-burst", "touch-drag-space",
                                    "mouse-queued-repeat", "mouse-queued-return", "mouse-queued-next",
                                    "key-queued-repeat", "key-queued-return", "key-queued-next",
                                    "mouse-queued-key", "key-queued-mouse", "mouse-queued-cancel",
                                    "mouse-queued-drag", "mouse-queued-redirect", "mouse-queued-reject",
                                    "mouse-queued-replace",
                                    "mouse-choice-replace", "touch-choice-replace", "touch-choice-expanded",
                                    "mouse-choice-restore", "touch-choice-restore",
                                    "mouse-choice-origin", "touch-choice-origin",
                                    "mouse-choice-target", "touch-choice-target",
                                    "mouse-choice-other", "touch-choice-other",
                                    "key-choice-replace", "key-choice-restore", "key-choice-other",
                                    "mouse-shared-catch-inner-left", "touch-shared-catch-inner-left",
                                    "mouse-shared-catch-inner-right", "touch-shared-catch-inner-right",
                                    "mouse-shared-catch-outer-left", "touch-shared-catch-outer-left",
                                    "mouse-shared-catch-outer-right", "touch-shared-catch-outer-right",
                                    "mouse-shared-return", "touch-shared-return",
                                    "mouse-shared-left", "touch-shared-left",
                                    "mouse-shared-unselected", "touch-shared-unselected",
                                    "touch-far", "touch-reverse", "touch-cancel", "cancel-retry",
                                    "restart-outside", "touch-tap", "mouse-owner", "mouse-away", "mouse-takeover",
                                    "touch-escape", "touch-deactivate", "touch-key",
                                    "touch-drag-escape", "touch-drag-deactivate", "touch-drag-key",
                                    "mouse-relocate", "mouse-drag-relocate", "touch-relocate", "touch-drag-relocate",
                                    "mouse-transfer", "mouse-transfer-burst", "touch-transfer",
                                    "touch-transfer-burst", "touch-drag-transfer", "touch-drag-transfer-burst"]),
    "native/check": dict(name="Checkbox", source=f"{NATIVE}/scenes.rs",
                         implementation="crates/glassloom/src/checkbox.rs",
                         scenarios=["click", "key-toggle", "touch-tap", "lost-burst", "restart-outside",
                                    "mouse-owner", "mouse-away", "mouse-takeover",
                                    "touch-escape", "touch-deactivate", "touch-key", "mouse-key-burst",
                                    "mouse-relocate", "touch-relocate",
                                    "mouse-transfer", "mouse-transfer-burst", "touch-transfer", "touch-transfer-burst"] + RAPID_TOGGLES),
    "native/toggle": dict(name="Toggle button", source=f"{NATIVE}/scenes.rs",
                          implementation="crates/glassloom/src/button.rs",
                          scenarios=RAPID_TOGGLES + ["touch-rapid-padding", "touch-rapid-padding-click",
                                                     "mouse-rapid-padding"]),
    "native/command": dict(name="Soundings button", source=f"{NATIVE}/scenes.rs",
                           implementation="crates/glassloom/src/button.rs",
                           scenarios=["press-return", "press-exit", "key-press", "lost-burst",
                                      "touch-tap", "touch-scroll", "touch-interrupt", "touch-slide",
                                      "touch-slide-return", "touch-slide-exit", "touch-slide-cancel",
                                      "touch-slide-interrupt", "touch-slide-hold-exit", "touch-slide-hold-return",
                                      "touch-slide-left", "touch-slide-right",
                                      "mouse-owner", "mouse-away", "mouse-takeover",
                                      "touch-escape", "touch-deactivate", "touch-key", "mouse-key-burst",
                                      "touch-drag-escape", "touch-drag-deactivate", "touch-drag-key",
                                      "mouse-relocate", "touch-relocate", "touch-drag-relocate",
                                      "mouse-transfer", "mouse-transfer-burst", "touch-transfer",
                                      "touch-transfer-burst", "touch-drag-transfer", "touch-drag-transfer-burst"]),
    "native/tabs": dict(name="Desktop tabs", source=f"{NATIVE}/scenes.rs",
                        implementation="crates/glassloom/src/navigation.rs",
                        scenarios=["click-mid", "edge-click", "lost-button", "drag-far",
                                   "restart-outside", "touch-owner", "mouse-owner", "touch-covered", "mouse-covered",
                                   "mouse-rim-owner", "touch-rim-cross", "touch-rim-release",
                                   "touch-rim-reverse", "touch-rim-cancel", "touch-rim-replace",
                                   "mouse-queued-repeat", "mouse-queued-return", "mouse-queued-next"]),
    "native/views": dict(name="Destinations", source=f"{NATIVE}/scenes.rs",
                         implementation="crates/glassloom/src/navigation/dock.rs",
                         scenarios=["drag-far", "click-mid", "lost-button", "key-burst", "edge-click", "gap-click",
                                    "touch-far", "touch-reverse", "touch-cancel", "cancel-retry",
                                    "restart-outside", "touch-owner", "mouse-owner", "touch-covered", "mouse-covered",
                                    "mouse-drag-transfer", "mouse-drag-transfer-burst",
                                    "touch-drag-transfer", "touch-drag-transfer-burst",
                                    "mouse-drag-escape", "touch-drag-escape", "mouse-arrow-burst",
                                    "mouse-home-burst",
                                    "mouse-rim-owner", "touch-rim-cross", "touch-rim-release",
                                    "touch-rim-reverse", "touch-rim-cancel", "touch-rim-replace",
                                    "mouse-queued-repeat", "mouse-queued-return", "mouse-queued-next"]),
    "native/strength": dict(name="Glass strength", source="crates/glassloom/examples/slider.rs",
                            implementation="crates/glassloom/src/slider_control.rs",
                            scenarios=["step-right", "drag-return", "restart-outside", "restart-inside",
                                       "mouse-relocate", "mouse-drag-relocate", "touch-relocate", "touch-drag-relocate",
                                       "touch-far", "touch-reverse", "touch-cancel", "touch-retry",
                                       "touch-tap", "mouse-owner", "mouse-away", "mouse-takeover",
                                       "touch-escape", "touch-deactivate", "touch-key",
                                       "touch-drag-escape", "touch-drag-deactivate", "touch-drag-key",
                                       "mouse-transfer", "mouse-transfer-burst", "mouse-move-transfer-burst",
                                       "touch-transfer", "touch-transfer-burst", "touch-claim-transfer-burst",
                                       "touch-drag-transfer", "touch-drag-transfer-burst", "touch-move-transfer-burst"]),
    "native/timeline": dict(name="Timeline", source=f"{NATIVE}/timeline.rs",
                            implementation="crates/glassloom/src/slider_control.rs",
                            scenarios=["fast-right", "fast-left", "slow-right", "slow-left",
                                       "touch-disable-retry", "touch-drag-disable-retry",
                                       "precise", "stepped", "reduced", "cancel", "regrip",
                                       "keyboard", "correction", "deactivate", "return", "escape",
                                       "rail", "resize", "pickup", "pickup-return",
                                       "pickup-inside", "pickup-edge",
                                       "glide-regrip", "glide-keyboard", "glide-correction", "glide-escape",
                                       "glide-disable", "glide-resize", "glide-deactivate", "glide-reduced"]),
    "native/soundings": dict(name="Soundings", source=f"{NATIVE}/scenes.rs",
                             implementation="crates/glassloom/src/switch.rs",
                             scenarios=["drag-on", "drag-reverse", "deactivate", "touch-on",
                                        "touch-claim-transfer-burst", "touch-move-transfer-burst",
                                        "mouse-relocate", "mouse-drag-relocate", "touch-relocate", "touch-drag-relocate",
                                        "mouse-disable", "mouse-drag-disable", "touch-disable", "touch-drag-disable",
                                        "mouse-drag-finish-disabled", "touch-drag-finish-disabled",
                                        "touch-reverse", "touch-cancel", "touch-retry",
                                        "touch-short", "touch-short-return", "touch-short-left",
                                        "touch-short-tie", "touch-short-tie-left",
                                        "touch-tap", "mouse-owner", "mouse-away", "mouse-takeover",
                                        "touch-escape", "touch-deactivate", "touch-key",
                                        "touch-drag-escape", "touch-drag-deactivate", "touch-drag-key",
                                        "mouse-transfer", "mouse-transfer-burst", "touch-transfer",
                                        "touch-transfer-burst", "touch-drag-transfer", "touch-drag-transfer-burst"] + RAPID_TOGGLES + ["mouse-rapid-stay", "mouse-rapid-reverse"]),
    "native/library": dict(name="Place Library", source=f"{NATIVE}/library.rs",
                           implementation="crates/glassloom/examples/library/scene.rs",
                           starterFiles=["library/scene.rs", "library/settings.rs"],
                           scenarios=["settings-return", "settings-reopen", "settings-fast-close"]),
    "native/studio": dict(name="Glass Studio", source=f"{NATIVE}/studio.rs",
                          implementation="crates/glassloom/examples/glass_studio.rs",
                          starterFiles=["main.rs", "fieldwork/coast.jpg", "fieldwork/river.jpg"],
                          scenarios=["drag-reverse", "off-center", "corner-clamp", "lost-button",
                                     "over-controls", "river-circle", "river-tile",
                                     "resize-grip", "escape", "deactivate", "regrip-rim", "morph-grip"]),
}


def emit(**fields):
    print(json.dumps(dict(schema=1, **fields), separators=(",", ":"), allow_nan=False), flush=True)


def elapsed(start):
    return round(1000 * (time.monotonic() - start), 2)


def paths():
    # Include uncommitted edits and deletions. The generated .deps tree is
    # deliberately not an input. Prepare the locked renderer independently.
    for name in ["Cargo.toml", "Cargo.lock", "crates/glassloom/Cargo.toml",
                 "crates/glassloom/build.rs", "crates/glassloom/src", "crates/glassloom/examples/slider.rs",
                 "crates/glassloom/examples/library",
                 "crates/glassloom/examples/glass_studio.rs", "crates/glassloom/examples/fieldwork/coast.jpg",
                 "crates/glassloom/examples/fieldwork/river.jpg",
                 "scripts/prepare", "scripts/prepare-gpui.py", "scripts/check-gpui",
                 "scripts/renderer-patches.py", "scripts/ordinary_shader.py", "scripts/shaders.py",
                 "rust-toolchain.toml", "shaders/glass.wgsl", "patches", "ports/linux/renderer",
                 "ports/windows/renderer", NATIVE]:
        item = ROOT / name
        for path in item.rglob("*") if item.is_dir() else [item]:
            if path.is_file() and not path.name.startswith("."):
                yield path


def starter_sources(scene, src):
    # Only replace the known app files. The checkout supplies the instrumented
    # GPUI renderer, framework and harness, never a starter build script.
    return {"crates/glassloom/examples/" + ("glass_studio.rs" if name == "main.rs" else name):
            src.absolute() / name for name in CATALOG[scene]["starterFiles"]}


def input_paths(overrides):
    inputs = {p.relative_to(ROOT).as_posix(): p for p in paths()}
    if overrides:
        inputs.update(overrides)
    return inputs


def sources(overrides=None):
    files = {name: path.read_bytes() for name, path in input_paths(overrides).items()}
    return fingerprint(files), files


def revision(overrides=None):
    # Watch metadata while idle. Replay and publication still hash every byte.
    try:
        return sorted((p, p.stat().st_ctime_ns) for p in input_paths(overrides).values())
    except OSError:
        return None


def wait_for_save(before, stale, overrides=None):
    # Agents often save as soon as they receive a result. Back off quickly
    # when idle and coalesce adjacent writes without starving a busy editor.
    current = revision(overrides)
    delay = .02
    while not stale and before == current:
        time.sleep(delay)
        delay = min(delay * 2, .15)
        current = revision(overrides)
    for _ in range(4):
        time.sleep(.02)
        latest = revision(overrides)
        if latest is not None and latest == current:
            return
        current = latest


def write_changed(dest, data):
    if not dest.is_file() or dest.read_bytes() != data:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)


def sync(directory, files):
    # Keep the Cargo paths and the mtimes of unchanged sources stable across edits.
    for path in directory.rglob("*"):
        if path.is_file() and path.relative_to(directory).as_posix() not in files:
            path.unlink()
    for name, data in files.items():
        write_changed(directory / name, data)


def run(args, directory, log, timeout, **env):
    subprocess.run(args, cwd=directory, env={**os.environ, **env}, stdin=subprocess.DEVNULL,
                   stdout=log, stderr=subprocess.STDOUT, check=True, timeout=timeout)


def fingerprint(files):
    digest = hashlib.sha256()
    for path, data in sorted(files.items()):
        digest.update(path.encode() + b"\0" + hashlib.sha256(data).digest())
    return digest.hexdigest()


def tree(path):
    return {p.relative_to(path).as_posix(): p.read_bytes() for p in path.rglob("*") if p.is_file()}


def prepare(files, log):
    # Keep Rust sources in a stable tree for incremental builds. A changed
    # patch stack always starts from the pinned archive, even after a deletion.
    workspace = CACHE / "workspace"
    inputs = {k: v for k, v in files.items() if k.startswith(("scripts/", "patches/", "ports/", "shaders/"))
              or k.endswith(".patch") or k == "rust-toolchain.toml"}
    key = fingerprint(inputs)
    renderer = workspace / ".deps/gpui"
    stamp = CACHE / "renderer"
    cached = stamp.read_text().split() if stamp.exists() else []
    if not cached or cached[0] != key or cached[1:] != [fingerprint(tree(renderer))]:
        with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
            stage = Path(tmp)
            sync(stage, inputs)
            run(["sh", "scripts/prepare"], stage, log, 120, GLASS_DEPS_DIR=str(stage / ".deps"),
                GLASS_PYTHON=sys.executable)
            gpui = stage / ".deps/gpui"
            run([sys.executable, "scripts/renderer-patches.py", "--pristine", gpui,
                 f"{NATIVE}/window.patch", f"{NATIVE}/metal.patch", f"{NATIVE}/contact.patch",
                 f"{NATIVE}/tree.patch"], stage, log, 30)
            patched = tree(gpui)
            sync(renderer, patched)
            stamp.write_text(f"{key} {fingerprint(patched)}\n")
    sync(workspace / "crates", {
        **{k.removeprefix("crates/"): v for k, v in files.items() if k.startswith("crates/")},
        "glassloom/examples/inspection/touch.rs": files["patches/upstream/windows_contacts.rs"],
        "glassloom/examples/inspection/glass_contacts.rs": files["ports/linux/renderer/contacts.rs"],
        **{f"glassloom/examples/inspection/{name}": files[f"{NATIVE}/{name}"]
           for name in ("main.rs", "library.rs", "scenes.rs", "context.rs", "menu.rs", "scroll.rs", "split.rs", "stepper.rs", "timeline.rs", "studio.rs")},
    })
    for name in ("Cargo.toml", "Cargo.lock"):
        write_changed(workspace / name, files[name])
    write_changed(workspace / "src/main.rs", b"fn main() {}\n")


def build(log):
    # Ask Cargo which binary it built. Never guess a path that might point
    # to a different target, a previous generation or a stale example.
    output = subprocess.run(["cargo", "build", "--locked", "--quiet", "-p", "glassloom",
                             "--example", "inspection", "--target-dir", CARGO,
                             "--message-format=json-render-diagnostics",
                             "--config", "profile.dev.package.png.opt-level=2",
                             "--config", "profile.dev.package.fdeflate.opt-level=2"],
                            cwd=CACHE / "workspace", stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=log, check=True, timeout=900)
    binary, = [Path(m["executable"]) for m in map(json.loads, output.stdout.splitlines())
               if m.get("executable") and m["target"]["name"] == "inspection"]
    return binary


def matching_digest(binary, candidate):
    # Compare every byte while hashing the Cargo product. Equal paths, sizes
    # or mtimes alone cannot establish which build an agent is inspecting.
    digest = hashlib.sha256()
    with binary.open("rb") as exe, candidate.open("rb") as copy:
        for chunk in iter(lambda: exe.read(1024 * 1024), b""):
            if chunk != copy.read(len(chunk)):
                return None
            digest.update(chunk)
        return None if copy.read(1) else digest.hexdigest()


def stable_binary(binary):
    # Cargo can replace the executable even for an unchanged build. macOS
    # spends extra time launching a new file. Keep one verified copy under
    # the build lock so unchanged replays can launch the same file.
    cached = CARGO / "inspection-replay"
    if not cached.is_symlink() and cached.is_file() and cached.stat().st_mode & 0o7777 == 0o700:
        digest = matching_digest(binary, cached)
        if digest is not None:
            return cached, digest
    with tempfile.TemporaryDirectory(dir=CARGO) as tmp:
        staged = Path(tmp) / cached.name
        shutil.copyfile(binary, staged)
        staged.chmod(0o700)
        digest = matching_digest(binary, staged)
        if digest is None:
            raise ValueError("inspection executable changed while staging")
        staged.replace(cached)
    return cached, digest


def current_input(overrides=None):
    try:
        return sources(overrides)[0]
    except OSError:
        return None


def case_info(scene, scenario, overrides=None):
    entry = CATALOG[scene]
    implementation = entry["implementation"]
    if overrides:
        implementation = str(overrides[implementation])
    return dict(scene=scene, scenario=scenario, source=entry["source"],
                implementation=implementation, artifacts=[])


def validate_report(data, capture):
    # A crashed or incomplete worker must not turn into a zero-check pass.
    settings, failures = data["settings"], data["failures"]
    frames = data["observations"]["checkpoints"]
    if (not isinstance(settings, dict) or not isinstance(failures, list)
            or not isinstance(frames, list) or len(frames) < 2
            or type(data["checked"]) is not int
            or any(type(f["checked"]) is not int or f["checked"] <= 0 for f in frames)
            or sum(f["checked"] for f in frames) != data["checked"]):
        raise ValueError("invalid checkpoint report")
    stages = [f["stage"] for f in frames]
    if (stages[0] != "initial" or stages[-1] != "final" or len(set(stages)) != len(stages)
            or not all(re.fullmatch(r"[a-z][a-z0-9-]*", name) for name in stages)):
        raise ValueError("invalid stages")
    expected = ["final"] if capture == "always" else []
    if capture == "frames" or (capture == "failure" and failures):
        expected = stages
    if data["images"] != expected:
        raise ValueError("incomplete capture")
    recorded = settings.get("componentTree", False)
    if type(recorded) is not bool:
        raise ValueError("invalid tree setting")
    for frame in frames:
        if ("componentTree" in frame) != recorded:
            raise ValueError("incomplete component tree")
        if recorded:
            validate_tree(frame["componentTree"])


def frame_viewport(scene, settings, point, scenario=None):
    if scene == "native/studio" and scenario == "resize-grip":
        compact = point["stage"] in {"compact-reference", "compact", "nudge", "clamp", "released-compact"}
        viewport = dict(width=830, height=590) if compact else dict(width=980, height=640)
        if point["viewport"] != viewport:
            raise ValueError("unexpected Studio viewport")
        return viewport
    if scene != "native/library":
        return settings["viewport"]
    # Validate the reported role and dimensions even in capture=never.
    viewport = {"library": dict(width=680, height=400),
                "settings": dict(width=440, height=218)}[point["window"]]
    if (point["viewport"] != viewport or
            point["stage"] in ("initial", "final") and point["window"] != "library"):
        raise ValueError("invalid Library window")
    return viewport


def run_case(binary, case, capture, watch, output, log, *, tree=False):
    step = "metal-replay"
    try:
        before = time.monotonic()
        with tempfile.TemporaryDirectory(dir=output) as tmp:
            scratch = Path(tmp)
            command = [binary, case["scene"], case["scenario"], capture]
            if tree:
                command.append("--tree")
            run(command, scratch, log, 20)
            case["replayMs"] = elapsed(before)
            step = "report"
            data = json.loads((scratch / "report.json").read_bytes())
            if tree:
                data["settings"]["componentTree"] = True
            validate_report(data, capture)
            data["settings"].update(backend="macos", os="macOS " + platform.mac_ver()[0],
                                    capture=capture, watch=watch)
            settings = data["settings"]
            viewports = {f["stage"]: frame_viewport(case["scene"], settings, f, case["scenario"])
                         for f in data["observations"]["checkpoints"]}
            for stage in data.pop("images"):
                path = scratch / (stage + ".png")
                image = path.read_bytes()
                width, height = struct.unpack(">II", image[16:24])
                viewport = viewports[stage]
                if (not image.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
                        or not image.endswith(b"\x00\x00\x00\x00IEND\xaeB\x60\x82")
                        or [width, height] != [viewport[d] * settings["scale"]
                                               for d in ("width", "height")]):
                    raise ValueError("invalid capture")
                dest = output / "replay" / path.name
                dest.parent.mkdir(exist_ok=True)
                path.rename(dest)
                case["artifacts"].append(dict(stage=stage, path=str(dest.relative_to(ROOT)),
                                              sha256=hashlib.sha256(image).hexdigest(),
                                              width=width, height=height))
            for key in ("settings", "firstFrameMs", "encodeMs", "observations", "checked", "failures"):
                case[key] = data[key]
            case["status"] = "failed" if case["failures"] else "passed"
    except subprocess.TimeoutExpired:
        case.update(status="timeout", reason=step)
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError, struct.error):
        shutil.rmtree(output / "replay", ignore_errors=True)
        case.update(status="failed", reason=step, artifacts=[])


def diagnostics(record, path):
    if record["status"] in ("failed", "timeout") and path.is_file() and path.stat().st_size:
        record["diagnostics"] = str(path.relative_to(ROOT))
    else:
        path.unlink(missing_ok=True)


def run_suite(binary, args, output):
    from concurrent.futures import ThreadPoolExecutor

    # One GPUI process per scenario. Keep the order stable even if a later
    # process finishes first. Each has its own diagnostics and PNG namespace.
    cases = [case_info(name, scenario, getattr(args, "overrides", None))
             for name, entry in CATALOG.items()
             if args.scene is None or args.scene == name for scenario in entry["scenarios"]]

    def worker(case):
        folder = output / "cases" / case["scene"] / case["scenario"]
        try:
            folder.mkdir(parents=True)
            path = folder / "diagnostics.log"
            with path.open("wb") as log:
                run_case(binary, case, args.capture, False, folder, log, tree=getattr(args, "tree", False))
            diagnostics(case, path)
        except OSError:
            case.update(status="failed", reason="case-output")

    jobs = min(args.jobs, len(cases))
    start = time.monotonic()
    pool = ThreadPoolExecutor(max_workers=jobs)
    try:
        list(pool.map(worker, cases))
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
    passed = sum(case["status"] == "passed" for case in cases)
    summary = dict(results=cases, jobs=jobs, replayMs=elapsed(start), passed=passed,
                   checked=sum(case.get("checked", 0) for case in cases),
                   status="passed" if passed == len(cases) else "failed")
    # A display or accessibility setting may change while the suite runs.
    if passed == len(cases):
        # Secondary windows have their own image sizes. Display settings
        # span every host, including the compact scenes.
        hosts = {"native/studio": dict(width=980, height=640),
                 "native/library": dict(width=680, height=400)}
        compact = next((c["settings"].get("viewport") for c in cases
                        if c["scene"] not in hosts), None)
        for case in cases:
            viewport = hosts.get(case["scene"], compact)
            if case["settings"] != dict(cases[0]["settings"], viewport=viewport):
                summary.update(status="failed", reason="settings-changed")
                break
    return summary


def replay(args, directory, generation):
    import fcntl

    start = time.monotonic()
    suite = args.command == "suite"
    output = directory / str(generation)
    output.mkdir()
    result = dict(session=directory.name, generation=generation, backend="macos",
                  phase="suite" if suite else "replay")
    overrides = getattr(args, "overrides", None)
    if overrides:
        result["starterSources"] = {name: str(path) for name, path in overrides.items()}
    if not suite:
        result.update(case_info(args.scene, args.scenario, overrides))
    step = "source-read"
    try:
        result["input"], files = sources(overrides)
        with (output / "diagnostics.log").open("wb") as log, (CACHE / "lock").open("a") as lock:
            # Only one writer may update the workspace and executable cache.
            step = "build-lock"
            wait = time.monotonic()
            while True:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() - wait > 120:
                        raise subprocess.TimeoutExpired(step, 120)
                    time.sleep(.05)
            result["lockMs"] = elapsed(wait)
            step = "prepare"
            before = time.monotonic()
            prepare(files, log)
            result["prepareMs"] = elapsed(before)
            step = "cargo-build"
            before = time.monotonic()
            binary = build(log)
            result["buildMs"] = elapsed(before)
            if result["input"] != current_input(overrides):
                result.update(status="stale", reason="sources-changed")
            else:
                step = "stage-executable"
                binary, result["build"] = stable_binary(binary)
                if suite:
                    # Pin the verified file while holding the lock. A concurrent
                    # build may atomically replace the cache without affecting us.
                    with tempfile.TemporaryDirectory(dir=CARGO) as tmp:
                        snapshot = Path(tmp) / "inspection"
                        os.link(binary, snapshot)
                        fcntl.flock(lock, fcntl.LOCK_UN)
                        step = "suite"
                        result.update(run_suite(snapshot, args, output))
                else:
                    run_case(binary, result, args.capture, args.command == "watch", output, log,
                             tree=getattr(args, "tree", False))
    except subprocess.TimeoutExpired:
        result.update(status="timeout", reason=step)
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError, struct.error) as error:
        result.update(status="failed", reason=step)
        if step == "source-read":
            result["error"] = str(error)
    if "input" in result and result["input"] != current_input(overrides):
        shutil.rmtree(output / ("cases" if suite else "replay"), ignore_errors=True)
        for key in ("observations", "checked", "failures", "results", "passed"):
            result.pop(key, None)
        result.update(status="stale", reason="sources-changed", artifacts=[])
    diagnostics(result, output / "diagnostics.log")
    emit(**result, elapsedMs=elapsed(start))
    return result


def read_receipt(path):
    """Read one JSON replay, suite or the latest generation of a JSONL watch."""
    def invalid(_):
        raise ValueError("non-finite number")

    def decode(text):
        return json.loads(text, parse_constant=invalid)

    # Watch emits one complete generation per line. Never silently select
    # an earlier pass if the newest generation is stale or incomplete.
    def latest(stream):
        first = next((line for line in stream if line.strip()), "")
        try:
            record = decode(first)
        except json.JSONDecodeError:  # A pretty-printed, single JSON document.
            return decode(first + stream.read())
        for line in stream:
            if line.strip():
                record = decode(line)
        return record

    if path == Path("-"):
        return latest(sys.stdin)
    with path.open(encoding="utf-8") as stream:
        return latest(stream)


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def validate_tree(tree):
    finite = math.isfinite

    def validate_rectangles(entry):
        for key in ("boundsPt", "clipPt"):
            rect = entry[key]
            # Empty elements and disjoint clips may have no visible area.
            if not isinstance(rect, list) or len(rect) != 4:
                raise ValueError("invalid element rectangle")
            # Most coordinates are JSON floats. Keep the common path in
            # this loop, while still rejecting booleans and non-finite values.
            for value in rect:
                if (type(value) is not float and type(value) is not int) or not finite(value):
                    raise ValueError("invalid element rectangle")

    nodes, boxes = tree["nodes"], tree["hitboxes"]
    if not isinstance(nodes, list) or not nodes or not isinstance(boxes, list):
        raise ValueError("invalid tree")
    focused = 0
    for index, node in enumerate(nodes):
        parent = node["parent"]
        if (parent is not None and (type(parent) is not int or not 0 <= parent < index)
                or not isinstance(node["type"], str) or not node["type"]
                or type(node["focused"]) is not bool or type(node["tracksFocus"]) is not bool
                or type(node["reused"]) is not bool or node["focused"] and not node["tracksFocus"]):
            raise ValueError("invalid element")
        focused += node["focused"]
        validate_rectangles(node)
    if focused > 1:
        raise ValueError("ambiguous focus")
    for box in boxes:
        owner = box["node"]
        if (owner is not None and (type(owner) is not int or not 0 <= owner < len(nodes))
                or box["behavior"] not in ("Normal", "BlockMouse", "BlockMouseExceptScroll")):
            raise ValueError("invalid hitbox")
        validate_rectangles(box)
    probe = tree["probe"]
    xy = probe["positionPt"]
    if not isinstance(xy, list) or len(xy) != 2 or not all(map(number, xy)):
        raise ValueError("invalid native hit test position")
    for key, stack in hit_stacks(tree, xy).items():
        if stack != probe[key] or not all(type(i) is int for i in probe[key]):
            raise ValueError("recorded native hit test disagrees with tree")


def hit_stacks(tree, position, target=None):
    # Replay Frame::hit_test, including GPUI's closed rectangle edges and
    # independent scroll cutoff. Neither stack guarantees a click listener.
    def px(value):
        # GPUI Pixels are f32. Both the query point and the far edge of
        # the clipped rectangle are rounded before Bounds::contains.
        return struct.unpack("f", struct.pack("f", value))[0]

    def within(value, left, right, clip_left, clip_right):
        start = max(left, clip_left)
        end = min(right, clip_right)
        return start <= value <= px(start + px(end - start))

    def contains(box, clip=True):
        l, t, r, b = box["boundsPt"]
        cl, ct, cr, cb = box["clipPt" if clip else "boundsPt"]
        return within(x, l, r, cl, cr) and within(y, t, b, ct, cb)

    def blocker(i):
        return dict(hitbox=i, node=boxes[i]["node"], behavior=boxes[i]["behavior"])

    x, y = map(px, position)
    mouse, scroll = [], []
    blocked = False
    boxes = tree["hitboxes"]
    for i in reversed(range(len(boxes))):
        box = boxes[i]
        if not contains(box):
            continue
        scroll.append(i)
        if not blocked:
            mouse.append(i)
        if box["behavior"] == "BlockMouse":
            break
        if box["behavior"] == "BlockMouseExceptScroll":
            blocked = True
    stacks = dict(mouseHitboxes=mouse, scrollHitboxes=scroll)
    if target is None:
        return stacks
    stacks.update(reachable=not target.isdisjoint(mouse), scrollReachable=not target.isdisjoint(scroll))
    if stacks["reachable"]:
        return stacks
    # Only look behind blockers on a miss. A clipped or absent hitbox
    # would still miss the point with all other elements removed.
    if any(contains(boxes[i]) for i in target):
        stacks.update(reason="blocked", blockedBy=blocker(mouse[-1]))
        if not stacks["scrollReachable"]:
            stacks.update(scrollBlockedBy=blocker(scroll[-1]))
    elif any(contains(boxes[i], clip=False) for i in target):
        stacks.update(reason="clipped")
    else:
        stacks.update(reason="outside-hitboxes" if target else "no-hitboxes")
    return stacks


def resolve_target(frame, args):
    """Select a single hitbox or a component and its entire dispatch subtree."""
    tree = frame["componentTree"]
    nodes, boxes = tree["nodes"], tree["hitboxes"]
    if args.hitbox is not None:
        if 0 <= args.hitbox < len(boxes):
            return boxes[args.hitbox]["node"], boxes[args.hitbox], {args.hitbox}
        return None
    if args.node is not None:
        matches = [args.node] if 0 <= args.node < len(nodes) else []
    else:
        # Only match a component wrapper's own type, never a nested type
        # parameter. Re-resolve every frame as indices can shift on redraw.
        pattern = re.compile(r"gpui::element::Component<glassloom::(?:\w+::)*" +
                             re.escape(args.target) + r"(?:<.*>)?>")
        matches = [i for i, node in enumerate(nodes) if pattern.fullmatch(node["type"])]
    if len(matches) > 1:
        raise ReceiptError("ambiguous-target", stage=frame["stage"], target=args.target,
                           candidates=[dict(node=i, boundsPt=nodes[i]["boundsPt"]) for i in matches])
    if not matches:
        return None
    index = matches[0]
    descendants = {index}
    for i in range(index + 1, len(nodes)):
        if nodes[i]["parent"] in descendants:
            descendants.add(i)
    return index, nodes[index], {i for i, box in enumerate(boxes) if box["node"] in descendants}


def verify_frame(frame, viewport, args, position):
    """Check membership in GPUI hit stacks, never infer event delivery."""
    tree = frame["componentTree"]
    if not all(type(viewport[k]) is int and viewport[k] > 0 for k in ("width", "height")):
        raise ValueError("invalid viewport")
    result = dict(stage=frame["stage"], viewportPt=viewport, window=frame.get("window"))
    resolved = resolve_target(frame, args)
    if resolved is None:
        return dict(result, hits=[dict(reachable=False, reason="target-not-found")])
    index, root, target = resolved
    kind = tree["nodes"][index]["type"] if index is not None else None
    result.update(node=index, type=kind, boundsPt=root["boundsPt"], clipPt=root["clipPt"],
                  targetHitboxes=[dict(tree["hitboxes"][i], hitbox=i) for i in sorted(target)])
    l, t, r, b = root["boundsPt"]
    if position is not None:
        samples = [("at", *position)]
    elif l >= r or t >= b:
        return dict(result, hits=[dict(reachable=False, reason="empty-bounds")])
    else:
        x, y = (l + r) / 2, (t + b) / 2
        samples = [("center", x, y)]
        if args.edges:
            dx, dy = min(2, (r - l) / 4), min(2, (b - t) / 4)
            samples.extend([("top", x, t + dy), ("right", r - dx, y),
                            ("bottom", x, b - dy), ("left", l + dx, y)])
    hits = []
    for sample, x, y in samples:
        if not number(x) or not number(y):
            raise ValueError("invalid sample")
        if 0 <= x < viewport["width"] and 0 <= y < viewport["height"]:
            hit = hit_stacks(tree, (x, y), target)
        else:
            hit = dict(reachable=False, scrollReachable=False, reason="outside-viewport")
        hits.append(dict(hit, sample=sample, positionPt=[x, y]))
    return dict(result, hits=hits)


def frame_areas(frame):
    """Normalize paint bounds and pixel probes, keeping their origins separate."""
    def bounds(rect):
        left, top, right, bottom = rect
        if not (all(map(number, rect)) and left < right and top < bottom):
            raise ValueError("invalid area")
        return rect

    if not isinstance(frame["lenses"], list) or not isinstance(frame.get("regions", {}), dict):
        raise ValueError("invalid geometry")
    for index, lens in enumerate(frame["lenses"]):
        x, y, w, h = (lens[k] for k in ("x", "y", "width", "height"))
        if (not all(map(number, (x, y, w, h, lens["strength"]))) or not 0 <= lens["strength"] <= 1
                or type(lens["flags"]) is not int or not 0 <= lens["flags"] <= 255):
            raise ValueError("invalid lens")
        yield dict(kind="lens", index=index, boundsPt=bounds([x, y, x + w, y + h]),
                   strength=lens["strength"], flags=lens["flags"])
    for name, region in frame.get("regions", {}).items():
        if (not name or ("changed" in region and type(region["changed"]) is not bool)
                or ("coverage" in region and not (number(region["coverage"]) and 0 <= region["coverage"] <= 1))):
            raise ValueError("invalid probe")
        yield dict(kind="probe", name=name, boundsPt=bounds(region["bounds"]),
                   **{k: region[k] for k in ("changed", "coverage") if k in region})


def pointer_events(event, path=()):
    # Library records descriptive key and click strings without coordinates.
    if isinstance(event, str):
        return
    kind, args = event["kind"], event.get("args")
    if kind == "burst":
        if not isinstance(args, list):
            raise ValueError("invalid input burst")
        for index, item in enumerate(args):
            if not isinstance(item, dict):
                raise ValueError("invalid burst child")
            yield from pointer_events(item, path + (index,))
    elif kind == "wheel" and "positionPt" in event:
        # Older reports only supply the signed delta. Do not invent a hit
        # position from the current fixture for an earlier recording.
        x, y = event["positionPt"]
        if not all(map(number, (x, y, args))):
            raise ValueError("invalid wheel sample")
        yield (x, y), event, path
    elif kind in ("contact", "press", "release", "drag", "hover", "right-click"):
        x, y = (args["x"], args["y"]) if kind == "contact" else args
        if not number(x) or not number(y):
            raise ValueError("invalid input position")
        yield (x, y), event, path


def recorded_point(position, frames, frame, viewport, scale, areas):
    x, y = position
    hits = []
    for i, area in enumerate(areas):
        left, top, right, bottom = area["boundsPt"]
        if left <= x < right and top <= y < bottom:
            hits.append(i)
    # Only compare samples in the same coordinate space. A resized
    # window or a settings sheet has a different viewport.
    samples = []
    for other in frames:
        if frame.get("window") != other.get("window") or other.get("viewport", viewport) != viewport:
            continue
        events, paths = [], []
        for pos, event, path in pointer_events(other["input"]):
            if pos == position:
                events.append(event)
                if path:
                    paths.append(path)
        if events:
            fields = ("actions", "pressHandled", "pressRoute", "value", "changes", "toggleRequests")
            sample = dict(stage=other["stage"], events=events,
                          **{k: other[k] for k in fields if k in other})
            # Actions and requests describe the checkpoint as a whole. Keep
            # surrounding keys and off-point inputs out of the exact matches.
            if paths:
                sample.update(input=other["input"], eventPaths=paths)
            samples.append(sample)
    return dict(positionPt=[x, y], pixel=[math.floor(x * scale), math.floor(y * scale)],
                areaIndices=hits, samples=samples, clickable=None, hitTarget=None)


def receipt_artifact(report, case, stage, viewport, scale, artifact):
    if artifact is None:
        return None
    folder = Path("target/inspect") / report["session"] / str(report["generation"])
    if report["phase"] == "suite":
        folder = folder / "cases" / case["scene"] / case["scenario"]
    if (artifact["path"] != (folder / "replay" / (stage + ".png")).as_posix()
            or not re.fullmatch("[0-9a-f]{64}", artifact["sha256"])
            or any(artifact[k] != viewport[k] * scale for k in ("width", "height"))):
        raise ValueError("invalid recorded capture")
    return artifact


def query_frame(report, case, frame, artifacts, position, sample_frames):
    stage = frame["stage"]
    viewport = frame_viewport(case["scene"], case["settings"], frame, case["scenario"])
    scale = case["settings"]["scale"]
    if not all(type(viewport[k]) is int and viewport[k] > 0 for k in ("width", "height")):
        raise ValueError("invalid viewport")
    areas = list(frame_areas(frame))
    artifact = receipt_artifact(report, case, stage, viewport, scale, artifacts.get(stage))
    point = None
    if position is not None and 0 <= position[0] < viewport["width"] and 0 <= position[1] < viewport["height"]:
        point = recorded_point(position, sample_frames, frame, viewport, scale, areas)
        if "componentTree" in frame:
            point.update(hit_stacks(frame["componentTree"], position))
    return dict(stage=stage, viewportPt=viewport, areas=areas, point=point, recordedArtifact=artifact,
                componentTree=frame.get("componentTree"),
                observations={k: v for k, v in frame.items() if k not in ("lenses", "regions", "componentTree")})


def profile_frames(frames):
    """Summarize sampled paint geometry and renderer costs, independent of replay waits."""
    costs = {field: dict(samples=0, peakStage=None, peakMs=None)
             for field in ("gpuDrawMs", "drawAndReadbackMs")}
    steps, shifts = [], []
    previous, previous_bounds = None, Counter()
    for frame in frames:
        state = frame["observations"]
        stage = frame["stage"]
        # Paint order can change halfway through a drag. Cancel unchanged
        # rectangles with multiplicity, never pair lenses by their array index.
        current = Counter(tuple(a["boundsPt"]) for a in frame["areas"] if a["kind"] == "lens")
        step = dict(stage=stage, lensCount=sum(current.values()))
        if tree := frame.get("componentTree"):
            step.update(nodeCount=len(tree["nodes"]), hitboxCount=len(tree["hitboxes"]),
                        focusedNodes=[i for i, node in enumerate(tree["nodes"]) if node["focused"]])
        for field, cost in costs.items():
            ms = state.get(field)
            if field in state and (not number(ms) or ms < 0):
                raise ValueError("invalid renderer timing")
            if field == "gpuDrawMs" and ms == 0:  # Unavailable in the Metal capture.
                ms = None
            step[field] = ms
            if ms is not None:
                cost["samples"] += 1
                if cost["peakMs"] is None or ms > cost["peakMs"]:
                    cost.update(peakStage=stage, peakMs=ms)
        if previous is None:
            step["baseline"] = "initial"
        elif previous["observations"].get("window") != state.get("window"):
            step["baseline"] = "window"
        elif previous["viewportPt"] != frame["viewportPt"]:
            step["baseline"] = "viewport"
        elif current != previous_bounds:
            removed = list((previous_bounds - current).elements())
            added = list((current - previous_bounds).elements())
            step.update(removedBoundsPt=removed, addedBoundsPt=added)
            if len(removed) == len(added) == 1:
                left, top, right, bottom = (b - a for a, b in zip(removed[0], added[0]))
                step["centerDeltaPt"] = [(left + right) / 2, (top + bottom) / 2]
                step["sizeDeltaPt"] = [right - left, bottom - top]
                shifts.append(math.hypot(*step["centerDeltaPt"]))
        if "baseline" in step:
            step.update(viewportPt=frame["viewportPt"], boundsPt=list(current.elements()))
            if "window" in state:
                step["window"] = state["window"]
        steps.append(step)
        previous, previous_bounds = frame, current
    return dict(costs=costs, steps=steps, isolatedChanges=len(shifts),
                isolatedCenterTravelPt=math.fsum(shifts) if shifts else None)


class ReceiptError(ValueError):
    def __init__(self, reason, **details):
        self.reason, self.details = reason, details


def matching_cases(report, args):
    if (not isinstance(report, dict) or type(report.get("schema")) is not int
            or report["schema"] != 1 or report.get("backend") != "macos"
            or report.get("phase") not in ("suite", "replay")):
        raise ValueError("invalid report")
    if report.get("status") not in ("passed", "failed"):
        raise ReceiptError("report-unavailable", reportStatus=report.get("status"))
    cases = report["results"] if report["phase"] == "suite" else [report]
    if (not isinstance(cases, list) or not cases
            or not re.fullmatch("session-[a-zA-Z0-9_-]+", report["session"])
            or type(report["generation"]) is not int or report["generation"] < 1
            or not re.fullmatch("[0-9a-f]{64}", report["build"])):
        raise ValueError("invalid report")
    matches = {}
    for case in cases:
        scene, scenario = case["scene"], case["scenario"]
        if not re.fullmatch(r"native/[a-z0-9-]+", scene) or not re.fullmatch(r"[a-z0-9-]+", scenario):
            raise ValueError("invalid case")
        if (args.scene is None or scene == args.scene) and (args.scenario is None or scenario == args.scenario):
            if (scene, scenario) in matches:
                raise ValueError("duplicate case")
            matches[scene, scenario] = case
    if not matches:
        raise ReceiptError("case-not-found")
    return matches


def checked_case(report, case):
    if "observations" not in case or case["status"] not in ("passed", "failed"):
        raise ReceiptError("case-unavailable", caseStatus=case.get("status"))
    settings = case["settings"]
    capture = settings["capture"]
    if (capture not in ("always", "frames", "failure", "never")
            or settings.get("backend", "macos") != "macos"
            or not isinstance(case["artifacts"], list)
            or not all(isinstance(case[k], str) and case[k] for k in ("source", "implementation"))
            or (report["status"] == "passed" and case["status"] != "passed")
            or (case["status"] == "passed") != (not case["failures"])
            or not number(settings["scale"]) or settings["scale"] <= 0):
        raise ValueError("invalid case")
    images = [a["stage"] for a in case["artifacts"]]
    validate_report(dict(case, images=images), capture)
    return case["observations"]["checkpoints"]


def tree_changes(before, after):
    # Indices describe the recorded paint order. Never match by type alone,
    # since siblings of the same type can have different focus and owners.
    for group in ("nodes", "hitboxes", "probe"):
        left, right = before[group], after[group]
        if group == "probe":
            left, right = [left], [right]
        if len(left) != len(right):
            yield group, None, "count", len(left), len(right)
        for index, (old, new) in enumerate(zip(left, right)):
            if old != new:
                for field in sorted(set(old) | set(new)):
                    if field not in old or field not in new or old[field] != new[field]:
                        yield group, index, field, old.get(field), new.get(field)


def compare_trees(args):
    """Compare two successful replays without opening any referenced files."""
    before, after = (read_receipt(p) for p in (args.against, args.report))
    previous, current = (matching_cases(r, args) for r in (before, after))
    if before["status"] != "passed" or after["status"] != "passed":
        raise ReceiptError("failed-replay")
    if previous.keys() != current.keys():
        raise ReceiptError("different-cases", added=sorted(current.keys() - previous.keys()),
                           removed=sorted(previous.keys() - current.keys()))
    frames = changed = 0
    counts, fields, examples = Counter(), Counter(), []
    maximum = 0
    for key, case in current.items():
        old = previous[key]
        a, b = checked_case(before, old), checked_case(after, case)
        where = dict(scene=key[0], scenario=key[1])
        if not all(c["settings"].get("componentTree") for c in (old, case)):
            raise ReceiptError("tree-required", **where)
        if {**old["settings"], "capture": None, "watch": None} != {**case["settings"], "capture": None, "watch": None}:
            raise ReceiptError("different-settings", **where)
        if [f["stage"] for f in a] != [f["stage"] for f in b]:
            raise ReceiptError("different-stages", **where)
        for first, second in zip(a, b):
            where["stage"] = first["stage"]
            if (first.get("window") != second.get("window")
                    or frame_viewport(key[0], old["settings"], first, key[1])
                    != frame_viewport(key[0], case["settings"], second, key[1])):
                raise ReceiptError("different-viewport", **where)
            if first.get("input") != second.get("input"):
                raise ReceiptError("different-input", **where)
            left, right = first["componentTree"], second["componentTree"]
            frames += 1
            for group in ("nodes", "hitboxes"):
                counts[group] += len(right[group])
            if left == right:
                continue
            changed += 1
            for group, index, field, x, y in tree_changes(left, right):
                fields[group + "." + field] += 1
                if field in ("boundsPt", "clipPt"):
                    maximum = max(maximum, max(abs(u - v) for u, v in zip(x, y)))
                if len(examples) < 24:
                    examples.append(dict(**where, group=group, index=index, field=field, before=x, after=y))
    emit(backend="macos", phase="diff", status="changed" if changed else "matched",
         baselineBuild=before["build"], build=after["build"], cases=len(current), checkpoints=frames,
         changedCheckpoints=changed, maxEdgeDeltaPt=maximum, entries=counts, changes=fields,
         examples=examples, omitted=sum(fields.values()) - len(examples))
    return int(bool(changed))


def query_receipt(args):
    """Offline only. Never open a binary, source or image path from a receipt."""
    def reject(reason, **details):
        emit(backend="macos", phase=args.command, status="failed", reason=reason, **details)
        return 2

    try:
        if args.command == "diff":
            return compare_trees(args)
        report = read_receipt(args.report)
        matches = matching_cases(report, args)
        if len(matches) > 1:
            return reject("case-required", cases=[dict(scene=s, scenario=n) for s, n in matches])
        (scene, scenario), case = next(iter(matches.items()))
        frames = checked_case(report, case)
        settings = case["settings"]
        artifacts = {a["stage"]: a for a in case["artifacts"]}
        stages = {f["stage"]: f for f in frames}
        stage = args.stage if args.stage is not None else "final"
        if stage not in stages:
            return reject("stage-not-found", stages=list(stages))
        scale = settings["scale"]
        position = None
        if args.at is not None:
            try:
                x, y = map(float, args.at.split(","))
            except ValueError:
                return reject("invalid-point")
            if not (number(x) and number(y)):
                return reject("invalid-point")
            position = (x, y)
        if args.command == "verify":
            if not settings.get("componentTree"):
                return reject("tree-required")
            if report["status"] != "passed":
                return reject("failed-replay")
            selected = frames if args.timeline else [stages[stage]]
            checks = [verify_frame(f, frame_viewport(scene, settings, f, scenario), args, position)
                      for f in selected]
            misses = sum(not hit["reachable"] for check in checks for hit in check["hits"])
            emit(backend="macos", phase="verify", status="failed" if misses else "passed",
                 session=report["session"], generation=report["generation"], build=report["build"],
                 scene=scene, scenario=scenario, scale=scale, target=args.target, node=args.node, hitbox=args.hitbox,
                 frames=checks, misses=misses)
            return int(bool(misses))
        if args.timeline or args.profile:
            # Each checkpoint contributes its own events once. Resizes or a
            # second window may put the point outside some of the viewports.
            timeline = [query_frame(report, case, f, artifacts, position, [f]) for f in frames]
            if position is not None and all(f["point"] is None for f in timeline):
                return reject("invalid-point")
            result = dict(frames=timeline, atPt=position) if args.timeline else {}
            if args.profile:
                result["profile"] = profile_frames(timeline)
        else:
            result = query_frame(report, case, stages[stage], artifacts, position, frames)
            if position is not None and result["point"] is None:
                return reject("invalid-point", viewportPt=result["viewportPt"])
        result.setdefault("componentTree", None)
        emit(backend="macos", phase="query", status="ok", reportStatus=report["status"],
             session=report["session"], generation=report["generation"], build=report["build"],
             scene=scene, scenario=scenario, source=case["source"], implementation=case["implementation"],
             caseStatus=case["status"], failures=case["failures"], stages=list(stages),
             scale=scale, settings=settings, **result)
        return 0
    except ReceiptError as exc:
        return reject(exc.reason, **exc.details)
    except OSError:
        return reject("report-unreadable")
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError, RecursionError):
        return reject("invalid-report")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=("list", "run", "watch", "suite", "query", "verify", "diff"))
    parser.add_argument("scene", nargs="?", choices=CATALOG)
    parser.add_argument("--backend", choices=["macos"])
    parser.add_argument("--scenario")
    parser.add_argument("--report", type=Path, help="query a saved native JSON/JSONL report, or - for stdin")
    parser.add_argument("--against", type=Path, help="baseline JSON or JSONL report for a component tree diff")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--stage", help="recorded checkpoint to query (default: final)")
    selection.add_argument("--timeline", action="store_true",
                           help="return all checkpoints in order, with point samples local to each frame")
    parser.add_argument("--tree", action="store_true",
                        help="record the GPUI element hierarchy, focus and hitboxes at each checkpoint")
    parser.add_argument("--profile", action="store_true",
                        help="summarize lens bounds changes and renderer costs, optionally alongside --timeline")
    parser.add_argument("--at", metavar="X,Y", help="window point to compare with paint, probes and recorded events")
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--target", help="verify a unique Glassloom component name, e.g. GlassSlider")
    target.add_argument("--node", type=int, help="verify one frame-local GPUI node by index")
    target.add_argument("--hitbox", type=int, help="verify one frame-local hitbox by index")
    parser.add_argument("--edges", action="store_true", help="verify the center plus four inset edge midpoints")
    parser.add_argument("--starter-src", type=Path,
                        help="use a trusted Library or Glass Studio starter's src directory")
    parser.add_argument("--jobs", type=int, choices=range(1, 5))
    parser.add_argument("--capture", choices=["always", "frames", "failure", "never"])
    parser.add_argument("--json", "--jsonl", action="store_true")
    args = parser.parse_args()
    if args.tree and args.command not in ("run", "watch", "suite"):
        parser.error("--tree requires run, watch or suite")
    if args.command == "verify":
        if (not args.report or args.against or args.starter_src or args.jobs or args.capture or args.profile
                or args.edges and args.at is not None):
            parser.error("verify requires --report, takes --edges or --at and accepts no build or profile options")
        if args.node is not None or args.hitbox is not None:
            if (args.node or 0) < 0 or (args.hitbox or 0) < 0 or args.timeline:
                parser.error("--node and --hitbox require a nonnegative index and a single frame")
        elif not re.fullmatch(r"[A-Za-z_]\w*", args.target or ""):
            parser.error("verify requires --target NAME, --node INDEX or --hitbox INDEX")
        return query_receipt(args)
    if args.target is not None or args.node is not None or args.hitbox is not None or args.edges:
        parser.error("--target, --node, --hitbox and --edges require verify")
    if args.command == "diff":
        if (not args.report or not args.against or args.report == args.against == Path("-")
                or args.starter_src or args.jobs or args.capture or args.stage is not None
                or args.timeline or args.profile or args.at is not None):
            parser.error("diff requires --report and --against, at most one stdin, and no build or query options")
        return query_receipt(args)
    if args.against:
        parser.error("--against requires diff")
    if args.command == "query":
        if not args.report or args.starter_src is not None or args.jobs is not None or args.capture:
            parser.error("query requires --report and takes no build or capture options")
        if args.profile and (args.stage is not None or args.at is not None and not args.timeline):
            parser.error("--profile covers all stages. Use --timeline with --profile for point queries")
        return query_receipt(args)
    if args.report is not None or args.stage is not None or args.timeline or args.profile or args.at is not None:
        parser.error("--report, --stage, --timeline, --profile and --at require query")
    overrides = None
    if args.starter_src is not None:
        if args.command == "list" or not CATALOG.get(args.scene, {}).get("starterFiles"):
            parser.error("--starter-src requires native/library or native/studio")
        overrides = starter_sources(args.scene, args.starter_src)
    args.overrides = overrides
    if args.jobs is not None and args.command != "suite":
        parser.error("--jobs requires suite")
    if args.command == "list":
        if args.scene or args.scenario is not None or args.capture:
            parser.error("list takes no replay options")
        emit(backend="macos", scenes=CATALOG)
        return 0
    if args.command == "suite":
        if args.scenario is not None:
            parser.error("use run for a single scenario")
        args.jobs = args.jobs or 4
    else:
        if not args.scene:
            parser.error("a scene is required")
        scenarios = CATALOG[args.scene]["scenarios"]
        if args.scenario is None:
            args.scenario = scenarios[0]
        if args.scenario not in scenarios:
            parser.error("unknown scenario")
    args.capture = args.capture or "always"
    if sys.platform != "darwin":
        emit(backend="macos", status="unsupported", reason="macos-required")
        return 2
    os.umask(0o077)
    CACHE.mkdir(parents=True, exist_ok=True)
    base = ROOT / "target/inspect"
    base.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="session-", dir=base))
    generation = 0
    while True:
        generation += 1
        if generation > 8:
            shutil.rmtree(directory / str(generation - 8))
        before = revision(overrides)
        result = replay(args, directory, generation)
        if args.command != "watch":
            return 0 if result["status"] == "passed" else 1
        wait_for_save(before, result["status"] == "stale", overrides)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(0 if "watch" in sys.argv[1:] else 130)

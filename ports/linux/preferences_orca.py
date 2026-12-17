"""Collect Orca's own utterance strings on the fixture's private accessibility bus."""
from contextlib import ExitStack, contextmanager
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import time

from atspi_fixture import eventually
from library_speech import running, speech_in_window, stop_reader


@contextmanager
def announcements(backend, out, press, *, executable):
    """Optional. The app stays on its original display, even on Wayland."""
    if not executable:
        yield None
        return
    # Keep unfiltered input diagnostics private to this disposable session.
    debug = Path(os.environ["XDG_RUNTIME_DIR"]) / "orca.debug"
    starts = {}
    with ExitStack() as stack:
        log = stack.enter_context((out / "reader.log").open("w"))
        env = dict(os.environ, GDK_BACKEND="x11")
        if backend == "wayland":
            # Orca 48 needs XKB. Supply a private X display for the reader
            # only, independent of the keymap created by each wtype command.
            path = debug.with_suffix(".display")
            with path.open("w") as display:
                stack.enter_context(running(["Xvfb", "-displayfd", "1", "-screen", "0",
                                             "1024x720x24", "-nolisten", "tcp"], display))
                eventually(lambda: path.read_text().strip().isdigit(), "Reader display did not start")
            env["DISPLAY"] = ":" + path.read_text().strip()
        version = subprocess.check_output([executable, "--version"], env=env, text=True).strip()
        reader = stack.enter_context(running([executable, f"--debug-file={debug}"], log, env))
        eventually(lambda: debug.exists() and "SPEECH OUTPUT:" in debug.read_text(errors="replace"),
                   "Orca did not start. See reader.log")
        time.sleep(.5)
        yield starts
        time.sleep(.4)
        end = datetime.now()
        assert reader.poll() is None, "Orca exited during the replay"
        stop_reader(reader, press)
    lines = debug.read_text(errors="replace").splitlines()
    if reader.returncode not in (0, 15) or not any("ORCA: Shutdown complete" in line for line in lines):
        raise RuntimeError(f"Incomplete Orca log (exit {reader.returncode}). Repeat the replay.")
    ends = [*list(starts.values())[1:], end]
    states = {name: speech_in_window(lines, start, stop)
              for (name, start), stop in zip(starts.items(), ends, strict=True)}
    report = dict(reader=version, display="isolated-xvfb" if backend == "wayland" else "x11",
                  shutdown_complete=True, states=states)
    (out / "utterances.json").write_text(json.dumps(report, indent=2) + "\n")

"""Start a private Wayland input method before the first keyboard focus."""
from contextlib import contextmanager
import os
import re
import subprocess

from atspi_fixture import Atspi, eventually, example_application


@contextmanager
def frame_after(root, event):
    """Allow a resize or scale change to reach the buffer before capture."""
    with (root / "window.log").open(errors="replace") as log:
        start = log.seek(0, os.SEEK_END)
        yield

        def ready():
            log.seek(start)
            trace = log.read()
            _, found, tail = trace.partition(event)
            if found:
                frame = re.search(r"wl_surface[@#]\d+\.frame\(new id (wl_callback[@#]\d+)\)", tail)
                return frame and f"{frame[1]}.done(" in tail[frame.end():]

        eventually(ready, f"No Wayland frame callback after {event}")


def committed(root):
    # A set_cursor_rectangle request only takes effect at the next commit.
    log = (root / "window.log").read_text(errors="replace")
    events = re.findall(r'zwp_text_input_v3[@#]\d+\.(set_cursor_rectangle|commit)\(([-\d, ]*)\)', log)
    pending = None
    anchors = []
    for action, args in events:
        if action == "set_cursor_rectangle":
            pending = [int(x) for x in args.split(",")]
        elif pending:
            anchors.append(pending)
            pending = None
    return anchors


@contextmanager
def session(root, example, *args):
    assert os.environ["WLR_BACKENDS"] == "headless"
    binary = os.environ["GLASS_FIXTURE_IME"]
    with subprocess.Popen([binary], text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as ime:
        assert ime.stdout.readline().strip() == "ready"
        # Register the input method before Sway assigns keyboard focus.
        with (root / "window.log").open("w") as log, subprocess.Popen(
            [example, *args], env={**os.environ, "WAYLAND_DEBUG": "client"},
            stdout=log, stderr=subprocess.STDOUT
        ) as process:
            try:
                app = example_application(process.pid)
                app.set_cache_mask(Atspi.Cache.NONE)

                def send(command):
                    print(command, file=ime.stdin, flush=True)
                    assert ime.stdout.readline().strip() == "ok", command

                yield app, send
            finally:
                process.terminate()
        ime.stdin.close()
        assert ime.wait(timeout=3) == 0

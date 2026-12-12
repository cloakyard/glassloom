"""Replay the library with Orca and record the disposable desktop's audio output."""
from array import array
from contextlib import ExitStack, contextmanager
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import wave

STEPS = [
    ("opened", None, ("Find places entry",)),
    ("filter", "p", ("p",)),
    ("list", "Tab", ("Places tree",)),
    ("selected", "Down", ("Pine",)),
    ("find", "ctrl+f", ("Find places entry", "p selected")),
    ("settings", "ctrl+comma", ("Library Settings", "Profile entry", "Home selected")),
]
SEARCH = dict(role="entry", name="Find places")
FOCUS = {
    "opened": SEARCH, "filter": SEARCH, "find": SEARCH,
    "list": dict(role="tree", name="Places"),
    "selected": dict(role="tree item", name="Pine"),
    "settings": dict(role="entry", name="Profile"),
}
RATE = 16000


@contextmanager
def running(command, output, env=None):
    process = subprocess.Popen(command, stdout=output, env=env)
    try:
        yield process
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def key(backend, shortcut):
    if backend == "x11":
        args = ["xdotool", "key", shortcut]
    else:
        modifier, _, name = shortcut.rpartition("+")
        args = ["wtype", "-M", modifier, "-k", name, "-m", modifier] if modifier else ["wtype", "-k", name]
    subprocess.run(args, check=True, timeout=10)


def speech_in_window(lines, start, end):
    phrases = []
    for line in lines:
        match = re.match(r"^(\d\d:\d\d:\d\d\.\d+) - SPEECH OUTPUT: '(.*?)' \{", line)
        if match:
            clock = datetime.strptime(match[1], "%H:%M:%S.%f").time()
            when = datetime.combine(start.date(), clock)
            if end.date() != start.date() and clock < start.time():
                when += timedelta(days=1)
            if start <= when < end:
                phrases.append(match[2])
    return phrases


def failures(report):
    """Check each step even if an earlier key echo was missing or the reader exited."""
    issues = {}
    for name, _, expected in STEPS:
        state = report["states"].get(name)
        if state is None:
            issues[name] = ["missing checkpoint"]
            continue
        spoken = " ".join(state["phrases"]).casefold()
        problems = [f"missing {phrase}" for phrase in expected
                    if not re.search(r"\b" + re.escape(phrase.casefold()) + r"\b", spoken)]
        if state["active_audio_ms"] < 50:
            problems.append("insufficient audio")
        if state.get("focus") is None:
            problems.append("focus unavailable")
        elif state["focus"] != FOCUS[name]:
            problems.append("wrong focus")
        if report["interrupted"] and report["interrupted"]["state"] == name:
            problems.append("interrupted")
        if problems:
            issues[name] = problems
    return issues


def replay(backend, out, binary):
    from atspi_fixture import Atspi, descendants, eventually, example_application

    debug = out / "orca.log"
    subprocess.run(["pulseaudio", "--start"], check=True)
    source = subprocess.check_output(["pactl", "get-default-source"], text=True).strip()
    assert source.endswith(".monitor"), source
    windows = {}
    focus = {}
    interrupted = None
    with ExitStack() as stack:
        log = stack.enter_context((out / "processes.log").open("w"))
        reader_env = os.environ.copy()
        reader_display = "x11"
        if backend == "wayland":
            assert "DISPLAY" not in os.environ and os.environ["WAYLAND_DISPLAY"]
            reader_display = "xwayland"
            reader_env["DISPLAY"] = os.environ["GLASS_ORCA_DISPLAY"]
            reader_env["GDK_BACKEND"] = "x11"
            if os.environ.get("GLASS_ORCA_ISOLATED_KEYMAP") == "1":
                # Give only Orca a separate XKB display. The library and wtype
                # still use the same native Sway session and accessibility bus.
                reader_display = "isolated-xvfb"
                reader_env["DISPLAY"] = ":88"
                stack.enter_context(running(["Xvfb", ":88", "-screen", "0", "1024x720x24",
                                            "-nolisten", "tcp"], log))
                eventually(lambda: subprocess.run(["xdotool", "getdisplaygeometry"], env=reader_env,
                                                   stdout=log, stderr=log).returncode == 0,
                           "Orca's isolated X display did not start")
        reader = stack.enter_context(running(["orca", f"--debug-file={debug}"], log, reader_env))
        eventually(lambda: debug.exists() and "SPEECH OUTPUT:" in debug.read_text(errors="replace"),
                   "Orca did not start speech")
        time.sleep(2)  # Let its startup announcement finish before recording the app.
        for name, shortcut, _ in STEPS:
            with (out / f"{name}.pcm").open("wb") as raw, running(
                ["parec", f"--device={source}", "--raw", "--format=s16le", f"--rate={RATE}", "--channels=1"], raw
            ):
                time.sleep(.25)
                start = datetime.now()
                if shortcut:
                    key(backend, shortcut)
                else:
                    app = stack.enter_context(running([binary], log))
                    application = example_application(app.pid)
                    application.set_cache_mask(Atspi.Cache.NONE)
                time.sleep(4)
                windows[name] = (start, datetime.now())
            if reader.poll() is not None or app.poll() is not None:
                interrupted = dict(state=name, orca_exit=reader.poll(), library_exit=app.poll())
                break
            for node in descendants(application):
                node.clear_cache()
                if node.get_state_set().contains(Atspi.StateType.FOCUSED):
                    focus[name] = dict(role=node.get_role_name(), name=node.get_name())
                    break

    lines = debug.read_text(errors="replace").splitlines()
    versions = subprocess.check_output(["dpkg-query", "-W", "orca", "speech-dispatcher",
                                        "speech-dispatcher-espeak-ng", "pulseaudio"], text=True)
    report = dict(backend=backend, scale=int(os.environ["GLASS_SCALE"]), appearance=os.environ["GLASS_APPEARANCE"],
                  packages=dict(line.split("\t") for line in versions.splitlines()), source=source,
                  reader_display=reader_display, interrupted=interrupted, states={})
    for name, window in windows.items():
        phrases = speech_in_window(lines, *window)
        raw = out / f"{name}.pcm"
        data = raw.read_bytes()
        samples = array("h", data)
        if sys.byteorder != "little":
            samples.byteswap()
        active_ms = round(1000 * sum(abs(sample) > 180 for sample in samples) / RATE)
        with wave.open(str(out / f"{name}.wav"), "wb") as audio:
            audio.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
            audio.writeframes(data)
        raw.unlink()
        report["states"][name] = dict(phrases=phrases, active_audio_ms=active_ms, focus=focus.get(name))
    report["failures"] = failures(report)
    (out / "results.json").write_text(json.dumps(report, indent=2) + "\n")
    assert not report["failures"], (report["failures"], interrupted)
    print(f"Orca emitted all six expected announcements with audio on {backend}.")


if __name__ == "__main__":
    replay(sys.argv[1], Path(sys.argv[2]), sys.argv[3])

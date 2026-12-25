"""Check mixed text composition through Sway's text-input-v3 protocol."""
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import time

from edit_input import TRIALS, observe, select
from atspi_fixture import Atspi, eventually
from ime_fixture import committed, frame_after, session
from pointer_fixture import fixture_pointer, visible_snapshot


def geometry():
    tree = subprocess.check_output(["swaymsg", "-t", "get_tree"])
    return subprocess.check_output(["jq", "-c", '.. | objects | select(.name? == "Trail notes") | .rect'],
                                   input=tree).decode().strip()


def reflow(entry, start):
    # The mark begins on the same line throughout. Only the caret crosses
    # the soft wrap. The previous layout must not supply the new anchor.
    rows = []
    steps = ("cancel", "convert") * 2 + ("inside", "segment", "discard")
    for i, action in enumerate(steps):
        mark = "みず" if action == "cancel" else "🌊東京湾"
        stage = "cancelled" if action == "discard" else "marked"
        previous = len(committed(folder))
        send(action)
        eventually(lambda: len(committed(folder)) > previous, f"No new cursor position at {action}")
        time.sleep(.2)
        row = observe(entry, "wrap", stage, start, mark)
        if stage == "marked":
            visible_snapshot("wayland", rect, folder / f"reflow-{i}.png")
        anchors = committed(folder)
        rows.append(dict(row, rect=anchors[-1], updates=anchors[previous:]))
        (folder / "reflow.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n")


def trial(name, label, y, start, end):
    pointer("move", 74, y)
    pointer("press")
    pointer("release")

    pointer("move", 366, 27)  # Keep the cursor clear of both underlines.
    entry = select(app, label, start, end)
    for stage, action in (("selected", None), ("marked", "convert"), ("committed", "commit"),
                          ("undo", "z"), ("pre-cancel", "convert"), ("cancelled", "discard"),
                          ("redo", "y"), ("restored", "z")):
        previous = len(committed(folder))
        if action in ("z", "y"):
            subprocess.run(["wtype", "-M", "ctrl", "-k", action, "-m", "ctrl"], check=True)
        elif action:
            send(action)
        # A busy renderer can publish the accessible value a frame before
        # the new cursor rectangle. Wait for both before sending another key.
        offset = {"convert": start + 4, "commit": start + 2, "y": start + 2}.get(action, end)

        def ready():
            entry.clear_cache()
            return (Atspi.Text.get_caret_offset(entry.get_text_iface()) == offset
                    and (not action or len(committed(folder)) > previous))

        eventually(ready, f"{name} did not publish selection and anchor for {stage}")
        time.sleep(.2)
        row = observe(entry, name, stage, start, "🌊東京湾")
        if stage == "marked":
            visible_snapshot("wayland", rect, folder / f"{name}.png")
            if name in ("title", "wrap"):
                # Same text and logical position. Only the caret should change.
                anchor = committed(folder)[-1]
                for command, offset in (("hidden", -1), ("convert", 13)):
                    with frame_after(folder, f'.preedit_string("🌊東京湾", {offset}, {offset})'):
                        send(command)
                    assert row == observe(entry, name, stage, start, "🌊東京湾")
                    assert committed(folder)[-1] == anchor
                    visible_snapshot("wayland", rect, folder / f"{name}-{command}.png")
        anchors = committed(folder)
        history.append(dict(row, rect=anchors[-1], commits=len(anchors)))
        (folder / "tree.json").write_text(json.dumps(history, indent=2, ensure_ascii=False) + "\n")

    if name == "wrap":
        reflow(entry, start)


def wait_for_enter(interface):
    pattern = re.compile(rf"{interface}[@#]\d+\.enter\(")
    eventually(lambda: pattern.search((folder / "window.log").read_text(errors="replace")),
               f"No {interface} focus on the editor surface")


example, output = sys.argv[1:]
folder = Path(output)
history = []
with session(folder, example, "--study", "--mixed") as (app, send):
    rect = eventually(geometry, "Trail notes did not open")
    wait_for_enter("zwp_text_input_v3")
    with fixture_pointer("wayland", int(os.environ["GLASS_SCALE"]), rect) as pointer:
        # Sway can acknowledge a virtual pointer before the editor binds
        # it. Wait for the client to receive entry, or the first press
        # can be lost while the release still reaches the window.
        pointer("move", 366, 27)
        wait_for_enter("wl_pointer")
        for args in TRIALS:
            trial(*args)

# Keep just the seat and input events needed to reproduce the hotplug check.
log = (folder / "window.log").read_text(errors="replace")
events = re.findall(r'(?:wl_seat[@#]\d+\.capabilities\(\d+\)|'
                    r'zwp_text_input_v3[@#]\d+\.(?:enter|destroy|preedit_string|commit_string)\(.*?\))', log)
(folder / "seat.txt").write_text("\n".join(events) + "\n")

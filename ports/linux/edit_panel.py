"""Move one editor with live Pinyin preedit between two Sway outputs."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

from atspi_fixture import Atspi, eventually, example_application
from edit_input import TRIALS, observe, select
from ime_fixture import committed, frame_after
from pointer_fixture import fixture_pointer
from xim_fixture import configure

MARK = "zhong guo"


def command(*args):
    return subprocess.check_output(list(map(str, args)), timeout=12, text=True).strip()


def window():
    def find(node):
        if node.get("name") == "Trail notes":
            return node
        for child in node["nodes"] + node["floating_nodes"]:
            if match := find(child):
                return match
    return find(json.loads(command("swaymsg", "-t", "get_tree")))


def scale_of(folder):
    events = re.findall(r"wp_fractional_scale_v1[@#]\d+\.preferred_scale\((\d+)\)",
                        (folder / "window.log").read_text(errors="replace"))
    return int(events[-1]) / 120 if events else None


def popup(folder):
    log = (folder / "fcitx.log").read_text(errors="replace")
    # The Wayland debug log also includes discarded events for a popup
    # that has already been destroyed. Those cannot reopen the panel.
    log = "\n".join(line for line in log.splitlines() if "discarded " not in line)
    events = re.findall(r"zwp_input_popup_surface_v2[@#]\d+\.(destroy|text_input_rectangle)\((.*?)\)", log)
    if events and events[-1][0] == "text_input_rectangle":
        return [int(x) for x in events[-1][1].split(",")]


def trial(folder, pointer, app, history, name, label, y, start, end):
    view = eventually(window, "Trail notes window did not appear")
    rect = view["rect"]
    # fixture_pointer uses 1024 units across both 1024 pt outputs.
    def enters():
        log = (folder / "window.log").read_text(errors="replace")
        return len(re.findall(r"wl_pointer[@#]\d+\.enter\(", log))

    old = enters()
    pointer("move", (rect["x"] + 74) // 2, rect["y"] + y)
    eventually(lambda: enters() > old, "Compositor did not route pointer to Trail notes")
    pointer("press")
    pointer("release")
    pointer("move", 12, 15)
    entry = select(app, label, start, end)

    def sample(stage, scale=1, position=None):
        marked = stage in ("marked", "pre-cancel")
        expected = start + len(MARK) if marked else start + 2 if stage in ("committed", "redo") else end

        def ready():
            entry.clear_cache()
            return (scale_of(folder) == scale and bool(popup(folder)) == marked and
                    Atspi.Text.get_caret_offset(entry.get_text_iface()) == expected)

        eventually(ready, f"{name} did not reach {stage} at {scale}×")
        time.sleep(.3)
        current = window()
        frame = current["rect"]
        assert view["id"] == current["id"] and current["focused"], current
        row = observe(entry, name, stage, start, MARK)
        anchors = committed(folder)
        if position:
            crop = f'{frame["x"]},{frame["y"]} 640x320'
            command("grim", "-s", scale, "-g", crop, folder / f"{name}-{position}.png")
        history.append(dict(row, window=frame, scale=scale_of(folder), rect=anchors[-1],
                            popup=popup(folder), commits=len(anchors)))
        (folder / "tree.json").write_text(json.dumps(history, indent=2, ensure_ascii=False) + "\n")

    def move_caret():
        # The input method consumes these keys and sends the same preedit
        # string with a different byte offset on each text-input-v3 done.
        moves = []
        for key, offset in (("Left", 8), ("Left", 7), ("Home", 0), ("Right", 1), ("End", 9)):
            command("wtype", "-k", key)

            def moved():
                entry.clear_cache()
                return Atspi.Text.get_caret_offset(entry.get_text_iface()) == start + offset

            eventually(moved, f"Preedit caret did not follow {key} to {offset}")
            log = (folder / "window.log").read_text(errors="replace")
            pending = re.findall(r'zwp_text_input_v3[@#]\d+\.preedit_string\("zhong guo", (\d+), (\d+)\)', log)
            row = observe(entry, name, "marked", start, MARK)
            moves.append(dict(row, key=key, cursor=list(map(int, pending[-1])), scale=scale_of(folder),
                              rect=committed(folder)[-1], popup=popup(folder)))
        (folder / "cursor.json").write_text(json.dumps(moves, indent=2, ensure_ascii=False) + "\n")

    def type_pinyin():
        command("fcitx5-remote", "--check", "-s", "pinyin")
        eventually(lambda: command("fcitx5-remote", "--check", "-n") == "pinyin", "Pinyin inactive")
        command("wtype", "-d", 125, "zhongguo")

    def shortcut(key):
        command("fcitx5-remote", "--check", "-c")
        command("wtype", "-M", "ctrl", "-k", key, "-m", "ctrl")

    sample("selected")
    type_pinyin()
    sample("marked", position="start")
    for scale, x, position in [(2, 1024 + rect["x"], "moved"), (1, rect["x"], "back")]:
        with frame_after(folder, f".preferred_scale({120 * scale})"):
            command("swaymsg", f'[con_id={view["id"]}] move absolute position {x} {rect["y"]}')
        sample("marked", scale, position)
        if name == "title" and scale == 2:
            move_caret()
    command("wtype", "-k", "space")
    sample("committed")
    shortcut("z")
    sample("undo")
    type_pinyin()
    sample("pre-cancel")
    command("wtype", "-k", "Escape")
    sample("cancelled")
    shortcut("y")
    sample("redo")
    shortcut("z")
    sample("restored")


def run(example, folder):
    assert os.environ["WLR_BACKENDS"] == "headless"
    assert Path(os.environ["XDG_CONFIG_HOME"]) == Path(os.environ["XDG_RUNTIME_DIR"]) / "config"
    configure(Path.home())
    outputs = json.loads(command("swaymsg", "-t", "get_outputs"))
    assert sorted((o["scale"], o["rect"]["x"], o["rect"]["width"], o["rect"]["height"])
                  for o in outputs) == [(1, 0, 1024, 720), (2, 1024, 1024, 720)], outputs
    env = {**os.environ, "WAYLAND_DEBUG": "client", "XDG_CURRENT_DESKTOP": "sway"}
    with (folder / "fcitx.log").open("w") as log, subprocess.Popen([
        "fcitx5", "-D", "-u", "classicui", "--disable=all",
        "--enable=wayland,waylandim,keyboard,classicui,pinyin,punctuation,dbus",
    ], env=env, stdout=log, stderr=subprocess.STDOUT) as server:
        try:
            eventually(lambda: ".get_input_method(" in (folder / "fcitx.log").read_text(errors="replace"),
                       "Fcitx did not register on the headless seat")
            with (folder / "window.log").open("w") as stdout, subprocess.Popen(
                [example, "--study", "--mixed"], env=env, stdout=stdout, stderr=subprocess.STDOUT
            ) as process:
                try:
                    app = example_application(process.pid)
                    app.set_cache_mask(Atspi.Cache.NONE)
                    eventually(lambda: scale_of(folder) == 1 and ".disable()" in
                               (folder / "window.log").read_text(errors="replace"), "First input frame missing")
                    history = []
                    with fixture_pointer("wayland", 1, '{"x":0,"y":0}') as pointer:
                        for args in TRIALS:
                            trial(folder, pointer, app, history, *args)
                finally:
                    process.terminate()
        finally:
            server.terminate()


if __name__ == "__main__":
    run(sys.argv[1], Path(sys.argv[2]))

"""Check standalone editing in the private Xvfb and AT-SPI session from ports/linux/capture.

Set GLASS_EDIT_COMMANDS to library, search or touch_edit and pass the matching executable.
Regrade a capture with python3 ports/linux/edit_shortcuts.py APP OUTPUT.
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from edit_replay import (MIXED, PROTECTED, SCENES, check_atspi_focus, check_restored_paint,
                         check_trail_selections, focus_at, sequence)


def read_tree(root, app, stage, folder):
    from atspi_fixture import Atspi, GLib, descendants

    context = GLib.MainContext.default()
    while context.pending():
        context.iteration(False)
    nodes = list(descendants(root))
    for node in nodes:
        node.clear_cache()
    focused, = [node for node in nodes if node.get_state_set().contains(Atspi.StateType.FOCUSED)]
    # Use the enum for live checks, retaining a locale-independent name for replay.
    roles = {Atspi.Role.PASSWORD_TEXT: "password text", Atspi.Role.ENTRY: "entry"}
    row = dict(focus=focused.get_name(), role=roles.get(focused.get_role()))
    assert row["focus"] == focus_at(app, stage), (stage, "focus")
    assert row["role"] == ("password text" if stage in PROTECTED else "entry"), (stage, "role")
    if stage in PROTECTED:
        # Never request password text. The study reports only a synthetic UTF-16 range.
        row.update(textInterface=focused.get_text_iface() is not None, children=focused.get_child_count())
        lines = (folder / "window.log").read_text().splitlines()
        row["range"] = next(line for line in reversed(lines) if line.startswith("selection "))
        return row
    text = focused.get_text_iface()
    row.update(value=Atspi.Text.get_text(text, 0, -1), selection=[])
    for i in range(Atspi.Text.get_n_selections(text)):
        span = Atspi.Text.get_selection(text, i)
        row["selection"].append([span.start_offset, span.end_offset])
    if app == "library":
        names = {"Lake", "Lagoon", "Larch", "Pine"}
        row["matches"] = [node.get_name() for node in nodes if node.get_name() in names]
    elif app == "search":
        lines = (folder / "window.log").read_text().splitlines()
        row["status"] = next(s.removeprefix("search state ") for s in reversed(lines) if s.startswith("search state "))
    return row


def capture(app, folder, pid, window):
    import gi

    gi.require_version("Gdk", "3.0")
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gdk, Gtk
    from atspi_fixture import Atspi, GLib, example_application
    from pointer_fixture import fixture_pointer, visible_snapshot

    root = example_application(pid)
    root.set_cache_mask(Atspi.Cache.NONE)
    clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
    assert not clipboard.wait_is_text_available()
    # Gtk's text helpers can translate CRLF to LF. Offer and inspect exactly
    # the UTF8_STRING bytes requested by GPUI's X11 clipboard implementation.
    utf8 = Gdk.Atom.intern("UTF8_STRING", False)
    owner = Gtk.Invisible()
    owner.realize()
    Gtk.selection_add_target(owner, Gdk.SELECTION_CLIPBOARD, utf8, 0)

    def provide_mixed(widget, data, info, timestamp):
        data.set(utf8, 8, MIXED.encode("utf-8"))

    owner.connect("selection-get", provide_mixed)
    history = {}

    def key(chord):
        subprocess.run(["xdotool", "key", chord.lower()], check=True)

    def click(x, y):
        pointer("move", x, y)
        pointer("press")
        pointer("release")
        pointer("move", 8, 230)

    with fixture_pointer("x11", 1, window) as pointer:
        visible_snapshot("x11", window, folder / "initial.png")
        click(*SCENES[app][2])
        for stage, chord, _, _ in sequence(app):
            if stage == "all-lines":
                click(210, 146)
            elif stage == "masked":
                click(220, 276)
            elif stage.endswith("-mixed"):
                assert Gtk.selection_owner_set(owner, Gdk.SELECTION_CLIPBOARD, Gdk.CURRENT_TIME)
                click(210, 84 if stage == "field-mixed" else 146)
                key("Ctrl+A")
            if stage == "cut":
                # A stale Copy result must not pass for a successful Cut.
                clipboard.set_text("before-cut", -1)
                assert clipboard.wait_for_text() == "before-cut"
            if stage == "empty-paste":
                assert not clipboard.wait_is_text_available()
            elif chord == "Ctrl+V":
                expected = MIXED if stage.endswith("-mixed") else "p"
                data = clipboard.wait_for_contents(utf8)
                assert data and data.get_data() == expected.encode("utf-8"), stage
            if chord:
                key(chord)

            # Dispatch GDK's clipboard requests while the client handles the shortcut.
            loop = GLib.MainLoop()
            GLib.timeout_add(350, loop.quit)
            loop.run()
            assert subprocess.check_output(["xdotool", "getactivewindow"], text=True).strip() == window
            visible_snapshot("x11", window, folder / (stage + ".png"))
            row = read_tree(root, app, stage, folder)
            if chord in ("Ctrl+C", "Ctrl+X"):
                # The masked study uses its own board. Only inspect the isolated system clipboard.
                row["systemClipboardIsP"] = clipboard.wait_for_text() == "p"
                assert row["systemClipboardIsP"], stage
            history[stage] = row
            (folder / "ranges.json").write_text(json.dumps(history, indent=2) + "\n")


def check(app, folder):
    import numpy as np
    from PIL import Image

    _, size, _, bounds = SCENES[app]
    history = json.loads((folder / "ranges.json").read_text())
    assert list(history) == [stage for stage, *_ in sequence(app)]
    crops = {}
    with Image.open(folder / "initial.png") as image:
        assert image.size == size
    for stage, chord, value, selected in sequence(app):
        row = history[stage]
        check_atspi_focus(app, stage, row)
        if chord in ("Ctrl+C", "Ctrl+X"):
            assert row["systemClipboardIsP"] is True, (stage, "clipboard")
        if stage not in PROTECTED:
            assert row["value"] == value, (stage, row)
            # AT-SPI reports scalar offsets, independently of GPUI's internal UTF-16 ranges.
            assert row["selection"] == ([[0, len(value)]] if selected else []), (stage, row)
        if app == "library":
            assert row["matches"] == (["Pine"] if value else ["Lake", "Lagoon", "Larch", "Pine"]), (stage, row)
        elif app == "search":
            assert row["status"] == f"query={value} scope=0 count={1 if value else 4} submits=0 presented=true", row
        with Image.open(folder / (stage + ".png")) as image:
            assert image.size == size, stage
            pixels = np.asarray(image.convert("RGB"), dtype=np.int16)
        x, y, right, bottom = bounds
        if row["focus"] == "Route":
            x, y, right, bottom = 21, 129, 375, 231
        if stage in PROTECTED:
            x, y, right, bottom = 21, 265, 375, 287
        crop = pixels[y:bottom, x:right]
        blue = (np.max(abs(crop - (186, 214, 251)), axis=2) <= 2).sum()
        if stage in PROTECTED:
            assert blue >= 72, (stage, blue)
        elif selected:
            minimum = {"all-lines": 1000, "undo-lines": 1000, "accent-selected": 380}.get(stage, 45)
            assert blue >= minimum, (stage, blue)
        else:
            assert blue < 12, (stage, blue)
        crops[stage] = crop.copy()
    check_restored_paint(app, crops)
    if app == "touch_edit":
        check_trail_selections((folder / "window.log").read_text(encoding="utf-8").splitlines())
    print(app, len(history) + 1, "frames,", len(history), "edit and focus checks")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", choices=SCENES)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--capture", nargs=2, metavar=("PID", "WINDOW"))
    args = parser.parse_args()
    if not __debug__:
        parser.error("checks require Python assertions")
    if args.capture:
        capture(args.app, args.folder, int(args.capture[0]), args.capture[1])
    else:
        check(args.app, args.folder)

"""Check live appearance changes, keyboard focus and AT-SPI in the disposable desktop."""
import io
from pathlib import Path
import subprocess
import sys

from PIL import Image, ImageChops

from atspi_fixture import Atspi, GLib, descendants, eventually, example_application
from pointer_fixture import fixture_pointer, read_frame


pid, backend, scale, geometry, directory = sys.argv[1:]
app = example_application(int(pid))
scale = int(scale)
context = GLib.MainContext.default()
TITLE, ARTIST = "Track title", "Artist name"


def key(name, modifier=None):
    if backend == "x11":
        command = ["xdotool", "key", f"{modifier}+{name}" if modifier else name]
    else:
        command = ["wtype", "-s", "100"]
        if modifier:
            command += ["-M", modifier]
        command += ["-P", name, "-s", "60", "-p", name]
        if modifier:
            command += ["-m", modifier]
    subprocess.run(command, check=True)


def check(name, focus, *, selected=False, dark=False):
    def matches():
        while context.pending():
            context.iteration(False)
        fields = [node for node in descendants(app) if node.get_role() in (Atspi.Role.ENTRY, Atspi.Role.TEXT)]
        if len(fields) != 2:
            return
        for node in fields:
            node.clear_cache()
            label = node.get_name()
            if node.get_state_set().contains(Atspi.StateType.FOCUSED) != (label == focus):
                return
            text = node.get_text_iface()
            draft = selected and label == TITLE
            if (Atspi.Text.get_text(text, 0, -1) or "") != ("lake" if draft else ""):
                return
            ranges = [Atspi.Text.get_selection(text, i) for i in range(Atspi.Text.get_n_selections(text))]
            if [(r.start_offset, r.end_offset) for r in ranges] != ([(0, 4)] if draft else []):
                return
        if {node.get_name() for node in fields} != {TITLE, ARTIST}:
            return
        # Focus and appearance notifications can precede the first visible paint.
        image = Image.open(io.BytesIO(read_frame(backend, geometry))).convert("RGB")
        assert image.size == (400 * scale, 224 * scale), image.size
        if (image.getpixel((20 * scale, 12 * scale))[0] < 128) != dark:
            return
        for y, label in [(25, TITLE), (137, ARTIST)]:
            rim = image.getpixel((200 * scale, y * scale))
            card = image.getpixel((200 * scale, (y + 8) * scale))
            if (max(abs(a - b) for a, b in zip(rim, card)) > 60) != (label == focus):
                return
            # A restored empty selection can precede the restored prompt.
            if not (selected and label == TITLE):
                ink = image.crop(tuple(p * scale for p in (79, y + 21, 184, y + 41)))
                low, high = ink.convert("L").getextrema()
                if high - low < 100:
                    return
        return image

    frame = eventually(matches, f"{name}: visible focus, appearance or AT-SPI state did not settle")
    frame.save(Path(directory) / f"{name}.png")
    # Ignore the blinking caret while comparing the restored prompt.
    return frame.crop(tuple(p * scale for p in (79, 46, 184, 66)))


def appearance(theme):
    subprocess.run(["gsettings", "set", "org.gnome.desktop.interface", "color-scheme", f"prefer-{theme}"], check=True)


with fixture_pointer(backend, scale, geometry) as pointer:
    check("idle", None)
    pointer("move", 100, 55)
    pointer("press")
    pointer("release")
    # Let Sway's 100 ms cursor timeout expire before capturing the client.
    pointer("move", 10, 10, delay=.2)
    prompt = check("title", TITLE)
    key("Tab")
    check("artist", ARTIST)
    key("Tab", "shift")
    check("reverse", TITLE)
    for letter in "lake":
        key(letter)
    key("a", "ctrl")
    check("selected", TITLE, selected=True)
    appearance("dark")
    check("dark-selected", TITLE, selected=True, dark=True)
    key("z", "ctrl")
    check("dark-undo", TITLE, dark=True)
    key("Tab")
    check("dark-artist", ARTIST, dark=True)
    key("Tab", "shift")
    check("dark-reverse", TITLE, dark=True)
    appearance("light")
    restored = check("returned", TITLE)
    assert ImageChops.difference(prompt, restored).getbbox() is None, "Prompt changed after round trip"

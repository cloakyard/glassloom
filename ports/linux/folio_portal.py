"""Exercise the real XDG file chooser in the private Folio X11 session."""
from pathlib import Path
import subprocess
import sys
import time

from folio_disk import record_files
from pointer_fixture import visible_snapshot

out, wid = Path(sys.argv[1]), sys.argv[2]
root = out / "sample"


def command(*args):
    return subprocess.check_output(["xdotool", *args], text=True).strip()


def active():
    try:
        handle = command("getactivewindow")
        return handle, command("getwindowname", handle)
    except subprocess.CalledProcessError:
        # The dialog may have been destroyed between the two X11 requests.
        return None, None


def wait(title):
    for _ in range(80):
        handle, actual = active()
        if title == actual:
            time.sleep(.5)
            return handle
        time.sleep(.1)
    raise AssertionError((title, actual))


def click(x, y):
    assert wait("Folio") == wid
    command("mousemove", "--window", wid, str(x), str(y), "click", "1")


def panel(name, title, x, *, cancel=False, path=None):
    click(x, 86 if title == "Open File" else 340)
    time.sleep(.35)
    visible_snapshot("x11", wid, out / (name + "-request.png"))
    click(616, 340)
    chooser = wait(title)
    print(name, title, chooser, flush=True)
    assert chooser != wid
    visible_snapshot("x11", chooser, out / (name + "-panel.png"))
    if path:
        command("key", "alt+Home")
        time.sleep(.35)
        command("key", "ctrl+l")
        time.sleep(.25)
        command("key", "ctrl+a")
        command("type", "--delay", "3", str(path) + ("/" if path.is_dir() else ""))
        time.sleep(.6)
    command("key", "Escape" if cancel else "Return")
    if path:
        time.sleep(1)
        if active() == (chooser, title):
            # In folder mode Return on a location opens the directory.
            # Click Move to confirm the open directory.
            visible_snapshot("x11", chooser, out / (name + "-location.png"))
            command("mousemove", "--window", chooser, "968", "670", "click", "1")
    assert wait("Folio") == wid
    visible_snapshot("x11", wid, out / (name + ".png"))
    record_files(out, name)
    with (out / "panels.tsv").open("a") as log:
        print(name, title, chooser, wid, sep="\t", file=log)


time.sleep(2.2)
panel("cancel-open", "Open File", 616, cancel=True)
panel("cancel-save", "Save File", 516, cancel=True)
assert not list((root / "Shelf").iterdir())
panel("save", "Save File", 516)
assert (root / "Shelf/Notes.txt").read_bytes() == b"Today's observations"
panel("cancel-move", "Open Folder", 636, cancel=True)
assert (root / "Shelf/Notes.txt").is_file()
panel("move", "Open Folder", 636, path=root / "Archive")
assert not (root / "Shelf/Notes.txt").exists()
assert (root / "Archive/Notes.txt").read_bytes() == b"Today's observations"
panel("open", "Open File", 616, path=root / "Inbox/Ridge.md")

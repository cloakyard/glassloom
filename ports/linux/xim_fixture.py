"""Run one example and a real Fcitx server on a private X display."""
import os
from pathlib import Path
import subprocess
import sys

from atspi_fixture import eventually


def configure(home):
    config = Path(os.environ["XDG_CONFIG_HOME"]) / "fcitx5"
    (config / "conf").mkdir(parents=True)
    (config / "profile").write_text("""[Groups/0]
Name=Default
Default Layout=us
DefaultIM=pinyin

[Groups/0/Items/0]
Name=keyboard-us
Layout=

[Groups/0/Items/1]
Name=pinyin
Layout=

[GroupOrder]
0=Default
""")
    (config / "conf/xim.conf").write_text("UseOnTheSpot=True\n")
    (config / "conf/pinyin.conf").write_text("PreeditCursorPositionAtBeginning=False\n")
    # Also support unpacked libime packages outside the system prefix.
    if dictionary := os.environ.get("GLASS_FCITX_DICTIONARY"):
        directory = home / ".local/share/fcitx5/pinyin/dictionaries"
        directory.mkdir(parents=True)
        (directory / "sc.dict").symlink_to(Path(dictionary).resolve(strict=True))


def xdo(*args):
    return subprocess.check_output(["xdotool", *map(str, args)], text=True, timeout=12).strip()


def geometry(window):
    values = dict(line.split("=") for line in xdo("getwindowgeometry", "--shell", window).splitlines())
    return [int(values[key]) for key in ("X", "Y", "WIDTH", "HEIGHT")]


def candidate():
    found = subprocess.run(["xdotool", "search", "--onlyvisible", "--name", "^Fcitx5 Input Window$"],
                           text=True, stdout=subprocess.PIPE, check=False)
    if found.returncode == 1 and not found.stdout:
        return None
    found.check_returncode()
    return geometry(found.stdout.strip())


def run(study, *arguments):
    example, output = sys.argv[1:]
    folder = Path(output)
    home = Path.home()
    assert Path(os.environ["XDG_CONFIG_HOME"]) == home / "config"
    configure(home)
    with (folder / "fcitx.log").open("w") as log, subprocess.Popen([
        "fcitx5", "-D", "--verbose=xim=5", "-u", "classicui", "--disable=all",
        "--enable=xcb,xim,keyboard,classicui,pinyin,punctuation,dbus",
    ], stderr=log, stdout=log) as server:
        try:
            eventually(lambda: "@server=fcitx" in subprocess.check_output(["xprop", "-root", "XIM_SERVERS"],
                       text=True), "Fcitx did not register an XIM server")
            with (folder / "app.log").open("w") as app_log, subprocess.Popen(
                [example, *arguments], env={**os.environ, "XMODIFIERS": "@im=fcitx"},
                stderr=app_log, stdout=app_log
            ) as app:
                try:
                    study(app.pid, folder, float(os.environ["GPUI_X11_SCALE_FACTOR"]))
                finally:
                    app.terminate()
        finally:
            server.terminate()

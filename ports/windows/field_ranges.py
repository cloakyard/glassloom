"""Drive the standalone public fields through Windows text patterns and physical keys."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from desktop import desktop


def replay(executable, output):
    with desktop(executable, output, inspect_controls=True) as (capture, key, _, _, _):
        hwnd = capture("initial", "Glass fields", 1)
        def probe(script, *args):
            command = ["powershell.exe", "-NoProfile", "-NonInteractive", "-File",
                       str(Path(__file__).with_name(script)), str(hwnd), *map(str, args)]
            return subprocess.check_output(command, timeout=20).decode("utf-8-sig")

        states = {}
        def snap(name):
            assert capture(name, "Glass fields", 1) == hwnd
            row = json.loads(probe("field-ranges.ps1"))
            row["sha256"] = hashlib.sha256((output / (name + ".png")).read_bytes()).hexdigest()
            states[name] = row
            (output / "ranges.json").write_text(json.dumps(states, indent=2) + "\n")

        def focus(name):
            probe("read-controls.ps1", "focus", "Edit", name)
        def set_value(value):
            probe("read-controls.ps1", "value", "Edit", "Enter name", value)
        def select(start, length):
            probe("field-ranges.ps1", "select", start, length)

        focus("Enter name")
        snap("name")
        set_value("lake lake")
        snap("two-words")
        probe("field-ranges.ps1", "word", 6)
        snap("second")
        key(hwnd, ord("L"))
        snap("replace")
        key(hwnd, ord("Z"), ctrl=True)
        snap("undo-edit")
        select(0, 4)
        snap("first")
        key(hwnd, ord("A"), ctrl=True)
        snap("whole")
        set_value("a🌊e\u0301 lake")
        select(1, 2)
        snap("unicode-pair")
        key(hwnd, ord("P"))
        snap("unicode-replaced")
        key(hwnd, ord("Z"), ctrl=True)
        snap("unicode-undo")
        key(hwnd, ord("A"), ctrl=True)
        key(hwnd, ord("C"), ctrl=True)
        focus("Enter password")
        for ch in "ABC":
            key(hwnd, ord(ch))
        snap("masked-three")
        key(hwnd, ord("A"), ctrl=True)
        key(hwnd, ord("X"), ctrl=True)
        snap("masked-cut")
        key(hwnd, ord("C"), ctrl=True)
        snap("masked-copy")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    replay(args.executable, args.output)

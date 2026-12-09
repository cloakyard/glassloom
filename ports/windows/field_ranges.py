"""Drive the standalone public fields through Windows text patterns and physical keys."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time

from desktop import desktop
from field_provider import FieldProvider


def replay(executable, output):
    with desktop(executable, output, inspect_controls=True) as (capture, key, _, _, _):
        hwnd = capture("initial", "Glass fields", 1)
        def probe(script, *args):
            command = ["powershell.exe", "-NoProfile", "-NonInteractive", "-File",
                       str(Path(__file__).with_name(script)), str(hwnd), *map(str, args)]
            return subprocess.check_output(command, timeout=20).decode("utf-8-sig")

        fields = FieldProvider(hwnd)
        states = {}
        def snap(name):
            assert capture(name, "Glass fields", 1) == hwnd
            row = fields.read()
            if row["focus"] == "Enter password":
                marker = '("a" + [char]::ConvertFromUtf32(0x1f30a) + "e" + [char]0x0301 + " lake")'
                check = subprocess.check_output(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                                                 "(Get-Clipboard -Raw) -ceq " + marker], timeout=10)
                row["clipboard_preserved"] = check.strip() == b"True"
            row["sha256"] = hashlib.sha256((output / (name + ".png")).read_bytes()).hexdigest()
            states[name] = row
            (output / "ranges.json").write_text(json.dumps(states, indent=2) + "\n")

        def focus(name):
            probe("read-controls.ps1", "focus", "Edit", name)
        def set_value(value):
            probe("read-controls.ps1", "value", "Edit", "Enter name", value)
            # SetValue is delivered on the GPUI foreground executor. Wait until the new
            # document is published before acquiring ranges with offsets into that text.
            deadline = time.monotonic() + 5
            while fields.pattern().DocumentRange.GetText(-1) != value:
                if time.monotonic() >= deadline:
                    raise RuntimeError("Timed out waiting for the UIA document to change")
                time.sleep(.04)

        focus("Enter name")
        snap("name")
        set_value("lake lake")
        snap("two-words")
        fields.select(6, "lake")
        snap("second")
        key(hwnd, ord("L"))
        snap("replace")
        key(hwnd, ord("Z"), ctrl=True)
        snap("undo-edit")
        fields.select(0, "lake", 4)
        snap("first")
        key(hwnd, ord("A"), ctrl=True)
        snap("whole")
        set_value("a🌊e\u0301 lake")
        fields.select(1, "🌊e\u0301", 2)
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

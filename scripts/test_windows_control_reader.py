"""Check the Windows inspector's pipe lifecycle without a desktop."""
from contextlib import contextmanager
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, "path", [str(ROOT / "ports/windows"), *sys.path]):
    from desktop import control_reader


@contextmanager
def reader_with_replies(payload):
    child = MagicMock()
    child.stdin = BytesIO()
    child.stdout = BytesIO(payload)
    with patch.object(subprocess, "CREATE_NO_WINDOW", 0, create=True), patch.object(subprocess, "Popen") as start:
        start.return_value.__enter__.return_value = child
        with control_reader() as reader:
            yield child, start, reader


class ControlReader(unittest.TestCase):
    def test_new_window_and_origin_are_sent_on_each_read(self):
        data = b'{"controls":[]}\r\n{"controls":[{"name":"Lake"}]}\r\n'
        with reader_with_replies(data) as (child, start, read):
            self.assertEqual(read(42, SimpleNamespace(x=5, y=6), True, None)["controls"], [])
            buttons = "Place,\u0394\nMap"
            self.assertEqual(read(44, SimpleNamespace(x=-9, y=0), False, buttons)["controls"], [{"name": "Lake"}])
            start.assert_called_once()
            self.assertEqual(start.call_args.args[0][-1], "-Stream")
            self.assertEqual(list(map(json.loads, child.stdin.getvalue().splitlines())), [
                dict(hwnd=42, x=5, y=6, patterns=True, buttons=None),
                dict(hwnd=44, x=-9, y=0, patterns=False, buttons=buttons),
            ])
        self.assertTrue(child.stdin.closed)
        child.wait.assert_called_once()
        child.kill.assert_not_called()

    def test_closed_pipe_never_reuses_a_previous_tree(self):
        with reader_with_replies(b'{"controls":[]}\n') as (child, _, read):
            origin = SimpleNamespace(x=1, y=1)
            read(42, origin, False, None)
            with self.assertRaisesRegex(RuntimeError, "exited"):
                read(42, origin, False, None)
            child.wait.side_effect = subprocess.TimeoutExpired("reader", 2)
        child.kill.assert_called_once()


if __name__ == "__main__":
    unittest.main()

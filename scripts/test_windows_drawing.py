"""Exercise the Windows canvas capture contract without assuming a live UIA result."""
from contextlib import contextmanager
from copy import deepcopy
import json
from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image

SCRIPTS = Path(__file__).resolve().parent
drawing = runpy.run_path(str(SCRIPTS.parent / "ports/windows/drawing.py"))
grader = runpy.run_path(str(SCRIPTS / "verify-windows-drawing.py"))


class WindowsDrawing(unittest.TestCase):
    def exercise(self, study, folder):
        # Stub only the external reader and the foreground desktop. Use the
        # real replay to send keys and pair captures with UIA observations.
        size = [520, 352] if study == "shapes" else [560, 360]
        states = drawing["STUDIES"][study]
        events, rows = [], []
        origin = object()

        @contextmanager
        def reader():
            def read(hwnd, client, patterns, buttons):
                self.assertEqual((hwnd, client, patterns, buttons), (123, origin, True, None))
                root = dict(role="Window", enabled=True, name="Glass " + study, invoke=False, expandCollapse=False)
                return dict(root=root, focused=root.copy(), controls=[])
            yield read

        @contextmanager
        def desktop(executable, output, *, inspect_controls, arguments):
            self.assertEqual(arguments, ["--study"] if study == "gradients" else [])

            def capture(stage, title, count, witness_pixels):
                events.append(stage)
                rows.append(dict(state=stage, title=title, windows=count, window=123, dpi=96,
                                 size=size, translation_px=[0, 0], automation=inspect_controls(123, origin)))
                if stage in (states[0], "tab"):
                    Image.new("RGB", size, "white").save(output / (stage + ".png"))
                return 123

            def key(hwnd, code):
                self.assertEqual(hwnd, 123)
                events.append(code)
            yield capture, key, lambda *_: None, None, None

        with patch.dict(sys.modules, desktop=SimpleNamespace(desktop=desktop, control_reader=reader)):
            drawing["replay"](study, "fixture", folder, "light")
        self.assertEqual(events, [states[0], 9, "tab", *(v for state in states[1:] for v in (67, state))])

        def check(trial):
            (folder / "observations.json").write_text(json.dumps(dict(states=trial)))
            return grader["check_window"](study, folder, states, size, require_access=True)
        return rows, check

    def test_live_split_controls_do_not_imply_a_decorative_tab_capture(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            size = [448, 352]
            states = ["initial", "narrow"]
            rows = [dict(state=name, window=44, windows=1, title="Glass splits", dpi=96,
                         size=size, translation_px=[0, 0],
                         automation={"controls": [{"role": "Thumb", "name": "Column width"}]})
                    for name in states]
            (folder / "observations.json").write_text(json.dumps(dict(states=rows)))
            self.assertIsNone(grader["check_window"]("splits", folder, states, size))
            with self.assertRaises(AssertionError):
                grader["check_window"]("splits", folder, states[::-1], size)

    def test_three_same_window_sequences(self):
        for study in drawing["STUDIES"]:
            with self.subTest(study=study), TemporaryDirectory() as temp:
                rows, check = self.exercise(study, Path(temp))
                self.assertEqual(check(rows)["states"], len(rows))

    def test_missing_reader_wrong_window_and_interactive_artwork(self):
        with TemporaryDirectory() as temp:
            rows, check = self.exercise("images", Path(temp))
            for fault in ("window", "missing", "focus", "action", "child", "legacy"):
                trial = deepcopy(rows)
                tree = trial[1]["automation"]
                if fault == "window":
                    trial[1]["window"] += 1
                elif fault == "missing":
                    del trial[-1]["automation"]
                elif fault == "focus":
                    tree["focused"] = None
                elif fault == "action":
                    for item in ("root", "focused"):
                        tree[item]["invoke"] = True
                elif fault == "child":
                    tree["controls"].append({"role": "Button"})
                else:
                    trial.pop(1)
                    for row in trial:
                        del row["automation"]
                with self.subTest(fault=fault), self.assertRaises(AssertionError):
                    check(trial)
            path = Path(temp) / "tab.png"
            with Image.open(path) as frame:
                altered = frame.copy()
            altered.putpixel((100, 100), (0, 0, 0))
            altered.save(path)
            with self.assertRaises(AssertionError):
                check(rows)

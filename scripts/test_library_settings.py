"""Reject substitutions that would make the Settings replay look successful."""
from copy import deepcopy
import json
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

study = run_path(str(Path(__file__).with_name("verify-library-settings.py")))


class SettingsReplayTest(unittest.TestCase):
    def test_transparent_drawable_cannot_pass_as_the_held_lens(self):
        path = study["ARCHIVE"].parent / "apple-27" / "settings"
        for theme in ("light", "dark"):
            with self.subTest(theme=theme):
                def sample(name):
                    with Image.open(path / (theme + "-" + name + ".png")) as image:
                        return study["held_lens"](image, 2)

                native = sample("swiftui-tracking")
                study["compare_lenses"](native, sample("gpui-tracking"))
                with self.assertRaises(AssertionError):
                    study["compare_lenses"](native, sample("clear-layer"))

    def test_drag_keeps_the_editor_and_typed_text_reaches_it(self):
        source = study["ARCHIVE"] / "light" / "gpui"
        original = json.loads((source / "observations.json").read_text())
        original["keyboardUIMode"] = 0
        original["profileRouting"] = dict(afterSwitch="AXTextField", afterPicker="AXTextField",
                                          afterEscape="AXTextField", typed="atlasx", restored="atlas")
        for row in original["states"]:
            if row["state"] in ("opened", "reused", "tracking", "edited"):
                row["focusedRole"] = "AXTextField"
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for path in source.glob("*.png"):
                (folder / path.name).symlink_to(path)

            def check(report):
                (folder / "observations.json").write_text(json.dumps(report))
                return study["grade"](folder, "light", "gpui", False, require_routing=True)

            self.assertEqual(check(original)["profile_routing"], original["profileRouting"])
            for field in ("missing", "tracking", "edited", *original["profileRouting"]):
                with self.subTest(field=field), self.assertRaises(AssertionError):
                    report = deepcopy(original)
                    if field == "missing":
                        del report["profileRouting"]
                    elif field in ("tracking", "edited"):
                        next(s for s in report["states"] if s["state"] == field)["focusedRole"] = "AXSlider"
                    else:
                        del report["profileRouting"][field]
                    check(report)

    def test_rejects_duplicate_window_stale_search_and_unconfirmed_action(self):
        source = study["ARCHIVE"] / "light" / "gpui"
        original = json.loads((source / "observations.json").read_text())
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for path in [*source.glob("*.png"), source / "readback.json"]:
                (folder / path.name).symlink_to(path)
            for failure in ("duplicate", "consumed key", "AX error"):
                with self.subTest(failure=failure):
                    report = deepcopy(original)
                    rows = {s["state"]: s for s in report["states"]}
                    if failure == "duplicate":
                        rows["reused"]["window"] += 1
                    elif failure == "consumed key":
                        labels = rows["typed"]["labels"]
                        labels[labels.index("4 places")] = "1 place"
                    else:
                        report["secondLinkAX"] = "AXPress -25205"
                    (folder / "observations.json").write_text(json.dumps(report))
                    with self.assertRaises(AssertionError):
                        study["grade"](folder, "light", "gpui", True)

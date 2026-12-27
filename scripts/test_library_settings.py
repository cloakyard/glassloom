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


fast = run_path(str(Path(__file__).with_name("verify-library-settings-fast-close.py")))
archive = study["ARCHIVE"].parent / "library-settings-return/fast-close/light"


class FastCloseTest(unittest.TestCase):
    def test_recorded_pixels_and_accessible_text(self):
        recorded = json.loads((archive / "results.json").read_text())
        self.assertEqual(fast["grade"](archive / "x11-1", "x11", 1, "light"), recorded["x11-1"])

    def test_stale_frames_and_wrong_input_target(self):
        source = archive / "x11-1"
        for state, field, replacement in (
                ("guard", "entry", "pz"), ("restored", "focusedRole", "entry"),
                ("reopened", "entry", "Home"), ("returned", "window", "another"),
                ("expanded", "size", [580, 400]), ("refocused", "scale", 2),
                ("guard", "png", "compact"), ("reopened", "png", "opened"),
                ("expanded", "png", "selected"), ("refocused", "png", "restored")):
            with self.subTest(state=state, field=field), TemporaryDirectory() as tmp:
                folder = Path(tmp)
                data = json.loads((source / "observations.json").read_text())
                for row in data["states"]:
                    name = row["state"]
                    image = name
                    if name == state:
                        if field == "png":
                            image = replacement
                        else:
                            row[field] = replacement
                    (folder / (name + ".png")).write_bytes((source / (image + ".png")).read_bytes())
                (folder / "observations.json").write_text(json.dumps(data))
                with self.assertRaises(ValueError):
                    fast["grade"](folder, "x11", 1, "light")

    def test_mac_profile_alignment_in_both_appearances(self):
        mac = archive.parent / "macos"
        recorded = json.loads((mac / "results.json").read_text())
        for theme in ("light", "dark"):
            pair = {}
            for app in ("swiftui", "gpui"):
                pair[app] = fast["grade"](mac / theme / app, app, 2, theme)
                self.assertEqual(pair[app], recorded[theme][app])
            self.assertEqual(pair["gpui"]["summaryOffsetPt"], pair["swiftui"]["summaryOffsetPt"])
            self.assertTrue(pair["swiftui"]["settingsWindowReused"])
            self.assertFalse(pair["gpui"]["settingsWindowReused"])

    def test_windows_normalization_checks_real_edit_values_and_focus(self):
        # Recorded UI Automation values exercise the actual Windows provider
        # before testing invalid metadata. This is not a live desktop replay.
        source = archive.parents[1] / "windows/light/observations.json"
        rows = {row["state"]: row for row in json.loads(source.read_text())["states"]}
        for name, role, value in (("first", "entry", ""), ("first-filtered", "entry", "p"),
                                  ("settings", "entry", "Home"), ("second-return", "frame", "la"),
                                  ("second-refocused", "entry", "k")):
            row = fast["windows_row"](rows[name])
            self.assertEqual((row["focusedRole"], row["entry"], row["scale"]), (role, value, 1))
        for change in ("duplicate", "wrong_name", "focus", "dpi"):
            with self.subTest(change=change):
                row = deepcopy(rows["settings"])
                ui = row["automation"]
                edit, = [item for item in ui["controls"] if item["role"] == "Edit"]
                if change == "duplicate":
                    ui["controls"].append(edit)
                elif change == "wrong_name":
                    edit["name"] = "Find places"
                elif change == "focus":
                    ui["focused"] = {"role": "Button", "name": "Next"}
                else:
                    row["dpi"] = 144
                with self.assertRaises(ValueError):
                    fast["windows_row"](row)

"""Exercise regressions at the open Help trigger and the surrounding backdrop."""

import json
from pathlib import Path
import runpy
import unittest

study = runpy.run_path(str(Path(__file__).with_name("verify-help-routing.py")))


class OpenHelp(unittest.TestCase):
    def test_reject_stale_or_swallowed_link_activation(self):
        for host in ("guide-link", "guide-desktop", "guide-touch"):
            report = json.loads((study["ARCHIVE"] / f"{host}.json").read_text())
            trace = (study["ARCHIVE"] / f"{host}.log").read_text().splitlines()
            study["grade_guide"](host, report, trace)
            for step in ("changed-release", "restored-release", "enabled-release", "press-release",
                         "second-click", "repaint-release", "space", "repeat", "replaced-repeat", "fresh-space"):
                row = next(r for r in report["steps"] if r["step"] == step)
                saved = row["opens"]
                row["opens"] += 1 if step != "repaint-release" else -1
                with self.subTest(host=host, step=step), self.assertRaises(AssertionError):
                    study["grade_guide"](host, report, trace)
                row["opens"] = saved
            with self.assertRaises(AssertionError):
                study["grade_guide"](host, report, [line.split("#")[0] for line in trace])

    def test_reject_linux_held_space_repeats(self):
        linux = study["ARCHIVE"] / "linux"
        for host in ("guide-link", "guide-desktop", "guide-touch"):
            def check(folder):
                report = json.loads((folder / f"{host}.json").read_text())
                trace = (folder / f"{host}.log").read_text().splitlines()
                study["grade_guide"](host, report, trace, atspi=True)

            check(linux)
            with self.subTest(host=host), self.assertRaises(AssertionError):
                check(linux / "before")

    def test_second_invoke_cannot_strand_focus_on_the_windows_opener(self):
        folder = study["ARCHIVE"] / "windows"
        for profile, width in (("desktop", 24), ("touch", 44)):
            name = f"calendar-{profile}.json"
            before = json.loads((folder / "before" / name).read_bytes())
            rows = json.loads((folder / name).read_bytes())
            study["grade_calendar"](rows, width)
            # Keep the same length and require the re-invocation to be
            # rejected for its focus alone, not the extra retry steps.
            assert before[2]["focus"] == "help"
            for step in ("press-again", "reinvoke", "escape-repeated", "space-done"):
                broken = [dict(r) for r in rows]
                row = next(r for r in broken if r["step"] == step)
                row["focus"] = "help" if row["opened"] else "done"
                with self.subTest(profile=profile, step=step), self.assertRaises(AssertionError):
                    study["grade_calendar"](broken, width)

    def test_never_reveal_a_covered_half(self):
        current = study["ARCHIVE"] / "glassloom-covered.json"
        study["grade_covered"](json.loads(current.read_text()))
        # Earlier builds exposed the blocked half only while the panel was open.
        with self.assertRaises(AssertionError):
            study["grade_covered"](json.loads((current.parent / "before" / current.name).read_text()))

    def test_reject_incorrect_routing(self):
        for host, width in (("glassloom", 24), ("glassloom-touch", 44)):
            raw = (study["ARCHIVE"] / f"{host}.json").read_text()
            study["grade_mac"](host, width, json.loads(raw))
            for index, field, mistake in [
                (1, "helpCenter", ["AXWindow", "Almanac"]),
                (1, "inside", [True, False, True, True]),
                (1, "siblingHit", ["AXCheckBox", "Desktop"]),
                (2, "activations", 1),
                (2, "focus", ["AXButton", "Calendar help"]),
                (3, "siblingHit", ["AXWindow", "Almanac"]),
                (9, "activations", 6),
                (9, "focus", ["AXButton", "Done"]),
            ]:
                with self.subTest(host=host, index=index, field=field):
                    rows = json.loads(raw)
                    rows[index][field] = mistake
                    with self.assertRaises(AssertionError):
                        study["grade_mac"](host, width, rows)


if __name__ == "__main__":
    unittest.main()

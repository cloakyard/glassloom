"""Coverage should distinguish starting an OS comparison from finishing parity."""
import unittest

import components
import progress


class WorkloadTest(unittest.TestCase):
    def test_reference_only_names_and_styles_do_not_inflate_the_denominator(self):
        groups = [{"items": [{"name": "Toggle", "rust": "GlassSwitch, GlassCheckbox",
                              "macOS": {"status": "Verified"}, "Linux": {"status": "Partial"}},
                             {"name": "Text"}]},
                  {"reference": True, "items": [{"name": "PhotosPicker"}]}]
        rows, platforms, pairs = components.workload(groups)
        self.assertEqual(rows, {"Verified": 0, "Partial": 1, "Planned": 1})
        self.assertEqual(platforms["Windows"]["Planned"], 2)
        self.assertEqual(pairs, {"Verified": 1, "Partial": 1, "Planned": 4})
        self.assertIn("5 of 6", components.pair_summary(groups))
        self.assertIn("83.3% pending", components.pair_summary(groups))
        self.assertIn("2 have evidence (33.3%)", components.pair_summary(groups))

    def test_partial_evidence_never_closes_a_pair(self):
        item = {os: {"status": "Partial"} for os in components.PLATFORMS}
        groups = [{"items": [item]}]
        self.assertIn("3 of 3", components.pair_summary(groups))
        for os in components.PLATFORMS:
            self.assertEqual(components.status(item), "Partial")
            item[os]["status"] = "Verified"
        self.assertEqual(components.status(item), "Verified")
        self.assertIn("0 of 3", components.pair_summary(groups))

    def test_backlog_groups_open_platforms_and_excludes_finished_work(self):
        verified = {"status": "Verified"}
        groups = [{"items": [
            {"name": "Toggle", "macOS": verified, "Linux": {"status": "Partial"}, "check": "Try Space"},
            {"name": "Label", "check": "Read", **dict.fromkeys(components.PLATFORMS, verified)},
        ]}, {"reference": True, "items": [{"name": "Legacy"}]}]
        self.assertEqual(list(progress.remaining(groups)), ["Toggle · Linux Partial, Windows Planned · Try Space"])
        self.assertEqual(list(progress.remaining(groups, "macOS")), [])
        self.assertEqual(list(progress.remaining(groups, "Windows")), ["Toggle · Windows Planned · Try Space"])

    def test_only_explicitly_completed_checks_count(self):
        roadmap = ("## Release milestones\n### 0 · Probe\n- **Done** Measure\n"
                   "- **Pending** Meet target\n## Notes\n- **Done** unrelated\n")
        self.assertEqual(progress.count(roadmap), {"0 · Probe": [True, False]})
        with self.assertRaises(ValueError):
            progress.count(roadmap.replace("Pending", "Mostly done"))

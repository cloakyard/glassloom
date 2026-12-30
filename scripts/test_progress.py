"""Coverage should distinguish starting a platform comparison from finishing parity."""
import unittest
import json
from unittest.mock import patch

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
        self.assertEqual(pairs, {"Verified": 1, "Partial": 1, "Planned": 6})
        self.assertIn("7 of 8", components.pair_summary(groups))
        self.assertIn("87.5% pending", components.pair_summary(groups))
        self.assertIn("2 have evidence (25.0%)", components.pair_summary(groups))
        self.assertIn("6 have no recorded comparison", components.pair_summary(groups))

    def test_partial_evidence_never_closes_a_pair(self):
        item = {os: {"status": "Partial"} for os in components.PLATFORMS}
        groups = [{"items": [item]}]
        summary = components.pair_summary(groups)
        self.assertIn("4 of 4", summary)
        self.assertIn("4 partial and 0 verified", summary)
        self.assertNotIn("no recorded comparison", summary)
        for os in components.PLATFORMS:
            self.assertEqual(components.status(item), "Partial")
            item[os]["status"] = "Verified"
        self.assertEqual(components.status(item), "Verified")
        self.assertIn("0 of 4", components.pair_summary(groups))

    def test_backlog_groups_open_platforms_and_excludes_finished_work(self):
        verified = {"status": "Verified"}
        groups = [{"items": [
            {"name": "Toggle", "macOS": verified, "Linux": {"status": "Partial"}, "check": "Try Space"},
            {"name": "Label", "check": "Read", **dict.fromkeys(components.PLATFORMS, verified)},
        ]}, {"reference": True, "items": [{"name": "Legacy"}]}]
        self.assertEqual(list(progress.remaining(groups)), ["Toggle · Linux Partial, Windows Planned, Web Planned · Try Space"])
        self.assertEqual(list(progress.remaining(groups, "macOS")), [])
        self.assertEqual(list(progress.remaining(groups, "Windows")), ["Toggle · Windows Planned · Try Space"])

    def test_desktop_evidence_cannot_complete_or_hide_a_web_target(self):
        item = {"name": "Picker", "check": "Tab exit", "priority": "Must have",
                **{platform: {"status": "Verified"} for platform in ("macOS", "Windows", "Linux")}}
        groups = [{"items": [item]}]
        self.assertEqual(components.status(item), "Partial")
        self.assertEqual(list(progress.remaining(groups, "Web")), ["Picker · Web Planned · Tab exit"])
        item["Web"] = {"status": "Partial"}
        self.assertEqual(components.priority_counts(groups, "Must have")["pending"], 1)
        self.assertEqual(list(progress.remaining(groups)), ["Picker · Web Partial · Tab exit"])

    def test_no_open_component_rows_is_scoped_to_the_requested_platform(self):
        item = {"name": "Slider", "priority": "Must have", "check": "Drag",
                **{key: {"status": "Verified"} for key in components.PLATFORMS}}
        groups = [{"items": [item]}]
        self.assertEqual(progress.backlog(groups, "all", "Must have"),
                         "Must have · no open component comparisons for all platforms.")
        item["Web"]["status"] = "Partial"
        self.assertIn("for Linux.", progress.backlog(groups, "Linux", "Must have"))
        self.assertIn("- Slider · Web Partial · Drag", progress.backlog(groups, "all", "Must have"))

    def test_only_explicitly_completed_checks_count(self):
        roadmap = ("## Release milestones\n### 0 · Probe\n- **Done** Measure\n"
                   "- **Pending** Meet target\n## Notes\n- **Done** unrelated\n")
        self.assertEqual(progress.count(roadmap), {"0 · Probe": [True, False]})
        with self.assertRaises(ValueError):
            progress.count(roadmap.replace("Pending", "Mostly done"))

    def test_priority_filters_keep_partial_checks_open_on_the_selected_platform(self):
        groups = [{"items": [
            {"name": "Button", "priority": "Must have", "check": "focus", "macOS": {"status": "Verified"}, "Linux": {"status": "Partial"}},
            {"name": "Menu", "priority": "Must have", "check": "dismiss", **{os: {"status": "Verified"} for os in components.PLATFORMS}},
            {"name": "Table", "priority": "Good to have", "check": "sort"}]},
            {"reference": True, "items": [{"name": "Map"}]}]
        self.assertEqual(components.priority_counts(groups, "Must have"),
                         dict(components=2, verified=1, pairs=8, evidence=6, pending=3))
        self.assertEqual(components.priority_counts(groups, "Good to have")["pending"], 4)
        self.assertEqual(components.priority_counts(groups, "Post-1.0")["pairs"], 0)
        self.assertEqual(list(progress.remaining(groups, "Windows", "Must have")), ["Button · Windows Planned · focus"])
        self.assertEqual(list(progress.remaining(groups, "macOS", "Must have")), [])

    def test_catalog_requires_priorities_only_for_component_targets(self):
        for reference, extra in ((False, {}), (False, {"priority": "Later"}), (True, {"priority": "Must have"})):
            groups = [{"title": "Test", "reference": reference, "items": [{"name": "Example", "check": "Compare", **extra}]}]
            with self.subTest(reference=reference, extra=extra), patch.object(components, "CATALOG") as catalog:
                catalog.read_text.return_value = json.dumps(groups)
                with self.assertRaisesRegex(ValueError, "priority"):
                    components.load_catalog()


class CatalogTest(unittest.TestCase):
    def test_only_pinned_studies_and_checked_in_reports_count(self):
        path = next(iter(components.STUDIES["reports"]))
        self.assertIn(f'/{components.STUDIES["revision"]}/{path}', components.report_url(path))
        for missing in ("evidence/unknown/README.md", "docs/verification/../research.md", "target/trace.json"):
            with self.assertRaisesRegex(ValueError, "Missing evidence"):
                components.report_url(missing)
        with patch.dict(components.STUDIES["reports"], {path: ""}):
            with self.assertRaisesRegex(ValueError, "Invalid revision"):
                components.report_url(path)

    def test_families_preserve_every_comparison(self):
        groups = components.load_catalog()
        catalog = components.load_controls(groups)
        roles = components.control_roles(catalog)
        self.assertEqual(roles["PasteButton"], ("Button", "action"))
        self.assertEqual(roles["RenameButton"], ("TextField", "variant"))
        self.assertEqual(roles["MultiDatePicker"], (None, "deferred"))
        self.assertEqual(roles["TextField"], ("TextField", "entry"))
        self.assertNotIn("Map", roles)
        pairs = components.workload(groups)[2]
        self.assertEqual(sum(pairs.values()), len(roles) * len(components.PLATFORMS))

    def test_a_role_cannot_be_grouped_twice_or_also_be_deferred(self):
        for entry in ({"variants": ["A"]}, {"actions": {"A": "Apply"}},
                      {"actions": {"C": "Copy"}, "variants": ["C"]}, {"variants": ["D"]}):
            controls = {"controls": {"A": {}, "B": entry}, "deferred": {"D": "Later"}}
            with self.subTest(entry=entry), self.assertRaisesRegex(ValueError, "Duplicate"):
                components.control_roles(controls)

    def test_actions_have_readable_labels(self):
        for actions in (["C"], {"C": " "}, {"C": None}):
            with self.subTest(actions=actions), self.assertRaisesRegex(ValueError, "action labels"):
                components.control_roles({"controls": {"B": {"actions": actions}}, "deferred": {}})

    def test_deferred_work_keeps_verified_and_partial_behavior_separate(self):
        items = [{"name": "Gauge", **{p: {"status": "Verified"} for p in components.PLATFORMS}},
                 {"name": "Date", "macOS": {"status": "Partial"}, "Web": {"status": "Verified"}},
                 {"name": "Active"}]
        table = components.deferred_table([{"items": items}], {"deferred": {"Gauge": "More styles", "Date": "Ranges"}})
        self.assertIn("| `Gauge` | More styles | 4/4 |", table)
        self.assertIn("| `Date` | Ranges | 1/4 |", table)
        self.assertNotIn("Active", table)

    def test_new_roles_require_a_scope_decision(self):
        groups = components.load_catalog()
        groups[0]["items"].append({"name": "NewControl"})
        with self.assertRaisesRegex(ValueError, "NewControl"):
            components.load_controls(groups)

    def test_must_have_cannot_be_silently_deferred(self):
        groups = components.load_catalog()
        item = next(i for group in groups for i in group["items"] if i["name"] == "Gauge")
        item["priority"] = "Must have"
        with self.assertRaisesRegex(ValueError, "Gauge"):
            components.load_controls(groups)

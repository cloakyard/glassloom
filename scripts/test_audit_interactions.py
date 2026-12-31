import json
import runpy
from pathlib import Path
import tempfile
import unittest

import audit_interactions as audit


def point(phase, t, x=0):
    return dict(phase=phase, seconds=t, x=x, y=1)


class CheckoutAuditTests(unittest.TestCase):
    def test_missing_is_distinct_from_malformed_or_recorded_input(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.assertIsNone(audit.appkit_input(root))
            capture = root / "evidence/interaction/touch/macos/touch.json"
            capture.parent.mkdir(parents=True)
            capture.write_text("{")
            with self.assertRaises(json.JSONDecodeError):
                audit.appkit_input(root)
            capture.write_text(json.dumps(dict(macOS="27.3", source="synthetic",
                                               studies={"slider": [{"action": ["drag"]}]})))
            self.assertEqual(audit.appkit_input(root)["actions"], {"slider": {"drag": 1}})


class InteractionAuditTests(unittest.TestCase):
    def test_paste_studies_are_independent(self):
        root = audit.ROOT / "evidence/interaction/apple-27/catalog/0.3/paste"
        denied, accepted = [[folder / family / "interactions.json" for family in ("iPhone", "iPad")]
                            for folder in (root, root / "accepted")]
        for files in (denied, accepted):
            self.assertTrue(audit.passed_catalog(audit.catalog_results(files)["PasteButton"]))
        with self.assertRaisesRegex(ValueError, "Mixed test cases"):
            audit.catalog_results([denied[0], accepted[1]])
        check = runpy.run_path(str(audit.ROOT / "scripts/compare-catalog"))["accepted_paste_sequence"]
        for path in accepted:
            for mode in ("light", "dark"):
                log = (path.parent / mode / "contacts.txt").read_text()
                self.assertTrue(check(log))
                self.assertFalse(check(log.replace("hold: 2", "hold: 1")))
                self.assertFalse(check(log.replace("repeat: 3", "repeat: 4")))
                self.assertFalse(check(log + log))
                self.assertEqual(log.count('s Tap "paste-route" Button'), 2)
                self.assertEqual(log.count('s Press "paste-route" Button'), 2)

    def test_each_target_has_a_review_without_inheriting_fixture_coverage(self):
        groups = audit.components.load_catalog()
        rows = {row["component"]: row for row in audit.inventory(groups)}
        self.assertEqual(set(rows), {i["name"] for g in groups if not g.get("reference") for i in g["items"]})
        self.assertEqual(set(rows["Slider"]["scripted"]), {"native", "study", "sliders", "catalog"})
        self.assertEqual(rows["Tab"]["scripted"], rows["TabView"]["scripted"])
        self.assertEqual(set(rows["ProgressView"]["scripted"]), {"catalog"})
        self.assertEqual(rows["ProgressView"]["staticFixture"]["page"], "writing")
        self.assertEqual(rows["contextMenu"]["staticFixture"]["scope"], "configured")
        self.assertEqual(rows["swipeActions"]["staticFixture"]["scope"], "configured")
        self.assertEqual(set(rows["swipeActions"]["scripted"]), {"catalog"})
        self.assertIn("catalog", rows["Button"]["scripted"])
        self.assertEqual(rows["MenuBarExtra"]["staticFixture"]["scope"], "excluded")
        self.assertIn("buttons", rows["Button"]["scripted"])
        self.assertIn("dwell", rows["Button"]["scripted"])
        self.assertIn("transitions", rows["Button"]["scripted"])
        self.assertEqual(set(rows["EditButton"]["scripted"]), {"catalog"})
        for name in ("InspectorCommands", "SidebarCommands", "TextEditingCommands",
                     "TextFormattingCommands", "ToolbarCommands"):
            self.assertEqual(rows[name]["staticFixture"]["scope"], "configured")
            self.assertEqual(set(rows[name]["scripted"]), {"catalog"})
        for name in ("DocumentGroup", "DocumentGroupLaunchScene"):
            self.assertEqual(rows[name]["staticFixture"]["scope"], "excluded")
            self.assertEqual(set(rows[name]["scripted"]), {"catalog"})
        self.assertEqual(rows["HelpLink"]["scripted"], {})
        self.assertTrue(rows["EditButton"]["rust"]["GlassButton::edit"].endswith("/button.rs"))
        with self.assertRaisesRegex(ValueError, "NewControl"):
            list(audit.inventory(groups + [{"items": [{"name": "NewControl"}]}]))

    def test_case_results_require_the_current_plan_and_four_matching_launches(self):
        catalog = runpy.run_path(str(audit.ROOT / "scripts/compare-catalog"))
        name = "testEditing"
        page, targets = catalog["TESTS"][name]
        with tempfile.TemporaryDirectory() as temp:
            files = []
            for platform, device in (("iOS", "iPhone-17"), ("iPadOS", "iPad-A16")):
                report = dict(input="XCTest simulated touch and typing", device=device, modes={},
                              plan={name: dict(page=page, targets=targets)})
                for mode in ("light", "dark"):
                    receipt = dict(platform=platform, os="Version 27.3", appearance=mode, page=page)
                    report["modes"][mode] = dict(conditions={name: receipt}, tests={name: "Passed"})
                files.append(Path(temp) / f"{device}.json")
                files[-1].write_text(json.dumps(report))
            def passed(paths):
                return audit.passed_catalog(audit.catalog_results(paths)["TextField"])
            self.assertFalse(passed(files[:1]))
            self.assertTrue(passed(files))
            separate = []
            for mode in ("dark", "light"):
                receipt = Path(temp) / f"tablet-{mode}.json"
                receipt.write_text(json.dumps(dict(report, modes={mode: report["modes"][mode]})))
                separate.append(receipt)
            self.assertFalse(passed(files[:1] + separate[:1]))
            self.assertTrue(passed(files[:1] + separate))
            self.assertTrue(passed(files[:1] + separate[::-1]))
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                passed(files + separate)
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                passed(files + files)
            for key, value in (("appearance", "light"), ("os", "26.0"), ("page", "search")):
                copy = json.loads(json.dumps(report))
                copy["modes"]["dark"]["conditions"][name][key] = value
                files[-1].write_text(json.dumps(copy))
                self.assertFalse(passed(files))
            report["modes"]["dark"]["tests"][name] = "Failed"
            files[-1].write_text(json.dumps(report))
            self.assertFalse(passed(files))
            report["plan"][name]["targets"] = {"Button": "unrelated tap"}
            files[-1].write_text(json.dumps(report))
            with self.assertRaisesRegex(ValueError, "Test plan"):
                passed(files)

    def test_archived_catalog_sessions_preserve_their_own_launch_receipts(self):
        directory = audit.ROOT / "evidence/interaction/apple-27/catalog"
        files = [directory / f"{family}.json" for family in ("iPhone", "iPad")]
        for path in files:
            report = json.loads(path.read_text())
            sessions = report["sessions"]
            cases = [case for session in sessions for case in session["tests"]]
            self.assertCountEqual(cases, list(report["plan"]))
            for session in sessions:
                self.assertTrue(session["sourceRevision"])
                self.assertEqual(session["status"], {"light": 0, "dark": 0})
            for mode in ("light", "dark"):
                run = report["modes"][mode]
                self.assertEqual(set(run["conditions"]), set(cases))
                self.assertEqual(run["tests"], dict.fromkeys(cases, "Passed"))
                self.assertTrue(run["matchingConditions"])
        for name, records in audit.catalog_results(files).items():
            self.assertTrue(audit.passed_catalog(records), name)

    def test_scroll_tracking_is_a_separate_measured_sequence(self):
        tool = runpy.run_path(str(audit.ROOT / "scripts/compare-catalog"))
        self.assertTrue(tool["TRACKING"].keys().isdisjoint(tool["TESTS"]))
        check = tool["tracking_sequence"]
        rows = []
        for control in ("Toggle", "Picker", "Slider"):
            for phase, hold, start, end in [
                ("up", 80, [50, 350], [50, 202]),
                ("up", 720, [50, 350], [50, 202]),
                ("right", 450, [50, 350], [78, 350]),
                ("left", 450, [78, 350], [50, 350]),
            ]:
                rows.append({"control": control, "phase": phase, "holdMs": hold, "frame": [30, 330, 70, 40],
                             "from": start, "to": end})
        self.assertTrue(check(rows))
        self.assertFalse(check(rows[:-1]))
        self.assertFalse(check([rows[1], rows[0], *rows[2:]]))
        shifted = [dict(row, frame=[32, 330, 70, 40]) for row in rows]
        self.assertFalse(check(shifted, rows))
        for field, value in (("holdMs", 100), ("to", [50, 185]), ("frame", [30, 331, 70, 40])):
            self.assertFalse(check([dict(rows[0], **{field: value}), *rows[1:]]))

    def test_archived_scroll_tracking_records_the_effect_of_each_drag(self):
        tool = runpy.run_path(str(audit.ROOT / "scripts/compare-catalog"))
        directory = audit.ROOT / "evidence/interaction/apple-27/catalog/scroll-tracking"
        for family, platform in (("iPhone", "iOS"), ("iPad", "iPadOS")):
            report = json.loads((directory / f"{family}.json").read_text())
            light = report["modes"]["light"]["tracking"]
            for mode in ("light", "dark"):
                run = report["modes"][mode]
                self.assertEqual(run["tests"], {"testScrollTracking": "Passed"})
                self.assertEqual(run["status"], 0)
                self.assertTrue(run["matchingConditions"])
                info = run["conditions"]["testScrollTracking"]
                self.assertEqual((info["platform"], info["appearance"]), (platform, mode))
                rows = run["tracking"]
                self.assertTrue(tool["tracking_sequence"](rows, light))
                for row in rows:
                    upward = row["phase"] == "up"
                    scroll = upward and row["holdMs"] == 80 and row["control"] != "Slider"
                    toggled = upward and row["holdMs"] == 720 and row["control"] == "Toggle"
                    self.assertEqual(row["after"] != row["before"], toggled or not upward)
                    if scroll:
                        self.assertGreater(row["scrollPt"], 100)
                    else:
                        self.assertAlmostEqual(row["scrollPt"], 0, delta=1)
                self.assertTrue(rows[-1]["finalCounts"].endswith("edits 2/2"))

    def test_scroll_sweep_checks_delivered_contacts_and_positions(self):
        tool = runpy.run_path(str(audit.ROOT / "scripts/compare-catalog"))
        self.assertTrue(tool["SWEEP"].keys().isdisjoint(tool["TESTS"].keys() | tool["TRACKING"].keys()))
        check = tool["timing_sequence"]
        directory = audit.ROOT / "evidence/interaction/apple-27/catalog/scroll-timing"
        for family, platform in (("iPhone", "iOS"), ("iPad", "iPadOS")):
            report = json.loads((directory / f"{family}.json").read_text())
            light = report["modes"]["light"]["tracking"]
            for mode in ("light", "dark"):
                run = report["modes"][mode]
                self.assertEqual(run["status"], 0)
                self.assertTrue(run["matchingConditions"])
                self.assertEqual(run["tests"], {"testScrollTiming": "Passed"})
                info = run["conditions"]["testScrollTiming"]
                self.assertEqual((info["platform"], info["appearance"], info["page"]), (platform, mode, "tracking"))
                rows = run["tracking"]
                self.assertTrue(check(rows, light))
                self.assertFalse(check(rows[:-1]))
                for row in rows:
                    if row["scrollPt"] > 100 or row["control"] in ("Picker", "Slider"):
                        self.assertEqual(row["before"], row["after"])
                        self.assertEqual(row["initialCounts"], row["finalCounts"])
                    if row["control"] == "Slider":
                        self.assertAlmostEqual(row["scrollPt"], 0, delta=1)
            for field, value in (("travelPt", 20), ("origin", 0), ("at1Ms", 9999), ("at10Ms", float("nan"))):
                contact = dict(light[0]["contact"], **{field: value})
                self.assertFalse(check([dict(light[0], contact=contact), *light[1:]]))
            self.assertFalse(check([dict(light[0], contact=light[1]["contact"]), *light[1:]]))
            self.assertFalse(check([dict(light[0], holdMs=99), *light[1:]]))

    def test_speed_contrast_keeps_track_geometry_and_dwell_times(self):
        tool = runpy.run_path(str(audit.ROOT / "scripts/compare-catalog"))
        folder = audit.ROOT / "evidence/interaction/apple-27/catalog/scroll-timing"
        for family in ("iPhone", "iPad"):
            primary = json.loads((folder / f"{family}.json").read_text())
            extra = json.loads((folder / f"{family}-speed.json").read_text())
            self.assertEqual(primary["sourceRevision"], extra["sourceRevision"])
            self.assertTrue((folder / extra["sourcePatch"]).is_file())
            for mode in ("dark", "light"):
                run = extra["modes"][mode]
                self.assertTrue(run["matchingConditions"])
                self.assertEqual(run["tests"], {"testScrollTiming": "Passed"})
                self.assertEqual(run["status"], 0)
                rows = run["tracking"]
                self.assertTrue(tool["timing_sequence"](rows, speed_mode=mode))
                corrupted = [dict(rows[0], speed=600), *rows[1:]]
                self.assertFalse(tool["timing_sequence"](corrupted, speed_mode=mode))
                originals = primary["modes"][mode]["tracking"]
                for row in rows:
                    original = next(x for x in originals if x["control"] == row["control"])
                    for key in ("frame", "from", "to", "before"):
                        self.assertEqual(row[key], original[key])
                    if row["scrollPt"] > 100:
                        self.assertEqual(row["after"], row["before"])
        pilot = json.loads((folder / "speed-calibration.json").read_text())
        self.assertEqual(pilot["test"], {"testScrollTiming": "Failed"})
        sample = pilot["observation"]
        self.assertGreater(sample["scrollPt"], sample["contact"]["travelPt"])

    def test_scroll_origins_record_real_selection_and_independent_reset_events(self):
        tool = runpy.run_path(str(audit.ROOT / "scripts/compare-catalog"))
        check = tool["origins_sequence"]
        directory = audit.ROOT / "evidence/interaction/apple-27/catalog/scroll-origins"
        for family, platform in (("iPhone", "iOS"), ("iPad", "iPadOS")):
            for suffix, case in (("", "testScrollOrigins"), ("-distance", "testScrollDistance")):
                report = json.loads((directory / f"{family}{suffix}.json").read_text())
                colors = json.loads((directory / "selection" / f"{family}{suffix}.json").read_text())
                light = report["modes"]["light"]["tracking"]
                for mode in ("light", "dark"):
                    run = report["modes"][mode]
                    self.assertEqual(run["tests"], {case: "Passed"})
                    self.assertTrue(run["matchingConditions"])
                    self.assertEqual(run["status"], 0)
                    info = run["conditions"][case]
                    self.assertEqual((info["platform"], info["appearance"], info["page"]), (platform, mode, "tracking"))
                    rows = run["tracking"]
                    self.assertTrue(check(rows, light, distance=bool(suffix)))
                    self.assertEqual(set(colors[mode]), {f"{case} {r['attachment']}.png" for r in rows})
                    for row in rows:
                        zone, phase = row["zone"], row["phase"]
                        scrolled = phase == "up" and row["holdMs"] == 80
                        self.assertEqual(row["scrollPt"] > 100, scrolled)
                        if not scrolled:
                            self.assertAlmostEqual(row["scrollPt"], 0, delta=1)
                        if row["control"] == "Toggle":
                            on = zone.startswith("On")
                            self.assertEqual(row["events"], [] if scrolled else ["Off" if on else "On"])
                            ended_on = on if scrolled else not on
                            self.assertEqual(row["resetEvents"], ["Off"] if ended_on else [])
                            self.assertEqual(row["after"], f"Alerts {int(ended_on)}, range 1, level 50")
                            selected = int(ended_on)
                        else:
                            target = {"left": "Near", "diagonalLeft": "Near", "right": "Far", "diagonalRight": "Far"}
                            self.assertEqual(row["events"], [] if phase == "up" else [target.get(phase, zone)])
                            self.assertEqual(row["resetEvents"], [] if phase == "up" else ["Mid"])
                            selected = ("Near", "Mid", "Far").index((row["events"] or ["Mid"])[0])
                            self.assertEqual(row["after"], f"Alerts 0, range {selected}, level 50")
                        self.assertEqual(row["before"] != row["after"], bool(row["events"]))
                        rgb = colors[mode][f"{case} {row['attachment']}.png"]
                        self.assertEqual(len(rgb), 3 if row["control"] == "Picker" else 2)
                        self.assertGreater(sum(rgb[selected]), max(sum(c) for i, c in enumerate(rgb) if i != selected))
                for change in (dict(contact=dict(light[0]["contact"], dxPt=float("nan"))),
                               dict(to=[0, 0]), dict(setup=["On"]), dict(resetCounts="Changes 99, edits 0/0")):
                    self.assertFalse(check([dict(light[0], **change), *light[1:]], distance=bool(suffix)))

        # Keep the failed positive control separate from the corrected measurements.
        pilot = json.loads((directory / "calibration.json").read_text())
        for run in pilot["modes"].values():
            self.assertEqual(run["tests"], {"testScrollDistance": "Failed"})
            self.assertEqual(run["failedContact"], "Near tap")
            self.assertFalse(check(run["tracking"], distance=True))
        first_taps = pilot["firstContactDiagnostics"]
        self.assertEqual([p["observation"]["events"] for p in first_taps], [[], ["Near"], ["Near"]])
        for probe in first_taps:
            self.assertEqual(probe["firstRead"], probe["observation"]["after"])

    def test_first_shortcut_reports_remain_separate_from_prepared_panel_runs(self):
        directory = audit.ROOT / "evidence/interaction/apple-27/catalog/first-shortcut"
        check = runpy.run_path(str(audit.ROOT / "scripts/compare-catalog"))["first_sidebar_key"]
        marker = "Catalog first shortcut without preparatory key\n"
        for family in ("iPhone", "iPad", "iPad-idle"):
            report = json.loads((directory / f"{family}.json").read_text())
            self.assertFalse(report["preparatoryKey"])
            self.assertEqual(set(report["plan"]), {"testCommandPanels"})
            for mode in ("light", "dark"):
                run = report["modes"][mode]
                key = run["firstKeyEvent"]
                self.assertTrue(check(marker + key))
                self.assertFalse(check(marker + "Type '→' key\n" + key))
                self.assertFalse(check(marker + key.replace("0x14", "0x10")))
                self.assertTrue(run["matchingConditions"])
                self.assertEqual(run["status"] == 0, run["tests"]["testCommandPanels"] == "Passed")
                self.assertEqual("failure" in run, run["status"] != 0)
                self.assertTrue((directory / run["firstShortcutScreenshot"]).exists())
                if family == "iPad-idle":
                    self.assertEqual(report["idleSeconds"], 3)
                    self.assertTrue((directory / report["patch"]).is_file())
                    self.assertEqual(key, run["keyEvents"][0])
                    self.assertTrue((directory / run["settledScreenshot"]).is_file())
                    traits = run["conditions"]["testCommandPanels"]
                    self.assertEqual((traits["platform"], traits["appearance"]), ("iPadOS", mode))
                    self.assertIn(traits["windowSample"], range(1, 42))
                    if run["status"] != 0:
                        self.assertTrue((directory / run["secondShortcutScreenshot"]).is_file())
                        self.assertEqual(len(run["keyEvents"]), 2)
                        self.assertTrue(check(marker + run["keyEvents"][1]))
                        self.assertEqual(run["tests"]["testCommandPanels"], "Failed")

    def test_shared_helpers_exclude_their_definitions(self):
        users = dict(audit.shared_calls())
        self.assertIn("refresh.rs", users["touch::watch_drag"])
        self.assertIn("refresh.mjs", users["watchGesture"])
        self.assertIn("collection/intrinsic.rs", users["grid.place"])
        for consumer in ("list.rs", "navigation.rs", "navigation/lens.rs", "slider_control.rs", "table.rs"):
            self.assertIn(consumer, users["GlassControlPresentation"])
        for files in users.values():
            self.assertFalse(any(name.endswith(".test.mjs") for name in files))
        self.assertIn("slider.rs", users["spring::lift"])
        self.assertIn("switch.rs", users["spring::lift"])
        self.assertIn("picker.mjs", users["selectionMotion"])
        self.assertIn("switch.mjs", users["selectionMotion"])
        self.assertNotIn("selection-motion.mjs", users["selectionMotion"])

    def test_move_back_to_origin_and_cancellation_are_retained(self):
        down = point("down", 0)
        event = audit.contact([down, point("move", .1), point("move", .5, 3),
                               point("move", .5), point("cancel", .6)])
        self.assertEqual(event, dict(quietMs=500, moved=True, end="cancel", lastMoveToEndMs=100,
                                     bindingChanges=None, pressReadings=0, releaseReadings=0))
        self.assertFalse(audit.contact([down, point("up", .7, 15)])["moved"])
        for invalid in ([down], [down, point("move", .3), point("up", .1)],
                        [down, point("up", .1, float("nan"))]):
            with self.assertRaises(ValueError):
                audit.contact(invalid)

    def test_binding_changes_are_distinct_from_the_contact_path(self):
        def reading(value):
            return {"bindings": {"selection": value}}
        down, move, up = point("down", 0), point("move", .4, 50), point("up", .5, 55)
        down.update(reading(0))
        up.update(reading(1), afterRelease=reading(1), releaseMotion=[reading(1), reading(2)])
        self.assertEqual(audit.contact([down, move, up])["bindingChanges"], {"selection": ["up", "after"]})
        move.update(reading(1))
        self.assertEqual(audit.contact([down, move, up])["bindingChanges"], {"selection": ["move", "after"]})

    def test_simulator_input_keeps_conditions_and_rejects_earlier_runtimes(self):
        with tempfile.TemporaryDirectory() as temp:
            mode = Path(temp) / "light"
            mode.mkdir()
            conditions = mode / "conditions.json"
            (mode / "gesture-1.json").write_text(json.dumps([point("down", 0), point("up", .8)]))
            for version in ("27.3", "26.5"):
                settings = dict(os=f"Version {version} (Build example)", platform="iPadOS")
                conditions.write_text(json.dumps(settings))
                if version == "27.3":
                    result, = audit.traces(mode.parent)
                    self.assertEqual(result["conditions"], settings)
                    self.assertEqual(result["contacts"]["gesture-1.json"]["quietMs"], 800)
                else:
                    with self.assertRaisesRegex(ValueError, "27"):
                        list(audit.traces(mode.parent))


if __name__ == "__main__":
    unittest.main()

"""Check isolated catalog retries without needing a simulator."""
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

SCRIPT = Path(__file__).with_name("compare-catalog")
CATALOG = runpy.run_path(str(SCRIPT))


class AppearanceTests(unittest.TestCase):
    def test_xctest_warnings_stay_with_the_case_that_emitted_them(self):
        timeout = "App animations complete notification not received, will attempt to continue."
        log = "\n".join([timeout, "Test Case '-[CatalogTests.CatalogTests testTextCommands]' started.",
                         timeout, timeout, "Test Case '-[CatalogTests.CatalogTests testTextCommands]' passed.",
                         timeout, "Test Case '-[CatalogTests.CatalogTests testCommandPanels]' started.",
                         "Catalog declining the iPad keyboard setup prompt"])
        self.assertEqual(CATALOG["automation_warnings"](log), {
            "testTextCommands": {"animationTimeouts": 2},
            "testCommandPanels": {"keyboardPrompt": True},
        })

    def test_locale_is_opt_in_and_confined_to_the_disposable_device(self):
        device = CATALOG["catalog_device"]
        for enabled in (False, True):
            def answer(action, *args):
                if action == "create":
                    return "disposable"
                self.assertEqual(args[0], "disposable")
                if action == "spawn" and "read" in args:
                    return {"AppleLocale": "en_US", "AppleLanguages": '("en-US")'}[args[-1]]
            simulator = Mock(side_effect=answer)
            with patch.dict(CATALOG["sim"].__globals__, sim=simulator), \
                    patch.object(subprocess, "run") as shutdown:
                with device("iPad", "27.3", us_english=enabled) as reference:
                    self.assertEqual(reference, "disposable")
            actions = [call.args[0] for call in simulator.call_args_list]
            self.assertEqual(actions.count("bootstatus"), 2 if enabled else 1)
            self.assertEqual(actions.count("spawn"), 4 if enabled else 0)
            self.assertEqual(actions[-1], "delete")
            self.assertEqual(shutdown.call_args.args[0], ["xcrun", "simctl", "shutdown", "disposable"])

    def test_failed_locale_setup_still_deletes_the_test_simulator(self):
        simulator = Mock(return_value="fresh")
        with patch.dict(CATALOG["sim"].__globals__, sim=simulator), patch.object(subprocess, "run"):
            with self.assertRaisesRegex(RuntimeError, "simulator locale"):
                with CATALOG["catalog_device"]("iPad", "27.3", us_english=True):
                    self.fail("Unverified setup")
        self.assertEqual(simulator.call_args.args, ("delete", "fresh"))

    def test_directed_rerun_only(self):
        for args in (["--check"], ["iPhone"], ["iPad", "--interactions"], ["iPhone", "--scroll-speed"]):
            result = subprocess.run([sys.executable, str(SCRIPT), *args, "--appearance", "dark"],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn("requires a directed", result.stderr)

    def test_text_fixture_targets_only_the_requested_disposable_device(self):
        interactions = CATALOG["interactions"]
        for case in ("testUnsupportedPaste", "testAcceptedPaste"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as temp:
                sim = Mock(return_value=temp)
                with patch.dict(interactions.__globals__, sim=sim, device_type=lambda family: family,
                                test_cases=lambda nodes: [(case, "Passed")]), \
                        patch.object(subprocess, "run", return_value=Mock(returncode=0)), \
                        patch.object(subprocess, "check_output", return_value=b'{"testNodes":[]}'):
                    self.assertEqual(interactions("disposable", "iPad", Path(temp), [case],
                                                  fresh_device=None), 1)  # No launch receipt.
                writes = [call for call in sim.call_args_list if call.args[0] == "pbcopy"]
                if case == "testAcceptedPaste":
                    self.assertNotIn(case, CATALOG["TESTS"])
                    self.assertEqual(len(writes), 2)
                    for call in writes:
                        self.assertEqual(call.args, ("pbcopy", "disposable"))
                        self.assertEqual(call.kwargs, {"input": "Lagoon · 03"})
                else:
                    self.assertFalse(writes)

    def test_fresh_dark_run_does_not_uninstall_a_missing_app(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            case = "testDocumentScene"
            interactions = CATALOG["interactions"]
            sim = Mock(return_value=temp)
            for appearance in ("dark", None):
                sim.reset_mock()
                fresh = Mock(return_value="second")
                with patch.dict(interactions.__globals__, sim=sim, device_type=lambda family: family,
                                test_cases=lambda nodes: [(case, "Passed")]), \
                        patch.object(subprocess, "run", return_value=Mock(returncode=0)), \
                        patch.object(subprocess, "check_output", return_value=b'{"testNodes":[]}'):
                    # No launch receipt. A passing XCTest alone must still fail.
                    self.assertEqual(interactions("sim", "iPhone", directory, [case],
                                                  fresh_device=fresh, appearance=appearance), 1)
                result = json.loads((directory / "interactions.json").read_text())
                modes = ["dark"] if appearance else ["light", "dark"]
                self.assertEqual(list(result["modes"]), modes)
                actions = [call.args[0] for call in sim.call_args_list]
                self.assertNotIn("uninstall", actions)
                self.assertEqual(fresh.call_count, int(appearance is None))
                self.assertEqual([call.args[1] for call in sim.call_args_list if call.args[0] == "ui"],
                                 ["sim"] if appearance else ["sim", "second"])
                self.assertEqual(actions.count("ui"), len(modes))

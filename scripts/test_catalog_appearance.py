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
    def test_directed_rerun_only(self):
        for args in (["--check"], ["iPhone"], ["iPad", "--interactions"], ["iPhone", "--scroll-speed"]):
            result = subprocess.run([sys.executable, str(SCRIPT), *args, "--appearance", "dark"],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn("requires a directed", result.stderr)

    def test_fresh_dark_run_does_not_uninstall_a_missing_app(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            case = "testDocumentScene"
            interactions = CATALOG["interactions"]
            sim = Mock(return_value=temp)
            for appearance in ("dark", None):
                sim.reset_mock()
                with patch.dict(interactions.__globals__, sim=sim, device_type=lambda family: family,
                                test_cases=lambda nodes: [(case, "Passed")]), \
                        patch.object(subprocess, "run", return_value=Mock(returncode=0)), \
                        patch.object(subprocess, "check_output", return_value=b'{"testNodes":[]}'):
                    # No launch receipt. A passing XCTest alone must still fail.
                    self.assertEqual(interactions("sim", "iPhone", directory, [case], appearance=appearance), 1)
                result = json.loads((directory / "interactions.json").read_text())
                modes = ["dark"] if appearance else ["light", "dark"]
                self.assertEqual(list(result["modes"]), modes)
                actions = [call.args[0] for call in sim.call_args_list]
                self.assertEqual(actions.count("uninstall"), int(appearance is None))
                self.assertEqual(actions.count("ui"), len(modes))

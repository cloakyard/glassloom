"""Regression tests for the offline GNOME AT-SPI report verifier."""
import json
from pathlib import Path
import runpy
import tempfile
import unittest


verify = runpy.run_path(str(Path(__file__).with_name("verify-ubuntu-atspi.py")))["verify"]


def fixture():
    results = []
    for client in ("wayland", "xwayland"):
        common = dict(client=client, status="passed", initiallyFocused=False, focused=True)
        results.append(dict(common, control="switch", label="Soundings", role="toggle button", actions=["click"],
                            states=[False, True, False], callbacks=[True, False]))
        values = zip((None, 73, 0, 5, 100, 95, 50), (50, 75, 0, 5, 100, 95, 50))
        results.append(dict(common, control="slider", label="Glass strength", role="slider", limits=[0., 100., 5.],
                            changes=[dict(request=r, value=float(v)) for r, v in values]))
    return dict(status="passed", system="Ubuntu 26.10", machine="aarch64", desktop="ubuntu:GNOME",
                session="wayland", softwareVulkanRequested=True, driverFiles=["lvp_icd.json"],
                binarySha256=dict(switch="a" * 64, slider="b" * 64), results=results)


class AtspiReportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "atspi.json"

    def test_all_clients_and_controls(self):
        data = fixture()
        data["results"].reverse()
        self.path.write_text(json.dumps(data))
        result = verify(self.path)
        self.assertEqual(result["focusedControls"], 4)
        self.assertEqual(result["switchCallbacks"], 4)
        self.assertEqual(result["sliderWrites"], 12)

    def test_duplicate_json_keys_and_prefixed_output(self):
        raw = json.dumps(fixture())
        for text in ('{"status":"failed",' + raw[1:], "session diagnostics\n" + raw):
            self.path.write_text(text)
            with self.assertRaises(ValueError):
                verify(self.path)

    def test_failed_missing_duplicate_or_inconsistent_report(self):
        for path, value in (
            (("status",), "failed"), (("session",), "x11"), (("desktop",), "NOTGNOME"),
            (("binarySha256", "slider"), "a" * 64), (("softwareVulkanRequested",), 1), (("driverFiles",), []),
            (("results",), fixture()["results"][:-1]), (("results", 2, "client"), "wayland"),
            (("results", 2, "status"), "failed"), (("results", 1, "error"), "timeout"),
            (("results", 3, "focused"), False), (("results", 0, "initiallyFocused"), 0),
            (("results", 0, "label"), "Other"), (("results", 1, "role"), "toggle button"),
            (("results", 0, "states"), [0, 1, 0]), (("results", 2, "callbacks"), [True, False, False]),
            (("results", 2, "actions"), []), (("results", 1, "limits"), [0, 100, 1]),
            (("results", 1, "changes", 1, "value"), 73), (("results", 3, "changes", 2, "request"), False),
            (("results", 3, "changes", 6, "value"), 95),
        ):
            data = fixture()
            parent = data
            for key in path[:-1]:
                parent = parent[key]
            parent[path[-1]] = value
            self.path.write_text(json.dumps(data))
            with self.subTest(path=path), self.assertRaises(ValueError):
                verify(self.path)


if __name__ == "__main__":
    unittest.main()

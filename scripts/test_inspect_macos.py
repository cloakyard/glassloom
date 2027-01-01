"""End-to-end tests for the hidden Metal inspector and recovery after edits."""
import argparse
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location("mac", Path(__file__).with_name("inspect-macos.py"))
mac = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mac)
CLI = ["node", mac.ROOT / "site/scripts/inspect.mjs", "--backend", "macos"]


def fixture_report(images, failures=()):
    return dict(settings={"scale": 1, "viewport": {"width": 1, "height": 1}},
                images=images, failures=list(failures), firstFrameMs=1, encodeMs=1, checked=2,
                observations={"checkpoints": [{"stage": s, "checked": 1} for s in ("initial", "final")]})


class NativeQuery(unittest.TestCase):
    """Exercise the query path without a renderer, display or screenshot files."""

    def receipt(self):
        case = mac.case_info("native/context", "mouse-transfer")
        case.update(schema=1, phase="replay", backend="macos", status="passed",
                    session="session-abc", generation=1, build="1" * 64,
                    settings=dict(capture="never", scale=2, viewport=dict(width=360, height=200)),
                    checked=3, failures=[])
        frames = [
            dict(stage="initial", checked=1, lenses=[], input=dict(kind="initial")),
            dict(stage="press", checked=1, changes=0, pressHandled=True,
                 lenses=[dict(x=12.5, y=18, width=30, height=22, strength=.5, flags=1)],
                 regions={"face": dict(bounds=[15, 20, 24, 28], changed=True)},
                 input=dict(kind="press", args=[15, 20])),
            dict(stage="final", checked=1, changes=1, value=2, lenses=[],
                 input=dict(kind="burst", args=[dict(kind="home"), dict(kind="release", args=[15, 20])])),
        ]
        case["observations"] = dict(checkpoints=frames)
        return case

    def query(self, report, *args, error=None):
        data = report if isinstance(report, str) else json.dumps(report)
        command = [sys.executable, mac.__file__, "query", *args, "--report", "-"]
        process = subprocess.run(command, text=True, input=data, capture_output=True)
        self.assertEqual(process.returncode, 2 if error else 0, process.stderr)
        result = json.loads(process.stdout)
        self.assertEqual(result["phase"], "query")
        if error:
            self.assertEqual(result["reason"], error)
            self.assertEqual(result["status"], "failed")
        else:
            self.assertEqual(result["status"], "ok")
        return result

    def test_paint_bounds_are_not_click_targets(self):
        case = self.receipt()
        result = self.query(case, "--stage", "press", "--at", "15,20")
        self.assertEqual(result["areas"][0]["boundsPt"], [12.5, 18, 42.5, 40])
        self.assertEqual(result["areas"][1]["name"], "face")
        self.assertEqual(result["point"]["pixel"], [30, 40])
        self.assertEqual(result["point"]["areaIndices"], [0, 1])
        self.assertIsNone(result["point"]["clickable"])
        self.assertIsNone(result["point"]["hitTarget"])
        self.assertIsNone(result["componentTree"])
        first, last = result["point"]["samples"]
        self.assertTrue(first["pressHandled"])
        self.assertEqual(last["changes"], 1)
        self.assertEqual(last["events"], [dict(kind="release", args=[15, 20])])
        result = self.query(case, "--stage", "press", "--at", "24,27.75")
        self.assertEqual(result["point"]["areaIndices"], [0])
        self.assertEqual(result["point"]["pixel"], [48, 55])
        self.assertEqual(result["point"]["samples"], [])
        result = self.query(case, "--stage", "press", "--at", "42.5,20")
        self.assertEqual(result["point"]["areaIndices"], [])
        self.assertEqual(self.query(case)["stage"], "final")

    def tree_case(self):
        case = self.receipt()
        case["settings"]["componentTree"] = True
        for frame in case["observations"]["checkpoints"]:
            rect = dict(boundsPt=[10, 5, 60, 35], clipPt=[0, 0, 55, 200])
            nodes = [dict(rect, parent=None, type="Root", tracksFocus=False, focused=False, reused=False),
                     dict(rect, parent=0, type="Button", tracksFocus=True, focused=True, reused=True)]
            boxes = [dict(rect, node=0, behavior="Normal"),
                     dict(rect, node=0, behavior="BlockMouse"),
                     dict(rect, node=1, behavior="BlockMouseExceptScroll"),
                     dict(rect, node=None, behavior="Normal")]
            boxes[-1]["clipPt"] = [20, 10, 24, 24]
            frame["componentTree"] = dict(nodes=nodes, hitboxes=boxes, probe=dict(
                positionPt=[20, 20], mouseHitboxes=[3, 2], scrollHitboxes=[3, 2, 1]))
        return case

    def compare(self, before, after, exit_code, *args):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "baseline.json"
            path.write_text(json.dumps(before))
            process = subprocess.run([sys.executable, mac.__file__, "diff", *args,
                                      "--against", path, "--report", "-"],
                                     input=json.dumps(after), text=True, capture_output=True)
        self.assertEqual(process.returncode, exit_code, process.stderr or process.stdout[:600])
        result = json.loads(process.stdout)
        self.assertEqual(result["phase"], "diff")
        return result

    def test_tree_validation_requires_finite_coordinates_and_boolean_focus(self):
        tree = self.tree_case()["observations"]["checkpoints"][0]["componentTree"]
        for group in ("nodes", "hitboxes"):
            for key in ("boundsPt", "clipPt"):
                entry = tree[group][0]
                keep = entry[key]
                for bad in (True, False, "0", None, float("inf"), float("nan")):
                    entry[key] = [0, 0.0, 100, bad]
                    with self.subTest(group=group, key=key, value=bad), self.assertRaises(ValueError):
                        mac.validate_tree(tree)
                entry[key] = keep
        for key in ("focused", "tracksFocus", "reused"):
            node = tree["nodes"][1]
            keep = node[key]
            node[key] = int(keep)
            with self.subTest(field=key), self.assertRaises(ValueError):
                mac.validate_tree(tree)
            node[key] = keep
        mac.validate_tree(tree)

    def test_diff_recorded_range_at_second_grip(self):
        folder = mac.ROOT / "evidence/macos/inspection/tree"
        left, right = (json.loads((folder / f"range-{side}.json").read_text())
                       for side in ("before", "after"))
        result = self.compare(left, right, 1)
        self.assertEqual(result["changedCheckpoints"], 4)
        self.assertEqual(result["changes"], {"nodes.boundsPt": 4})
        self.assertEqual(result["maxEdgeDeltaPt"], .5)
        self.assertEqual([e["stage"] for e in result["examples"]], ["returning", "catch", "resume", "reverse"])
        self.assertTrue(all(e["index"] == 7 for e in result["examples"]))

    def test_diff_tracks_bounds_focus_clip_and_hitbox_ownership(self):
        before, after = self.tree_case(), self.tree_case()
        after["build"] = "2" * 64
        after["observations"]["checkpoints"][1]["atMs"] = 800
        result = self.compare(before, after, 0)
        self.assertEqual((result["status"], result["changedCheckpoints"]), ("matched", 0))
        self.assertEqual(result["entries"], dict(nodes=6, hitboxes=12))
        tree = after["observations"]["checkpoints"][1]["componentTree"]
        tree["nodes"][1].update(focused=False, boundsPt=[10.5, 5, 60.5, 35])
        tree["hitboxes"][1].update(node=1, clipPt=[0, 0, 55, 199])
        result = self.compare(before, after, 1)
        self.assertEqual((result["status"], result["changedCheckpoints"]), ("changed", 1))
        self.assertEqual(result["maxEdgeDeltaPt"], 1)
        self.assertEqual(result["changes"], {"nodes.boundsPt": 1, "nodes.focused": 1,
                                             "hitboxes.node": 1, "hitboxes.clipPt": 1})
        self.assertEqual(result["examples"][0], dict(scene="native/context", scenario="mouse-transfer",
                         stage="press", index=1, group="nodes", field="boundsPt",
                         before=[10, 5, 60, 35], after=[10.5, 5, 60.5, 35]))

    def test_diff_pairs_suite_by_scenario_and_limits_examples(self):
        cases = [dict(self.tree_case(), scenario=f"trial-{i}") for i in range(30)]
        before = dict(self.tree_case(), phase="suite", results=cases)
        after = json.loads(json.dumps(before))
        after["results"].reverse()
        self.assertEqual(self.compare(before, after, 0)["cases"], 30)
        for case in after["results"]:
            case["observations"]["checkpoints"][2]["componentTree"]["nodes"].pop()
            # A missing owner is invalid, even in a frame outside the sample cap.
        self.assertEqual(self.compare(before, after, 2)["reason"], "invalid-report")
        for case in after["results"]:
            case["observations"]["checkpoints"][2]["componentTree"]["hitboxes"][2]["node"] = 0
        result = self.compare(before, after, 1)
        self.assertEqual(result["changes"], {"nodes.count": 30, "hitboxes.node": 30})
        self.assertEqual((len(result["examples"]), result["omitted"]), (24, 36))
        after["results"].pop()
        self.assertEqual(self.compare(before, after, 2)["reason"], "different-cases")
        selected = self.compare(before, after, 1, "native/context", "--scenario", "trial-5")
        self.assertEqual(selected["cases"], 1)

    def test_diff_rejects_missing_or_incomparable_evidence(self):
        before = self.tree_case()
        for reason, change in [
                ("report-unavailable", lambda r: r.update(status="stale")),
                ("failed-replay", lambda r: r.update(status="failed", failures=["wrong-value"])),
                ("different-settings", lambda r: r["settings"].update(scale=1)),
                ("different-input", lambda r: r["observations"]["checkpoints"][1].update(input={})),
                ("different-stages", lambda r: r["observations"]["checkpoints"][1].update(stage="hold")),
                ("invalid-report", lambda r: r["observations"]["checkpoints"][1]["componentTree"]
                 ["probe"].update(mouseHitboxes=[]))]:
            after = self.tree_case()
            change(after)
            with self.subTest(reason=reason):
                self.assertEqual(self.compare(before, after, 2)["reason"], reason)
        self.assertEqual(self.compare(before, self.receipt(), 2)["reason"], "tree-required")

    def test_hitboxes_respect_order_clip_and_separate_scroll_routing(self):
        case = self.tree_case()
        answer = self.query(case, "--stage", "press", "--at", "24,24")
        self.assertEqual(answer["componentTree"]["nodes"][1]["parent"], 0)
        self.assertNotIn("componentTree", answer["observations"])
        point = answer["point"]
        self.assertEqual(point["mouseHitboxes"], [3, 2])
        self.assertEqual(point["scrollHitboxes"], [3, 2, 1])
        self.assertIsNone(point["hitTarget"])
        self.assertIsNone(point["clickable"])
        # GPUI includes the far edge of a hitbox even though paint probes
        # are half open. An absent click handler cannot be inferred here.
        point = self.query(case, "--at", "55,35")["point"]
        self.assertEqual(point["mouseHitboxes"], [2])
        self.assertEqual(point["scrollHitboxes"], [2, 1])
        self.assertEqual(self.query(case, "--at", "55.000001,35")["point"]["mouseHitboxes"], [2])
        point = self.query(case, "--at", "55.25,35")["point"]
        self.assertEqual(point["scrollHitboxes"], [])
        self.assertEqual(point["mouseHitboxes"], [])

    def test_recorded_slider_tree(self):
        saved = mac.ROOT / "evidence/macos/inspection/tree/slider.json"
        result = self.query(saved.read_text(), "--stage", "press", "--at", "180,100")
        tree, point = result["componentTree"], result["point"]
        self.assertEqual(point["mouseHitboxes"], [2, 1, 0])
        self.assertEqual(point["scrollHitboxes"], [2, 1, 0])
        self.assertIsNone(point["clickable"])
        self.assertIsNone(point["hitTarget"])
        index = tree["hitboxes"][point["mouseHitboxes"][0]]["node"]
        path = []
        while index is not None:
            node = tree["nodes"][index]
            path.append(node["type"])
            index = node["parent"]
        self.assertTrue(any("GlassSlider" in kind for kind in path), path)

    def verify(self, report, code, *args):
        if isinstance(report, str):
            data = (mac.ROOT / "evidence/macos/inspection/tree" / report).read_text()
        else:
            data = json.dumps(report)
        process = subprocess.run([sys.executable, mac.__file__, "verify", *args, "--report", "-"],
                                 input=data, text=True, capture_output=True)
        self.assertEqual(process.returncode, code, process.stderr or process.stdout[:500])
        result = json.loads(process.stdout)
        self.assertEqual(result["phase"], "verify")
        self.assertEqual(result["status"], "failed" if code else "passed")
        return result

    def test_verify_named_control_tracks_bounds_and_scroll_blocking(self):
        slider = self.verify("slider.json", 0, "--target", "GlassSlider", "--timeline", "--edges")
        self.assertEqual(sum(len(f["hits"]) for f in slider["frames"]), 70)
        self.assertEqual(slider["misses"], 0)
        button = self.verify("scroll.json", 1, "--target", "GlassButton", "--timeline", "--edges")
        self.assertEqual(button["misses"], 20)
        frames = {f["stage"]: f for f in button["frames"]}
        self.assertEqual([stage for stage, f in frames.items() if not f["hits"][0]["reachable"]],
                         ["wheel", "rest", "covered-press", "covered-release"])
        self.assertEqual(frames["press"]["hits"][0]["positionPt"], [180, 102])
        self.assertEqual(frames["covered-press"]["hits"][0]["positionPt"], [180, 48])
        for hit in frames["covered-press"]["hits"]:
            self.assertEqual(hit["reason"], "blocked")
            self.assertTrue(hit["scrollReachable"])
            self.assertEqual(hit["blockedBy"], dict(hitbox=3, node=22, behavior="BlockMouseExceptScroll"))
            self.assertNotIn("scrollBlockedBy", hit)

    def test_verify_partial_tab_cover_and_specific_hitbox(self):
        tab = "covered-tab.json"
        root = self.verify(tab, 0, "--stage", "cover", "--target", "GlassTabView", "--at", "180,178")
        self.assertEqual([b["hitbox"] for b in root["frames"][0]["targetHitboxes"]], list(range(6)))
        self.verify(tab, 0, "--stage", "cover", "--hitbox", "2")
        result = self.verify(tab, 1, "--stage", "cover", "--hitbox", "2", "--edges")
        self.assertEqual(result["misses"], 1)
        hits = result["frames"][0]["hits"]
        self.assertEqual([h["sample"] for h in hits], ["center", "top", "right", "bottom", "left"])
        self.assertEqual(hits[2]["positionPt"], [235, 178])
        self.assertEqual(hits[2]["blockedBy"], dict(hitbox=6, node=29, behavior="BlockMouse"))
        self.assertEqual(hits[2]["scrollBlockedBy"], hits[2]["blockedBy"])
        self.verify(tab, 0, "--stage", "uncover", "--hitbox", "2", "--edges")

    def test_verify_clipping_unowned_hitbox_and_distinct_blockers(self):
        case = self.tree_case()
        clipped = self.verify(case, 1, "--node", "1", "--edges")["frames"][0]
        self.assertEqual([(h["sample"], h["reason"]) for h in clipped["hits"] if not h["reachable"]],
                         [("right", "clipped")])
        self.verify(case, 0, "--node", "1", "--at", "55.000001,35")
        self.verify(case, 0, "--hitbox", "3", "--at", "20,20")
        hit = self.verify(case, 1, "--hitbox", "0", "--at", "20,20")["frames"][0]["hits"][0]
        self.assertEqual(hit["blockedBy"]["hitbox"], 2)
        self.assertEqual(hit["scrollBlockedBy"]["hitbox"], 1)
        self.assertEqual(hit["mouseHitboxes"], [3, 2])
        self.assertEqual(hit["scrollHitboxes"], [3, 2, 1])
        for point, reason in (("99,100", "outside-hitboxes"), ("360,0", "outside-viewport")):
            result = self.verify(case, 1, "--node", "0", "--at", point)
            self.assertEqual(result["frames"][0]["hits"][0]["reason"], reason)

    def test_verify_requires_complete_successful_trees_and_unique_target(self):
        self.assertEqual(self.verify(self.receipt(), 2, "--node", "0")["reason"], "tree-required")
        case = self.tree_case()
        self.assertEqual(self.verify(case, 2, "--node", "0", "--at", "0,nan")["reason"], "invalid-point")
        missing = self.verify(case, 1, "--target", "GlassButton")
        self.assertEqual(missing["frames"][0]["hits"][0]["reason"], "target-not-found")
        for node in case["observations"]["checkpoints"][-1]["componentTree"]["nodes"]:
            node["type"] = "gpui::element::Component<glassloom::button::GlassButton>"
        result = self.verify(case, 2, "--target", "GlassButton", "--timeline")
        self.assertEqual(result["reason"], "ambiguous-target")
        self.assertEqual(result["stage"], "final")
        self.assertEqual([c["node"] for c in result["candidates"]], [0, 1])
        case.update(status="failed", failures=["failed input"])
        self.assertEqual(self.verify(case, 2, "--hitbox", "0")["reason"], "failed-replay")

    def test_verify_name_is_resolved_again_after_insertion(self):
        case = self.tree_case()
        for frame in case["observations"]["checkpoints"]:
            tree = frame["componentTree"]
            tree["nodes"][1]["type"] = "gpui::element::Component<glassloom::button::GlassButton>"
            if frame["stage"] == "press":
                wrapper = "gpui::element::Component<glassloom::custom::Group<glassloom::button::GlassButton>>"
                tree["nodes"].insert(1, dict(tree["nodes"][0], parent=0, type=wrapper))
                tree["hitboxes"][2]["node"] = 2
        result = self.verify(case, 0, "--target", "GlassButton", "--timeline")
        self.assertEqual([f["node"] for f in result["frames"]], [1, 2, 1])
        self.assertEqual([f["hits"][0]["mouseHitboxes"] for f in result["frames"]], [[2], [2], [2]])

    def test_recorded_panel_blocks_the_button_but_allows_wheel_events(self):
        folder = mac.ROOT / "evidence/macos/inspection/tree"
        saved = (folder / "scroll.json").read_text()
        hashes = {a["stage"]: a["sha256"] for a in json.loads(saved)["artifacts"]}
        for stage in ("initial", "covered-press", "exposed", "press"):
            image = (folder / (stage + ".png")).read_bytes()
            self.assertEqual(hashlib.sha256(image).hexdigest(), hashes[stage])
        self.assertEqual(hashes["rest"], hashes["covered-press"])
        self.assertEqual(hashes["rest"], hashes["covered-release"])
        self.assertNotEqual(hashes["press"], hashes["exposed"])
        self.assertEqual(hashes["final"], hashes["initial"])
        covered = self.query(saved, "--stage", "covered-press", "--at", "180,48")
        tree, point = covered["componentTree"], covered["point"]
        self.assertEqual(tree["probe"], dict(positionPt=[180, 48], mouseHitboxes=[3],
                                             scrollHitboxes=[3, 2, 1, 0]))
        self.assertEqual(tree["hitboxes"][3]["behavior"], "BlockMouseExceptScroll")
        for key in ("positionPt", "mouseHitboxes", "scrollHitboxes"):
            self.assertEqual(point[key], tree["probe"][key])
        self.assertEqual([(s["stage"], s["value"], s["changes"]) for s in point["samples"]], [
            ("wheel", 102, 0), ("covered-press", 102, 0), ("covered-release", 102, 0),
            ("exposed", 48, 0), ("final", 0, 1),
        ])
        exposed = self.query(saved, "--stage", "press", "--at", "180,102")["point"]
        self.assertEqual(exposed["mouseHitboxes"], [2, 1, 0])
        self.assertEqual(exposed["scrollHitboxes"], exposed["mouseHitboxes"])
        self.assertEqual([(s["stage"], s["changes"]) for s in exposed["samples"]],
                         [("press", 0), ("release", 1)])

    def test_only_located_wheel_events_are_queryable(self):
        case = self.receipt()
        event = dict(kind="wheel", args=-48)
        case["observations"]["checkpoints"][1]["input"] = event
        self.assertEqual(self.query(case, "--at", "180,48")["point"]["samples"], [])
        event["positionPt"] = [180, False]
        self.query(case, "--at", "180,48", error="invalid-report")
        event.update(positionPt=[180, 48], args="down")
        self.query(case, "--at", "180,48", error="invalid-report")

    def test_tree_is_local_to_each_frame_and_profile_is_compact(self):
        case = self.tree_case()
        first = case["observations"]["checkpoints"][0]["componentTree"]
        first["hitboxes"].clear()
        first["probe"].update(mouseHitboxes=[], scrollHitboxes=[])
        first["nodes"][1]["focused"] = False
        result = self.query(case, "--timeline", "--profile", "--at", "21,21")
        frames, steps = result["frames"], result["profile"]["steps"]
        self.assertIsNone(result["componentTree"])
        self.assertEqual(frames[0]["componentTree"], first)
        self.assertEqual([s["focusedNodes"] for s in steps], [[], [1], [1]])
        self.assertEqual([s["hitboxCount"] for s in steps], [0, 4, 4])
        self.assertEqual([s["nodeCount"] for s in steps], [2, 2, 2])
        self.assertEqual(frames[0]["point"]["mouseHitboxes"], [])
        self.assertEqual(frames[-1]["point"]["mouseHitboxes"], [3, 2])
        self.assertNotIn("frames", self.query(case, "--profile"))

    def test_invalid_hierarchy_rejected_even_when_querying_another_stage(self):
        for mutate in (
            lambda t: t["nodes"][0].update(parent=1),
            lambda t: t["nodes"][1].update(parent=1),
            lambda t: t["nodes"][1].update(parent=False),
            lambda t: t["nodes"][0].update(focused=True),
            lambda t: t["nodes"][0].update(focused=True, tracksFocus=True),
            lambda t: t["probe"].update(mouseHitboxes=[3]),
            lambda t: t["probe"].update(scrollHitboxes=[3, 2, True]),
            lambda t: t["hitboxes"][2].update(node=2),
            lambda t: t["hitboxes"][0].update(clipPt=[1, 2, 3, "4"]),
            lambda t: t["hitboxes"][0].update(behavior="unknown"),
        ):
            case = self.tree_case()
            mutate(case["observations"]["checkpoints"][0]["componentTree"])
            self.query(case, error="invalid-report")
        case = self.tree_case()
        del case["observations"]["checkpoints"][1]["componentTree"]
        self.query(case, error="invalid-report")

    def test_suite_resolves_one_case_and_preserves_failures(self):
        a, b = self.receipt(), self.receipt()
        b.update(scenario="touch-transfer", status="failed", failures=[dict(check="press.value")])
        frame = b["observations"]["checkpoints"][1]
        frame.update(input=dict(kind="contact", args=dict(phase="down", x=12, y=33)), actions=["begin"])
        suite = dict(a, phase="suite", status="failed", results=[a, b])
        self.query(suite, error="case-required")
        self.query(suite, "--scenario", "missing", error="case-not-found")
        result = self.query(suite, "native/context", "--scenario", "touch-transfer", "--at", "12,33")
        self.assertEqual(result["point"]["samples"][0]["actions"], ["begin"])
        self.assertEqual((result["reportStatus"], result["caseStatus"]), ("failed", "failed"))
        self.assertEqual(result["failures"], b["failures"])
        self.assertEqual(self.query(suite, "--scenario", a["scenario"])["caseStatus"], "passed")

    def test_rapid_toggle_burst_keeps_siblings_and_cumulative_requests(self):
        case = self.receipt()
        case.update(scene="native/soundings", scenario="mouse-rapid-reverse")
        _, queued, final = case["observations"]["checkpoints"]
        inputs = [dict(kind=kind, args=[x, 100]) for kind, x in (
            ("press", 171), ("release", 171), ("press", 189), ("drag", 171), ("release", 171))]
        queued.update(stage="queued", input=dict(kind="burst", args=inputs),
                      actions=[], changes=2, value=False, toggleRequests=[True, False])
        final.update(input=dict(kind="wait-ms", args=650), value=False, changes=2, toggleRequests=[True, False])
        sample, = self.query(case, "--at", "171,100")["point"]["samples"]
        self.assertEqual(sample["toggleRequests"], [True, False])
        self.assertEqual(sample["input"], queued["input"])
        self.assertEqual(sample["eventPaths"], [[0], [1], [3], [4]])
        self.assertEqual(sample["events"], [inputs[0], inputs[1], inputs[3], inputs[4]])
        frame = self.query(case, "--timeline", "--at", "189,100")["frames"][1]
        other, = frame["point"]["samples"]
        self.assertEqual(other["eventPaths"], [[2]])
        self.assertEqual(other["events"], [inputs[2]])
        self.assertEqual(other["toggleRequests"], sample["toggleRequests"])

    def test_burst_distinguishes_point_matches_from_keyboard_and_rejection(self):
        case = self.receipt()
        case.update(scene="native/check", scenario="mouse-rapid-reject")
        _, queued, final = case["observations"]["checkpoints"]
        click = [dict(kind=kind, args=[171, 100]) for kind in ("press", "release")]
        queued.update(stage="queued", input=dict(kind="burst", args=[dict(kind="reject-toggle"), *click]),
                      changes=1, value=False, toggleRequests=[True], actions=["handled"])
        final.update(input=dict(kind="wait-ms", args=650))
        sample, = self.query(case, "--at", "171,100")["point"]["samples"]
        self.assertEqual(sample["input"]["args"][0], {"kind": "reject-toggle"})
        self.assertEqual(sample["events"], click)
        self.assertEqual(sample["toggleRequests"], [True])
        self.assertFalse(sample["value"])
        queued["input"]["args"] = [dict(kind="reject-toggle"), dict(kind="space")]
        frame = self.query(case, "--timeline", "--at", "171,100")["frames"][1]
        self.assertEqual(frame["point"]["samples"], [])
        self.assertEqual(frame["observations"]["toggleRequests"], [True])
        queued["input"]["args"] = [dict(kind="space"), dict(kind="burst", args=click)]
        sample, = self.query(case, "--at", "171,100")["point"]["samples"]
        self.assertEqual(sample["eventPaths"], [[1, 0], [1, 1]])
        for children in ("invalid", [*click, "invalid"]):
            queued["input"]["args"] = children
            self.query(case, "--at", "171,100", error="invalid-report")

    def test_timeline_has_ordered_geometry_and_only_local_events(self):
        case = self.receipt()
        case.update(status="failed", failures=[dict(check="press.value")])
        case["observations"]["checkpoints"][1]["atMs"] = 12.5
        result = self.query(case, "--timeline", "--at", "15,20")
        self.assertEqual(result["atPt"], [15, 20])
        self.assertEqual(result["caseStatus"], "failed")
        self.assertEqual(result["failures"], case["failures"])
        self.assertIsNone(result["componentTree"])
        self.assertEqual([f["stage"] for f in result["frames"]], ["initial", "press", "final"])
        first, press, last = result["frames"]
        self.assertEqual(first["point"]["samples"], [])
        self.assertEqual(press["observations"]["atMs"], 12.5)
        self.assertEqual(press["point"]["areaIndices"], [0, 1])
        self.assertEqual(last["point"]["areaIndices"], [])
        single = self.query(case, "--stage", "press", "--at", "15,20")
        self.assertEqual(press["areas"], single["areas"])
        self.assertEqual(press["point"]["samples"] + last["point"]["samples"], single["point"]["samples"])
        self.assertEqual(last["point"]["samples"][0]["stage"], "final")
        self.assertTrue(all(f["point"] is None for f in self.query(case, "--timeline")["frames"]))
        case["observations"]["checkpoints"][1]["lenses"][0]["height"] = 0
        self.query(case, "--timeline", error="invalid-report")

    def test_secondary_window_and_saved_artifact(self):
        case = self.receipt()
        case.update(scene="native/library", scenario="settings-return")
        case["settings"].update(viewport=dict(width=680, height=400), capture="always")
        initial, opened, final = case["observations"]["checkpoints"]
        for frame in (initial, final):
            frame.update(viewport=dict(width=680, height=400), window="library")
        opened.update(stage="opened", input="cmd-,", window="settings", viewport=dict(width=440, height=218))
        case["artifacts"] = [dict(stage="final", width=1360, height=800, sha256="a" * 64,
                                  path="target/inspect/session-abc/1/replay/final.png")]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "receipt.json"
            path.write_text(json.dumps(case, indent=2))
            output = subprocess.check_output([*CLI, "query", "--report", path, "--stage", "opened", "--at", "15,20"])
            result = json.loads(output)
        self.assertEqual(result["viewportPt"], dict(width=440, height=218))
        self.assertEqual(result["point"]["samples"], [])
        self.assertIsNone(result["recordedArtifact"])
        self.assertEqual(self.query(case)["recordedArtifact"], case["artifacts"][0])
        timeline = self.query(case, "--timeline", "--at", "540,190")
        first, settings, last = timeline["frames"]
        self.assertEqual(first["point"]["pixel"], [1080, 380])
        self.assertIsNone(settings["point"])
        self.assertEqual(settings["observations"]["window"], "settings")
        self.assertEqual(settings["viewportPt"], result["viewportPt"])
        self.assertEqual(last["recordedArtifact"], case["artifacts"][0])
        profile = self.query(case, "--profile")["profile"]
        self.assertEqual([step["baseline"] for step in profile["steps"]], ["initial", "window", "window"])
        self.assertEqual([step["window"] for step in profile["steps"]], ["library", "settings", "library"])
        self.assertIsNone(profile["isolatedCenterTravelPt"])
        self.query(case, "--timeline", "--at", "680,190", error="invalid-point")
        self.query(case, "--stage", "opened", "--at", "540,190", error="invalid-point")
        case["artifacts"][0]["path"] = "../other.png"
        self.query(case, error="invalid-report")

    def test_timeline_checks_every_capture_without_opening_files(self):
        case = self.receipt()
        case["settings"]["capture"] = "frames"
        folder = "target/inspect/session-abc/1/cases/native/context/mouse-transfer/replay"
        case["artifacts"] = [
            dict(stage=s, width=720, height=400, sha256="d" * 64, path=f"{folder}/{s}.png")
            for s in ("initial", "press", "final")
        ]
        suite = dict(case, phase="suite", results=[case])
        result = self.query(suite, "native/context", "--scenario", "mouse-transfer", "--timeline")
        self.assertEqual([f["recordedArtifact"] for f in result["frames"]], case["artifacts"])
        case["artifacts"][1]["width"] = 721
        self.query(suite, "--timeline", error="invalid-report")
        self.query(suite, "--profile", error="invalid-report")

    def test_profile_compares_unordered_paint_bounds_with_duplicates(self):
        case = self.receipt()
        first, press, last = case["observations"]["checkpoints"]
        lens = dict(x=10, y=20, width=10, height=10, strength=.5, flags=1)
        fixed = dict(lens, x=100)
        first["lenses"] = [lens, lens, fixed]
        press["lenses"] = [fixed, lens, lens]
        last["lenses"] = [lens, fixed, dict(lens, x=11, y=24, width=14)]
        compact = self.query(case, "--profile")
        self.assertNotIn("frames", compact)
        profile = compact["profile"]
        initial, reordered, moved = profile["steps"]
        self.assertEqual(initial["lensCount"], 3)
        self.assertEqual(initial["boundsPt"], [[10, 20, 20, 30], [10, 20, 20, 30], [100, 20, 110, 30]])
        self.assertEqual(profile["costs"]["gpuDrawMs"], dict(samples=0, peakStage=None, peakMs=None))
        self.assertNotIn("removedBoundsPt", reordered)
        self.assertEqual(moved["removedBoundsPt"], [[10, 20, 20, 30]])
        self.assertEqual(moved["addedBoundsPt"], [[11, 24, 25, 34]])
        self.assertEqual(moved["centerDeltaPt"], [3, 4])
        self.assertEqual(moved["sizeDeltaPt"], [4, 0])
        self.assertEqual(profile["isolatedChanges"], 1)
        self.assertEqual(profile["isolatedCenterTravelPt"], 5)
        full = self.query(case, "--timeline", "--profile", "--at", "15,20")
        self.assertEqual(full.pop("profile"), profile)
        self.assertEqual(full, self.query(case, "--timeline", "--at", "15,20"))
        last["lenses"][1] = dict(fixed, x=110)
        ambiguous = self.query(case, "--profile")["profile"]
        self.assertEqual(len(ambiguous["steps"][-1]["addedBoundsPt"]), 2)
        self.assertNotIn("centerDeltaPt", ambiguous["steps"][-1])
        self.assertIsNone(ambiguous["isolatedCenterTravelPt"])

    def test_profile_resets_after_resize_and_keeps_renderer_costs_separate(self):
        case = self.receipt()
        case.update(scene="native/studio", scenario="resize-grip", status="failed",
                    failures=[dict(check="final.value")])
        first, compact, last = case["observations"]["checkpoints"]
        first.update(viewport=dict(width=980, height=640), gpuDrawMs=0, drawAndReadbackMs=4)
        compact.update(viewport=dict(width=830, height=590), stage="compact", gpuDrawMs=2,
                       drawAndReadbackMs=3, atMs=4500, input=dict(kind="wait-ms", args=4000))
        last.update(viewport=first["viewport"], gpuDrawMs=2)
        result = self.query(case, "--profile")
        self.assertEqual(result["caseStatus"], "failed")
        self.assertEqual(result["failures"], case["failures"])
        profile = result["profile"]
        self.assertEqual([s["baseline"] for s in profile["steps"]], ["initial", "viewport", "viewport"])
        self.assertEqual(profile["steps"][1]["viewportPt"], compact["viewport"])
        self.assertIsNone(profile["steps"][0]["gpuDrawMs"])
        self.assertIsNone(profile["steps"][-1]["drawAndReadbackMs"])
        self.assertEqual(profile["costs"]["gpuDrawMs"], dict(samples=2, peakStage="compact", peakMs=2))
        self.assertEqual(profile["costs"]["drawAndReadbackMs"], dict(samples=2, peakStage="initial", peakMs=4))
        for field, invalid in (("gpuDrawMs", -1), ("drawAndReadbackMs", False), ("gpuDrawMs", "1")):
            self.query(dict(case, observations=dict(checkpoints=[first, dict(compact, **{field: invalid}), last])),
                       "--profile", error="invalid-report")

    def test_watch_does_not_reuse_stale_output(self):
        case = self.receipt()
        start = json.dumps(case) + "\n"
        case.update(generation=2)
        self.assertEqual(self.query(start + json.dumps(case))["generation"], 2)
        self.query(start + json.dumps(dict(case, status="stale")), error="report-unavailable")
        self.query(start + '{"schema":', error="invalid-report")

    def test_invalid_query(self):
        case = self.receipt()
        for at in ("360,50", "0,200", "-1,5", "nan,4", "1,inf", "1,2,3", "none"):
            self.query(case, "--at=" + at, error="invalid-point")
        self.query(case, "--stage", "missing", error="stage-not-found")
        for bad in (dict(backend="web"), dict(schema=2), dict(checked=0), dict(artifacts=[{}])):
            self.query(dict(case, **bad), error="invalid-report")
        frame = case["observations"]["checkpoints"][1]
        frame["lenses"][0]["width"] = -4
        self.query(case, "--stage", "press", error="invalid-report")
        frame["stage"] = "initial"
        self.query(case, error="invalid-report")
        self.query("{}", error="invalid-report")
        for args in (["query"], ["query", "--report", "-", "--jobs", "1"], ["list", "--timeline"],
                     ["query", "--report", "-", "--target", "GlassSlider"], ["verify", "--report", "-"],
                     ["verify", "--report", "-", "--node", "0", "--timeline"],
                     ["verify", "--report", "-", "--hitbox", "0", "--timeline"],
                     ["verify", "--report", "-", "--hitbox", "0", "--node", "0"],
                     ["verify", "--report", "-", "--node", "1", "--edges", "--at", "15,20"],
                     ["list", "--profile"], ["query", "--report", "-", "--profile", "--at", "15,20"],
                     ["query", "--report", "-", "--profile", "--stage", "press"],
                     ["query", "--report", "-", "--timeline", "--stage", "press"],
                     ["query", "--report", "-", "--capture", "always"], ["list", "--stage", "final"]):
            result = subprocess.run([sys.executable, mac.__file__, *args], input=b"", capture_output=True)
            self.assertEqual(result.returncode, 2)
            self.assertFalse(result.stdout)


class Inspection(unittest.TestCase):
    def test_relocated_controls(self):
        folder = mac.ROOT / "evidence/verification/native-press"
        report = json.loads((folder / "replays.json").read_bytes())
        outcomes = {"native/check": True, "native/command": 1, "native/range": 2}
        expected = {(scene, scenario) for scene in outcomes for scenario in mac.CATALOG[scene]["scenarios"]
                    if scenario.endswith("-relocate")}
        self.assertEqual(len(expected), 9)
        self.assertEqual(len(report["cases"]), len(expected))
        self.assertEqual(sum(row["checked"] for row in report["cases"]), 843)
        for row in report["cases"]:
            scene, scenario = row["scene"], row["scenario"]
            with self.subTest(scene=scene, scenario=scenario):
                expected.remove((scene, scenario))
                before, after = row["before"], row["after"]
                self.assertEqual(before["status"], "failed")
                self.assertFalse(before["restingFace"])
                self.assertEqual(before["late-up"], {"changes": 1, "value": outcomes[scene]})
                self.assertEqual(after["status"], "passed")
                self.assertTrue(after["restingFace"])
                self.assertEqual(after["late-up"], {"changes": 0, "value": row["initial"]})
                self.assertEqual(after["final"], {"changes": 1, "value": outcomes[scene]})
                for probe in (before, after):
                    if "image" in probe:
                        image = probe["image"]
                        self.assertEqual(image["sha256"], hashlib.sha256((folder / image["file"]).read_bytes()).hexdigest())
        self.assertFalse(expected)

    def test_range_feedback(self):
        folder = mac.ROOT / "evidence/verification/range-feedback"
        report = json.loads((folder / "replays.json").read_bytes())
        cases = {(c["scene"], c["scenario"]): c for c in report["cases"]}
        self.assertEqual(len(cases), 18)
        self.assertEqual(sum(c["checked"] for c in cases.values()), 1564)
        self.assertEqual(sum(c["before"]["status"] == "failed" for c in cases.values()), 10)
        for (scene, scenario), case in cases.items():
            with self.subTest(scene=scene, scenario=scenario):
                self.assertIn(scenario, mac.CATALOG[scene]["scenarios"])
                before, after = case["before"], case["after"]
                self.assertEqual((after["status"], after["failed"]), ("passed", 0))
                if scenario.endswith("-relocate"):
                    self.assertIn("restored", before["liftedAt"])
                    self.assertEqual(after["liftedAt"], ["hold"])
                    if scene == "native/soundings":
                        self.assertEqual(before["late-up"], {"value": True, "changes": 1})
                        self.assertEqual(after["late-up"], {"value": False, "changes": 0})
                        self.assertEqual(after["final"], {"value": True, "changes": 1})
                    elif scenario == "touch-drag-relocate":
                        self.assertEqual(after["late-up"], {"value": 50, "changes": 2})
                    elif scenario == "mouse-drag-relocate":
                        self.assertEqual(after["late-up"], {"value": 75, "changes": 1})
                if scene == "native/timeline":
                    pairs = 2 if scenario.startswith("touch-drag-") else 1
                    self.assertEqual(after["final"]["edits"], [True, False] * pairs)
                    self.assertEqual(after["liftedAt"], ["hold"])
                if scenario == "touch-claim-transfer-burst":
                    self.assertFalse(before["late-up"]["pinFocused"])
                    self.assertTrue(after["late-up"]["pinFocused"])
                    self.assertTrue(after["final"]["pinned"])
                    self.assertEqual(after["final"]["changes"], 0)
                for row in (before, after):
                    if "image" in row:
                        image = row["image"]
                        digest = hashlib.sha256((folder / image["file"]).read_bytes()).hexdigest()
                        self.assertEqual(image["sha256"], digest)

    def test_focus_transfer(self):
        folder = mac.ROOT / "evidence/macos/inspection/focus-transfer"
        report = json.loads((folder / "replays.json").read_bytes())
        checks = failures = total = 0
        for scene, cases in report["cases"].items():
            self.assertTrue(set(cases).issubset(mac.CATALOG[scene]["scenarios"]))
            for name, case in cases.items():
                with self.subTest(scene=scene, scenario=name):
                    total += 1
                    failures += bool(case["failuresBefore"])
                    checks += case["checked"]
                    old, new = case["before"], case["after"]
                    if name.endswith("-burst") or scene == "native/check":
                        self.assertEqual(old["changes"], 1)
                    self.assertEqual(new["changes"], 0)
                    self.assertFalse(new.get("changedAtTransfer"))
                    if scene == "native/stepper":
                        self.assertEqual((new["value"], new["finalChanges"]), (5, 1))
                    else:
                        self.assertTrue(new["pinFocused"] and new["pinned"])
                        self.assertEqual(new["finalChanges"], 0)
                    if (scene, name) in (("native/check", "touch-transfer"),
                                         ("native/range", "touch-drag-transfer-burst")):
                        for version in ("before", "after"):
                            digest = hashlib.sha256((folder / f"{name}-{version}.png").read_bytes()).hexdigest()
                            self.assertEqual(case[version]["png"], digest)
        self.assertEqual((total, failures, checks), (24, 19, 2078))
        for version, passed in (("before", 5), ("after", 24)):
            run = report["runs"][version]
            self.assertEqual((run["passed"], run["checked"]), (passed, checks))

    def test_slider_focus(self):
        folder = mac.ROOT / "evidence/macos/inspection/slider-focus"
        report = json.loads((folder / "replays.json").read_bytes())
        self.assertTrue(set(report["checks"]).issubset(mac.CATALOG["native/strength"]["scenarios"]))
        self.assertEqual(set(report["cases"]), {n for n in report["checks"] if "transfer" in n})
        self.assertEqual((len(report["cases"]), len(report["checks"])), (9, 27))
        for version, passed in (("before", 18), ("after", 27)):
            run = report["runs"][version]
            self.assertEqual(run["passed"], passed)
            self.assertEqual(run["checked"], sum(report["checks"].values()))
        for name, case in report["cases"].items():
            with self.subTest(scenario=name):
                self.assertTrue(case["failuresBefore"])
                old, new = case["before"], case["after"]
                self.assertTrue(old["railPressed"] or old["value"] != 50)
                self.assertTrue(new["pinFocused"] and new["pinned"])
                self.assertFalse(new["railPressed"])
                changes = 2 if name.startswith(("touch-drag-", "touch-move-")) else 0
                self.assertEqual((new["value"], new["changes"]), (50, changes))
                self.assertEqual((new["finalValue"], new["finalChanges"]), (50, changes))
                self.assertEqual(new["rendered"], 75 if name == "touch-drag-transfer" else 50)
                if "lateUp" in new:
                    self.assertEqual(new["lateUp"], {"value": 50, "rendered": 50, "changes": changes})
                if name == "touch-move-transfer-burst":
                    self.assertEqual((old["rendered"], old["changes"]), (25, 3))
                if name in ("touch-claim-transfer-burst", "touch-transfer-burst"):
                    self.assertFalse(old["pinFocused"] or old["pinned"])
                if name in ("touch-move-transfer-burst", "touch-transfer-burst"):
                    for version in ("before", "after"):
                        digest = hashlib.sha256((folder / f"{name}-{version}.png").read_bytes()).hexdigest()
                        self.assertEqual(case[version]["png"], digest)

    def test_tab_focus(self):
        folder = mac.ROOT / "evidence/macos/inspection/tab-focus"
        report = json.loads((folder / "replays.json").read_bytes())
        cases, checks = report["cases"], report["checks"]
        self.assertTrue(set(checks).issubset(mac.CATALOG["native/views"]["scenarios"]))
        self.assertEqual((len(checks), len(cases)), (23, 8))
        self.assertEqual(sum(checks[name] for name in cases), 974)
        for version, passed in (("before", 16), ("after", 23)):
            run = report["runs"][version]
            self.assertEqual((run["passed"], run["checked"]), (passed, 2012))
            self.assertEqual(run["checked"], sum(checks.values()))
        for name, case in cases.items():
            with self.subTest(scenario=name):
                old, new = case["before"], case["after"]
                self.assertEqual(bool(case["failuresBefore"]), name != "mouse-arrow-burst")
                for frames in (old, new):
                    center, = frames["preview"]["centers"]
                    self.assertAlmostEqual(center, 297, delta=14)
                if "transfer" in name:
                    self.assertEqual(old["final"]["value"], 2)
                    self.assertFalse(old["final"]["pinFocused"])
                    self.assertTrue(new["final"]["pinFocused"] and new["final"]["pinned"])
                    self.assertTrue(all((f["value"], f["changes"]) == (0, 0) for f in new.values()))
                    if not name.endswith("-burst"):
                        self.assertEqual(len(old["rest"]["centers"]), 1)
                        self.assertEqual(new["rest"]["centers"], [])
                    if name.startswith("touch"):
                        stage = "final" if name.endswith("-burst") else "rest"
                        for version in ("before", "after"):
                            digest = hashlib.sha256((folder / f"{name}-{version}.png").read_bytes()).hexdigest()
                            self.assertEqual(case[version][stage]["png"], digest)
                else:
                    if name != "mouse-arrow-burst":
                        release = "late-up" if name.endswith("escape") else "cancelled"
                        self.assertEqual(old[release]["value"], 2)
                        self.assertEqual(new[release]["changes"], 0)
                    self.assertEqual((new["final"]["value"], new["final"]["changes"]), (1, 1))

    def test_context_interruptions(self):
        folder = mac.ROOT / "evidence/macos/inspection/context-interruptions"
        report = json.loads((folder / "replays.json").read_bytes())
        cases = report["cases"]
        self.assertTrue(set(cases).issubset(mac.CATALOG["native/context"]["scenarios"]))
        self.assertEqual(len(cases), 22)
        self.assertEqual(sum(c["checked"] for c in cases.values()), 1710)
        self.assertEqual(sum(len(c["after"]) for c in cases.values()), 168)
        for version, passed in (("before", 13), ("after", 22)):
            run = report["runs"][version]
            self.assertEqual((run["passed"], run["checked"]), (passed, 1710))
        stale_frames = {"mouse-transfer", "touch-transfer", "touch-drag-transfer-burst"}
        stale_commands = {"mouse-transfer-burst", "mouse-key-takeover", "mouse-key-before-paint",
                          "mouse-lost-row", "mouse-lost-outside", "mouse-gap-restart"}
        for name, case in cases.items():
            with self.subTest(scenario=name):
                old, new = case["before"], case["after"]
                self.assertEqual({k: f["input"] for k, f in old.items()},
                                 {k: f["input"] for k, f in new.items()})
                self.assertEqual(bool(case["failuresBefore"]), name in stale_frames | stale_commands)
                if name in stale_frames:
                    self.assertFalse(old["transfer"]["popupOpen"])
                    self.assertTrue(old["transfer"]["panelChanged"])
                if name in stale_commands:
                    stage = "transfer" if "transfer" in name else "late-up"
                    self.assertEqual(old[stage]["changes"], 1)
                    self.assertEqual(new[stage]["changes"], 0)
                self.assertEqual(new["opening"]["input"]["kind"], "right-click")
                self.assertTrue(new["row-press"]["panelChanged"])
                for frame in new.values():
                    if "panelChanged" in frame:
                        self.assertEqual(frame["panelChanged"], frame["popupOpen"])
                    self.assertEqual(frame["menuLenses"], int(frame["popupOpen"]))
                if "transfer" in name:
                    self.assertTrue(new["transfer"]["pinFocused"])
                    self.assertFalse(new["transfer"]["popupOpen"])
                    self.assertTrue(new["final"]["pinned"])
                if "choose" in new:
                    expected = 1 if "-key-" in name or name == "mouse-drag-select" else 2
                    self.assertEqual((new["choose"]["value"], new["choose"]["changes"]), (expected, 1))
                    self.assertTrue(new["choose"]["sourceFocused"])
                else:
                    self.assertEqual(new["final"]["changes"], 0)
        for name, stage in (("mouse-transfer", "transfer"), ("mouse-key-before-paint", "late-up"),
                            ("mouse-lost-outside", "late-up")):
            for version in ("before", "after"):
                path = folder / f"{name}-{stage}-{version}.png"
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                self.assertEqual(cases[name][version][stage]["png"], digest)

    def test_menu_reveal(self):
        folder = mac.ROOT / "evidence/macos/inspection/menu-reveal"
        report = json.loads((folder / "replays.json").read_bytes())
        cases = report["cases"]
        self.assertTrue(set(cases).issubset(mac.CATALOG["native/menu"]["scenarios"]))
        self.assertEqual(len(cases), 13)
        self.assertEqual(sum(c["checked"] for c in cases.values()), 776)
        for version, passed in (("before", 6), ("after", 13)):
            run = report["runs"][version]
            self.assertEqual((run["passed"], run["checked"]), (passed, 776))
        for name, case in cases.items():
            with self.subTest(scenario=name):
                old, new = case["before"], case["after"]
                self.assertEqual({k: f["input"] for k, f in old.items()},
                                 {k: f["input"] for k, f in new.items()})
                hidden = name in ("mouse-drag-hidden", "touch-reveal", "touch-reveal-hold",
                                  "touch-branch", "mouse-reveal", "mouse-reveal-hold", "mouse-branch")
                self.assertEqual(bool(case["failuresBefore"]), hidden)
                self.assertEqual((new["final"]["value"], new["final"]["changes"]), (2, 1))
                self.assertFalse(new["final"]["notesVisible"])
                if hidden:
                    for point in (old, new):
                        self.assertFalse(point["early-press"]["notesVisible"])
                    self.assertEqual(old["early-release"]["changes"], 1)
                    self.assertEqual(old["early-release"]["menuLenses"], 0)
                    self.assertEqual(new["early-release"]["changes"], 0)
                    self.assertEqual(new["early-release"]["menuLenses"], 2 if name.endswith("-branch") else 1)
                    self.assertTrue(new["revealed"]["notesVisible"])
                    self.assertEqual(new["row-press"]["changes"], 0)
                    self.assertEqual(new["row-release"]["changes"], 1)
        for name, stage in (("touch-reveal-hold", "early-press"), ("touch-reveal-hold", "revealed"),
                            ("touch-branch", "revealed"), ("mouse-reveal", "revealed")):
            for version in ("before", "after"):
                path = folder / f"{name}-{stage}-{version}.png"
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                self.assertEqual(cases[name][version][stage]["png"], digest)

    def test_menu_command_ownership(self):
        folder = mac.ROOT / "evidence/verification/menu-native"
        report = json.loads((folder / "replays.json").read_bytes())
        cases = report["cases"]
        self.assertTrue(set(cases).issubset(mac.CATALOG["native/menu"]["scenarios"]))
        self.assertEqual(len(cases), 34)
        self.assertEqual(sum(c["checked"] for c in cases.values()), 2428)
        self.assertEqual(sum(len(c["steps"]) for c in cases.values()), 319)
        for version, passed in (("before", 26), ("after", 34)):
            run = report["runs"][version]
            self.assertEqual((run["passed"], run["checked"], run["frames"]), (passed, 2428, 319))
        wrong = {"mouse-row-disabled": 2, "mouse-row-replace": 3, "mouse-row-restore": 2}
        failed = set(wrong) | {"mouse-row-reenable", "mouse-incidental-tap", "mouse-incidental-outside",
                               "touch-trigger-key", "touch-trigger-escape"}
        self.assertEqual({n for n, c in cases.items() if c["firstFailureBefore"]}, failed)
        for name, case in cases.items():
            with self.subTest(scenario=name):
                old = {s["stage"]: s.get("before", s["after"]) for s in case["steps"]}
                new = {s["stage"]: s["after"] for s in case["steps"]}
                self.assertEqual((new["final"]["value"], new["final"]["changes"], new["final"]["panels"]),
                                 (2, 1, 0))
                for stage in ("held", "replace", "restore", "late-up", "finger-up", "takeover", "drag"):
                    if stage in new:
                        self.assertEqual((new[stage]["changes"], new[stage]["panels"]), (0, 1))
                if name in wrong:
                    self.assertEqual((old["late-up"]["value"], old["late-up"]["changes"]), (wrong[name], 1))
                if name == "mouse-row-reenable":
                    self.assertEqual(old["replace"]["panels"], 0)
                if name.startswith("mouse-incidental-"):
                    self.assertEqual(old["finger-up"]["panels"], 0)
                    self.assertEqual(old["finger-up"]["changes"], int(name.endswith("-tap")))
                if "interrupted" in new:
                    self.assertFalse(new["interrupted"]["notesVisible"])
                    self.assertEqual(old["interrupted"]["notesVisible"], name in failed)
                    self.assertTrue(new["revealed"]["notesVisible"])
                if name.endswith("-reverse-branch"):
                    self.assertEqual([new[stage]["panels"] for stage in ("branch-open", "back", "again")],
                                     [2, 1, 2])
        for name, stage in (("mouse-row-replace", "late-up"), ("mouse-row-reenable", "replace"),
                            ("mouse-incidental-tap", "finger-up"), ("touch-trigger-escape", "interrupted")):
            step = next(s for s in cases[name]["steps"] if s["stage"] == stage)
            for version in ("before", "after"):
                image = folder / f"{name}-{stage}-{version}.png"
                self.assertEqual(hashlib.sha256(image.read_bytes()).hexdigest(), step[version]["sha256"])

    def check_menu_touch_highlight(self, hashes):
        for stage in ("mouse", "mouse-up"):
            self.assertEqual(hashes[stage], hashes["held"], stage)
        if "cancel" in hashes:
            self.assertNotEqual(hashes["cancel"], hashes["held"])
            self.assertEqual(hashes["retry-press"], hashes["held"])

    def test_menu_touch_owner(self):
        folder = mac.ROOT / "evidence/verification/menu-native/touch-owner"
        report = json.loads((folder / "replays.json").read_bytes())
        runs = report["runs"]
        self.assertEqual(runs["before"]["settings"], runs["after"]["settings"])
        for version, passed in (("before", 38), ("after", 42)):
            run = runs[version]
            self.assertEqual((run["passed"], run["scenarios"], run["checked"], run["frames"]),
                             (passed, 42, 3106, 409))
        cases = report["cases"]
        self.assertTrue(set(cases).issubset(mac.CATALOG["native/menu"]["scenarios"]))
        hashes = {path.stem: hashlib.sha256(path.read_bytes()).hexdigest() for path in folder.glob("*.png")}
        notes = dict(value=0, changes=0, panels=1, sha256=hashes["notes"])
        chosen = dict(value=2, changes=1, panels=0, sha256=hashes["closed"])
        for suffix, point, early in (("tap", [61, 70], 1), ("outside", [300, 60], 0),
                                     ("same", [61, 114], 2), ("cancel", [61, 70], 1)):
            with self.subTest(scenario=suffix):
                case = cases[f"touch-incidental-{suffix}"]
                old, new, inputs = case["before"], case["after"], case["inputs"]
                self.check_menu_touch_highlight({k: v["sha256"] for k, v in new.items()})
                self.assertEqual(inputs["held"]["args"], dict(id=2, phase="down", x=61, y=114))
                self.assertEqual(inputs["mouse"], dict(kind="press", args=point))
                self.assertEqual(inputs["mouse-up"], dict(kind="release", args=point))
                self.assertEqual(old["held"], notes)
                if early == 1:
                    self.assertEqual(old["mouse"]["sha256"], hashes["map"])
                self.assertEqual(old["mouse-up"], dict(chosen, value=early, changes=int(early != 0)))
                for stage in ("held", "mouse", "mouse-up"):
                    self.assertEqual(new[stage], notes)
                if suffix == "cancel":
                    self.assertEqual(inputs["cancel"]["args"], dict(id=2, phase="cancel", x=61, y=114))
                    self.assertEqual(new["cancel"], dict(notes, sha256=hashes["cancelled"]))
                    self.assertEqual(new["retry-press"], notes)
                    self.assertEqual(inputs["release"], dict(kind="release", args=[61, 114]))
                else:
                    self.assertEqual(inputs["release"]["args"], dict(id=2, phase="up", x=61, y=114))
                for stage in ("release", "final"):
                    self.assertEqual(new[stage], chosen)

    def test_nested_menu_ownership(self):
        folder = mac.ROOT / "evidence/verification/menu-native/ownership"
        report = json.loads((folder / "replays.json").read_bytes())
        runs = report["runs"]
        self.assertEqual(runs["before"]["settings"], runs["after"]["settings"])
        for version, passed in (("before", 34), ("after", 38)):
            run = runs[version]
            self.assertEqual((run["passed"], run["scenarios"], run["checked"], run["frames"]),
                             (passed, 38, 2816, 371))
        cases = report["cases"]
        self.assertTrue(set(cases).issubset(mac.CATALOG["native/menu"]["scenarios"]))
        for device in ("mouse", "touch"):
            for event, wrong in (("replace", 3), ("restore", 2)):
                name = f"{device}-{event}-branch"
                old, new = (cases[name][key] for key in ("before", "after"))
                stale = old["late-up"]
                self.assertEqual((stale["value"], stale["changes"], stale["panels"]), (wrong, 1, 0), name)
                self.assertEqual(list(new).index("restore") < list(new).index("late-up"), event == "restore")
                for stage in ("held", "replace", "restore", "late-up", "row-press"):
                    step = new[stage]
                    self.assertEqual((step["value"], step["changes"], step["panels"]), (0, 0, 2), name)
                for stage in ("row-release", "final"):
                    self.assertEqual(new[stage], dict(value=2, changes=1, panels=0), name)
        for version in ("before", "after"):
            for stage in ("replace", "late-up"):
                frame = folder / f"{stage}-{version}.png"
                self.assertEqual(hashlib.sha256(frame.read_bytes()).hexdigest(),
                                 cases["mouse-replace-branch"][version][stage]["sha256"])

    def test_split_focus(self):
        folder = mac.ROOT / "evidence/macos/inspection/split-focus"
        report = json.loads((folder / "replays.json").read_bytes())
        cases = report["cases"]
        self.assertTrue(set(cases).issubset(mac.CATALOG["native/split"]["scenarios"]))
        self.assertEqual(len(cases), 21)
        self.assertEqual(sum(c["checked"] for c in cases.values()), 1191)
        for version, passed in (("before", 8), ("after", 21)):
            run = report["runs"][version]
            self.assertEqual((run["passed"], run["checked"]), (passed, 1191))
        for name, case in cases.items():
            with self.subTest(scenario=name):
                start = 100 if "-vertical-" in name else 180
                old, new = case["before"], case["after"]
                mixed = name.startswith("mouse-hold-")
                jitter = name.startswith("touch-jitter")
                self.assertEqual(bool(case["failuresBefore"]), mixed or jitter or "transfer" in name)
                delta = 64 if mixed or name.endswith("-resize") else 8 if name == "touch-drag-key" else 0
                self.assertEqual((new["final"]["value"], new["final"]["changes"]),
                                 (start + delta, int(delta != 0)))
                for stage, frame in new.items():
                    expected = start + 48 if stage in ("cross", "intruder-up") else frame["value"]
                    self.assertEqual(frame["dividerPt"], expected)
                if "transfer" in name:
                    self.assertTrue(new["transfer"]["pinFocused"])
                    self.assertTrue(new["final"]["pinned"])
                    self.assertTrue(all(f["changes"] == 0 for f in new.values()))
                    self.assertTrue(old["transfer"]["dividerPt"] != start or not old["final"]["pinFocused"])
                if mixed:
                    self.assertEqual(old["final"]["changes"], 0)
                    self.assertEqual(new["intruder-up"]["actions"], ["tap"])
                if jitter:
                    self.assertEqual(old["final"]["value"], 182)
                    self.assertEqual(new["release"]["actions"], ["tap"])
                if name in ("touch-drag-transfer", "touch-drag-vertical-transfer-burst", "mouse-hold-tap"):
                    stage = "transfer" if name == "touch-drag-transfer" else "final"
                    for version in ("before", "after"):
                        digest = hashlib.sha256((folder / f"{name}-{version}.png").read_bytes()).hexdigest()
                        self.assertEqual(case[version][stage]["png"], digest)

    def test_stepper_relocation(self):
        folder = mac.ROOT / "evidence/verification/stepper-relocation"
        report = json.loads((folder / "results.json").read_bytes())
        expected = {"mouse-relocate": (6, 1), "mouse-down-relocate": (4, 1),
                    "touch-relocate": (5, 0), "touch-drag-relocate": (5, 0),
                    "touch-repeat-relocate": (6, 1)}
        scenarios = set(mac.CATALOG["native/stepper"]["scenarios"])
        self.assertEqual(set(expected), {s for s in scenarios if s.endswith("-relocate")})
        rows = [json.loads(line) for line in (folder / "frames.jsonl").read_text().splitlines()]
        hashes = {(s, stage): baseline for s, stage, baseline, *_ in rows}
        self.assertEqual({s for s, _ in hashes}, scenarios)
        self.assertEqual(len(hashes), len(rows))
        self.assertEqual(len(rows), 238)
        self.assertEqual((sum(r[4] for r in rows), sum(r[5] for r in rows)), (1508, 1103))
        for name, stage, baseline, optimized, before, after in rows:
            self.assertEqual(baseline, optimized, (name, stage))
            self.assertRegex(baseline, r"^[0-9a-f]{64}$")
            self.assertIn(before - after, (0, 1, 2))
        for version in ("old", "fixed", "new"):
            run = report[version]
            self.assertEqual((run["passed"], run["checked"]), (26 if version == "old" else 31, 2230))
            self.assertEqual(set(run["cases"]), set(expected))
            for scenario, (value, changes) in expected.items():
                case = run["cases"][scenario]
                stages = case["stages"]
                self.assertEqual(set(stages), {t for s, t in hashes if s == scenario})
                self.assertGreaterEqual(stages["cancelled"]["atMs"] - stages["restored"]["atMs"], 720)
                self.assertEqual(stages["relocated"]["restingFace"], version != "old")
                if version == "old":
                    self.assertIn("relocated.restingFace", case["failures"])
                    if scenario.startswith("mouse"):
                        self.assertEqual(stages["late-up"]["changes"], 4)
                        self.assertEqual(stages["late-up"]["value"], 9 if value == 6 else 1)
                else:
                    self.assertEqual(case["failures"], [])
                    for stage in ("relocated", "restored", "cancelled", "late-up"):
                        frame = stages[stage]
                        self.assertEqual((frame["value"], frame["changes"]), (value, changes))
                    final = stages["final"]
                    self.assertEqual((final["value"], final["changes"]), (value + 1, changes + 1))
                if version != "fixed" and scenario in ("mouse-down-relocate", "touch-drag-relocate"):
                    for stage in ("relocated", "late-up"):
                        frame = stages[stage]
                        digest = hashlib.sha256((folder / frame["image"]).read_bytes()).hexdigest()
                        self.assertEqual(digest, frame["sha256"])
                        if version == "new":
                            self.assertEqual(digest, hashes[scenario, stage])
        comparison = json.loads((folder / "swiftui.json").read_bytes())
        for theme in ("light", "dark"):
            pair = comparison[theme]
            self.assertEqual(pair["gpui"]["accessibility"], pair["swiftui"]["accessibility"])
            self.assertEqual(len(pair["faceMAE"]), 14)
            self.assertLess(max(pair["faceMAE"].values()), 3)

    def test_stepper_interruptions(self):
        folder = mac.ROOT / "evidence/macos/inspection/stepper"
        report = json.loads((folder / "replays.json").read_bytes())
        self.assertTrue(set(report["checks"]).issubset(mac.CATALOG["native/stepper"]["scenarios"]))
        self.assertEqual(len(report["checks"]), 24)
        self.assertEqual(set(report["regressions"]), {
            "touch-escape", "touch-drag-stray-up", "mouse-owner", "mouse-away",
            "mouse-takeover", "restart-outside", "touch-blur", "touch-drag-blur",
            "touch-repeat-blur", "mouse-blur",
        })
        for version, passed in (("before", 14), ("after", 24)):
            run = report["runs"][version]
            self.assertEqual(run["passed"], passed)
            self.assertEqual(run["checked"], sum(report["checks"].values()))
            for case, sample in report["regressions"].items():
                point = sample[version]
                if case == "touch-escape":
                    self.assertEqual((point["value"], point["changes"]),
                                     (6, 1) if version == "before" else (5, 0))
                elif case == "touch-drag-stray-up":
                    self.assertEqual((point["value"], point["changes"]),
                                     (5, 0) if version == "before" else (4, 1))
                elif case.endswith("-blur"):
                    self.assertEqual(sample["stage"], "transfer")
                    self.assertEqual(point["upper"] or point["lower"], version == "before")
                else:
                    # The old press should be gone only after a replacement down.
                    highlighted = "before" if case == "restart-outside" else "after"
                    self.assertEqual(point["lower"], version == highlighted)
                if case in ("touch-escape", "mouse-owner", "touch-repeat-blur"):
                    digest = hashlib.sha256((folder / f"{case}-{version}.png").read_bytes()).hexdigest()
                    self.assertEqual(digest, point["png"])
        self.assertEqual(set(report["repeats"]), {n for n in report["checks"] if n.startswith("touch-repeat-")})
        for scenario, frames in report["repeats"].items():
            self.check_stepper_repeat(scenario, frames)

    def check_stepper_repeat(self, scenario, frames):
        stages = {f["stage"]: f for f in frames}
        repeat = stages["repeat"]
        self.assertEqual((repeat["value"], repeat["changes"]), (6, 1))
        self.assertEqual(repeat["input"]["kind"], "run-loop-ms")
        self.assertGreaterEqual(repeat["atMs"] - stages["press"]["atMs"], 500)
        cancel = scenario == "touch-repeat-cancel"
        lift = stages["cancel" if cancel else "late-up"]
        self.assertEqual(lift["actions"], ["hold-cancelled" if cancel else "hold-ended"])
        guard = stages["final" if cancel else "cancelled"]
        interrupted = frames[frames.index(guard) - 1]
        self.assertEqual(guard["input"]["kind"], "run-loop-ms")
        self.assertGreaterEqual(guard["atMs"] - interrupted["atMs"], 502)
        for f in (lift, guard):
            self.assertEqual((f["value"], f["changes"]), (5, 2) if scenario.endswith("-key") else (6, 1))
        if scenario.endswith("-blur"):
            self.assertEqual((stages["final"]["value"], stages["final"]["changes"]), (1, 2))

    def test_control_interruptions(self):
        folder = mac.ROOT / "evidence/macos/inspection/control-interruptions"
        report = json.loads((folder / "replays.json").read_bytes())
        checks = report["checks"]
        self.assertEqual(sum(map(len, checks.values())), 29)
        for name, cases in checks.items():
            self.assertTrue(set(cases).issubset(mac.CATALOG[name]["scenarios"]))
        for version, expected in (("before", 22), ("after", 29)):
            run = report["runs"][version]
            self.assertEqual(run["passed"], expected)
            self.assertEqual(run["checked"], sum(sum(c.values()) for c in checks.values()))
        regressions = {(case["scene"], case["scenario"]): case for case in report["regressions"]}
        self.assertEqual(set(regressions), {
            ("native/range", "touch-escape"), ("native/range", "touch-key"),
            ("native/check", "touch-escape"), ("native/check", "touch-deactivate"),
            ("native/soundings", "touch-escape"), ("native/strength", "touch-escape"),
            ("native/command", "mouse-key-burst"),
        })
        for (scene, scenario), case in regressions.items():
            with self.subTest(scene=scene, scenario=scenario):
                count = int(scenario == "mouse-key-burst")
                self.assertEqual(case["checkpoint"], "burst" if count else "late-up")
                self.assertEqual((case["before"]["changes"], case["after"]["changes"]),
                                 (count + 1, count))
        picker = regressions["native/range", "touch-key"]
        for version, target in (("before", 2), ("after", 1)):
            self.assertEqual(picker[version]["finalValue"], target)
            digest = hashlib.sha256((folder / (version + ".png")).read_bytes()).hexdigest()
            self.assertEqual(digest, picker[version]["finalPng"])

    def test_picker_space_interrupts_a_held_preview(self):
        folder = mac.ROOT / "evidence/verification/picker-mac/keyboard"
        report = json.loads((folder / "replays.json").read_bytes())
        self.assertEqual(report["scene"], "native/range")
        cases = {case["scenario"]: case for case in report["cases"]}
        self.assertEqual(set(cases), {"mouse-space-burst", "touch-drag-space"})
        self.assertTrue(set(cases).issubset(mac.CATALOG["native/range"]["scenarios"]))
        for name, case in cases.items():
            with self.subTest(scenario=name):
                before, after = case["before"], case["after"]
                self.assertEqual((before["status"], after["status"]), ("failed", "passed"))
                self.assertEqual((before["lateUp"]["value"], before["lateUp"]["changes"]), (2, 1))
                self.assertEqual(after["lateUp"], {"value": 0, "changes": 0, "changedRegions": []})
                self.assertEqual(after["final"], {"value": 1, "changes": 1,
                                                   "changedRegions": ["near", "middle"]})
        for version in ("before", "after"):
            frame = cases["touch-drag-space"][version]
            self.assertEqual(frame["keyFarChanged"], version == "before")
            digest = hashlib.sha256((folder / (version + ".png")).read_bytes()).hexdigest()
            self.assertEqual(frame["keyPng"], digest)

    def test_flat_tab_lens_alignment(self):
        folder = mac.ROOT / "evidence/verification/tab-edges"
        report = json.loads((folder / "alignment.json").read_bytes())
        before, after = report["before"], report["after"]
        self.assertEqual((before["passed"], after["passed"]), (12, 18))
        self.assertEqual((len(before["failed"]), after["failed"]), (6, []))
        for run in [before, after]:
            self.assertEqual((run["checked"], run["frames"], run["painted"]), (1099, 136, 78))
            self.assertEqual(hashlib.sha256((folder / run["image"]).read_bytes()).hexdigest(), run["sha256"])
        self.assertGreater(before["centerErrorMaxPt"], 4)
        self.assertLess(after["centerErrorMaxPt"], 0.01)
        self.assertGreater(after["minTopPt"], 15)
        self.assertAlmostEqual(before["preview"]["height"], after["preview"]["height"], delta=0.1)
        # A real clipping parent still takes precedence over centering.
        self.assertEqual(report["parent"]["preview"]["y"], 20)
        self.assertEqual(report["parent"]["failed"], ["hold.selectionCenter", "preview.selectionCenter"])
        self.assertEqual(report["unmasked"]["failed"], [])
        for run in (after, report["unmasked"]):
            preview = run["preview"]
            self.assertAlmostEqual(preview["y"] + preview["height"] / 2, report["centerPt"], delta=0.01)

    def test_tab_edges_and_rapid_clicks(self):
        folder = mac.ROOT / "evidence/verification/tab-edges"
        report = json.loads((folder / "replays.json").read_bytes())
        self.assertEqual(set(report["scenes"]), {"native/tabs", "native/views"})
        self.assertEqual(sum(scene["beforeChecked"] for scene in report["scenes"].values()), 3791)
        self.assertEqual(sum(scene["checked"] for scene in report["scenes"].values()), 3793)
        for name, scene in report["scenes"].items():
            self.assertEqual(scene["after"] - scene["before"], 6)
            expected = {s for s in mac.CATALOG[name]["scenarios"] if "-rim-" in s or "-queued-" in s}
            self.assertEqual(set(scene["cases"]), expected)
            for scenario, case in scene["cases"].items():
                with self.subTest(scene=name, scenario=scenario):
                    before, after = case["before"], case["after"]
                    self.assertEqual(before["status"], "failed" if "-rim-" in scenario else "passed")
                    self.assertEqual(after["status"], "passed")
                    self.assertEqual(after["centers"]["final"], [])
                    states = dict(zip(case["stages"], after["values"], strict=True))
                    if "-queued-" in scenario:
                        self.assertEqual(before["values"], after["values"])
                        self.assertEqual(states["queued"], [0, 2] if scenario.endswith("-return") else [1, 1])
                        self.assertEqual(states["final"], [2, 2] if "regrip" in states else states["queued"])
                    else:
                        release = case["stages"].index("release")
                        self.assertTrue(all(v == [0, 0] for v in after["values"][:release]))
                        commit = scenario.endswith(("-cross", "-release", "-owner"))
                        self.assertEqual(states["final"], [2, 1] if commit else [0, 0])
                        if scenario == "mouse-rim-owner":
                            self.assertEqual(before["actions"]["intruder-up"], ["tap"])
                            self.assertEqual(before["values"][-1], [1, 1])
                            self.assertEqual(after["actions"]["intruder-up"], ["drag-ended"])
                        else:
                            self.assertEqual(after["actions"]["cross"], ["drag-moved"])
                            phase = "drag-cancelled" if scenario.endswith("-cancel") else "drag-ended"
                            self.assertEqual(after["actions"]["release"], [phase])
                            if scenario.endswith("-replace"):
                                self.assertEqual(after["centers"]["restore"], [])
                    for stage, centers in after["centers"].items():
                        if stage in ("hold", "preview", "return", "regrip"):
                            near, far = (109, 251) if name == "native/tabs" else (63, 297)
                            center, = centers
                            self.assertAlmostEqual(center, near if stage in ("hold", "return") else far, delta=14)
                    if name == "native/views":
                        self.assertEqual("final" in after["focus"], not scenario.endswith(("-cancel", "-replace")))
                    for run in (before, after):
                        if "image" in run:
                            image = run["image"]
                            self.assertEqual(hashlib.sha256((folder / image["file"]).read_bytes()).hexdigest(),
                                             image["sha256"])

    def test_queued_toggles(self):
        folder = mac.ROOT / "evidence/verification/queued-toggles"
        report = json.loads((folder / "replays.json").read_bytes())
        cases = report["cases"]
        pairs = [(s, n) for s in ("native/soundings", "native/check", "native/toggle")
                 for n in mac.CATALOG[s]["scenarios"] if "-rapid-" in n]
        self.assertEqual([(c["scene"], c["scenario"]) for c in cases], pairs)
        self.assertEqual(sum(len(c["steps"]) for c in cases), 165)
        for control, old, new, checks in (("soundings", 47, 55, 3110), ("check", 26, 31, 1848),
                                         ("toggle", 9, 16, 470)):
            for version, passed in (("before", old), ("after", new)):
                run = report[version][control]
                self.assertEqual((run["passed"], run["scenarios"], run["checks"]), (passed, new, checks))
        for c in cases:
            name = c["scenario"]
            switch = c["scene"] == "native/soundings"
            control = c["scene"].split("/")[1]
            with self.subTest(control=control, scenario=name):
                before, after = c["before"], c["after"]
                failed = name in {"mouse-rapid-double", "mouse-rapid-triple", "mouse-rapid-next",
                                  "touch-rapid-click", "mouse-rapid-tap",
                                  "mouse-rapid-padding", "touch-rapid-padding-click"} or (
                    switch and name in {"mouse-rapid-stay", "mouse-rapid-reverse", "mouse-rapid-far-click"})
                self.assertEqual(before["status"], "failed" if failed else "passed")
                self.assertEqual(any(f["check"] == "final.toggleRequests" for f in before["failures"]), failed)
                self.assertEqual((after["status"], after["failures"]), ("passed", []))
                self.assertEqual(c["steps"]["queued"]["kind"], "burst")
                expected = [True, False]
                if name.endswith("-triple"):
                    expected.append(True)
                elif name.endswith("-reject"):
                    expected = [True, True]
                elif name.endswith(("-away", "-stay")) or (not switch and name.endswith("-far-click")):
                    expected = [True]
                for run in (before, after):
                    self.assertEqual(list(c["steps"]), list(run["observed"]))
                    for stage, digest in run.get("pictures", {}).items():
                        version = "before" if run is before else "after"
                        path = folder / f"{control}-{name}-{version}-{stage}.png"
                        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)
                observed = after["observed"]
                self.assertEqual(observed["final"]["requests"], expected)
                for stage, state in observed.items():
                    requests = expected
                    if stage in ("initial", "focus"):
                        requests = []
                    elif stage == "queued" and name.endswith(("-next", "-far-click", "-reject")):
                        requests = [True]
                    elif stage == "retry" and name == "mouse-rapid-reject":
                        requests = [True]
                    value = requests[-1] if requests else False
                    if name.endswith("-reject") and len(requests) == 1:
                        value = False
                    self.assertEqual((state["value"], state["changes"], state["requests"]),
                                     (value, len(requests), requests), stage)
                if not failed:
                    self.assertEqual(before["observed"], observed)

    def test_picker_follow_up_before_paint(self):
        folder = mac.ROOT / "evidence/verification/picker-queued"
        report = json.loads((folder / "rapid.json").read_bytes())
        cases = {case["scenario"]: case for case in report["cases"]}
        self.assertEqual(set(cases), {name for name in mac.CATALOG["native/range"]["scenarios"]
                                      if "-queued-" in name})
        self.assertEqual(report["preservedFrames"], 390)
        for phase, passed in [("before", 59), ("ordered", 64), ("optimized", 64)]:
            row = report[phase]
            self.assertEqual((row["passed"], row["scenarios"], row["frames"], row["checked"]),
                             (passed, 64, 445, 4314))
        failed = {"mouse-queued-" + suffix for suffix in ["repeat", "return", "next", "drag", "cancel"]}
        for name, case in cases.items():
            with self.subTest(scenario=name):
                before, after = case["before"], case["after"]
                self.assertEqual(before["status"], "failed" if name in failed else "passed")
                self.assertEqual((after["status"], after["failures"]), ("passed", []))
                self.assertEqual(bool(before["failures"]), name in failed)
                self.assertEqual(case["steps"]["queued"]["kind"], "burst")
                expected = [2, 2]
                if name.endswith("-return"):
                    expected = [0, 2]
                elif name.endswith(("-repeat", "-cancel", "-replace")):
                    expected = [1, 1]
                elif name.endswith("-redirect"):
                    expected = [2, 1]
                elif name.endswith("-reject"):
                    expected = [1, 2]
                queued = expected if name.endswith(("-return", "-redirect")) else [1, 1]
                if name.endswith("-reject"):
                    queued = [0, 1]
                self.assertEqual(len(after["observed"]), len(case["steps"]))
                self.assertEqual(after["observed"][list(case["steps"]).index("queued")], queued)
                self.assertEqual(after["observed"][-1], expected)
                if name in failed:
                    earlier = [1, 2] if name.endswith("-repeat") else [1, 1]
                    self.assertEqual(before["observed"][-1], earlier)
                else:
                    self.assertEqual(before["observed"], after["observed"])
                if name in failed and name.endswith(("-next", "-drag", "-cancel")):
                    self.assertFalse(before["farOnFirstPaint"])
                    self.assertTrue(after["farOnFirstPaint"])
                for version in ("before", "after"):
                    for stage, digest in case[version].get("pictures", {}).items():
                        path = folder / f"{name}-{version}-{stage}.png"
                        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)

    def test_picker_choice_replacement(self):
        folder = mac.ROOT / "evidence/verification/picker-native"
        report = json.loads((folder / "choice.json").read_bytes())
        cases = {case["scenario"]: case for case in report["cases"]}
        self.assertEqual(set(cases), {name for name in mac.CATALOG["native/range"]["scenarios"]
                                      if "-choice-" in name})
        for name, case in cases.items():
            with self.subTest(scenario=name):
                other = name.endswith("-other")
                key = name.startswith("key-")
                late = case["stages"].index("late-up")
                goal = 1 if key else 2
                self.assertEqual(case["before"]["status"], "passed" if other else "failed")
                self.assertEqual(case["after"]["status"], "passed")
                for version in ("before", "after"):
                    replay = case[version]
                    commit = late if other or version == "before" else case["stages"].index("release")
                    expected = [int(i >= commit) for i in range(len(case["stages"]))]
                    if key and not other and version == "before":
                        # After the stale key selected Mid the retry advanced again to Far.
                        expected[-2:] = [2, 2]
                    self.assertEqual(replay["changes"], expected)
                    self.assertEqual(replay["values"], [v * goal for v in expected])
                    self.assertIn("label", replay["changedRegions"])
                    self.assertEqual("far" in replay["changedRegions"], not key and (other or version == "before"))
                    for stage, digest in replay.get("pictures", {}).items():
                        path = folder / f"{name}-{stage}-{version}.png"
                        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)

    def test_picker_catch_during_return(self):
        folder = mac.ROOT / "evidence/verification/picker-native"
        report = json.loads((folder / "catch.json").read_bytes())
        cases = {case["scenario"]: case for case in report["cases"]}
        self.assertEqual(set(cases), {name for name in mac.CATALOG["native/range"]["scenarios"]
                                      if "-shared-catch-" in name})
        self.assertEqual(report["preservedFrames"], 445)
        self.assertFalse(report["settings"]["reducedMotion"])
        self.assertEqual((report["before"]["passed"], report["after"]["passed"]), (64, 72))
        for name, case in cases.items():
            with self.subTest(scenario=name):
                self.assertEqual(case["stages"], ["initial", "press", "outward", "lift", "returning",
                                                  "catch", "resume", "reverse", "edge", "release", "final"])
                sign = -1 if name.endswith("-left") else 1
                self.assertEqual(case["values"], [1] * 9 + [1 + sign] * 2)
                self.assertEqual(case["changes"], [0] * 9 + [1] * 2)
                self.assertEqual(case["inputs"][4], {"kind": "wait-ms", "args": 45})
                grip = 50 if "-outer-" in name else 25
                for event, dx in zip(case["inputs"][5:8], (grip, grip+15, grip), strict=True):
                    touch = name.startswith("touch-")
                    self.assertEqual(event["kind"] == "contact", touch)
                    x = event["args"]["x"] if touch else event["args"][0]
                    self.assertEqual(x, 180 + sign * dx)
                before, after = case["before"], case["after"]
                self.assertEqual((before["status"], after["status"]), ("failed", "passed"))
                self.assertIn("resume.capsuleCenterPt", before["failures"])
                self.assertEqual(after["failures"], [])
                self.assertGreater(abs(before["centers"][6] - before["centers"][4] - 15 * sign), 20)
                centers = after["centers"]
                self.assertEqual(centers[2:4], [180 + 38 * sign] * 2)
                self.assertTrue(10 < (centers[4] - 180) * sign < 38)
                self.assertEqual(centers[5:8], [centers[4], centers[4] + 15 * sign, centers[4]])
                self.assertEqual(centers[-1], 180 + 85 * sign)
                for version in ("before", "after"):
                    for stage, digest in case[version].get("pictures", {}).items():
                        path = folder / f"{name}-{stage}-{version}.png"
                        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)

    def test_picker_shared_capsule_reversal(self):
        folder = mac.ROOT / "evidence/verification/picker-native"
        report = json.loads((folder / "shared.json").read_bytes())
        cases = {case["scenario"]: case for case in report["cases"]}
        self.assertEqual(set(cases), {name for name in mac.CATALOG["native/range"]["scenarios"]
                                      if "-shared-" in name and "-catch-" not in name})
        for name, case in cases.items():
            with self.subTest(scenario=name):
                before, after = case["before"], case["after"]
                self.assertEqual((before["status"], after["status"]), ("failed", "passed"))
                self.assertEqual(before["firstFailure"]["check"], "pickup.capsuleCenterPt")
                self.assertIsNone(after["firstFailure"])
                self.assertEqual(case["stages"][:4], ["initial", "press", "across", "pickup"])
                self.assertEqual(case["stages"][-2:], ["release", "final"])
                xs = [i["args"]["x"] if i["kind"] == "contact" else i["args"][0]
                      for i in case["inputs"][1:-1]]
                self.assertEqual(xs[0], xs[2])
                self.assertEqual(abs(xs[0] - xs[1]), 85)
                goal = 2 if name.endswith("-left") else 0
                held = len(xs) - 1
                self.assertEqual(after["changes"], [0] * (held + 1) + [1, 1])
                self.assertEqual(after["values"], [1] * (held + 1) + [goal, goal])
                self.assertEqual(before["values"], after["values"])
                self.assertEqual(before["changes"], after["changes"])
                # The stationary press keeps Regular. Each subsequent drag
                # sample must offset the capsule by the original 8 pt grip.
                centers = [180, 180] + [x - 8 for x in xs[1:]] + [xs[-1] - 8]
                self.assertEqual(after["centers"], centers)
                self.assertEqual(abs(before["centers"][3] - centers[3]), 85)
                for version in ("before", "after"):
                    for stage, digest in case[version].get("pictures", {}).items():
                        path = folder / f"{name}-{stage}-{version}.png"
                        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)

    def test_control_ownership(self):
        folder = mac.ROOT / "evidence/macos/inspection/control-ownership"
        report = json.loads((folder / "replays.json").read_bytes())
        outcomes = {"native/check": True, "native/command": 1, "native/range": 2,
                    "native/soundings": True, "native/strength": 75}
        self.assertEqual(set(report["cases"]), set(outcomes))
        for scene, cases in report["cases"].items():
            self.assertEqual(set(cases), {"mouse-owner", "mouse-away", "mouse-takeover"})
            self.assertTrue(set(cases).issubset(mac.CATALOG[scene]["scenarios"]))
            for name, case in cases.items():
                with self.subTest(scene=scene, scenario=name):
                    before, after = case["before"], case["after"]
                    self.assertEqual((before["status"], after["status"]), ("failed", "passed"))
                    early = (scene == "native/check" and name != "mouse-away"
                             or scene == "native/command" and name == "mouse-owner")
                    self.assertEqual(before["intruder-up"]["changes"], int(early))
                    self.assertEqual(before["final"]["changes"], int(early))
                    self.assertEqual(after["intruder-up"]["changes"], 0)
                    self.assertEqual(after["final"], {"value": outcomes[scene], "changes": 1})
        case = report["cases"]["native/command"]["mouse-owner"]
        for version in ("before", "after"):
            digest = hashlib.sha256((folder / (version + ".png")).read_bytes()).hexdigest()
            self.assertEqual(digest, case[version]["maintainPng"])

    def test_tab_ownership(self):
        folder = mac.ROOT / "evidence/macos/inspection/tab-ownership"
        report = json.loads((folder / "replays.json").read_bytes())
        stages = {"restart-outside": "lost", "touch-owner": "intruder-up", "mouse-owner": "intruder-up",
                  "touch-covered": "covered-up", "mouse-covered": "covered-up"}
        self.assertEqual(set(report["cases"]), {"native/tabs", "native/views"})
        for scene, cases in report["cases"].items():
            self.assertEqual(set(cases), set(stages))
            self.assertTrue(set(cases).issubset(mac.CATALOG[scene]["scenarios"]))
            for name, case in cases.items():
                with self.subTest(scene=scene, scenario=name):
                    stage = stages[name]
                    before, after = case["before"], case["after"]
                    prior = 1 if name.endswith("-owner") else 0 if name == "mouse-covered" else 2
                    self.assertEqual((before[stage]["value"], before[stage]["changes"]), (prior, int(prior > 0)))
                    self.assertEqual((after[stage]["value"], after[stage]["changes"]), (0, 0))
                    self.assertEqual(after["final"], {"value": 2, "changes": 1})
                    self.assertEqual(after["status"], "passed")
                    if name.endswith("-covered"):
                        self.assertTrue(before[stage]["covered"] and after[stage]["covered"])
        views = report["cases"]["native/views"]
        for version in ("before", "after"):
            digest = hashlib.sha256((folder / (version + ".png")).read_bytes()).hexdigest()
            self.assertEqual(digest, views["touch-owner"][version]["finalPng"])
        self.assertEqual(hashlib.sha256((folder / "covered.png").read_bytes()).hexdigest(),
                         views["touch-covered"]["after"]["coveredPng"])

    def check_command_slide(self, scenario, settings, frames, *, archived=False):
        stages = {f["stage"]: f for f in frames}
        held = ["hold", "slide", "travel"]
        end = ["release"]
        held_exit = scenario.startswith("touch-slide-hold-")
        first = {"touch-slide-left": 70, "touch-slide-right": 290}.get(scenario, 262 if held_exit else 198)
        self.assertEqual(stages["hold"]["input"], {"kind": "wait-ms", "args": 540 if held_exit else 200})
        samples = [(1, "down", 180, ["begin"]), (1, "move", first, ["drag-started", "drag-moved"])]
        if scenario.endswith("-return"):
            if not held_exit:
                held.extend(["outside", "away"])
                samples.append((1, "move", 302, ["drag-moved"]))
            held.extend(["back", "return"])
            samples.append((1, "move", 162, ["drag-moved"]))
        if scenario == "touch-slide-interrupt":
            samples.extend([(2, "down", 208, ["drag-cancelled"]), (1, "up", 198, []), (2, "up", 208, [])])
            end = ["interrupt", "first-up", "second-up"]
        elif scenario == "touch-slide-cancel":
            samples.extend([(1, "cancel", 198, ["drag-cancelled"]), (1, "up", 198, [])])
            end = ["cancel", "late-up"]
        else:
            x = 162 if scenario.endswith("-return") else 302 if scenario == "touch-slide-exit" else first
            # Archived traces contain a separate move for the final displacement.
            lift = ["drag-moved", "drag-ended"] if archived and x == 302 else ["drag-ended"]
            samples.append((1, "up", x, lift))
        self.assertEqual([f["stage"] for f in frames], ["initial", "press", *held, *end, "rebound", "final"])
        self.assertEqual([(f["input"]["args"], f["actions"]) for f in frames if f["input"]["kind"] == "contact"],
                         [(dict(id=finger, phase=phase, x=x, y=82), actions) for finger, phase, x, actions in samples])
        commits = scenario in ("touch-slide", "touch-slide-return", "touch-slide-hold-return")
        for f in frames:
            count = int(commits and f["stage"] in ("release", "rebound", "final"))
            self.assertEqual((f["value"], f["changes"]), (count, count))
            if f["stage"] != "initial":
                self.assertEqual(f["regions"]["counter"]["changed"], bool(count))
        for stage in held:
            self.assertTrue(stages[stage]["regions"]["face"]["changed"])
        self.assertFalse(stages["final"]["regions"]["face"]["changed"])
        self.assertEqual(stages["rebound"]["input"], {"kind": "wait-ms", "args": 210})
        if not settings["reducedTransparency"]:
            for stage in held:
                self.assertAlmostEqual(stages[stage]["growthPt"], 0 if settings["reducedMotion"] else 16, delta=1)
            # A real lift outside suppresses the callback but still springs
            # below rest. An interruption retires at rest on the first pass.
            rebound = stages["rebound"]
            compress = "release" in stages and not settings["reducedMotion"]
            self.assertEqual(rebound["regions"]["face"]["changed"], compress)
            if compress:
                self.assertLess(rebound["growthPt"], -.5)
            else:
                self.assertAlmostEqual(rebound["growthPt"], 0, delta=.5)

    def test_command_slides(self):
        # Exercise the same guards without requiring a running Metal session.
        folder = mac.ROOT / "evidence/macos/inspection/command"
        report = json.loads((folder / "replays.json").read_bytes())
        cases = report["cases"]
        self.assertEqual(report["after"]["passed"], len(cases))
        self.assertEqual(report["after"]["frames"], sum(map(len, cases.values())))
        self.assertEqual(report["after"]["checked"], sum(f["checked"] for steps in cases.values() for f in steps))
        slides = {"touch-slide", "touch-slide-return", "touch-slide-exit", "touch-slide-cancel", "touch-slide-interrupt"}
        self.assertEqual(set(report["before"]["failures"]), slides)
        self.assertTrue(slides.issubset(mac.CATALOG["native/command"]["scenarios"]))
        for name in slides:
            with self.subTest(scenario=name):
                self.assertEqual(report["before"]["failures"][name]["slideActions"], ["drag-started", "scroll-started"])
                frames = cases[name]
                self.check_command_slide(name, report["settings"], frames, archived=True)
                for frame in frames:
                    if "growthPt" in frame:
                        self.assertAlmostEqual(frame["widthPt"] - frames[0]["widthPt"], frame["growthPt"])
        digests = {"before": report["before"]["travelSha256"]}
        for name, stage in (("touch-slide", "travel"), ("touch-slide-exit", "rebound"), ("touch-slide-return", "final")):
            digests[stage] = next(f["sha256"] for f in cases[name] if f["stage"] == stage)
        away = next(f for f in cases["touch-slide-return"] if f["stage"] == "away")
        self.assertEqual(away["sha256"], digests["travel"])
        for key, digest in digests.items():
            self.assertEqual(hashlib.sha256((folder / (key + ".png")).read_bytes()).hexdigest(), digest)

    def test_held_first_move(self):
        folder = mac.ROOT / "evidence/macos/inspection/command"
        report = json.loads((folder / "held.json").read_bytes())
        cases = report["cases"]
        self.assertEqual(sum(len(case) for case in cases.values()), 29)
        self.assertEqual(sum(c["checked"] for steps in cases.values() for c in steps), 306)
        raised = hashlib.sha256((folder / "travel.png").read_bytes()).hexdigest()
        for name in ("touch-slide-hold-exit", "touch-slide-hold-return"):
            self.assertIn(name, mac.CATALOG["native/command"]["scenarios"])
            self.check_command_slide(name, report["settings"], cases[name], archived=True)
            self.assertEqual(next(f["sha256"] for f in cases[name] if f["stage"] == "travel"), raised)
        scroll = cases["touch-hold-scroll"]
        self.assertIn("touch-hold-scroll", mac.CATALOG["native/scroll"]["scenarios"])
        self.check_held_scroll(scroll)

    def test_first_move_can_reach_both_side_limits(self):
        folder = mac.ROOT / "evidence/macos/inspection/command"
        report = json.loads((folder / "sides.json").read_bytes())
        cases = report["cases"]
        self.assertEqual(set(cases), {"touch-slide-left", "touch-slide-right"})
        self.assertEqual(sum(c["checked"] for steps in cases.values() for c in steps), 168)
        raised = hashlib.sha256((folder / "travel.png").read_bytes()).hexdigest()
        for name, frames in cases.items():
            self.assertIn(name, mac.CATALOG["native/command"]["scenarios"])
            self.check_command_slide(name, report["settings"], frames, archived=True)
            self.assertEqual(next(f["sha256"] for f in frames if f["stage"] == "travel"), raised)
            self.assertEqual(frames[0]["sha256"], frames[-1]["sha256"])

    def check_held_scroll(self, frames):
        stages = {f["stage"]: f for f in frames}
        contacts = [f for f in frames if f["input"]["kind"] == "contact"]
        self.assertEqual(stages["hold"]["input"], {"kind": "wait-ms", "args": 540})
        self.assertEqual([f["actions"] for f in contacts], [
            ["begin"], ["drag-started", "scroll-started"], ["scroll-moved"],
            ["scroll-ended"], ["begin"], ["tap"],
        ])
        self.assertEqual([f["value"] for f in contacts], [0, 24, 48, 48, 48, 48])
        self.assertEqual([f["changes"] for f in contacts], [0, 0, 0, 0, 0, 1])

    def test_example_watch_inputs(self):
        # Both photographs are compiled into the real app even when the
        # recording only visits its first photograph.
        paths = [mac.CATALOG["native/studio"]["implementation"],
                 mac.CATALOG["native/library"]["implementation"],
                 "scripts/prepare-gpui.py", "scripts/check-gpui",
                 "ports/linux/renderer/contacts.rs", "patches/upstream/windows_contacts.rs",
                 "shaders/glass.wgsl", "rust-toolchain.toml",
                 "crates/glassloom/examples/library/settings.rs",
                 "crates/glassloom/examples/fieldwork/coast.jpg",
                 "crates/glassloom/examples/fieldwork/river.jpg"]
        _, files = mac.sources()
        with tempfile.TemporaryDirectory() as tmp, patch.object(mac, "ROOT", Path(tmp)):
            mac.sync(mac.ROOT, {name: files[name] for name in paths})
            for name in paths:
                with self.subTest(name=name):
                    digest, _ = mac.sources()
                    before = mac.revision()
                    (mac.ROOT / name).write_bytes(files[name] + b"!")
                    self.assertNotEqual(mac.sources()[0], digest)
                    self.assertNotEqual(mac.revision(), before)

    def test_starter_sources_replace_only_the_selected_scene(self):
        for scene in ("native/studio", "native/library"):
            with self.subTest(scene=scene), tempfile.TemporaryDirectory() as tmp:
                src = Path(tmp) / "Relocated starter" / "src"
                overrides = mac.starter_sources(scene, src)
                self.assertEqual(set(src / name for name in mac.CATALOG[scene]["starterFiles"]),
                                 set(overrides.values()))
                with patch.object(mac, "ROOT", Path(tmp) / "repo"):
                    mac.sync(mac.ROOT, {name: b"original" for name in overrides})
                    for path in overrides.values():
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_bytes(b"edited")
                    for name, path in overrides.items():
                        digest, inputs = mac.sources(overrides)
                        self.assertEqual(inputs[name], b"edited")
                        before = mac.revision(overrides)
                        (mac.ROOT / name).write_bytes(b"irrelevant")
                        self.assertEqual(mac.revision(overrides), before)
                        self.assertEqual(mac.current_input(overrides), digest)
                        path.write_bytes(b"new edit")
                        self.assertNotEqual(mac.revision(overrides), before)
                        self.assertNotEqual(mac.current_input(overrides), digest)
                        path.unlink()
                        self.assertIsNone(mac.current_input(overrides))
                        self.assertIsNone(mac.revision(overrides))
                        path.write_bytes(b"edited")

    @unittest.skipUnless(sys.platform == "darwin", "requires a macOS Metal session")
    def test_relocated_library_watch_detects_real_edits_and_missing_file(self):
        install = runpy.run_path(str(mac.ROOT / "scripts/install"))
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "My Library/src"
            install["install_starter"](src, "library")
            settings = src / "library/settings.rs"
            original = settings.read_text()
            edited = original.replace('profile: "Home"', 'profile: "Cove"')
            self.assertNotEqual(edited, original)
            results = []

            class Finished(Exception):
                pass

            def receive(**report):
                results.append(report)
                if len(results) == 1:
                    settings.write_text(edited)
                elif len(results) == 2:
                    settings.unlink()
                elif len(results) == 3:
                    settings.write_text(original)
                else:
                    raise Finished()

            with patch.object(mac, "emit", receive), patch.object(sys, "argv", [
                    "inspect", "watch", "native/library", "--starter-src", str(src),
                    "--scenario", "settings-fast-close", "--capture", "failure"]):
                with self.assertRaises(Finished):
                    mac.main()
            initial, changed, missing, restored = results
            self.assertEqual([row["status"] for row in results], ["passed", "failed", "failed", "passed"])
            self.assertEqual(Path(initial["implementation"]), src / "library/scene.rs")
            self.assertIn(str(settings), initial["starterSources"].values())
            self.assertEqual(initial["input"], restored["input"])
            self.assertNotEqual(initial["input"], changed["input"])
            self.assertEqual(changed["observations"]["checkpoints"][0]["value"]["profile"], "Cove")
            self.assertTrue(changed["artifacts"])
            self.assertEqual(missing["reason"], "source-read")
            self.assertIn(str(settings), missing["error"])
            self.assertFalse(missing["artifacts"])

    def test_suite_shares_display_settings_across_different_scene_sizes(self):
        def simulate(command, cwd, log, timeout):
            _, scene, name, _ = command
            data = fixture_report([])
            if scene == "native/studio":
                data["settings"]["viewport"] = {"width": 980, "height": 640}
                if name == "resize-grip":
                    for point in data["observations"]["checkpoints"]:
                        point["viewport"] = data["settings"]["viewport"]
            if scene == target and (scenario is None or name == scenario):
                data["settings"].update(change)
            (cwd / "report.json").write_text(json.dumps(data))

        catalog = {key: mac.CATALOG[key] for key in ("native/tabs", "native/studio", "native/scroll")}
        for target, scenario, change in (
            ("native/studio", None, {}),
            ("native/studio", "off-center", {"scale": 2}),
            ("native/studio", None, {"viewport": {"width": 980, "height": 641}}),
            ("native/scroll", None, {"viewport": {"width": 2, "height": 1}}),
        ):
            with self.subTest(scene=target, change=change), tempfile.TemporaryDirectory() as tmp, \
                    patch.object(mac, "CATALOG", catalog), patch.object(mac, "run", side_effect=simulate):
                args = argparse.Namespace(scene=None, jobs=2, capture="never")
                result = mac.run_suite(Path(tmp) / "binary", args, Path(tmp))
                self.assertEqual(result["status"], "failed" if change else "passed")
                if change:
                    self.assertEqual(result["reason"], "settings-changed")

    def test_resize_requires_each_expected_viewport(self):
        original = {"width": 980, "height": 640}
        compact = {"width": 830, "height": 590}
        for stage, valid, invalid in (("initial", original, compact), ("compact", compact, original),
                                      ("released-compact", compact, original), ("final", original, compact)):
            with self.subTest(stage=stage):
                def check(viewport):
                    return mac.frame_viewport("native/studio", {"viewport": original},
                                              dict(stage=stage, viewport=viewport), "resize-grip")
                self.assertEqual(check(valid), valid)
                with self.assertRaises(ValueError):
                    check(invalid)

    def test_library_capture_requires_the_right_window(self):
        library, panel = dict(width=680, height=400), dict(width=440, height=218)
        for role, size, stage in (("settings", library, "opened"), ("library", panel, "returned"),
                                  ("settings", panel, "final"), ("settings", panel, "initial")):
            with self.subTest(role=role, stage=stage), self.assertRaises(ValueError):
                mac.frame_viewport("native/library", {"viewport": library},
                                   dict(stage=stage, window=role, viewport=size))

    def test_timed_takeover_guards(self):
        benchmark = runpy.run_path(str(Path(__file__).with_name("measure-inspect-suite.py")))
        check = benchmark["timeline_glide"]
        self.assertEqual(set(benchmark["TAKEOVERS"]),
                         {s for s in mac.CATALOG["native/timeline"]["scenarios"] if s.startswith("glide-")})
        lift = .5 + 43 / 252
        for t in (.105, .121):
            omega = math.tau / .35
            distance = 20 + ((.25 * 10 / .033 - omega * 20) * t - 20) * math.exp(-omega * t)
            sample = lift + distance / 252
            points = [dict(stage=s) for s in ("initial", "press", "drag", "move", "lift", "glide")]
            points[3]["atMs"] = 55
            points[4].update(value=lift, edits=[True], changes=2)
            points[5].update(value=sample, edits=[True], changes=3, railPt=252,
                             glideMs=t * 1000, glideObservedMs=t * 1000 + 4, atMs=t * 1000 + 60)
            for stage in ("key", "handoff", "final"):
                points.append(dict(stage=stage, value=sample + .01, edits=[True, False], changes=4,
                                   capCenterPt=54 + 252 * (sample + .01), railPt=252,
                                   disabled=False, reduceMotion=False, simulatedActive=True))
            self.assertEqual(check("glide-keyboard", points)["value"], sample)
            for k, stale in (("value", lift + .01), ("capCenterPt", 54 + sample * 252),
                             ("changes", 5), ("edits", [True, False, False])):
                with self.subTest(t=t, field=k), patch.dict(points[-2], {k: stale}):
                    with self.assertRaises(ValueError):
                        check("glide-keyboard", points)

    def test_watch_coalesces_writes_and_bounds_delay(self):
        for stale, revisions, delays in [
            (False, [1, 1, 1, 1, 1, 2, 3, 3], [.02, .04, .08, .15, .15, .02, .02]),
            (False, [2, 2], [.02]),
            (True, [1, 1], [.02]),
            (False, [None, None, 2, 2], [.02] * 3),
            (False, [2, 3, 4, 5, 6], [.02] * 4),
        ]:
            with self.subTest(revisions=revisions), patch.object(mac, "revision", side_effect=revisions), \
                    patch.object(mac.time, "sleep") as sleep:
                mac.wait_for_save(1, stale)
                self.assertEqual([call.args[0] for call in sleep.call_args_list], delays)

    @unittest.skipUnless(os.name == "posix", "requires Unix executable permissions")
    def test_stable_binary(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(mac, "CARGO", Path(tmp)):
            binary = Path(tmp) / "product"
            original = b"x" * (1024 * 1024) + b"1"
            binary.write_bytes(original)
            cached, digest = mac.stable_binary(binary)
            self.assertEqual(cached.parent, mac.CARGO)
            self.assertFalse(cached.samefile(binary))
            self.assertEqual(cached.read_bytes(), original)
            self.assertEqual(digest, hashlib.sha256(original).hexdigest())
            inode = cached.stat().st_ino

            # A fresh Cargo file with identical bytes keeps the launch file.
            binary.unlink()
            binary.write_bytes(original)
            self.assertEqual(mac.stable_binary(binary), (cached, digest))
            self.assertEqual(cached.stat().st_ino, inode)

            # A change in the second chunk must replace the cached bytes.
            changed = original[:-1] + b"2"
            binary.write_bytes(changed)
            updated = hashlib.sha256(changed).hexdigest()
            self.assertEqual(mac.stable_binary(binary), (cached, updated))
            self.assertNotEqual(cached.stat().st_ino, inode)
            self.assertEqual(cached.read_bytes(), changed)
            for corrupt in (original, changed[:-1], changed + b"extra"):
                cached.write_bytes(corrupt)
                self.assertEqual(mac.stable_binary(binary), (cached, updated))
                self.assertEqual(cached.read_bytes(), changed)

            cached.unlink()
            binary.chmod(0o700)
            cached.symlink_to(binary)
            self.assertEqual(mac.stable_binary(binary), (cached, updated))
            self.assertFalse(cached.is_symlink())
            self.assertEqual(cached.stat().st_mode & 0o777, 0o700)
            self.assertEqual(binary.read_bytes(), changed)

    @unittest.skipUnless(os.name == "posix", "requires the native build lock")
    def test_suite_shares_one_build_and_drops_superseded_captures(self):
        import fcntl
        import threading

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            product = root / "product"
            product.write_bytes(b"one build")
            args = argparse.Namespace(command="suite", scene="native/scroll", capture="frames", jobs=2)
            barrier = threading.Barrier(2, timeout=5)
            names = mac.CATALOG[args.scene]["scenarios"]

            def simulate(command, cwd, log, timeout):
                binary, scene, name, capture = command
                self.assertEqual((scene, capture), (args.scene, args.capture))
                if name in names[:2]:
                    barrier.wait()
                    if name == names[0]:
                        # A new save can rebuild while a suite uses the pinned file.
                        with (root / "lock").open("a") as lock:
                            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                            new = root / "new"
                            new.write_bytes(b"next build")
                            new.replace(root / "inspection-replay")
                    barrier.wait()
                self.assertEqual(binary.read_bytes(), b"one build")
                import base64
                png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=")
                images = ["initial", "final"]
                (cwd / "report.json").write_text(json.dumps(fixture_report(images)))
                for stage in images:
                    (cwd / (stage + ".png")).write_bytes(png)

            with patch.multiple(mac, ROOT=root, CARGO=root, CACHE=root), \
                    patch.object(mac, "emit"), patch.object(mac, "prepare"), \
                    patch.object(mac, "sources", return_value=("v1", {})), \
                    patch.object(mac, "build", return_value=product) as build, \
                    patch.object(mac, "run", side_effect=simulate), \
                    patch.object(mac, "current_input", side_effect=["v1", "v1", "v1", "v2"]):
                report = mac.replay(args, root, 1)
                build.assert_called_once()
                self.assertEqual(report["status"], "passed")
                self.assertEqual(report["jobs"], 2)
                self.assertEqual(report["checked"], 2 * len(names))
                self.assertEqual(report["build"], hashlib.sha256(product.read_bytes()).hexdigest())
                self.assertEqual([c["scenario"] for c in report["results"]], names)
                for case in report["results"]:
                    self.assertEqual(len(case["artifacts"]), 2)
                    for item in case["artifacts"]:
                        path = root / item["path"]
                        self.assertEqual(path.parent.parent.name, case["scenario"])
                        self.assertEqual(item["sha256"], hashlib.sha256(path.read_bytes()).hexdigest())
                stale = mac.replay(args, root, 2)
                self.assertEqual(stale["status"], "stale")
                for field in ("results", "checked", "passed"):
                    self.assertNotIn(field, stale)
                self.assertFalse((root / "2/cases").exists())
                self.assertTrue((root / "1/cases").exists())

    def test_suite_reports_independent_failures(self):
        names = mac.CATALOG["native/scroll"]["scenarios"]

        def simulate(command, cwd, log, timeout):
            name = command[2]
            if name == names[0]:
                log.write(b"timeout")
                raise subprocess.TimeoutExpired(command, timeout)
            data = fixture_report([], ["lost press"] if name == names[1] else [])
            (cwd / "report.json").write_text(json.dumps(data))

        with tempfile.TemporaryDirectory() as tmp, patch.object(mac, "ROOT", Path(tmp)), \
                patch.object(mac, "run", side_effect=simulate):
            args = argparse.Namespace(scene="native/scroll", jobs=4, capture="never")
            report = mac.run_suite(Path(tmp) / "binary", args, Path(tmp))
            self.assertEqual(report["status"], "failed")
            self.assertEqual(report["passed"], len(names) - 2)
            self.assertEqual([r["status"] for r in report["results"]], ["timeout", "failed"] + ["passed"] * (len(names) - 2))
            self.assertEqual((Path(tmp) / report["results"][0]["diagnostics"]).read_bytes(), b"timeout")
            self.assertEqual(report["results"][1]["failures"], ["lost press"])

    def test_suite_rejects_incomplete_reports_and_mixed_settings(self):
        names = mac.CATALOG["native/scroll"]["scenarios"]

        def simulate(command, cwd, log, timeout):
            data = fixture_report([])
            if command[2] == names[1]:
                data.update(change)
            (cwd / "report.json").write_text(json.dumps(data))

        for change in ({"checked": None}, {"checked": 0}, {"settings": None},
                       {"failures": {}}, {"images": ["../x"]}, {"settings": {"scale": 3}},
                       {"settings": {"scale": 3, "viewport": {"width": 1, "height": 1}}}):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as tmp, \
                    patch.object(mac, "run", side_effect=simulate):
                args = argparse.Namespace(scene="native/scroll", jobs=2, capture="never")
                result = mac.run_suite(Path(tmp) / "binary", args, Path(tmp))
                self.assertEqual(result["status"], "failed")
                self.assertEqual([c["scenario"] for c in result["results"]], names)
                if isinstance(change.get("settings"), dict) and "viewport" in change["settings"]:
                    self.assertEqual(result["reason"], "settings-changed")
                else:
                    self.assertEqual(result["passed"], len(names) - 1)
                    self.assertEqual(result["results"][1]["reason"], "report")

    def test_discovery_and_rejections(self):
        result = json.loads(subprocess.check_output([*CLI, "list", "--json"]))
        self.assertEqual(result["scenes"], mac.CATALOG)
        for args in [["run", "../slider"], ["run", "native/strength", "--scenario", "arbitrary"],
                     ["run", "native/soundings", "--renderer", "webgpu"],
                     ["list", "--capture", "frames"], ["list", "--starter-src", "."],
                     ["suite", "--starter-src", "."], ["run", "native/scroll", "--starter-src", "."], ["run", "native/strength", "--jobs", "2"],
                     ["suite", "--jobs", "0"], ["suite", "--jobs", "5"],
                     ["suite", "--scenario", "drag-on"], ["suite", "unknown"]]:
            process = subprocess.run([*CLI, *args], capture_output=True)
            self.assertEqual(process.returncode, 2)
            self.assertFalse(process.stdout)

    @unittest.skipUnless(sys.platform == "darwin", "requires a macOS Metal session")
    def test_scenes(self):
        result = subprocess.run([*CLI, "suite", "--capture", "frames"], stdout=subprocess.PIPE)
        report = json.loads(result.stdout)
        if result.returncode:
            failures = [(case["scene"], case["scenario"], case.get("reason"), case.get("failures"))
                        for case in report.get("results", []) if case["status"] != "passed"]
            self.fail(f'{report.get("session")}: {report.get("status")} {report.get("reason")} {failures}')
        pairs = [(name, case) for name, scene in mac.CATALOG.items() for case in scene["scenarios"]]
        self.assertEqual(report["phase"], "suite")
        self.assertEqual(report["status"], "passed")
        self.assertEqual(report["passed"], len(pairs))
        self.assertEqual(report["checked"], sum(case["checked"] for case in report["results"]))
        self.assertEqual([(case["scene"], case["scenario"]) for case in report["results"]], pairs)
        for (name, scenario), record in zip(pairs, report["results"]):
            with self.subTest(scene=name, scenario=scenario):
                self.assertEqual(record["status"], "passed")
                settings = record["settings"]
                self.assertEqual(settings["nativeWindow"], "hidden")
                self.assertEqual(settings["activation"], "simulated")
                if name not in ("native/studio", "native/library"):
                    self.assertEqual(settings["viewport"], {"width": 360, "height": 200})
                frames = record["observations"]["checkpoints"]
                self.assertEqual(record["checked"], sum(f["checked"] for f in frames))
                self.assertEqual([a["stage"] for a in record["artifacts"]], [f["stage"] for f in frames])
                self.assertGreaterEqual(len(frames), 3)
                self.assertEqual((frames[0]["stage"], frames[-1]["stage"]), ("initial", "final"))
                if name == "native/library":
                    self.assertEqual(settings["viewport"], {"width": 680, "height": 400})
                    stages = {f["stage"]: f for f in frames}
                    for point in frames:
                        panel = point["stage"] in ("opened", "edited", "toggle", "large", "reopened")
                        self.assertEqual(point["window"], "settings" if panel else "library")
                        self.assertEqual(point["windows"], 2 if panel else 1)
                    self.assertEqual(stages["opened"]["value"]["profile"], "Home")
                    self.assertEqual(stages["edited"]["value"]["profile"], "atlas")
                    for stage in ("returned", "guard", "find", "final"):
                        point = stages[stage]
                        self.assertEqual(point["value"]["profile"], "atlas")
                        self.assertEqual(point["value"]["query"], "i" if stage == "final" else "p")
                        self.assertEqual(point["value"]["selected"], None if scenario == "settings-return" else "Pine")
                        self.assertEqual(point["focused"], "search" if stage in ("find", "final") else "window")
                    if scenario == "settings-reopen":
                        self.assertEqual(stages["reopened"]["value"]["profile"], "atlas")
                        self.assertFalse(stages["protected"]["value"]["previews"])
                        self.assertEqual(stages["protected"]["value"]["label"], "Large")
                elif name == "native/studio":
                    self.assertEqual(settings["viewport"], {"width": 980, "height": 640})
                    stages = {f["stage"]: f for f in frames}
                    river = scenario in ("river-circle", "river-tile")
                    self.assertEqual(frames[0]["value"], [872, 532] if river else [314, 259.42])
                    self.assertFalse(frames[-1]["held"])
                    expected = {
                        "resize-grip": ("compact", [555, 420], [490, 320]),
                        "morph-grip": ("travel", [420, 438], [490, 320]),
                        "regrip-rim": ("stationary", [500, 420], [413, 380]),
                        "escape": ("travel", [475, 405], [395, 417]),
                        "deactivate": ("regrip", [500, 420], [330, 422]),
                        "drag-reverse": ("reverse", [190, 425], [200, 390]),
                        "off-center": ("regrip", [370, 405], [255, 315]),
                        "corner-clamp": ("bottom-right", [849.5, 579.5], [130.5, 60.5]),
                        "lost-button": ("travel", [510, 450], [570, 490]),
                        "over-controls": ("switch", [849.5, 374], [849.5, 574]),
                        "river-circle": ("ridge", [479, 137], [248, 213]),
                        "river-tile": ("ridge", [479, 137], [248, 213]),
                    }
                    stage, center, final = expected[scenario]
                    self.assertTrue(stages[stage]["held"])
                    self.assertEqual(stages[stage]["value"], center)
                    self.assertEqual(frames[-1]["value"], final)
                    for f in frames:
                        inspector = frames[0]["inspector"].copy()
                        if river:
                            inspector.update(photo=1, shape=1 if scenario == "river-circle" else 2,
                                             strength=0, size=6, zoom=100,
                                             refraction=f["stage"] not in ("off", "flat"))
                        if scenario == "morph-grip" and f["stage"] in ("pickup", "hold", "travel", "release", "final"):
                            inspector["shape"] = 1
                        self.assertEqual(f["inspector"], inspector)
                        if not settings["reducedTransparency"] and f["stage"] in (
                                "initial", "hold", "rest", "settled", "flat", "final"):
                            base = (200, 200) if river else (245, 105)
                            if scenario == "morph-grip" and f["stage"] == "final":
                                base = (140, 140)
                            dimensions = [n + (16 if f["stage"] == "hold" else 0) for n in base]
                            for actual, expected in zip(f["paintedSize"], dimensions, strict=True):
                                self.assertAlmostEqual(actual, expected, delta=1)
                        if f["stage"] not in ("initial", "focus", "compact-reference", "restore"):
                            for side in (("left", "right", "top", "bottom") if river else ("left", "right")):
                                self.assertGreaterEqual(f["regions"][side]["coverage"], .25)
                    if river:
                        self.assertEqual(stages["rest"]["value"], stages["regrip"]["value"])
                        self.assertFalse(stages["rest"]["held"])
                        self.assertTrue(stages["regrip"]["held"])
                        for corner in ("nw", "ne", "sw", "se"):
                            self.assertEqual(stages["final"]["regions"][corner]["coverage"] >= .25,
                                             scenario == "river-tile")
                        if not settings["reducedTransparency"]:
                            for patch_name in ("ridgeBend", "riverBend"):
                                self.assertGreaterEqual(stages["flat"]["regions"][patch_name]["coverage"], .5)
                                self.assertEqual(stages["final"]["regions"][patch_name]["coverage"], 0)
                    elif scenario == "resize-grip":
                        self.assertEqual(stages["compact"]["value"], stages["hold"]["value"])
                        self.assertEqual(stages["nudge"]["value"], [557, 422])
                        self.assertEqual(stages["clamp"]["value"], [699.5, 529.5])
                        self.assertEqual(stages["expand"]["value"], [815, 579.5])
                        self.assertEqual(stages["released-compact"]["value"], [415, 295])
                        self.assertEqual(stages["restored"]["value"], stages["release"]["value"])
                    elif scenario == "morph-grip":
                        self.assertEqual(stages["pickup"]["value"], stages["rest"]["value"])
                        self.assertEqual(stages["hold"]["value"], stages["pickup"]["value"])
                        self.assertTrue(stages["hold"]["held"])
                        self.assertFalse(stages["release"]["held"])
                    elif scenario == "regrip-rim":
                        self.assertEqual(stages["hold"]["value"], stages["regrip"]["value"])
                        self.assertTrue(stages["regrip"]["held"])
                        self.assertEqual(stages["reverse"]["value"], [435, 400])
                    elif scenario == "escape":
                        for step in ("escape", "late-up", "burst"):
                            self.assertEqual(stages[step]["value"], stages["land"]["value"])
                            self.assertFalse(stages[step]["held"])
                    elif scenario == "deactivate":
                        self.assertEqual(stages["interrupt"]["value"], stages["travel"]["value"])
                        self.assertFalse(stages["interrupt"]["held"])
                    elif scenario == "drag-reverse":
                        self.assertTrue(stages["focus"]["resetFocused"])
                        self.assertTrue(stages["press"]["rootFocused"])
                        self.assertTrue(stages["hold"]["held"])
                        self.assertEqual(stages["hold"]["value"], stages["press"]["value"])
                        self.assertGreaterEqual(stages["hold"]["atMs"] - stages["press"]["atMs"], 500)
                    elif scenario == "off-center":
                        self.assertEqual([x["kind"] for x in stages["regrip"]["input"]["args"]],
                                         ["release", "press", "drag", "drag"])
                    elif scenario == "lost-button":
                        self.assertEqual(stages["lost"]["value"], stages["release"]["value"])
                        for step in ("lost", "early-loss", "moving-loss"):
                            self.assertFalse(stages[step]["held"])
                if "transfer" in scenario or scenario.endswith("-blur-burst"):
                    stages = {f["stage"]: f for f in frames}
                    transfer = stages["transfer"]
                    moving = "-move-" in scenario or "-claim-" in scenario
                    self.assertEqual("late-up" in stages, moving or not scenario.endswith("-burst"))
                    changes = 0
                    if name == "native/strength":
                        changes = 2 if "mid" in stages else 0
                        if changes:
                            self.assertEqual((stages["mid"]["value"], stages["mid"]["changes"]), (75, 1))
                        self.assertTrue(stages["hold"]["regions"]["rail"]["changed"])
                        self.assertFalse(transfer["regions"]["rail"]["changed"])
                        self.assertEqual(transfer["strengthAtRender"], 75 if scenario == "touch-drag-transfer" else 50)
                    for event in (transfer, stages.get("late-up", transfer)):
                        self.assertEqual((event["changes"], event["value"]), (changes, frames[0]["value"]))
                    if scenario.startswith("touch-") and scenario.endswith("-burst"):
                        self.assertTrue(transfer["input"]["args"]["focusNext"])
                        lift = ["drag-ended"]
                        if moving:
                            expected = ["drag-moved"] if "-move-" in scenario else ["drag-started", "drag-moved"]
                            self.assertEqual(stages["late-up"]["actions"], lift)
                        else:
                            expected = lift if "-drag-" in scenario else ["tap"]
                        self.assertEqual(transfer["actions"], expected)
                    if name == "native/stepper":
                        self.assertEqual((frames[-1]["value"], frames[-1]["changes"]), (1, 1))
                    else:
                        self.assertTrue(transfer["pinFocused"])
                        self.assertFalse(transfer["pinned"])
                        self.assertTrue(frames[-1]["pinned"])
                        self.assertEqual(frames[-1]["changes"], changes)
                if scenario == "mouse-key-burst":
                    self.assertEqual([f["changes"] for f in frames], [0, 0, 1, 1])
                    self.assertEqual([e["kind"] for e in frames[2]["input"]["args"]],
                                     ["press", "space", "release"])
                if scenario in ("touch-escape", "touch-key", "touch-deactivate",
                                "touch-drag-escape", "touch-drag-key", "touch-drag-deactivate"):
                    stages = {f["stage"]: f for f in frames}
                    late = stages["stale-trigger" if name == "native/menu" else "late-up"]
                    drag = scenario.startswith("touch-drag-")
                    lift = ["drag-ended"]
                    self.assertEqual(late["actions"], lift if drag else ["tap"])
                    before = (stages["reactivate"] if name == "native/menu"
                              else stages["key" if scenario.endswith("-key") else "cancelled"])
                    self.assertEqual((late["value"], late["changes"]), (before["value"], before["changes"]))
                    if scenario.endswith("-deactivate"):
                        self.assertEqual([f["stage"] for f in frames if not f["simulatedActive"]], ["deactivate"])
                    if "retry" in stages:
                        expected = 4 if name == "native/stepper" and scenario.endswith("-key") else frames[0]["value"]
                        self.assertEqual(late["value"], expected)
                        self.assertEqual(stages["retry"]["changes"], late["changes"])
                        self.assertEqual(stages["final"]["changes"], late["changes"] + 1)
                    if name == "native/strength" and drag:
                        expected = 80 if scenario.endswith("-key") else 50
                        self.assertEqual((late["value"], late["changes"]), (expected, 2))
                    if name == "native/range" and scenario.endswith("-key"):
                        self.assertEqual((late["value"], stages["final"]["value"]), (0, 1))
                if scenario in ("mouse-owner", "mouse-away", "mouse-takeover") and name not in ("native/views", "native/tabs"):
                    stages = {f["stage"]: f for f in frames}
                    self.assertEqual(stages["intruder-up"]["actions"],
                                     ["drag-ended"] if scenario == "mouse-owner" else ["tap"])
                    if name == "native/stepper":
                        for stage in ("hold", "intruder-up", "retarget"):
                            self.assertEqual((stages[stage]["value"], stages[stage]["changes"]), (6, 1))
                            self.assertEqual(stages[stage]["regions"]["lower"]["changed"], stage == "retarget")
                            self.assertEqual(stages[stage]["regions"]["upper"]["changed"], stage != "retarget")
                    else:
                        for step in ("hold", "intruder-up", "maintain"):
                            self.assertEqual(stages[step]["changes"], 0)
                            self.assertEqual(stages[step]["value"], frames[0]["value"])
                    self.assertEqual(stages["final"]["changes"], 1)
                    if name == "native/strength":
                        self.assertEqual(stages["mid"]["value"], 75)
                    if name == "native/range":
                        segments = stages["maintain"]["regions"]
                        self.assertTrue(segments["far"]["changed"])
                        self.assertFalse(segments["middle"]["changed"])
                if "-rapid-" in scenario:
                    queued, = [f for f in frames if f["stage"] == "queued"]
                    contacts = [e for e in queued["input"]["args"] if e["kind"] == "contact"]
                    taps = 2 if scenario in ("touch-rapid-double", "touch-rapid-padding") else int(
                        scenario.startswith("touch-") or scenario.endswith(("-tap", "-padding")))
                    self.assertEqual(len(contacts), taps * 2)
                    self.assertEqual([a for a in queued["actions"] if a != "handled"], ["begin", "tap"] * taps)
                    for f in frames:
                        self.assertEqual(f["changes"], len(f["toggleRequests"]))
                elif scenario.startswith("touch-"):
                    contacts = [f for f in frames if f["input"]["kind"] == "contact"]
                    self.assertGreaterEqual(len(contacts), 2)
                    self.assertEqual(contacts[0]["actions"], ["begin"])
                    self.assertTrue(all("actions" in f for f in contacts))
                if name == "native/context":
                    stages = {f["stage"]: f for f in frames}
                    self.assertEqual(stages["opening"]["input"]["kind"], "right-click")
                    self.assertTrue(stages["initial"]["sourceFocused"])
                    self.assertTrue(stages["row-press"]["popupOpen"])
                    self.assertFalse(stages["final"]["popupOpen"])
                    for point in frames:
                        if "panel" in point.get("regions", {}):
                            self.assertEqual(point["regions"]["panel"]["changed"], point["popupOpen"])
                    if "late-up" in stages:
                        self.assertEqual(stages["late-up"]["changes"], 0)
                    if "choose" in stages:
                        self.assertTrue(stages["choose"]["sourceFocused"])
                        self.assertEqual(stages["final"]["changes"], 1)
                    if "-key-" in scenario:
                        self.assertTrue(stages["late-up"]["popupOpen"])
                        self.assertEqual(stages["choose"]["value"], 1)
                if name == "native/menu":
                    stages = {f["stage"]: f for f in frames}
                    self.assertEqual((frames[-1]["value"], frames[-1]["changes"]), (2, 1))
                    if scenario.startswith("touch-incidental-"):
                        self.check_menu_touch_highlight({a["stage"]: a["sha256"] for a in record["artifacts"]})
                    if "interrupted" in stages:
                        self.assertFalse(stages["interrupted"]["notesVisible"])
                    if "late-up" in stages:
                        self.assertEqual(stages["late-up"]["changes"], 0)
                    if "early-release" in stages:
                        self.assertFalse(stages["early-press"]["notesVisible"])
                        self.assertEqual(stages["early-release"]["changes"], 0)
                        self.assertTrue(stages["revealed"]["notesVisible"])
                    if "row-press" in stages:
                        self.assertTrue(stages["row-press"]["notesVisible"])
                        self.assertEqual(stages["row-press"]["changes"], 0)
                        self.assertEqual(stages["row-release"]["changes"], 1)
                if name == "native/scroll" and scenario == "touch-hold-scroll":
                    self.check_held_scroll(frames)
                if name == "native/stepper":
                    if scenario.startswith("touch-repeat-"):
                        self.check_stepper_repeat(scenario, frames)
                    if scenario.endswith("-blur"):
                        transfer = next(f for f in frames if f["stage"] == "transfer")
                        for region in ("upper", "lower"):
                            self.assertFalse(transfer["regions"][region]["changed"])
                        self.assertEqual(frames[-1]["input"]["kind"], "space")
                        self.assertEqual(frames[-1]["value"], 1)
                if name in ("native/check", "native/command", "native/range") and scenario.endswith("-relocate"):
                    stages = {f["stage"]: f for f in frames}
                    self.assertTrue(stages["relocated"]["restingFace"])
                    self.assertTrue(stages["relocated"]["regions"]["vacated"]["changed"])
                    for stage in ("relocated", "restored", "late-up", "retry"):
                        self.assertEqual((stages[stage]["value"], stages[stage]["changes"]), (frames[0]["value"], 0))
                    if scenario.startswith("touch-"):
                        lift = ["drag-ended"] if "-drag-" in scenario else ["tap"]
                        self.assertEqual(stages["late-up"]["actions"], lift)
                        self.assertEqual(stages["release"]["actions"], ["tap"])
                    self.assertEqual(stages["final"]["changes"], 1)
                if name == "native/command":
                    if scenario.startswith("touch-slide"):
                        self.check_command_slide(scenario, settings, frames)
                    elif scenario == "touch-scroll":
                        self.assertEqual([f["actions"] for f in contacts],
                                         [["begin"], ["drag-started", "scroll-started"], ["scroll-ended"]])
                        self.assertTrue(all(f["changes"] == 0 for f in frames))
                if name == "native/soundings" and scenario.startswith("touch-short"):
                    on = scenario.endswith("-left")
                    reverse = scenario == "touch-short-return"
                    distance = 9 if "tie" in scenario else 10
                    down, near = (192, 192 - distance) if on else (168, 168 + distance)
                    self.assertEqual([p["input"]["args"]["x"] for p in contacts],
                                     [down, near, down, down] if reverse else [down, near, near])
                    self.assertEqual(contacts[1]["actions"], ["drag-started", "drag-moved"])
                    self.assertEqual(contacts[-1]["actions"], ["drag-ended"])
                    for p in frames[:-2]:
                        self.assertEqual((p["value"], p["changes"]), (on, 0))
                        if p["stage"] in ("hold", "preview", "return"):
                            self.assertEqual(p["input"], {"kind": "wait-ms", "args": 500})
                            if not (settings["reducedMotion"] or settings["reducedTransparency"]):
                                lens, = p["lenses"]
                                right = on != (p["stage"] == "preview")
                                self.assertAlmostEqual(lens["x"] + lens["width"] / 2,
                                                       189 if right else 171, delta=1)
                    for p in frames[-2:]:
                        self.assertEqual((p["value"], p["changes"]),
                                         (on if reverse else not on, int(not reverse)))
                    self.assertEqual(frames[-1]["differentFromInitial"], not reverse)
                if name == "native/split":
                    start = 100 if "-vertical-" in scenario else 180
                    committing = scenario.endswith("-resize") or scenario.startswith("mouse-hold-")
                    delta = 64 if committing else 8 if scenario == "touch-drag-key" else 0
                    self.assertEqual((frames[-1]["value"], frames[-1]["changes"]),
                                     (start + delta, int(delta != 0)))
                    for frame in frames:
                        if frame["stage"] in ("cross", "intruder", "intruder-up"):
                            self.assertEqual((frame["value"], frame["changes"]), (start, 0))
                            self.assertEqual(frame["dividerPt"], start + 48)
                        else:
                            self.assertEqual(frame["dividerPt"], frame["value"])
                if name == "native/views":
                    self.assertIn("panel", frames[-1]["regions"])
                if name in ("native/views", "native/tabs"):
                    self.assertEqual(frames[-2]["stage"], "landing")
                    self.assertEqual(frames[-2]["changes"], frames[-1]["changes"])
                    self.assertEqual(frames[-2]["value"], frames[-1]["value"])
                    if scenario in ("restart-outside", "touch-owner", "mouse-owner", "touch-covered", "mouse-covered"):
                        self.assertEqual(frames[-3]["stage"], "release")
                        self.assertTrue(all((f["value"], f["changes"]) == (0, 0) for f in frames[:-3]))
                        self.assertTrue(all((f["value"], f["changes"]) == (2, 1) for f in frames[-3:]))
                        if scenario.endswith("-covered"):
                            self.assertEqual([(f["stage"], f["covered"]) for f in frames if "covered" in f],
                                             [("cover", True), ("covered-up", True), ("uncover", False)])
                if name == "native/tabs":
                    self.assertIn("firstShadow", frames[-1]["regions"])
                    for point in frames:
                        for lens in point["lenses"]:
                            self.assertGreater(lens["y"], 0)
                            self.assertAlmostEqual(lens["y"] + lens["height"] / 2, 31.5, delta=0.5)
                if name == "native/check":
                    self.assertTrue(all(frame["maskSprites"] > 0 for frame in frames))
                    areas = {"label", "box", "counter"}
                    expected = 2 if scenario == "key-toggle" else 1
                    if scenario in mac.RAPID_TOGGLES:
                        expected = {"mouse-rapid-triple": 3, "mouse-rapid-away": 1,
                                    "mouse-rapid-far-click": 1}.get(scenario, 2)
                    if "transfer" in scenario:
                        areas.add("pin")
                        expected = 0
                    self.assertEqual(set(frames[-1]["regions"]), areas)
                    self.assertEqual(frames[-1]["changes"], expected)
                if name == "native/timeline":
                    stages = {f["stage"]: f for f in frames}
                    self.assertEqual(stages["press"]["edits"], [])
                    if scenario != "touch-disable-retry":
                        self.assertEqual(stages["drag"]["edits"], [True])
                    regrip = scenario in ("regrip", "glide-regrip", "touch-drag-disable-retry")
                    self.assertEqual(stages["final"]["edits"], [True, False] * (2 if regrip else 1))
                    if scenario.startswith(("glide-", "pickup")):
                        for f in frames:
                            center = 180 + f["railPt"] * (f["value"] - .5)
                            self.assertAlmostEqual(f["capCenterPt"], center, delta=.75)
                    if scenario.startswith("pickup"):
                        down = {"pickup-inside": 189, "pickup-edge": 190}.get(scenario, 184)
                        first = 217 if down == 184 else 222
                        travel = 42 if scenario == "pickup-edge" else 23
                        for stage, x, distance in (("press", down, 0), ("drag", first, travel),
                                                   ("move", first + 10, travel + 10)):
                            self.assertEqual(stages[stage]["input"]["args"]["x"], x)
                            self.assertAlmostEqual((stages[stage]["value"] - .5) * 252, distance, places=4)
                        if scenario == "pickup-return":
                            self.assertNotIn("glide", stages)
                            self.assertEqual(stages["final"]["value"], .5)
                            self.assertEqual(stages["final"]["changes"], 3)
                        elif scenario == "pickup-edge":
                            self.assertNotIn("glide", stages)
                            self.assertEqual(stages["lift"]["edits"], [True, False])
                            self.assertEqual(stages["final"]["value"], stages["move"]["value"])
                            self.assertEqual(stages["final"]["changes"], 2)
                    if scenario.startswith("glide-"):
                        self.assertEqual("glide" in stages, not settings["reducedMotion"])
                        sample = stages.get("glide", stages["lift"])
                        if not settings["reducedMotion"]:
                            self.assertEqual(sample["edits"], [True])
                            self.assertEqual(sample["changes"], 3)
                            self.assertGreater(sample["value"], stages["lift"]["value"])
                        handoff = stages["handoff"]
                        self.assertEqual(handoff["input"], {"kind": "wait-ms", "args": 16})
                        self.assertEqual(handoff["edits"], [True, False])
                        expected, changes = sample["value"], sample["changes"]
                        if scenario == "glide-keyboard":
                            expected, changes = expected + .01, changes + 1
                        elif scenario == "glide-escape" and not settings["reducedMotion"]:
                            expected, changes = .5, changes + 1
                        elif scenario == "glide-correction":
                            expected = .25
                        for f in (handoff, stages["final"]):
                            self.assertAlmostEqual(f["value"], expected, places=12)
                            self.assertEqual(f["railPt"], 180 if scenario == "glide-resize" else 252)
                            self.assertEqual(f["disabled"], scenario == "glide-disable")
                            self.assertEqual(f["reduceMotion"], scenario == "glide-reduced")
                        self.assertEqual(handoff["changes"], changes)
                        self.assertEqual(stages["final"]["changes"], changes + (2 if regrip else 0))
                        if regrip:
                            self.assertEqual(stages["regrip"]["input"]["args"]["x"],
                                             math.floor(54.5 + 252 * sample["value"]))
                            self.assertEqual(stages["drag-again"]["edits"], [True, False, True])
                            self.assertEqual(stages["abort"]["value"], sample["value"])
                    coasts = scenario.startswith(("slow-", "fast-")) or scenario in ("pickup", "pickup-inside")
                    if coasts and not settings["reducedMotion"]:
                        self.assertEqual(stages["lift"]["edits"], [True])
                        self.assertGreaterEqual(stages["glide"]["glideMs"], 100)
                        lift = stages["lift"]["value"]
                        final = stages["final"]["value"]
                        if scenario.startswith("slow-"):
                            self.assertEqual(final, lift)
                        else:
                            self.assertAlmostEqual((final - lift) * 252,
                                                   -20 if scenario == "fast-left" else 20, places=4)
                if scenario in ("lost-burst", "restart-outside") and name != "native/strength":
                    lost = next(f for f in frames if f["stage"] == "lost")
                    self.assertEqual(lost["changes"], int(name == "native/stepper"))
                    self.assertEqual(frames[-1]["changes"], 1)
                if scenario == "lost-button" and name != "native/studio":
                    self.assertEqual(frames[-1]["changes"], int(name == "native/stepper"))
                if scenario == "cancel-retry":
                    self.assertEqual(frames[-1]["changes"], 1)
                for frame, item in zip(frames, record["artifacts"], strict=True):
                    path = mac.ROOT / item["path"]
                    self.assertTrue(path.is_relative_to(mac.ROOT / "target/inspect" / report["session"]))
                    self.assertEqual(path.stat().st_mode & 0o077, 0)
                    self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), item["sha256"])
                    for axis in ("width", "height"):
                        size = mac.frame_viewport(name, settings, frame, scenario)
                        self.assertEqual(item[axis], settings["scale"] * size[axis])
                if scenario == "deactivate" and name != "native/studio":
                    self.assertEqual([f["stage"] for f in frames if not f["simulatedActive"]],
                                     ["deactivate"] if name == "native/timeline" else ["deactivate", "release"])

    @unittest.skipUnless(sys.platform == "darwin", "requires a macOS Metal session")
    def test_watch_recovers(self):
        # Only edit a synthetic copy. Share the serialized build cache as an
        # ordinary second CLI session would. Never change a user's source.
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            mac.sync(root, mac.sources()[1])
            example = root / mac.CATALOG["native/strength"]["source"]
            original = example.read_text()
            fault = original.replace(".step(5.)", ".step(10.)")
            self.assertNotEqual(fault, original)
            self.addCleanup(os.umask, os.umask(0o077))
            reports = []
            real_build = mac.build

            def build(log):
                binary = real_build(log)
                if len(reports) == 2:
                    # A save during a successful build invalidates its result.
                    example.write_text(fault)
                return binary

            class Finished(Exception):
                pass

            def emit(**record):
                reports.append(record)
                if len(reports) == 1:
                    example.write_text(original + "\ncompile_error!(\"fixture error\");\n")
                elif len(reports) == 2:
                    example.write_text(original + "\n// superseded\n")
                elif len(reports) == 3:
                    self.assertEqual(record["status"], "stale")
                elif len(reports) == 4:
                    example.write_text(original)
                elif len(reports) == 5:
                    raise Finished()

            with patch.object(mac, "ROOT", root), patch.object(mac, "build", build), \
                    patch.object(mac, "emit", emit), patch.object(sys, "argv", [
                        "inspect", "watch", "native/strength", "--capture", "failure"]):
                with self.assertRaises(Finished):
                    mac.main()
            first, broken, stale, changed, recovered = reports
            self.assertEqual([r["status"] for r in reports], ["passed", "failed", "stale", "failed", "passed"])
            self.assertEqual(broken["reason"], "cargo-build")
            self.assertTrue((root / broken["diagnostics"]).is_file())
            self.assertNotIn("observations", stale)
            self.assertNotIn("replayMs", stale)
            self.assertNotIn("diagnostics", stale)
            self.assertFalse((root / "target/inspect" / stale["session"] / "3/diagnostics.log").exists())
            self.assertFalse(stale["artifacts"])
            self.assertIn({"check": "final.value", "expected": 55, "actual": 60}, changed["failures"])
            self.assertEqual(len(changed["artifacts"]), 3)
            self.assertEqual(first["input"], recovered["input"])
            self.assertNotEqual(changed["input"], recovered["input"])
            self.assertEqual(recovered["generation"], 5)
            self.assertFalse(recovered["artifacts"])


if __name__ == "__main__":
    unittest.main()

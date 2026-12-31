"""Exercise the paired iPad Search checks without an SDK or simulator."""
import copy
import json
from pathlib import Path
import runpy
import unittest

import numpy as np
from PIL import Image

study = runpy.run_path(str(Path(__file__).with_name("check-search-pair.py")))
default = Path(__file__).resolve().parents[1] / "evidence/interaction/convergence/search-web/tablet/drag/presented"


class ProbeComparison(unittest.TestCase):
    def test_require_one_build_one_backend_and_both_contacts(self):
        check = runpy.run_path(str(Path(__file__).with_name("view-search-pair.py")))["check_pipeline"]
        times = dict(receivedMs=0, firstDrawMs=5, issuedMs=6)
        web = dict(backend="WebGL 2", aligned=dict(down=times.copy(), up=times.copy()))
        first = dict(module="same", sheets=[dict(rows=[{}, web])])
        second = copy.deepcopy(first)
        traced = second["sheets"][0]["rows"][1]
        for edge in traced["aligned"].values():
            edge["observedMs"] = 10
        check([first, second], probe=True)
        check([second, second], probe=False)
        for pair, probe in (([second, first], True), ([first, first], True), ([first, second], False),
                            ([first, dict(second, module="other")], True)):
            with self.assertRaises(ValueError):
                check(pair, probe)
        web["backend"] = "WebGPU"
        with self.assertRaises(ValueError):
            check([first, second], probe=True)
        web["backend"] = "WebGL 2"
        del traced["aligned"]["up"]["observedMs"]
        with self.assertRaises(ValueError):
            check([first, second], probe=True)


class SearchPairTests(unittest.TestCase):
    def setUp(self):
        self.ms = np.arange(-40, 721, 20)
        self.frames = np.full((len(self.ms), 60, 590), 60, dtype=np.uint8)
        self.frames[self.ms >= 20, 15:30, 31:55] = 190
        self.frames[self.ms >= 60, 6:46, 45:150] = 195
        self.frames[self.ms >= 260, 6:46, 45:150] = 165
        self.frames[self.ms < 160, 15:45, 543:573] = 171

    def score(self):
        return study["score"](self.ms, self.frames, 100)

    def test_distinct_feedback_and_lift_clocks(self):
        self.assertEqual(self.score(), dict(firstMs=20, broadMs=60, settledMs=160,
                                            capGoneMs=60, crossingFrames=0, peakGapPixels=0))

    def test_ghost_between_the_rail_and_search(self):
        self.frames[self.ms == 180, 14:46, 412:448] = 187
        self.assertEqual(self.score()["crossingFrames"], 1)
        self.assertEqual(self.score()["peakGapPixels"], 32*36)

    def test_missing_cap(self):
        self.frames[:, :, 530:] = 60
        with self.assertRaises(ValueError):
            self.score()

    def test_matched_search_uses_glyph_polarity_and_clear_background(self):
        score = study["score"]
        for appearance, surface, glyph in [("dark", 57, 220), ("dark", 101, 235), ("light", 165, 25)]:
            with self.subTest(appearance=appearance, surface=surface):
                frames = self.frames.copy()
                cap = frames[:, 15:45, 543:573]
                cap[:] = 73
                cap[self.ms < 160] = surface
                # The first dark example has almost the same mean with
                # and without the icon, as in the matched Web recording.
                cap[self.ms < 160, 9:18, 10:20] = glyph
                result = score(self.ms, frames, 100, matched=appearance)
                self.assertEqual(result["capGoneMs"], 60)
                self.assertEqual(result["settledMs"], 160)
                if appearance == "dark":
                    with self.assertRaises(ValueError):
                        score(self.ms, frames, 100)
                with self.assertRaises(ValueError):
                    score(self.ms, frames, 100, matched="light" if appearance == "dark" else "dark")
                for when, replacement in [(0, surface), (40, 73), (720, 65), (720, glyph)]:
                    broken = frames.copy()
                    broken[self.ms == when, 15:45, 543:573] = replacement
                    with self.assertRaises(ValueError):
                        score(self.ms, broken, 100, matched=appearance)

    def test_subtle_matched_dark_selection_must_move_to_saved(self):
        frames = self.frames.copy()
        cap = frames[:, 15:45, 543:573]
        cap[:] = 73
        cap[self.ms < 160] = 75
        cap[self.ms < 160, 9:18, 10:20] = 230
        frames[self.ms >= 260, :, :350] = 60
        frames[self.ms < 160, 14:46, 278:316] = 73
        frames[self.ms >= 260, 14:46, 125:188] = 73
        score = lambda f: study["score"](self.ms, f, 100, matched="dark")
        self.assertEqual(score(frames)["settledMs"], 160)
        for x, shade in [(125, 60), (278, 73), (47, 73)]:
            broken = frames.copy()
            broken[self.ms >= 260, 14:46, x:x+60] = shade
            with self.assertRaises(ValueError):
                score(broken)
        broken = frames.copy()
        broken[-2, 5:30, :80] = 200
        with self.assertRaises(ValueError):
            score(broken)

    def test_last_frame_flicker(self):
        self.frames[-2, 5:30, :80] = 200
        with self.assertRaises(ValueError):
            self.score()

    def test_late_settling_requires_a_long_stable_tail(self):
        self.frames[self.ms == 680, 5:30, :80] = 255
        measure = study["score"]
        with self.assertRaises(ValueError):
            measure(self.ms, self.frames, 100, record_late=True)
        ms = np.arange(-40, 1161, 20)
        frames = np.pad(self.frames, ((0, len(ms)-len(self.ms)), (0, 0), (0, 0)), mode="edge")
        with self.assertRaises(ValueError):
            measure(ms, frames, 100)
        result = measure(ms, frames, 100, record_late=True)
        self.assertEqual(result["settledMs"], 600)
        self.assertEqual(result["lateFrames"], 1)
        self.assertEqual(result["lateChanges"], [
            dict(frame=36, afterLiftMs=580, pixels=2000, outsideGuide=0, bounds=[230, 29, 80, 25])])
        # Exactly 550 ms is still in time. The two columns straddling
        # the first slot boundary belong to different regions.
        frames[ms == 680, 5:30, 123:125] = 200
        result = measure(ms, frames, 100, record_late=True)
        self.assertEqual(result["lateChanges"][0]["outsideGuide"], 25)
        self.assertEqual(measure(ms, frames, 130, record_late=True)["lateChanges"], [])
        frames[ms == 1020, 5:30, :80] = 200
        with self.assertRaises(ValueError):
            measure(ms, frames, 100, record_late=True)

    def test_page_response_uses_separate_clocks(self):
        marker = np.where((self.ms >= 40) & (self.ms < 160), 250, 4)
        page = dict(events=[["pointerdown", 4004], ["pointerup", 4104]], edges=[
            dict(event=4004, received=4007, frame=4006, callback=4009),
            dict(event=4104, received=4115, frame=4110, callback=4118)])
        measure = study["page_response"]
        self.assertEqual(measure(self.ms, marker, 100, page),
                         dict(down=dict(dispatchMs=3, callbackMs=2, markerMs=40),
                              up=dict(dispatchMs=11, callbackMs=3, markerMs=60)))
        for value in (4, 124, np.nan):
            broken = marker.astype(float)
            broken[self.ms == 60] = value
            with self.assertRaises(ValueError):
                measure(self.ms, broken, 100, page)
        for patch in (dict(event=4005), dict(received=4000), dict(callback=4005),
                      dict(frame=4023), dict(callback=float("nan"))):
            broken = copy.deepcopy(page)
            broken["edges"][0].update(patch)
            with self.assertRaises(ValueError):
                measure(self.ms, marker, 100, broken)

    def test_submission_uses_page_clock_and_allows_a_prebooked_frame(self):
        marker = np.where((self.ms >= 40) & (self.ms < 160), 250, 4)
        page = dict(backend="WebGL 2", events=[["pointerdown", 4004], ["pointerup", 4104]], edges=[
            dict(event=4004, received=4007, frame=4006, callback=4009),
            dict(event=4104, received=4115, frame=4110, callback=4118)])
        measure = study["page_response"]
        with self.assertRaises(ValueError):
            measure(self.ms, marker, 100, page, submission=True)
        down = dict(backend="WebGL 2", first=4024, last=4027, frame=4023, calls=4, blits=1, contacts=1)
        up = dict(backend="WebGL 2", first=4116, last=4117, frame=4110, calls=3, blits=0, contacts=1)
        page["edges"][0]["submission"] = down
        with self.assertRaises(ValueError):
            measure(self.ms, marker, 100, page)
        page["edges"][1]["submission"] = up
        report = measure(self.ms, marker, 100, page)
        self.assertEqual(report["down"], dict(dispatchMs=3, callbackMs=2, markerMs=40,
                                              eventToFirstMs=20, eventToLastMs=23, issueFrameDeltaMs=17))
        self.assertEqual(report["up"], dict(dispatchMs=11, callbackMs=3, markerMs=60,
                                            eventToFirstMs=12, eventToLastMs=13, issueFrameDeltaMs=0))
        for patch in (dict(backend="WebGPU"), dict(first=4006), dict(last=4023), dict(last=4120),
                      dict(frame=None), dict(first=float("nan")), dict(calls=0), dict(blits=-1), dict(contacts=2),
                      dict(leadingBlits=-1), dict(leadingBlits=True), dict(leadingBlits=2)):
            broken = copy.deepcopy(page)
            broken["edges"][0]["submission"].update(patch)
            with self.assertRaises(ValueError):
                measure(self.ms, marker, 100, broken)

    def test_pipeline_receipts(self):
        for path in ("pipeline/before/results.json", "pipeline/after/results.json", "pipeline/unfenced.json",
                     "repair/before/results.json", "repair/after/results.json"):
            report = json.loads((default / path).read_bytes())
            self.assertTrue(report["matched"])
            self.assertEqual(report["origin"], "press")
            for source in study["sessions"]:
                self.assertEqual(len(report[source]["takes"]), 2)
                for take in report[source]["takes"]:
                    fit = take["movieClock"]
                    self.assertGreater(fit["anchors"], 0)
                    self.assertTrue(0 <= fit["p90Ms"] <= fit["peakMs"])
                    self.assertEqual(take["crossingFrames"], 0)
                    self.assertLessEqual(take["settledMs"], 550)
                    if source.startswith("Native"):
                        continue
                    page, native = take["page"], take["nativeEdges"]
                    completion = path != "pipeline/unfenced.json"
                    aligned = study["bridge_response"](page, native, completion=completion)
                    self.assertEqual(aligned, take["aligned"])
                    self.assertEqual("observedMs" in aligned["up"], completion)
                    self.assertAlmostEqual(native[1][0]-native[0][0], take["liftMs"], places=1)
                    response = take["response"]
                    self.assertEqual(response["down"]["markerMs"], take["firstMs"])
                    self.assertEqual(response["up"]["markerMs"], take["capGoneMs"])
                    for key in ("down", "up"):
                        self.assertEqual(response[key]["issueFrameDeltaMs"], 0)
                        if path == "pipeline/after/results.json":
                            self.assertEqual(aligned[key]["firstDrawMs"], aligned[key]["issuedMs"])
                    lift = take["liftMs"]
                    ms = np.array([-1, response["down"]["markerMs"], lift+response["up"]["markerMs"]])
                    self.assertEqual(study["page_response"](ms, np.array([0, 255, 0]), lift,
                                                            page, submission=True), response)

    def test_reject_wrong_origin_or_unreliable_completion(self):
        report = json.loads((default / "pipeline/after/results.json").read_bytes())
        take = report["Web"]["takes"][0]
        page, native = take["page"], take["nativeEdges"]
        measure = study["bridge_response"]
        for bad in (native[::-1], np.add(native, 100), native[:1],
                    np.add(native, [250, 0]), np.add(native, [-250, 0])):
            with self.assertRaises(ValueError):
                measure(page, bad)
        batches = np.array(page["bridge"])
        drift = batches.copy()
        drift[1, :, 1] += 10
        late = batches.copy()
        late[1] -= late[1, 0, 0] - page["edges"][1]["received"] - 500
        for bad in (None, batches[::-1], batches[:, :-1], batches[:, :, ::-1], drift, late,
                    batches*float("nan")):
            with self.assertRaises(ValueError):
                measure(dict(page, bridge=bad), native)
        for patch in (dict(observed=None), dict(observed=0), dict(observed=float("nan")),
                      dict(observed=float(batches[1, 0, 0]+1)), dict(polls=0), dict(fault="wait")):
            broken = copy.deepcopy(page)
            broken["edges"][0]["submission"].update(patch)
            with self.assertRaises(ValueError):
                measure(broken, native, completion=True)
        del page["edges"][0]["submission"]["observed"]
        with self.assertRaises(ValueError):
            measure(page, native, completion=True)

    def test_webgl_artwork_order_and_frame_digests(self):
        logs = json.loads((default / "pipeline/uploads.json").read_bytes())
        for adapter in ("metal", "software"):
            old, new = (logs[adapter][k] for k in ("before", "after"))
            self.assertEqual(old["gl"], new["gl"])
            self.assertEqual(old["chromium"], new["chromium"])
            self.assertEqual(len(old["runs"]), 8)
            for a, b in zip(old["runs"], new["runs"], strict=True):
                for key in ("backend", "colorScheme", "width", "frames", "digest"):
                    self.assertEqual(a[key], b[key])
                self.assertEqual(b["frames"], 25)
                self.assertRegex(b["digest"], r"^[0-9a-f]{64}$")
                if b["backend"] == "WebGL 2":
                    count = {390: 10, 820: 24}[b["width"]]
                    for mode in ("full", "overlay"):
                        self.assertEqual(a[mode], dict(uploads=count, afterDraw=count))
                        self.assertEqual(b[mode], dict(uploads=count, afterDraw=0))

    def test_lower_overlay_repair_matches_full_redraw(self):
        phases = [default / "repair" / p for p in ("before", "after")]
        versions = [json.loads((path / "results.json").read_bytes())["module"] for path in phases]
        self.assertNotEqual(*versions)
        for adapter in ("metal", "swiftshader"):
            reports = [json.loads((p / f"{adapter}.json").read_bytes()) for p in phases]
            self.assertEqual([r["module"] for r in reports], versions)
            old, new = reports
            self.assertEqual(old["chromium"], new["chromium"])
            expected = {(backend, width, theme) for backend in ("WebGL 2", "WebGPU")
                        for width in (390, 820) for theme in ("dark", "light")}
            for a, b in zip(old["runs"], new["runs"], strict=True):
                expected.remove((b["backend"], b["width"], b["colorScheme"]))
                for key in ("backend", "colorScheme", "width", "height", "frames", "digest", "full"):
                    self.assertEqual(a[key], b[key])
                self.assertEqual(b["frames"], 25)
                self.assertRegex(b["digest"], r"^[0-9a-f]{64}$")
                before, after = a["overlay"], b["overlay"]
                for key in ("device", "draws", "width", "height", "rim"):
                    self.assertEqual(before[key], after[key])
                self.assertTrue(0 < after["copies"] <= before["copies"])
                self.assertTrue(0 < after["pixels"] < before["pixels"]/2)
                if b["backend"] == "WebGL 2":
                    self.assertEqual(before["ink"], after["ink"])
                    self.assertEqual(after["ink"]["afterDraw"], 0)
            self.assertFalse(expected)

    def test_matched_overhang_and_first_submission(self):
        # A 12 pt strip follows a fixed 20 pt arc over 32 rows. No
        # alignment to either renderer or to any sample's actual edge.
        y = np.arange(14, 46)
        x = np.rint(36-np.sqrt(400-(y-29.5)**2)).astype(int)[:, None]+np.arange(12)
        errors = []
        for phase in ("before", "after"):
            folder = default / "caps" / phase
            report = json.loads((folder / "results.json").read_bytes())
            self.assertTrue(report["matched"])
            self.assertEqual(report["origin"], "press")
            turns = []
            for suffix, appearance in (("", "light"), ("Dwell", "dark")):
                for source in ("Native", "Web"):
                    part = report[source+suffix]
                    self.assertEqual(part["appearance"], appearance)
                    for take in part["takes"]:
                        self.assertLess(abs(take["previewMs"][-1]-235), 12)
                        self.assertEqual(take["crossingFrames"], 0)
                        self.assertLessEqual(take["settledMs"], 550)
                        if source == "Web":
                            self.assertEqual(take["response"]["down"]["markerMs"], take["firstMs"])
                            self.assertEqual(take["response"]["up"]["markerMs"], take["capGoneMs"])
                            if phase == "after":
                                for action, edge in zip(("down", "up"), take["page"]["edges"], strict=True):
                                    receipt = take["response"][action]
                                    self.assertEqual(receipt["issueFrameDeltaMs"], 0)
                                    self.assertEqual(edge["submission"]["frame"], edge["frame"])
                                    for key, field in (("eventToFirstMs", "first"), ("eventToLastMs", "last")):
                                        self.assertEqual(receipt[key], edge["submission"][field]-edge["event"])
                with Image.open(folder / f"turns{suffix}.png") as image:
                    self.assertEqual((image.size, image.mode), ((1180, 1200), "L"))
                    frame = np.array(image, dtype=np.int16).reshape(2, 10, 60, 2, 590)[:, -1]
                delta = abs(frame[:, :, 0]-frame[:, :, 1])
                strip = delta[:, y[:, None], x]
                turns.append(np.stack([strip.mean((1, 2)), strip[:, :, :2].mean((1, 2)),
                                       delta[:, :, :350].mean((1, 2))]))
            errors.append(np.stack(turns))
        self.assertTrue(np.all(errors[1] < errors[0]))
        np.testing.assert_allclose(errors[0][:, 0].mean(1), [85.96, 16.42], atol=.005)
        np.testing.assert_allclose(errors[1][:, 0].mean(1), [24.32, 10.97], atol=.005)

    def check_ink(self, sample, dark):
        rgb = np.array([sample["ink"], sample["plate"]])/255
        linear = np.where(rgb <= .04045, rgb/12.92, ((rgb+.055)/1.055)**2.4)
        ink, plate = linear @ [.2126, .7152, .0722]
        self.assertEqual(ink > plate, dark)
        ratio = (max(ink, plate)+.05)/(min(ink, plate)+.05)
        self.assertAlmostEqual(ratio, sample["ratio"], delta=.005)
        return ratio

    def test_phone_contrast(self):
        folder = default.parents[2] / "dark-contrast" / "phone"
        labels = {"guide", "route", "saved", "placeholder", "query"}
        icons = {"search", "back", "close"}
        regions = labels | icons | {icon+"Held" for icon in icons}
        minima = []
        for theme in ("light", "dark"):
            for version in ("before", "release"):
                gpu, gl = [json.loads((folder / f"{version}-{theme}-{suffix}.json").read_bytes())
                           for suffix in ("webgpu", "webgl")]
                self.assertEqual((gpu["backend"], gl["backend"]), ("WebGPU", "WebGL 2"))
                for key in ("html", "script", "module", "samples", "viewport", "scale", "appearance"):
                    self.assertEqual(gpu[key], gl[key])
                self.assertEqual((gpu["appearance"], gpu["scale"]), (theme, 2))
                self.assertEqual(gpu["viewport"], {"width": 390, "height": 844})
                samples = gpu["samples"]
                self.assertEqual(set(samples), {"landscape", "1a5980", "777777", "e6cc99", "301c45", "000000", "ffffff"})
                for background, row in samples.items():
                    self.assertEqual(set(row), regions)
                    for name, sample in row.items():
                        ratio = self.check_ink(sample, theme == "dark")
                        if version == "release":
                            self.assertGreaterEqual(ratio, 4.5 if name in labels else 3, (theme, background, name))
                minima.append([min(row[key]["ratio"] for row in samples.values())
                               for key in ("guide", "placeholder", "closeHeld")])
        self.assertEqual(minima, [[3.09, 3.38, 8.76], [4.64, 4.69, 8.76],
                                  [3.10, 3.52, 1.70], [5.11, 5.09, 4.90]])

    def test_dark_tablet_ink(self):
        folder = default.parents[2] / "dark-contrast"
        minima = []
        for version in ("before", "gray", "interim", "release"):
            gpu, gl = [json.loads((folder / f"{version}-{suffix}.json").read_bytes())
                       for suffix in ("webgpu", "webgl")]
            self.assertEqual((gpu["backend"], gl["backend"]), ("WebGPU", "WebGL 2"))
            for key in ("html", "script", "module", "samples"):
                self.assertEqual(gpu[key], gl[key])
            samples = gpu["samples"]
            self.assertEqual(set(samples), {"landscape", "1a5980", "777777", "e6cc99", "301c45", "000000", "ffffff"})
            for labels in samples.values():
                self.assertEqual(set(labels), {"guide", "route", "saved", "search", "query"})
                for sample in labels.values():
                    ratio = self.check_ink(sample, True)
                    if version == "release":
                        self.assertGreaterEqual(ratio, 4.5)
            minima.append(min(labels["guide"]["ratio"] for labels in samples.values()))
        self.assertEqual(minima, [3.10, 1.94, 4.48, 4.61])

    def test_held_rim(self):
        # Fixed before either new gesture. Both strips use x 295–314 pt
        # and y 34–39, 68–73 pt in the original 820 × 1180 pt display.
        errors = []
        for phase in ("glide", "rim"):
            folder = default / phase
            data = json.loads((folder / "results.json").read_bytes())
            self.assertEqual(data["origin"], "press")
            for name in study["sessions"]:
                for row in data[name]["takes"]:
                    self.assertLess(abs(row["previewMs"][-1]-235), 12)
                    self.assertEqual(row["crossingFrames"], 0)
                    if row["page"]:
                        self.assertEqual(row["response"]["down"]["markerMs"], row["firstMs"])
                        self.assertEqual(row["response"]["up"]["markerMs"], row["capGoneMs"])
            strips = []
            for suffix in ("", "Dwell"):
                with Image.open(folder / f"turns{suffix}.png") as image:
                    self.assertEqual(image.mode, "L")
                    self.assertEqual(image.size, (1180, 1200))
                    strips.append(np.array(image).reshape(2, 10, 60, 2, 590))
            # Compare both poses of both launch orders, using their own
            # paired SwiftUI references. Keep the two rims separate.
            held = np.concatenate(strips)[:, -1, :, :, 65:85].mean(axis=-1)
            rims = np.stack([held[:, y:y+6] for y in (10, 44)])
            peaks = np.abs(np.diff(rims[..., 1], axis=2)).max(axis=2)
            if phase == "glide":
                self.assertGreater(peaks.min(), 120)
            else:
                self.assertLess(peaks.max(), 32)
            errors.append(np.abs(rims[..., 0]-rims[..., 1]).mean(axis=2))
        self.assertTrue(np.all(errors[1] < errors[0]))
        np.testing.assert_allclose([e.mean() for e in errors], [52.50, 17.53], atol=.005)

    def test_archived_frames_and_page_paths(self):
        for phase in ("before", "after"):
            data = json.loads((default / phase / "results.json").read_bytes())
            for name in study["sessions"]:
                takes = data[name]["takes"]
                self.assertEqual(len(takes), 2)
                for row in takes:
                    self.assertGreater(row["firstMs"], 0)
                    self.assertGreaterEqual(row["broadMs"], row["firstMs"])
                    self.assertGreater(row["settledMs"], 0)
                    web = name.startswith("Web")
                    self.assertEqual(row["crossingFrames"] > 0, web and phase == "before")
                    if not web:
                        continue
                    page = row["page"]
                    last = [[0, 0, 0, page["events"][-1][1]-page["events"][0][1]]]
                    study["check_page"](page, last)
                    for broken in (dict(live=False), dict(stage="selected"), dict(selected="guide")):
                        with self.assertRaises(ValueError):
                            study["check_page"]({**page, **broken}, last)
                    changed = copy.deepcopy(page)
                    changed["events"][1][5] = "route"
                    with self.assertRaises(ValueError):
                        study["check_page"](changed, last)


class StationarySearchTests(unittest.TestCase):
    # The paired iPad 27.3 WebTaps receipts. UIKit delivery and UITouch
    # timestamps are in seconds. Page event timestamps are in milliseconds.
    tap = [[113206.94504983336, 304, 54, 113206.94330820833, 0],
           [113207.01787412503, 304, 54, 113207.009974875, 3]]
    hold = [[113217.20203562503, 304, 54, 113217.19907079167, 0],
            [113217.51761933336, 304, 54, 113217.49907079167, 3]]

    @staticmethod
    def page(down=4907, up=4974, backend="WebGL 2"):
        return dict(viewport=[820, 1180, 2], selected="guide", stage="tabs", live=True, backend=backend,
                    events=[["pointerdown", down, 304, 54, "touch", "guide", "selected", backend],
                            ["pointerup", up, 304, 54, "touch", "guide", "selected", backend]])

    def test_tap_and_hold_use_touch_duration_not_delivery(self):
        contacts = study["tap_contacts"]
        tap, hold = contacts(self.tap, "tap"), contacts(self.hold, "hold")
        self.assertEqual(tap, [[0, 304, 54, 0], [72.824, 304, 54, 66.667]])
        self.assertEqual(hold, [[0, 304, 54, 0], [315.584, 304, 54, 300]])
        check = study["check_page"]
        check(self.page(), tap, stationary=True)
        check(self.page(4609, 4909), hold, stationary=True)
        check(self.page(4609, 4909, "WebGPU"), hold, stationary=True)
        # Three milliseconds of page timestamp rounding are permitted.
        check(self.page(4609, 4912), hold, stationary=True)
        for page, received in ((self.page(), hold), (self.page(4609, 4909), tap),
                               (self.page(4609, 4925), hold), (self.page(4609, 4913), hold)):
            with self.subTest(page=page), self.assertRaises(ValueError):
                check(page, received, stationary=True)

    def test_reject_wrong_schedule_or_invalid_ui_touch(self):
        contacts = study["tap_contacts"]
        for records, schedule in ((self.tap, "hold"), (self.hold, "tap"), (self.tap[::-1], "tap"),
                                  (self.tap[:1], "tap"), (self.tap, "drag")):
            with self.subTest(records=records, schedule=schedule), self.assertRaises(ValueError):
                contacts(records, schedule)
        for column, value in ((0, self.tap[0][0]), (1, 304.25), (2, 55), (3, np.nan), (4, 4)):
            records = copy.deepcopy(self.tap)
            records[1][column] = value
            with self.subTest(column=column), self.assertRaises(ValueError):
                contacts(records, "tap")
        # Isolate each duration check while the two clocks still agree
        # within the allowed 50 ms delivery jitter.
        for schedule, delivery, touch in (("tap", 151, 130), ("tap", 130, 151),
                                          ("hold", 351, 310), ("hold", 300, 321)):
            records = [[1, 304, 54, 1, 0], [1+delivery/1000, 304, 54, 1+touch/1000, 3]]
            with self.subTest(delivery=delivery, touch=touch), self.assertRaises(ValueError):
                contacts(records, schedule)

    def test_stationary_page_requires_uninterrupted_guide_touch(self):
        check = study["check_page"]
        tap = study["tap_contacts"](self.tap, "tap")
        for change in (dict(selected="route"), dict(stage="selected"), dict(live=False),
                       dict(viewport=[1180, 820, 2]), dict(backend="Solid")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                check({**self.page(), **change}, tap, stationary=True)
        for index, column, value in ((0, 0, "pointermove"), (1, 0, "pointercancel"),
                                     (1, 1, np.nan), (0, 2, 304.5), (1, 3, 55), (0, 4, "mouse"),
                                     (1, 5, "route"), (0, 6, "tabs"), (1, 7, "WebGPU")):
            page = self.page()
            page["events"][index][column] = value
            with self.subTest(event=index, column=column), self.assertRaises(ValueError):
                check(page, tap, stationary=True)
        page = self.page()
        page["events"].insert(1, ["pointermove", 4940, *page["events"][0][2:]])
        with self.assertRaises(ValueError):
            check(page, tap, stationary=True)
        with self.assertRaises(ValueError):
            check(self.page(), tap)  # A stationary tap cannot stand in for the drag study.

    def test_archived_taps_and_holds(self):
        path = default.parents[1] / "clock/presented/results.json"
        report = json.loads(path.read_bytes())
        self.assertEqual(report["origin"], "press")
        sessions = study["tap_sessions"]
        self.assertEqual(sessions, ("WebTaps", "NativeTaps", "NativeRepeat", "WebRepeat"))
        self.assertEqual(len({report[name]["sha256"] for name in sessions}), len(sessions))
        for name in sessions:
            takes = report[name]["takes"]
            self.assertEqual([row["schedule"] for row in takes], ["tap", "hold"])
            for row in takes:
                with self.subTest(name=name, schedule=row["schedule"]):
                    self.assertEqual(row["touchCount"], 2)
                    self.assertEqual(row["crossingFrames"], 0)
                    self.assertGreaterEqual(row["broadMs"], row["firstMs"])
                    # Both archived Web taps missed the 550 ms gate. The
                    # report must retain those misses alongside the holds.
                    expected_late = {"WebTaps": 6, "WebRepeat": 5}.get(name, 0)
                    self.assertEqual(row["lateFrames"], expected_late if row["schedule"] == "tap" else 0)
                    self.assertEqual(row["settledMs"] > 550, row["lateFrames"] > 0)
                    preview = row["previewMs"]
                    self.assertEqual(len(preview), 12)
                    self.assertLess(preview[0], 0)
                    self.assertEqual(preview, sorted(preview))
                    self.assertGreater(preview[-1], row["liftMs"]+650)
                    page = row["page"]
                    if name.startswith("Native"):
                        self.assertIsNone(page)
                        continue
                    contacts = [[0, 304, 54, 0], [row["liftMs"], 304, 54, row["touchMs"]]]
                    study["check_page"](page, contacts, stationary=True)
                    for edge, event, key in zip(page["edges"], page["events"], ("down", "up"), strict=True):
                        response = row["response"][key]
                        self.assertEqual(edge["event"], event[1])
                        self.assertEqual(response["dispatchMs"], round(edge["received"]-event[1], 1))
                        self.assertEqual(response["callbackMs"], round(edge["callback"]-edge["received"], 1))
                        self.assertGreaterEqual(response["markerMs"], 0)

    def test_late_pixels_between_preview_samples(self):
        root = default.parents[1] / "clock/presented/ink"
        report = json.loads((root / "results.json").read_bytes())
        with Image.open(root / "late.png") as image:
            self.assertEqual(image.size, (1050, 120))
            strips = np.asarray(image, dtype=np.int16).reshape(2, 60, 3, 350)
        for name in study["tap_sessions"]:
            for row in report[name]["takes"]:
                changes = row["lateChanges"]
                self.assertEqual(row["crossingFrames"], 0)
                self.assertEqual(len(changes), row["lateFrames"])
                self.assertEqual(len(changes), int(name.startswith("Web") and row["schedule"] == "tap"))
                for sample in changes:
                    self.assertLess(550, sample["afterLiftMs"])
                    self.assertLess(sample["afterLiftMs"], row["settledMs"])
                    index = int(name == "WebRepeat")
                    self.assertEqual(sample["strip"], index)
                    source, final, mask = strips[index].transpose(1, 0, 2)
                    np.testing.assert_array_equal(mask, 255*(abs(source-final) > 15))
                    y, x = np.nonzero(mask)
                    self.assertEqual(sample["pixels"], len(x))
                    self.assertEqual(sample["outsideGuide"], np.count_nonzero(x >= 124))
                    self.assertEqual(sample["bounds"], [230+x.min(), 24+y.min(), 1+np.ptp(x), 1+np.ptp(y)])
                    self.assertGreater(len(x), 105)
                    self.assertEqual(sample["outsideGuide"], (102, 104)[index])

    def test_early_recovery_in_both_launch_orders(self):
        folder = default.parents[1] / "clock/presented"
        before, after = [json.loads((folder / name / "results.json").read_bytes())
                         for name in ("ink", "recovery")]
        grid = json.loads((folder / "recovery/grid.json").read_bytes())
        self.assertEqual(grid["previousWebGL"]["module"], before["module"])
        self.assertEqual(grid["webgl"]["module"], after["module"])
        self.assertEqual(grid["webgpu"], grid["webgl"])
        self.assertEqual(len(grid["webgl"]["grid"]), 8)
        for old, new in zip(grid["previousWebGL"]["grid"], grid["webgl"]["grid"], strict=True):
            for key in ("hz", "lift", "phase"):
                self.assertEqual(old[key], new[key])
            self.assertEqual(old["drawWidthPx"], 600)
            self.assertLess(new["drawWidthPx"], 600)
            self.assertEqual(round(new["drawWidthPx"]), 600)
            self.assertAlmostEqual(old["afterLiftMs"]-new["afterLiftMs"], 50)
        for name in study["tap_sessions"]:
            for take in after[name]["takes"]:
                self.assertEqual(take["lateFrames"], 0)
                self.assertEqual(take["lateChanges"], [])
                self.assertEqual(take["crossingFrames"], 0)
                tail = take["settling"]
                self.assertLess(tail[0]["afterLiftMs"], 500)
                self.assertGreater(tail[-1]["afterLiftMs"], 650)
                self.assertTrue(all(t["pixels"] <= 105 for t in tail if t["afterLiftMs"] > 550))
            if name.startswith("Web"):
                old, new = [r[name]["takes"][0]["settling"] for r in (before, after)]
                self.assertGreater(min(t["afterLiftMs"] for t in old if not t["outsideGuide"]), 565)
                self.assertLess(min(t["afterLiftMs"] for t in new if not t["outsideGuide"]), 521)
                self.assertTrue(all(not t["outsideGuide"] for t in new if t["afterLiftMs"] > 521))

    def test_returning_plate_stops_resampling_neighbouring_labels(self):
        folder = default.parents[1] / "clock/presented"
        # Compare the two last visible samples, nominally 580 and 700 ms
        # after lift. Exclude Guide (through x 353) to isolate the other
        # two labels and the Search symbol in the rail.
        for index, suffix in enumerate(("Taps", "Repeat")):
            for revised in (False, True):
                root = folder / "after" if revised else folder
                data = json.loads((root / "results.json").read_bytes())
                rows = data["Web" + suffix]["takes"]
                with Image.open(root / (suffix.lower()+".png")) as sheet:
                    rail = np.asarray(sheet, dtype=np.int16).reshape(2, 12, 60, 1180)[:, :, :, 590:940]
                for gesture, row in enumerate(rows):
                    with self.subTest(order=suffix, revised=revised, gesture=row["schedule"]):
                        times = np.asarray(row["previewMs"][-2:]) - row["liftMs"]
                        self.assertTrue(np.allclose(times, [580, 700], atol=20))
                        changed = abs(rail[gesture, -2]-rail[gesture, -1]) > 15
                        count = np.count_nonzero(changed[:, 124:])
                        self.assertEqual(count, 0 if revised or gesture else (96, 105)[index])
                        self.assertEqual(row["crossingFrames"], 0)
                        if revised:
                            self.assertEqual(row["lateFrames"], int(gesture == 0 and index == 0))
                            self.assertLess(row["settledMs"], 570 if not gesture else 440)

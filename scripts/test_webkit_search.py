"""Replay Search rotation and startup receipts and reject incomplete timing evidence without Xcode."""
import json
from pathlib import Path
import runpy
import tempfile
import unittest

from PIL import Image, ImageChops, ImageStat

check = runpy.run_path(str(Path(__file__).with_name("check-webkit-search")))
archive = check["ROOT"] / "evidence/interaction/convergence/search-mobile/compact"


class SearchRotation(unittest.TestCase):
    def report(self, name="phone"):
        return json.loads((archive / "rotation" / (name + ".json")).read_bytes())

    def test_rotated_touch_targets_and_restoration(self):
        phone, pad = self.report(), self.report("pad")
        for report in (phone, pad):
            check["check_rotation"](report)
        self.assertEqual(phone["sha256"], pad["sha256"])
        self.assertEqual(phone["package"], pad["package"])

    def test_rotation_after_dock_handoff(self):
        for name in ("phone", "pad"):
            with self.subTest(name=name):
                folder = archive / "handoff" / name
                rotation = json.loads((folder / "rotation.json").read_bytes())
                portrait = json.loads((folder / "frames.json").read_bytes())
                check["check_rotation"](rotation)
                self.assertEqual(rotation["frames"], self.report(name)["frames"])
                for key in ("model", "runtime", "package", "sha256", "submitted"):
                    self.assertEqual(rotation[key], portrait[key])

    def test_consecutive_rotation_samples_preserve_the_initial_miss(self):
        for name, model in (("phone", "iPhone-17"), ("pad", "iPad-A16")):
            with self.subTest(model=model):
                folder = archive / "ready" / "after" / model
                first = json.loads((folder / "rotation-first.json").read_bytes())
                if name == "phone":
                    with self.assertRaisesRegex(ValueError, "left/right unstable field"):
                        check["check_rotation"](first)
                else:
                    check["check_rotation"](first)
                report = json.loads((folder / "rotation.json").read_bytes())
                layout = json.loads((folder / "frames.json").read_bytes())
                for key in ("model", "runtime", "package", "sha256", "submitted"):
                    self.assertEqual(report[key], layout[key])
                    self.assertEqual(first[key], layout[key])
                check["check_rotation"](report)
                self.assertEqual(report["frames"], self.report(name)["frames"])
                rows = report["samples"]["right"]
                rows[-2]["field"][1] += 0.1
                with self.assertRaisesRegex(ValueError, "missing stable rotation bounds"):
                    check["check_rotation"](report)
                report["samples"]["right"] = rows[-1:]
                with self.assertRaisesRegex(ValueError, "missing stable rotation bounds"):
                    check["check_rotation"](report)

    def test_glass_follows_keyboard_without_a_window_resize(self):
        folder = archive / "handoff" / "viewport"
        for state, count in (("before", 91520), ("after", 0)):
            with self.subTest(state=state), Image.open(folder / f"{state}.png") as pan, \
                    Image.open(folder / f"{state}-resize.png") as aligned:
                self.assertEqual(pan.size, (700, 394))
                self.assertEqual(pan.size, aligned.size)
                diff = ImageChops.difference(pan.convert("RGB"), aligned.convert("RGB"))
                r, g, b = diff.split()
                equal = ImageChops.lighter(r, ImageChops.lighter(g, b)).histogram()[0]
                self.assertEqual(pan.width * pan.height - equal, count)
        for event, position, y in (("95scroll", 95, 343), ("0resize", 0, 153)):
            with self.subTest(event=event), Image.open(folder / f"gpu-{event}.png") as moved, \
                    Image.open(folder / f"gpu-{position}window.png") as aligned:
                diff = ImageChops.difference(moved.convert("RGB"), aligned.convert("RGB"))
                self.assertEqual(diff.getbbox(), (401, y, 470, y + 1))
                self.assertEqual(max(high for _, high in diff.getextrema()), 1)
        for name in ("phone", "pad"):
            rotation = json.loads((folder / f"{name}-rotation.json").read_bytes())
            check["check_rotation"](rotation)
            self.assertEqual(rotation["frames"], self.report(name)["frames"])

    def test_portrait_controls_use_the_same_build_and_return_to_glass(self):
        for name in ("phone", "pad"):
            with self.subTest(name=name):
                folder = archive / "rotation" / name
                portrait = json.loads((folder / "frames.json").read_bytes())
                rotation = self.report(name)
                for key in ("model", "runtime", "package", "sha256", "submitted"):
                    self.assertEqual(portrait[key], rotation[key])
                check["compare_native"](portrait)
                self.assertEqual(portrait["frames"]["returned"]["search"],
                                 rotation["frames"]["returned"]["search"])
                self.assertEqual(portrait["frames"]["typed"]["field"],
                                 rotation["frames"]["upright"]["field"])
                rest = check["resting_search"](folder, portrait, from_strip=True)
                self.assertEqual(rest, json.loads((folder / "rest.json").read_bytes()))
                self.assertTrue(rest["matched"])

    def test_reject_invalid_rotations(self):
        cases = [
            ("right", "field", [584, -89, 280, 44]),
            ("left", "result", [217, 164, 440, 51]),
            ("left", "result", [62, 64, 367, 51]),  # Under the padding above the toolbar.
            ("right", "result", [532, 33, 280, 44]),
            ("portrait", "close", [300, 422, 48, 48]),
            ("upright", "close", None),
            ("right", "close", [820, 33, 44, 44]),
            ("right", "field", [532, 33, 280, 43]),
            ("upright", "result", [20, 126, 362, 51]),
            ("left", "accessory", None),
            ("left", "toolbar", None),
            ("right", "toolbar", [0, 100, 874, 48]),
            ("right", "keyboard", [75, 222, 724, 277]),
            ("chosen", "destination", [-900, 193, 369, 95]),
            ("chosen", "search", None),
            ("returned", "field", [8, 422, 330, 48]),
            ("returned", "keyboard", [0, 590, 402, 226]),
            ("returned", "web", [0, 0, 874, 402]),
        ]
        for state, key, value in cases:
            with self.subTest(state=state, key=key, value=value):
                report = self.report()
                frame = report["frames"][state]
                if value is None:
                    del frame[key]
                else:
                    frame[key] = value
                with self.assertRaises(ValueError):
                    check["check_rotation"](report)

    def test_measure_accessory_during_rotation(self):
        frame = self.report()["frames"]["right"]
        box = frame.pop("accessory")
        check["measure_accessory"]([
            "Search scene right",
            "  Other, 0x11, {{0.0, 110.0}, {874.0, 68.0}}",
            "    Toolbar, 0x12, {{0.0, 120.0}, {874.0, 48.0}}",
        ], {"right": frame})
        self.assertEqual(frame["accessory"], box)


class SearchRestingPixels(unittest.TestCase):
    def test_browser_dock_color_step_and_live_pixels(self):
        # Same interior rectangles on the opaque and rendered crops,
        # including text and symbols. Do not fit or register a new mask.
        for width, box, light, dark in (
            (402, (68, 72, 740, 160), (56.23, 22.95), (15.54, 7.95)),
            (820, (158, 72, 688, 144), (80.75, 41.70), (33.91, 14.20)),
        ):
            for scheme, expected in (("light", light), ("dark", dark)):
                with self.subTest(width=width, scheme=scheme):
                    rendered, changes = [], []
                    for build in ("previous", "latest"):
                        root = archive / "handoff" / build
                        with Image.open(root / f"{width}-{scheme}-before.png") as before, \
                                Image.open(root / f"{width}-{scheme}-after.png") as after:
                            self.assertEqual(before.size, after.size)
                            rendered.append(after.convert("RGB"))
                            change = ImageChops.difference(before.convert("RGB"), rendered[-1])
                            changes.append(round(sum(ImageStat.Stat(change.crop(box)).mean) / 3, 2))
                    self.assertIsNone(ImageChops.difference(*rendered).getbbox())
                    self.assertEqual(tuple(changes), expected)
                    self.assertLess(changes[1], changes[0])

    def test_first_live_frame_is_independent_of_layout(self):
        # Keep both failures and passes in the archive. A working tap and
        # matching control bounds cannot establish first-frame glass.
        for name, solid in (("phone", False), ("pad", True), ("pad-repeat", False),
                            ("viewport/phone", True), ("viewport/phone-repeat", True),
                            ("viewport/pad", False)):
            with self.subTest(name=name):
                folder = archive / "handoff" / name
                device = folder.name.split("-")[0]
                report = json.loads((folder / "frames.json").read_bytes())
                previous = archive / "interruptions" / device / "frames.json"
                self.assertEqual(report["frames"], json.loads(previous.read_bytes())["frames"])
                check["compare_native"](report)
                self.assertEqual(report["submitted"], "Lake Cove")
                rest = check["resting_search"](folder, report, from_strip=True)
                self.assertEqual(rest, json.loads((folder / "rest.json").read_bytes()))
                self.assertEqual(rest["samples"]["start"]["fallbackColor"], solid)
                self.assertFalse(rest["samples"]["returned"]["fallbackColor"])
                self.assertEqual(rest["matched"], not solid)
                startup = json.loads((folder / "startup.json").read_bytes())
                for key in ("model", "runtime", "package", "sha256", "submitted"):
                    self.assertEqual(startup[key], report[key])
                for visit in ("expansion", "submission"):
                    marks = startup[visit]["trace"]["marks"]
                    self.assertEqual(marks["live"] - marks["interactive"],
                                     startup[visit]["intervals"]["interactiveToLive"])

    def test_packaged_search_geometry_and_cold_start_are_separate(self):
        root = check["ROOT"] / "evidence/verification/touch-scale"
        for name, model, count in (("phone", "iPhone-17", 25), ("pad", "iPad-A16", 24)):
            with self.subTest(device=name):
                folder = root / ("search-" + name)
                report = json.loads((folder / "frames.json").read_bytes())
                self.assertEqual(report["package"], "glassloom-892cd4966abbb091")
                self.assertEqual(report["model"], model)
                self.assertEqual(report["submitted"], "Lake Cove")
                self.assertEqual(sum(map(len, report["frames"].values())), count)
                check["compare_native"](report)
                result = check["resting_search"](folder, report, from_strip=True)
                self.assertEqual(result, json.loads((folder / "rest.json").read_bytes()))
                # This is a historical mismatch. Never convert it into
                # evidence for first-frame glass or require it of new builds.
                self.assertTrue(result["samples"]["start"]["fallbackColor"])
                self.assertFalse(result["samples"]["returned"]["fallbackColor"])
                self.assertFalse(result["matched"])

    def test_search_interruption_builds_preserve_layout_across_cold_launches(self):
        # The earlier phone run must remain distinguishable from the
        # successful repeat even though every control rectangle is equal.
        for run in ("cold", "repeat", "phone", "pad"):
            with self.subTest(run=run):
                folder = archive / "interruptions" / run
                reference = archive / "rotation" / ("pad" if run == "pad" else "phone")
                report = json.loads((folder / "frames.json").read_bytes())
                check["compare_native"](report)
                self.assertEqual(report["submitted"], "Lake Cove")
                self.assertEqual(report["frames"], json.loads((reference / "frames.json").read_bytes())["frames"])
                rest = check["resting_search"](folder, report, from_strip=True)
                self.assertEqual(rest, json.loads((folder / "rest.json").read_bytes()))
                self.assertFalse(rest["samples"]["returned"]["fallbackColor"])
                if run == "cold":
                    self.assertTrue(rest["samples"]["start"]["fallbackColor"])
                    self.assertFalse(rest["matched"])
                    continue
                self.assertTrue(rest["matched"])
                startup = json.loads((folder / "startup.json").read_bytes())
                for key in ("package", "sha256", "model", "runtime", "submitted"):
                    self.assertEqual(startup[key], report[key])
                for launch in ("expansion", "submission"):
                    trace = startup[launch]
                    marks = trace["trace"]["marks"]
                    self.assertEqual(marks["live"] - marks["interactive"], trace["intervals"]["interactiveToLive"])

    def test_same_bounds_can_hide_fallback_or_a_changed_surface(self):
        sample = check["resting_search"]
        for model, scale in (("iPhone-17", 3), ("iPad-A16", 2)):
            with self.subTest(model=model), tempfile.TemporaryDirectory() as tmp:
                base = Path(tmp)
                report = dict(model=model, package="test", frames={
                    name: dict(search=[10, 15, 44, 44]) for name in ("start", "returned")})

                def paint(name, color):
                    shot = Image.new("RGB", (70 * scale, 70 * scale), "red" if name == "start" else "black")
                    shot.paste(color, (10 * scale, 15 * scale, 54 * scale, 59 * scale))
                    shot.save(base / (name + ".png"))

                blue = (127, 193, 225)
                paint("returned", blue)
                paint("start", blue)
                self.assertTrue(sample(base, report)["matched"])
                paint("start", (122, 193, 225))
                self.assertFalse(sample(base, report)["matched"])
                for fallback in ((247, 248, 250), (32, 36, 44), (53, 54, 59),
                                 (186, 219, 237), (32, 52, 73)):
                    paint("start", fallback)
                    paint("returned", fallback)
                    result = sample(base, report)
                    self.assertTrue(result["samples"]["start"]["fallbackColor"])
                    self.assertFalse(result["matched"])
                report["frames"]["start"]["search"][0] = -1
                with self.assertRaisesRegex(ValueError, "Invalid start"):
                    sample(base, report)


class WebKitSearchStartupTests(unittest.TestCase):
    def setUp(self):
        self.receipt = json.loads((archive / "timeline/phone.json").read_bytes())
        self.trace = self.receipt["expansion"]["trace"]

    def test_search_launch_programs_and_resting_pixels(self):
        # A late artwork poll can succeed immediately even when the
        # first glass program waited many frames. Replay both visits.
        for device, model in (("phone", "iPhone-17"), ("pad", "iPad-A16")):
            original = json.loads((archive / "handoff" / device / "frames.json").read_bytes())
            for run in ("before", "trial", "trial-repeat", "after"):
                with self.subTest(model=model, run=run):
                    root = archive / "launch" / run / model
                    profile = json.loads((root / "startup.json").read_bytes())
                    layout = json.loads((root / "frames.json").read_bytes())
                    self.assertEqual(layout["frames"], original["frames"])
                    self.assertEqual(profile["model"], model)
                    self.assertEqual(profile["submitted"], "Lake Cove")
                    for key in ("model", "runtime", "package", "sha256", "submitted"):
                        self.assertEqual(profile[key], layout[key])
                    rest = check["resting_search"](root, layout, from_strip=True)
                    self.assertEqual(rest, json.loads((root / "rest.json").read_bytes()))
                    self.assertFalse(rest["samples"]["returned"]["fallbackColor"])
                    check["verify_visits"](profile)
                    for visit in ("expansion", "submission"):
                        trace = profile[visit]["trace"]
                        self.assertEqual(check["startup_metrics"](trace), profile[visit]["intervals"])
                        self.assertEqual(len(check["program_observations"](trace)), 2)
                        self.assertEqual(trace["calls"]["compileShader"]["count"], 4 if run == "before" else 3)
                    if run in ("trial", "after"):
                        rotated = json.loads((root / "rotation.json").read_bytes())
                        self.assertEqual(rotated["sha256"], layout["sha256"])
                        prior = archive / "handoff" / "viewport" / f"{device}-rotation.json"
                        self.assertEqual(rotated["frames"], json.loads(prior.read_bytes())["frames"])
                        check["check_rotation"](rotated)

    def test_replay_archived_timelines(self):
        for device in ("phone", "pad"):
            with self.subTest(device=device), tempfile.TemporaryDirectory() as tmp:
                frames = json.loads((archive / f"{device}.json").read_bytes())
                report = json.loads((archive / f"timeline/{device}.json").read_bytes())
                for test in ("expansion", "submission"):
                    (Path(tmp) / f"{test}-row.trace").write_text(json.dumps(report[test]["trace"]))
                self.assertEqual(check["startup_report"](Path(tmp), frames), report)

    def test_interaction_can_precede_live_glass(self):
        result = check["startup_metrics"](self.trace)
        self.assertLess(result["downMinusLive"], 0)
        self.assertGreater(result["callbacksDuringLink"], 0)
        self.assertLess(self.trace["calls"]["linkPoll"]["busy"], result["lastLinkToFirstStatus"])
        self.assertEqual(result["drawCallbackGap"], 331)

    def program_rows(self):
        # Synthetic per-program observations for an archived aggregate.
        return [
            dict(link=[2883, 2883], status=[4611, 4611, True],
                 poll=dict(first=2883, count=105, busy=2, lastPending=[4591, 4591], ready=[4610, 4610])),
            dict(link=[2883, 2883], status=[4611, 4611, True],
                 poll=dict(first=4610, count=1, busy=0, ready=[4610, 4610])),
        ]

    def test_early_context_still_needs_a_callback_bracketing_the_draw(self):
        # A microtask can start both contexts and finish a warm link
        # before the first animation callback. The draw is at 4643 ms.
        calls = dict(self.trace["calls"], linkPoll=dict(first=2883, last=2883, count=2, busy=0))
        trace = dict(self.trace, callbacks=[4620, 4941], calls=calls)
        with self.assertRaises(ValueError):
            check["startup_metrics"](trace)
        trace["programs"] = self.program_rows()
        for row in trace["programs"]:
            row["poll"] = dict(first=2883, count=1, busy=0, ready=[2883, 2883])
        result = check["startup_metrics"](trace)
        self.assertEqual(result["callbacksDuringLink"], 0)
        self.assertEqual(result["drawCallbackGap"], 321)
        with self.assertRaisesRegex(ValueError, "bracket"):
            check["startup_metrics"](dict(trace, callbacks=[4644, 4941]))
        for stamp in (2584, 2853):
            art = dict(self.trace["calls"]["artContext"], first=stamp, last=stamp)
            with self.assertRaises(ValueError):
                check["startup_metrics"](dict(trace, calls=dict(calls, artContext=art)))

    def test_serial_polls_do_not_charge_the_first_wait_to_the_second_program(self):
        aggregate = check["startup_metrics"](self.trace)
        self.assertEqual(check["program_observations"](self.trace), [])
        rows = self.program_rows()
        trace = dict(self.trace, programs=rows)
        self.assertEqual(check["startup_metrics"](trace), aggregate)
        glass, ink = check["program_observations"](trace)
        self.assertEqual(glass, dict(polls=105, linkToFirstPoll=0, firstPollToReady=1727,
                                     pollBusy=2, readyToStatus=1, statusBusy=0))
        self.assertEqual(ink, dict(polls=1, linkToFirstPoll=1727, firstPollToReady=0,
                                   pollBusy=0, readyToStatus=1, statusBusy=0))
        for broken in (None, [], rows[:1], [rows[0], rows[0]], list(reversed(rows)),
                       [rows[0], {**rows[1], "status": [4611, 4611, False]}]):
            with self.subTest(broken=broken), self.assertRaises(ValueError):
                check["startup_metrics"](dict(trace, programs=broken))
        for change in (dict(count=104), dict(busy=0), dict(first=True), dict(ready=None), dict(ready=[4606, 4610]),
                       dict(lastPending=[4612, 4612]), dict(ready=[4608, 4612])):
            first = dict(rows[0], poll={**rows[0]["poll"], **change})
            with self.subTest(change=change), self.assertRaises(ValueError):
                check["startup_metrics"](dict(trace, programs=[first, rows[1]]))

        # A fence is shared. Without KHR there are no per-program polls.
        calls = {k: v for k, v in self.trace["calls"].items() if k != "linkPoll"}
        trace.update(parallel=False, calls=calls)
        with self.assertRaises(ValueError):
            check["startup_metrics"](trace)
        for row in rows:
            del row["poll"]
        self.assertEqual(check["program_observations"](trace), [dict(statusBusy=0), dict(statusBusy=0)])
        self.assertEqual(check["startup_metrics"](trace), aggregate)

    def test_webgl_flush_and_first_deferred_poll(self):
        # JS can return from flush immediately and still receive its
        # first timer late. Keep the two observed waits separate.
        rows = self.program_rows()
        rows[0]["poll"]["second"] = [3952, 3953]
        flush = dict(first=2883, last=2886, count=1, busy=3, samples=[[2883, 2886]])
        calls = dict(self.trace["calls"], flush=flush)
        trace = dict(self.trace, programs=rows, calls=calls)
        self.assertEqual(check["startup_metrics"](trace), check["startup_metrics"](self.trace))
        glass, ink = check["program_observations"](trace)
        self.assertEqual((glass["flushBusy"], glass["flushToSecondPoll"]), (3, 1066))
        self.assertNotIn("flushBusy", ink)
        for change in (dict(busy=1), dict(count=2), dict(samples=[]), dict(samples=[[2884, 2886]])):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "flush"):
                check["startup_metrics"](dict(trace, calls=dict(calls, flush={**flush, **change})))
        with self.assertRaisesRegex(ValueError, "flush"):
            check["startup_metrics"](dict(trace, calls=self.trace["calls"]))
        for second in (None, [], [2885, 2886], [3952, 3951], [4591, 4592], [3952, 3955]):
            rows[0]["poll"]["second"] = second
            with self.subTest(second=second), self.assertRaises(ValueError):
                check["startup_metrics"](trace)

    def test_two_deferred_programs_do_not_double_count_short_poll_sequences(self):
        rows = self.program_rows()
        rows[0]["poll"] = dict(first=2883, count=2, lastPending=[2883, 2883], busy=1,
                               second=[4591, 4592], ready=[4591, 4592])
        rows[1]["poll"] = dict(first=4592, count=3, lastPending=[4600, 4601], busy=1,
                               second=[4600, 4601], ready=[4610, 4610])
        calls = dict(self.trace["calls"], linkPoll=dict(first=2883, last=4610, count=5, busy=2),
                     flush=dict(first=2883, last=4593, count=2, busy=1, samples=[[2883, 2883], [4592, 4593]]))
        trace = dict(self.trace, programs=rows, calls=calls)
        glass, ink = check["program_observations"](trace)
        self.assertEqual((glass["flushToSecondPoll"], ink["flushToSecondPoll"]), (1708, 7))
        for i in (0, 1):
            poll = rows[i]["poll"]
            previous = poll["second"]
            poll["second"] = [previous[0], previous[0]]
            with self.assertRaisesRegex(ValueError, "second poll"):
                check["startup_metrics"](trace)
            poll["second"] = previous

    def test_validation_waits_and_control_bounds(self):
        for device in ("phone", "pad"):
            original = json.loads((archive / f"{device}.json").read_bytes())
            frames = json.loads((archive / f"draw/{device}-frames.json").read_bytes())
            self.assertEqual(frames["frames"], original["frames"])
            self.assertEqual(frames["submitted"], "Lake Cove")
            report = json.loads((archive / f"draw/{device}.json").read_bytes())
            with tempfile.TemporaryDirectory() as tmp:
                for test in ("expansion", "submission"):
                    trace = report[test]["trace"]
                    intervals = report[test]["intervals"]
                    self.assertAlmostEqual(intervals["setupCheck"] + intervals["frameCheck"],
                                           trace["calls"]["getError"]["busy"])
                    self.assertLessEqual(intervals["frameCheck"], intervals["firstDrawToLive"])
                    (Path(tmp) / f"{test}-row.trace").write_text(json.dumps(trace))
                self.assertEqual(check["startup_report"](Path(tmp), frames), report)

    def test_replay_delayed_webgl_assets(self):
        for device in ("phone", "pad"):
            original = json.loads((archive / f"{device}.json").read_bytes())
            for variant in ("before", "after"):
                with self.subTest(device=device, variant=variant), tempfile.TemporaryDirectory() as tmp:
                    path = archive / "delivery" / variant
                    frames = json.loads((path / f"{device}-frames.json").read_bytes())
                    self.assertEqual(frames["frames"], original["frames"])
                    self.assertEqual(frames["submitted"], "Lake Cove")
                    report = json.loads((path / f"{device}.json").read_bytes())
                    for test in ("expansion", "submission"):
                        trace = report[test]["trace"]
                        (Path(tmp) / f"{test}-row.trace").write_text(json.dumps(trace))
                    self.assertEqual(check["startup_report"](Path(tmp), frames), report)
                    # The second navigation may hit the HTTP cache. Only
                    # require the injected response delays on first launch.
                    cold = report["expansion"]
                    for asset in ("module", "shader"):
                        start, end = cold["trace"][asset]
                        self.assertGreaterEqual(end-start, 800)
                    if variant == "before":
                        self.assertEqual(cold["intervals"]["sourceOverlap"], 0)
                    else:
                        self.assertGreaterEqual(cold["intervals"]["sourceOverlap"], 800)

    def test_reject_invalid_resource_intervals(self):
        source = json.loads((archive / "delivery/after/phone.json").read_bytes())["expansion"]["trace"]
        for name, invalid in [
            ("module", None), ("glsl", []), ("module", [1, 2]),
            ("module", source["module"][::-1]), ("glsl", source["module"][::-1]),
            ("shader", [source["module"][0], source["marks"]["live"]]),
            ("glsl", [float("nan"), 100]),
        ]:
            with self.subTest(name=name, invalid=invalid), self.assertRaises(ValueError):
                check["startup_metrics"]({**source, name: invalid})

    def test_three_simultaneous_downloads(self):
        trace = json.loads((archive / "delivery/after/phone.json").read_bytes())["expansion"]["trace"]
        # A shared module can start before its importer finishes downloading.
        concurrent = {**trace, "glsl": trace["module"]}
        actual = check["startup_metrics"](concurrent)
        self.assertEqual(actual["contextToCompile"], check["startup_metrics"](trace)["contextToCompile"])

    def test_reject_changed_cache_conditions(self):
        source = {"delayMs": 800, "glslDelayMs": 800, "cache": "fresh",
                  "responses": {"module": [200], "glsl": [200], "shader": [200]}}
        check["verify_cache"](source)
        for invalid in [{"delayMs": -1}, {"glslDelayMs": True}, {"cache": "default"},
                        {"responses": {}}, {"responses": {**source["responses"], "glsl": [200, 304]}},
                        {"responses": {**source["responses"], "module": [200, 200]}}]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                check["verify_cache"]({**source, **invalid})

    def test_matched_profiles(self):
        folder = archive / "parallel"
        summary = json.loads((folder / "comparison.json").read_bytes())
        for device, model in (("phone", "iPhone-17"), ("pad", "iPad-A16")):
            original = json.loads((archive / f"{device}.json").read_bytes())
            for side in ("before", "after"):
                source = folder / side / model
                receipt = json.loads((source / "assets.json").read_bytes())
                check["verify_cache"](receipt)
                self.assertEqual(receipt, summary["assets"])
                frames = json.loads((source / "frames.json").read_bytes())
                self.assertEqual(frames["frames"], original["frames"])
                report = json.loads((source / "startup.json").read_bytes())
                with tempfile.TemporaryDirectory() as tmp:
                    for visit in ("expansion", "submission"):
                        trace = report[visit]["trace"]
                        (Path(tmp) / f"{visit}-row.trace").write_text(json.dumps(trace))
                    self.assertEqual(check["startup_report"](Path(tmp), frames), report)
                first = report["expansion"]["trace"]
                for asset in ("module", "glsl", "shader"):
                    start, end = first[asset]
                    self.assertGreaterEqual(end-start, 800)
                if side == "before":
                    self.assertLessEqual(first["module"][1], first["glsl"][0])
                else:
                    spans = [first[key] for key in ("module", "glsl", "shader")]
                    overlap = min(b for _, b in spans) - max(a for a, _ in spans)
                    self.assertGreater(overlap, 750)
                    self.assertEqual(summary["devices"][device]["expansion"]["threeWayOverlapMs"], [0, overlap])

    def test_viewer_rejects_mixed_simulator_runs(self):
        viewer = runpy.run_path(str(Path(__file__).with_name("view-webkit-startup.py")))
        root = archive / "parallel"
        pairs = {key: [viewer["read"](root / side, key, matched=True) for side in ("before", "after")]
                 for key in ("phone", "pad")}
        self.assertEqual(viewer["match_profiles"](pairs), pairs["phone"][0]["assets"])
        tablet = pairs["pad"][1]
        for change in ({"package": pairs["pad"][0]["package"]}, {"sha256": {}},
                       {"runtime": "27.1"}, {"submitted": "Another query"},
                       {"assets": {**tablet["assets"], "glslDelayMs": 0}}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                viewer["match_profiles"]({**pairs, "pad": [pairs["pad"][0], {**tablet, **change}]})
        with self.assertRaisesRegex(ValueError, "separate submission"):
            check["verify_visits"]({**tablet, "submission": tablet["expansion"]})
        # A real layout regression must remain visible in a comparable run.
        frames = tablet["frames"]
        start = {key: box for key, box in frames["start"].items() if key != "search"}
        altered = {**tablet, "frames": {**frames, "start": start}}
        self.assertEqual(viewer["compare"]([tablet, altered])["changedControls"], {"start": ["search"]})

    def test_reject_invalid_error_samples(self):
        source = json.loads((archive / "draw/phone.json").read_bytes())["expansion"]["trace"]
        a, b = source["calls"]["getError"]["samples"]
        for replacement in ([], [a], [b, a], [a, [*b[:2], 1282]], [a, [b[0]-1, *b[1:]]],
                            [[a[0], b[1], 0], b], [a, [b[0], float("nan"), 0]]):
            with self.subTest(samples=replacement), self.assertRaises(ValueError):
                source["calls"]["getError"]["samples"] = replacement
                check["startup_metrics"](source)

    def test_link_poll_requires_extension(self):
        self.trace["parallel"] = False
        with self.assertRaisesRegex(ValueError, "without the extension"):
            check["startup_metrics"](self.trace)

    def test_callback_gap_must_surround_the_draw(self):
        self.trace["callbacks"][-2] = self.trace["calls"]["drawArrays"]["first"] + 1
        with self.assertRaisesRegex(ValueError, "bracket the first draw"):
            check["startup_metrics"](self.trace)

    def test_missing_and_duplicate_launch(self):
        with tempfile.TemporaryDirectory() as tmp:
            for index, reason in enumerate(("Missing launch", "Unexpected startup trace")):
                (Path(tmp) / f"expansion-{index}.trace").write_text(json.dumps(self.trace))
                with self.assertRaisesRegex(ValueError, reason):
                    check["startup_report"](Path(tmp), self.receipt)

    def test_overlapping_navigations(self):
        with tempfile.TemporaryDirectory() as tmp:
            for test in ("expansion", "submission"):
                (Path(tmp) / f"{test}-row.trace").write_text(json.dumps(self.trace))
            with self.assertRaisesRegex(ValueError, "separate submission"):
                check["startup_report"](Path(tmp), self.receipt)

    def test_invalid_startup_evidence(self):
        for path, bad in [
            ("marks.interactive", None), ("marks.pointerdown", 0), ("marks.pointerup", float("nan")),
            ("live.targets", 0), ("live.renderer", "Checking WebGL 2…"), ("shader", [9, 1]),
            ("callbacks", []), ("callbacks", self.trace["callbacks"][:-1]),
            ("callbacks", list(reversed(self.trace["callbacks"]))), ("parallel", 1),
            ("calls.linkProgram.count", 17), ("calls.getError.busy", 100000),
            ("calls.drawArrays.first", self.trace["calls"]["linkStatus"]["first"] - 1),
            ("calls.linkPoll.last", self.trace["marks"]["live"]),
        ]:
            with self.subTest(path=path):
                trace = json.loads(json.dumps(self.trace))
                target = trace
                *fields, key = path.split(".")
                for field in fields:
                    target = target[field]
                target[key] = bad
                with self.assertRaises(ValueError):
                    check["startup_metrics"](trace)

    def test_unobserved_draw_cannot_prove_live_glass(self):
        del self.trace["calls"]["drawArrays"]
        with self.assertRaisesRegex(ValueError, "Incomplete WebGL"):
            check["startup_metrics"](self.trace)


if __name__ == "__main__":
    unittest.main()

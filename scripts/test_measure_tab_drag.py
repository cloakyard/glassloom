"""Movement markers, paired trace clocks and ambiguous contact positions."""
import base64
from copy import deepcopy
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import hashlib
import json
from pathlib import Path
import runpy
from shutil import copytree
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np


reader = runpy.run_path(str(Path(__file__).with_name("measure-tab-drag.py")))


class TabDragTests(unittest.TestCase):
    def test_rim_errors_measure_each_edge_even_when_center_motion_cancels_resizing(self):
        errors = runpy.run_path(str(Path(__file__).with_name("review-tab-turns.py")))['rim_errors']
        pair = dict(before=[10, 2, 72, 45], after=[15, 1, 75, 49])
        self.assertEqual(errors(pair, 50, 80), {
            'center': [4, 2.5], 'width': [8, 5], 'left': [0, 5], 'right': [8, 0],
        })

    def test_width_traces_require_the_original_crop_and_never_replace_a_fit(self):
        attach = runpy.run_path(str(Path(__file__).with_name("review-tab-turns.py")))['attach_widths']
        crop = b'recorded frame'
        sample = dict(file='a.webp', frame=7, scale=3, width=100, cropHeight=60,
                      image=base64.b64encode(crop).decode(), rim=[55, 90])
        reading = dict(file=sample['file'], frame=7, scale=3, left=30, right=270, y=90,
                       center=50, width=80, note='Outer stroke', sha256=hashlib.sha256(crop).hexdigest())
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()):
            path = Path(folder)/'width.json'

            def check(records, *marks):
                path.write_text(json.dumps(records))
                attach(marks, path)

            missing = dict(sample, file='b.webp')
            del missing['rim']
            check([reading], sample, missing)
            self.assertEqual(sample['rim'], [55, 90])
            self.assertEqual(sample['traced'], dict(rim=[50, 80], y=30, note='Outer stroke'))
            self.assertNotIn('traced', missing)
            check([dict(reading, file='b.webp')], missing)
            self.assertNotIn('rim', missing)
            for changes in [dict(frame=6), dict(scale=2), dict(sha256='wrong'), dict(center=51),
                            dict(left=-3, center=44.5, width=91), dict(right=30), dict(y=180),
                            dict(width=79), dict(note=' '), dict(file='absent.webp')]:
                with self.subTest(changes=changes), self.assertRaises(ValueError):
                    check([dict(reading, **changes)], sample)
            with self.assertRaisesRegex(ValueError, 'repeated width'):
                check([reading, reading], sample)
            with self.assertRaisesRegex(ValueError, 'Missing width'):
                check([], sample)

    def test_height_subset_checks_frames_and_bounds_against_matched_clocks(self):
        root = Path(__file__).resolve().parents[1]
        source = root/'evidence/interaction/apple-27/tabs/settling'
        attach = runpy.run_path(str(root/'scripts/review-tab-turns.py'))['attach_heights']
        data = {d: json.loads((source/f'{d}-landings.json').read_text()) for d in ('iPad', 'iPhone')}
        path = source/'height.json'
        with redirect_stdout(StringIO()):
            attach(data, path)
        marked = [r for report in data.values() for r in report['clocks'] if 'vertical' in r]
        self.assertEqual(len(marked), 14)
        row = marked[0]
        row['image'] = "AAAA"
        with self.assertRaisesRegex(ValueError, "Different native recording"):
            attach(data, path)
        del row['image']
        row['after'][1] += 2
        with self.assertRaisesRegex(ValueError, "Web bounds do not match"):
            attach(data, path)
        row['frame'] += 1
        with self.assertRaisesRegex(ValueError, "Invalid native height or frame"):
            attach(data, path)

    def test_height_only_mark_does_not_create_a_horizontal_fit(self):
        root = Path(__file__).resolve().parents[1]
        source = root/'evidence/interaction/apple-27/tabs/settling'
        attach = runpy.run_path(str(root/'scripts/review-tab-turns.py'))['attach_heights']
        data = {d: json.loads((source/f'{d}-landings.json').read_text()) for d in ('iPad', 'iPhone')}
        path = source/'height.json'
        with redirect_stdout(StringIO()):
            original = attach(data, path)
            row = next(r for r in data['iPad']['clocks'] if 'vertical' in r)
            expected = [row['native'][0]-data['iPad']['crop'][0], row['native'][1]]
            self.assertIn(expected, [s['rim'] for s in original])
            row['native'][1] = 0
            with self.assertRaisesRegex(ValueError, 'Invalid native width'):
                attach(data, path)
            del row['native']
            marks = attach(data, path)
        self.assertEqual(len(marks), len(original))
        self.assertEqual(sum(not s['horizontal'] for s in marks), 1)
        self.assertNotIn('vertical', row)
        self.assertNotIn('native', row)
        mark = next(s for s in marks if not s['horizontal'])
        self.assertNotIn('rim', mark)
        self.assertEqual(mark['frame'], row['frame'])
        self.assertTrue(mark['image'])
        with TemporaryDirectory() as folder:
            crops = copytree(source/'height', Path(folder)/'extracted')
            (crops/mark['file']).write_bytes(b'wrong recording')
            with self.assertRaisesRegex(ValueError, 'Different native recording'):
                attach(data, path, crops)
        data['iPad']['clocks'].append(deepcopy(row))
        with self.assertRaisesRegex(ValueError, 'Ambiguous release clock'):
            attach(data, path)
        data['iPad']['clocks'].pop()
        del row['frame']
        with self.assertRaisesRegex(ValueError, 'Unknown or repeated release crop'):
            attach(data, path)

    def test_gpui_and_web_share_clocks_but_keep_independent_bounds(self):
        root = Path(__file__).resolve().parents[1]
        source = root/'evidence/interaction/apple-27/tabs/flick'
        viewer = runpy.run_path(str(root/'scripts/review-tab-turns.py'))
        data = {d: json.loads((source/f'{d}-landings.json').read_text()) for d in ('iPad', 'iPhone')}
        marks = json.loads((source/'height.json').read_text())
        original = deepcopy(marks)
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()):
            study = copytree(source/'gpui', Path(folder)/'study')
            runs = [study/name for name in ('cdd96e24.txt', '93981487.txt')]
            attach = viewer['attach_gpui']
            output = StringIO()
            with redirect_stdout(output):
                attach(data, marks, runs)
            for axis in ('width', 'center', 'right', 'left'):
                totals = [line.split() for line in output.getvalue().splitlines() if line.startswith('GPUI both all '+axis+' ')]
                self.assertEqual(len(totals), 1)
                count = sum(int(line.split()[4]) for line in output.getvalue().splitlines()
                            if not line.startswith('GPUI both ') and line.split()[3] == axis)
                self.assertEqual(int(totals[0][4]), count)
            self.assertEqual([m['after'] for m in marks], [m['after'] for m in original])
            self.assertTrue(all(m['gpui']['after'] != m['after'] for m in marks))
            # A partial trace can back the marked frames but must never
            # leave Web geometry labelled as Rust in the full player.
            self.assertFalse(any('gpui' in row for d in data.values() for row in d['clocks']))
            partial = deepcopy(data)
            for report in partial.values():
                report['clocks'] = [row for row in report['clocks']
                                    if row['sweep'].split('-')[0] in ('fast', 'press', 'flick')
                                    and row['sweep'] not in ('press-first', 'press-last')]
            attach(partial, [], runs)
            for report in partial.values():
                for row in report['clocks']:
                    self.assertEqual('gpui' in row, row['phase'] == 'release')
            first = original[0]
            device, theme, _ = first['file'].split('/')
            clock = next(row for row in partial[device]['clocks']
                         if row['theme'] == theme and row.get('frame') == first['frame'])
            self.assertEqual(clock['gpui'], marks[0]['gpui'])
            sample = runs[1].read_text()
            runs[1].write_text(sample.replace('REPLAY 0 ', 'REPLAY 1 ', 1))
            with self.assertRaisesRegex(ValueError, 'Invalid GPUI bounds'):
                attach(data, marks, runs)
            runs[1].write_text(sample)
            contacts = study/'contacts.txt'
            contacts.write_text(contacts.read_text().replace('check ', 'check 1', 1))
            with self.assertRaisesRegex(ValueError, 'GPUI clock mismatch'):
                attach(data, marks, runs)

    def test_release_guard_keeps_raw_pairs_and_does_not_reject_the_recovery(self):
        for sign in (-1, 1):
            clocks = []
            for i, center in enumerate((200, 201, 200+sign*120, 202)):
                # The two Web readings agree with the false fit. Their
                # values must not affect which native stamp gets screened.
                pair = dict(before=[center, 80], after=[center, 80])
                clocks.append(dict(phase="release", theme="dark", sweep="turn-right",
                                   packet=i, elapsed=.018*(i+1), frame=10+i, direction=1,
                                   native=[center, 80], queued=pair, **pair))
            report = dict(builds=dict(before="a", after="b"), targets=[dict(rect=[0, 0, 65, 36])],
                          clocks=clocks, samples=[], queue=dict(maxMs=80))
            raw = deepcopy(report)
            guard = reader["release_guard"](report)
            self.assertEqual(report, raw)
            self.assertEqual(guard["omitted"], 1)
            self.assertEqual([s["frame"] for s in guard["rejected"]], [12])
            self.assertEqual(guard["phases"]["release"]["used"], 3)
            self.assertEqual(guard["phases"]["release"]["total"], 4)
            queued = guard["queue"]["phases"]["release"]
            self.assertEqual((queued["used"], queued["total"]), (3, 3))
            clocks[2]["after"] = [200, 60]
            del clocks[2]["queued"]
            self.assertEqual(reader["release_guard"](report), guard)

    def test_release_guard_accounts_for_gaps_and_unpaired_native_fits(self):
        def screen(last=.06, **change):
            def point(i, x):
                return dict(theme="light", sweep="press-next", packet=i, phase="release",
                            frame=3*i, elapsed=.02*(i+1), direction=1,
                            native=[x, 90], before=[10, 90], after=[80, 90])
            a, b, c = point(0, 50), point(1, 51), point(2, 200)
            a.update(change)
            c["elapsed"] = last
            b["nativeOnly"] = b.pop("native")
            del b["before"]
            return reader["release_guard"](dict(clocks=[a, b, c], builds=["before", "after"],
                                                targets=[dict(rect=[0, 0, 70, 36])]), landing=True)
        guard = screen()
        self.assertEqual(guard["omitted"], 1)
        self.assertEqual(guard["phases"]["held"]["release"]["used"], 1)
        self.assertEqual(guard["phases"]["held"]["release"]["total"], 3)
        for change in (dict(theme="dark"), dict(sweep="press-back"), dict(phase="press"),
                       dict(native=[160, 90]), dict(native=[350, 90]), dict(last=.16)):
            self.assertEqual(screen(**change)["omitted"], 0)
        with self.assertRaisesRegex(ValueError, "clocks must advance"):
            screen(elapsed=.041)

    def test_guard_requires_recorded_release_clocks(self):
        with self.assertRaisesRegex(ValueError, "recorded clocks"):
            reader["release_guard"]({"clocks": []})
        for extra in (["--json", "out.json"], ["--turns"], ["--landings"]):
            args = ["measure-tab-drag.py", "recording", "a", "b", "--guard-release", *extra]
            with patch("sys.argv", args), redirect_stderr(StringIO()) as errors, self.assertRaises(SystemExit):
                reader["main"]()
            self.assertIn("--guard-release requires", errors.getvalue())

    def landing_fixture(self):
        viewer = runpy.run_path(str(Path(__file__).with_name("review-tab-turns.py")))
        builds = {"before": "a", "after": "b"}
        rows = []
        for theme in ("light", "dark"):
            for name, (initial, _, target) in viewer["landings"].items():
                for packet in (0, 1):
                    index = len(rows)
                    # The two Web models disagree on every frame. Only a
                    # change in the native observation should be flagged.
                    rows.append(dict(theme=theme, sweep=name, packet=packet,
                                     direction=1 if target > initial else -1,
                                     delivered=index*.02, elapsed=.02*(packet+1), frame=index, phase="release",
                                     native=[180 if index == 1 else 60, 95],
                                     before=[60, 95], after=[180, 95]))
        phases = reader["landing_summary"](rows, builds)
        return viewer["review"], dict(builds=builds, clocks=rows, phases=phases, targets=[dict(rect=[0, 0, 90, 50])],
                                      conditions=dict(platform="iOS", scale=3))

    def test_landing_review_flags_native_jumps_without_removing_pairs(self):
        review, report = self.landing_fixture()
        with redirect_stdout(StringIO()):
            checked = review(report, landing=True)
        self.assertEqual([s["frame"] for s in checked["clocks"] if "jump" in s], [1])
        self.assertEqual(checked["phases"]["sweepRelease"]["used"], 40)
        self.assertEqual(checked["phases"]["held"]["release"]["used"], 16)
        report["clocks"][1]["native"][0] = 70
        with self.assertRaisesRegex(ValueError, "Changed press or release"):
            review(report, landing=True)

    def test_landing_review_recomputes_guard_and_keeps_the_flagged_frame_for_inspection(self):
        review, report = self.landing_fixture()
        rows = report["clocks"]
        rows.append(dict(rows[-1], frame=len(rows), delivered=len(rows)*.02, elapsed=.06,
                         packet=2, native=[210, 95]))
        report["phases"] = reader["landing_summary"](rows, report["builds"])
        guard = report["releaseGuard"] = reader["release_guard"](report, landing=True)
        with redirect_stdout(StringIO()):
            checked = review(report, landing=True)
        self.assertEqual([s["packet"] for s in checked["clocks"] if "guardOmit" in s], [2])
        self.assertEqual(guard["phases"]["held"]["release"]["used"], 16)
        self.assertEqual(checked["phases"]["held"]["release"]["used"], 17)
        guard["rejected"].clear()
        with self.assertRaisesRegex(ValueError, "release guard"):
            review(report, landing=True)

    def test_single_slot_warning_does_not_change_guarded_scores_or_flag_the_return(self):
        review, report = self.landing_fixture()
        rows = report["clocks"]
        for packet, x in ((2, 160), (3, 60)):
            rows.append(dict(rows[-1], frame=len(rows), delivered=len(rows)*.02,
                             elapsed=(packet+1)*.02, packet=packet, native=[x, 95]))
        report["phases"] = reader["landing_summary"](rows, report["builds"])
        guard = report["releaseGuard"] = reader["release_guard"](report, landing=True)
        with redirect_stdout(StringIO()):
            review(report, landing=True)
        self.assertEqual(rows[-2]["jump"], 100)
        self.assertNotIn("jump", rows[-1])
        self.assertEqual(guard["omitted"], 0)
        self.assertEqual(guard["phases"], report["phases"])

    def test_consecutive_suspect_fits_do_not_move_the_inspection_reference(self):
        review, report = self.landing_fixture()
        rows = report["clocks"]
        for packet, x in ((2, 210), (3, 160), (4, 62)):
            rows.append(dict(rows[-1], frame=len(rows), delivered=len(rows)*.02,
                             elapsed=(packet+1)*.02, packet=packet, native=[x, 95]))
        report["phases"] = reader["landing_summary"](rows, report["builds"])
        guard = report["releaseGuard"] = reader["release_guard"](report, landing=True)
        with redirect_stdout(StringIO()):
            review(report, landing=True)
        self.assertEqual([s.get("jump") for s in rows[-3:]], [150, 100, None])
        self.assertEqual(guard["omitted"], 1)
        self.assertNotIn("guardOmit", rows[-2])

    def test_marker_uses_the_bar_crop_only_for_the_contact(self):
        for scale in (2, 3):
            rows = np.zeros((3, 300*scale, 3), dtype=np.uint8)
            rows[0, (35+15*6)*scale] = [0, 255, 255]
            rows[1, 20*scale] = [0, 255, 0]
            rows[2, 42*scale:48*scale] = [255, 0, 255]
            self.assertEqual(reader["marker"](rows, scale, 53), (15, 98))
            rows[1, 20*scale] = [255, 0, 0]
            self.assertIsNone(reader["marker"](rows, scale, 53))

    def test_only_one_delivered_coordinate_may_match_within_one_pixel(self):
        points = [dict(x=x) for x in (45, 46, 48, 48)]
        self.assertEqual(reader["match"](points, 45+1/3, 3), 0)
        self.assertIsNone(reader["match"](points, 45.5, 2))
        self.assertIsNone(reader["match"](points, 48, 3))
        self.assertIsNone(reader["match"](points, 56, 2))

    def test_last_turn_marker_is_distinct_from_an_ordinary_sweep(self):
        rows = np.zeros((3, 640, 3), dtype=np.uint8)
        rows[0, (35+36*6)*2] = [0, 255, 255]
        rows[1, 40] = [0, 255, 0]
        rows[2, 42*2:48*2] = [255, 0, 255]
        self.assertIsNone(reader["marker"](rows, 2, 15))
        self.assertEqual(reader["marker"](rows, 2, 15, True), (36, 60))
        rows[0, (35+35*6)*2] = [0, 255, 255]
        self.assertIsNone(reader["marker"](rows, 2, 15, True))

    def test_reversals_keep_the_original_selection_until_lift(self):
        targets = [[0, 36, 66, 36], [66, 36, 130, 36], [196, 36, 66, 36]]
        for name, (initial, start, end) in reader["TURNS"].items():
            old, new = {"selection": initial}, {"selection": end}
            centers = [x+w/2 for x, y, w, h in targets]
            points = [dict(phase="down", x=centers[start], bindings=old, pressMotion=[dict(bindings=old)]),
                      dict(phase="move", bindings=old),
                      dict(phase="up", x=centers[end], bindings=new,
                           releaseMotion=[dict(bindings=new, elapsed=.42)])]
            self.assertEqual(reader["check_turn"](name, points, targets), 1 if end > start else -1)
            points[1]["bindings"] = {"selection": start}
            with self.assertRaisesRegex(ValueError, "selection"):
                reader["check_turn"](name, points, targets)
            points[1]["bindings"] = old
            points[-1]["x"] = centers[start]
            with self.assertRaisesRegex(ValueError, "contact path"):
                reader["check_turn"](name, points, targets)

    def test_press_and_lift_clocks_are_relative_to_independent_deliveries(self):
        # The display clock is measured from delivery, not hardware contact.
        down = dict(x=50, delivered=.012, pressMotion=[dict(elapsed=t) for t in (.02, .1, .11)])
        up = dict(x=12, delivered=.4, releaseMotion=[dict(elapsed=.02*j) for j in range(1, 12)])
        def bounds(samples):
            return [dict(elapsed=p["elapsed"], lens=[8, 0, 22, 16]) for p in samples]
        trace = dict(name="turn-home", press=bounds(down["pressMotion"]), release=bounds(up["releaseMotion"]))
        after = deepcopy(trace)
        after["release"][0]["lens"] = None
        samples = list(reader["side_samples"]([down, up], trace, after, -1))
        self.assertEqual(len(samples), 2 + 9)
        self.assertAlmostEqual(samples[0]["delivered"], .032)
        self.assertAlmostEqual(samples[2]["delivered"], .42)
        self.assertEqual([r["direction"] for r in samples], [1]*2 + [-1]*9)
        self.assertEqual(samples[2]["before"], (19, 22))
        self.assertNotIn("after", samples[2])
        after["release"][0]["elapsed"] += .001
        with self.assertRaisesRegex(ValueError, "release clock"):
            list(reader["side_samples"]([down, up], trace, after, -1))

    def test_sweep_landing_skips_the_stationary_start_and_pairs_both_lenses(self):
        first = dict(x=1, delivered=.01, pressMotion=[dict(elapsed=.02)])
        last = dict(x=9, delivered=.40, releaseMotion=[dict(elapsed=.02), dict(elapsed=.04)])
        visible = dict(elapsed=.02, lens=[4, 0, 8, 10])
        trace = dict(name="sweep-forward", press=[visible], release=[visible, dict(visible, elapsed=.04)])
        revised = deepcopy(trace)
        revised["release"][1]["lens"] = None
        rows = list(reader["side_samples"]([first, last], trace, revised, 1))
        self.assertEqual([r["phase"] for r in rows], ["release", "release"])
        self.assertEqual(rows[0]["before"], (8, 8))
        self.assertNotIn("after", rows[1])
        # A held switch also has a travelling press, with the same sign.
        trace["name"] = revised["name"] = "press-back"
        held = list(reader["side_samples"]([first, last], trace, revised, -1))
        self.assertEqual([(s["phase"], s["direction"]) for s in held],
                         [("press", -1), ("release", -1), ("release", -1)])

    def test_queue_requires_same_movie_coordinates_timestamps_and_builds(self):
        rows = [dict(name=name, drag=[dict(x=45, delivered=.5, lens=[2, 0, 10, 10])],
                     press=[dict(elapsed=.04, skipped=True, lens=None)],
                     release=[dict(elapsed=.12, lens=[3, 0, 12, 10])]) for name in reader["TURNS"]]
        before = {mode: dict(conditions=dict(tabTurnProbe=True, backdrop=mode), targets=[],
                             gestures=[{}]*29+deepcopy(rows), build="old", queuedMs=80)
                  for mode in ("dark", "light")}
        after = deepcopy(before)
        for replay in after.values():
            replay["build"] = "new"
        move = dict(theme="light", sweep="turn-home", direction=1, packet=0, native=[7, 11])
        report = dict(conditions=before["dark"]["conditions"], targets=[], builds=dict(before="old", after="new"),
                      samples=[dict(move, x=45, delivered=.5)], clocks=[
                          dict(move, phase="press", elapsed=.04), dict(move, phase="release", elapsed=.12)])
        reader["pair_queue"](report, before, after)
        phases = report["queue"]["phases"]
        self.assertEqual(phases["press"], dict(used=0, total=1))
        self.assertEqual(phases["drag"]["before"]["centerMAE"], 0)
        self.assertEqual(phases["release"]["after"]["widthMAE"], 1)
        after["light"]["gestures"][29]["press"][0]["elapsed"] += .001
        with self.assertRaisesRegex(ValueError, "press time"):
            reader["pair_queue"](report, before, after)
        after["light"]["build"] = "unrelated"
        with self.assertRaisesRegex(ValueError, "Web builds"):
            reader["pair_queue"](report, before, after)

    def test_same_coordinates_but_different_packet_times_are_rejected(self):
        sweeps = [dict(name=name, drag=[dict(x=45, delivered=.5)]) for name in reader["SWEEPS"]]
        before = dict(conditions={}, targets=[], gestures=[{}]*15+sweeps)
        after = deepcopy(before)
        reader["validate"](before, after)
        after["gestures"][-1]["drag"][0]["delivered"] += .001
        with self.assertRaisesRegex(ValueError, "packets"):
            reader["validate"](before, after)


if __name__ == "__main__":
    unittest.main()

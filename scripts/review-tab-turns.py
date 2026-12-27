#!/usr/bin/env python3
"""Check tab turns or landings and optionally embed SwiftUI crops in an offline review."""
import argparse
import base64
import hashlib
import json
import math
from pathlib import Path
import runpy
from statistics import mean

from PIL import Image

HERE = Path(__file__).resolve().parent
drag = runpy.run_path(str(HERE / 'measure-tab-drag.py'))
trips = drag['TURNS']
landings = {name: (0, 0, 2) if name.endswith("forward") else (2, 2, 0) for name in drag["SWEEPS"]}
landings.update({name: (a, b, b) for name, (a, b) in drag["reader"]["TRIPS"].items()})


def review(report, crops=None, landing=False):
    paths = landings if landing else trips
    samples = [] if landing else report['samples']
    platform = report['conditions']['platform']
    seen = set()
    by_name = {}
    stable = {}
    scale = report['conditions']['scale']
    summarize = drag["landing_summary"] if landing else drag["side_summary"]
    if summarize(report["clocks"], report["builds"]) != report["phases"]:
        raise ValueError("Changed press or release measurements")
    if "queue" in report:
        queue = report["queue"]
        if queue["maxMs"] != 80 or drag["queue_summary"](report) != queue["phases"]:
            raise ValueError("Changed delayed delivery measurements")
        if any("queued" not in s for s in samples):
            raise ValueError("Expected matching drag packets in both delivery modes")
    rejected = {}
    if "releaseGuard" in report:
        guard = drag["release_guard"](report, landing)
        if guard != report["releaseGuard"]:
            raise ValueError("Changed release guard or guarded measurements")
        rejected = {(r["theme"], r["sweep"], r["packet"]): r for r in guard["rejected"]}
        print(f"{platform} paired fits omitted by the release guard = {guard['omitted']}")
    combined = samples + [s for s in report["clocks"] if "native" in s]
    for s in sorted(combined, key=lambda s: s["frame"]):
        theme, name, packet = s['theme'], s['sweep'], s['packet']
        if theme not in ('light', 'dark') or name not in paths or packet < 0:
            raise ValueError('Unexpected packet')
        initial, origin, end = paths[name]
        key = (theme, name)
        phase = s.get('phase', 'drag')
        if landing:
            direction = end-initial
        else:
            direction = origin-initial if phase == 'press' else end-origin
        if (key, phase, packet) in seen or s['direction'] != (1 if direction > 0 else -1):
            raise ValueError('Repeated packet or wrong direction')
        seen.add((key, phase, packet))
        items = by_name.setdefault(key, [])
        if items and (s['delivered'] < items[-1]['delivered'] or s['frame'] <= items[-1]['frame']):
            raise ValueError('Movie frames and delivered clocks disagree')
        # Inspection labels are derived here each time, never trusted from the receipt.
        s.pop("guardOmit", None)
        s.pop("jump", None)
        match = rejected.get((theme, name, packet))
        if phase == "release" and match:
            s["guardOmit"] = match["reason"]
            s["jump"] = round(abs(match["checks"][-1]["deltaPt"]), 2)
            print(f"Inspect {platform} {theme} {name} frame {s['frame']}, {s['guardOmit']}")
        elif phase == "release":
            # A fading rim can be mistaken for text on consecutive frames.
            # Inspect each suspect fit against the last unflagged center,
            # without mistaking the recovery for another jump. Inspection
            # leaves both the raw and continuity-screened scores alone.
            center = s["native"][0]
            jump = abs(center-stable.get(key, center))
            if jump > min(t["rect"][2] for t in report["targets"]):
                s["jump"] = round(jump, 2)
                print(f"Inspect {platform} {theme} {name} frame {s['frame']}, {jump:.2f} pt from last unflagged fit")
            else:
                stable[key] = center
        items.append(s)
        if crops:
            index = tuple(paths).index(name) + (15 if landing else 29)
            label = '' if phase == 'drag' else phase+'-'
            path = crops / theme / f'{index}-{label}{packet}.webp'
            with Image.open(path) as source:
                if source.size != tuple(round(x*scale) for x in report['crop'][2:]):
                    raise ValueError(f'Wrong scale for {path}')
                source.load()
            s['image'] = base64.b64encode(path.read_bytes()).decode('ascii')
    if landing:
        if len(by_name) != 2*len(paths) or not all(
                any(s["phase"] == "release" for s in items) for items in by_name.values()):
            raise ValueError("Expected every landing in both appearances")
        report["samples"] = []
        return report
    if len({(s['theme'], s['sweep']) for s in samples}) != 2*len(trips):
        raise ValueError('Expected all eight paths in both appearances')
    if set(report["summary"]) != {"light", "dark", "all", "reversals", "continuations", *trips}:
        raise ValueError("Missing turn comparison")
    for key, stored in report['summary'].items():
        if key in ('light', 'dark'):
            rows = [s for s in samples if s['theme'] == key]
        elif key == 'all':
            rows = samples
        else:
            names = {'reversals': tuple(trips)[:6], 'continuations': tuple(trips)[6:]}.get(key, (key,))
            rows = [s for s in samples if s['sweep'] in names]
        result = drag['reader']['summary'](rows, report['builds'])
        if result['used'] > stored['total'] or result != dict(stored, total=len(rows)):
            raise ValueError(f'Changed {platform} measurements for {key}')
    return report


def attach_heights(data, path, crops=None):
    """Match the vertical marks by recording time, independently of the horizontal fit."""
    available = {}
    for device, study in data.items():
        for row in study['clocks']:
            row.pop('vertical', None)
            if row['phase'] == 'release' and all(k in row for k in ('frame', 'before', 'after')):
                index = 15 + tuple(landings).index(row['sweep'])
                filename = f"{device}/{row['theme']}/{index}-release-{row['packet']}.webp"
                if filename in available:
                    raise ValueError(f'Ambiguous release clock for {filename}')
                available[filename] = (study, row)
    marked = json.loads(path.read_text())
    if not marked:
        raise ValueError('Missing height observations')
    for sample in marked:
        filename = sample['file']
        if filename not in available:
            raise ValueError(f'Unknown or repeated release crop {filename}')
        study, row = available.pop(filename)
        origin, _, width, height = study['crop']
        scale = study['conditions']['scale']
        top, bottom = sample['top'], sample['bottom']
        if (row['frame'] != sample['frame'] or row['sweep'] != sample['sweep']
                or round(1000*row['elapsed'], 2) != sample['ms'] or scale != sample['scale']
                or not 0 <= top < bottom <= height*scale or not 0 <= sample['x'] < width*scale
                or round((bottom-top)/scale, 2) != sample['height']):
            raise ValueError(f'Invalid native height or frame for {filename}')
        crop = path.parent/'height'/filename
        with Image.open(crop) as image:
            if image.size != (width*scale, height*scale):
                raise ValueError(f'Wrong height crop size for {filename}')
            image.load()
        raw = crop.read_bytes()
        encoded = base64.b64encode(raw).decode('ascii')
        if (('image' in row and row['image'] != encoded)
                or (crops and 'image' not in row and (crops/filename).read_bytes() != raw)):
            raise ValueError(f'Different native recording for {filename}')
        vertical = dict(native=[top/scale, bottom/scale], note=sample['note'])
        for key in ('before', 'after'):
            x, y, w, h = sample[key]
            center, span = row[key]
            if (not all(map(math.isfinite, (x, y, w, h, center, span))) or w <= 0 or not 0 <= y < y+h <= height
                    or abs(x+w/2+origin-center) > .001 or abs(w-span) > .001):
                raise ValueError(f'Web bounds do not match {key} for {filename}')
            vertical[key] = [y, y+h]
        # Keep the horizontal player and its sample population unchanged.
        if 'native' in row:
            row['vertical'] = vertical
            center, span = row['native']
            if not math.isfinite(center) or not math.isfinite(span) or span <= 0:
                raise ValueError(f'Invalid native width for {filename}')
            sample['rim'] = [center-origin, span]
        else:
            sample.pop('rim', None)
        sample.pop('traced', None)
        sample.update(image=encoded, horizontal='native' in row, width=width, cropHeight=height)
    paired = sum(s['horizontal'] for s in marked)
    print(len(marked), 'manual height checks,', paired, 'with horizontal fits')
    return marked


def attach_widths(marks, path):
    """Keep independently traced edges separate from the automated fits."""
    available = {s['file']: s for s in marks}
    readings = json.loads(path.read_text())
    if not readings:
        raise ValueError('Missing width observations')
    for reading in readings:
        filename = reading['file']
        sample = available.pop(filename, None)
        if sample is None:
            raise ValueError(f'Unknown or repeated width crop {filename}')
        scale = sample['scale']
        left, right, y = reading['left'], reading['right'], reading['y']
        center, width = (left+right)/(2*scale), (right-left)/scale
        if (reading['frame'] != sample['frame'] or reading['scale'] != scale
                or reading['sha256'] != hashlib.sha256(base64.b64decode(sample['image'])).hexdigest()
                or not 0 <= left < right <= sample['width']*scale
                or not 0 <= y < sample['cropHeight']*scale
                or round(width, 2) != reading['width']
                or round(center, 2) != reading['center']
                or not reading['note'].strip()):
            raise ValueError(f'Invalid native width or frame for {filename}')
        sample['traced'] = dict(rim=[center, width], y=y/scale, note=reading['note'])
    print(len(readings), 'manual width checks')


def rim_errors(pair, center, width):
    """Absolute errors for two model boxes in the same coordinate system as the rim."""
    return {
        'center': [abs(x+w/2-center) for x, _, w, _ in pair.values()],
        'width': [abs(w-width) for _, _, w, _ in pair.values()],
        'left': [abs(x-(center-width/2)) for x, _, _, _ in pair.values()],
        'right': [abs(x+w-(center+width/2)) for x, _, w, _ in pair.values()],
    }


def attach_gpui(data, marks, paths):
    """Pair GPUI model bounds by the exact same delivered release packets."""
    before, after = paths
    if before.parent != after.parent or before.stem == after.stem:
        raise ValueError('Use two different GPUI runs from the same contact study')
    clocks = {}
    for device, report in data.items():
        for row in report['clocks']:
            if row['phase'] == 'release':
                row.pop('gpui', None)
                i = 15 + tuple(landings).index(row['sweep'])
                clocks[f"{device}/{row['theme']}/{i}-release-{row['packet']}.webp"] = report, row
    inputs = (before.parent / 'contacts.txt').read_text().splitlines()
    checks = [line for line in inputs if line.startswith('check ')]
    results = [p.read_text().splitlines() for p in paths]
    paired = {}
    replayed = []
    errors = {}

    def record(filename, row, metrics):
        group = filename.split('/')[0], row['sweep'].split('-')[0]
        scores = errors.setdefault(group, {})
        for metric, values in metrics.items():
            scores.setdefault(metric, []).append(values)

    for i, (check, a, b) in enumerate(zip(checks, *results, strict=True)):
        _, time, index, _, name = check.split()
        report, row = clocks.pop(name)
        if int(index) != i or float(time) != row['delivered']:
            raise ValueError(f'GPUI clock mismatch at {name}')
        x0, y0, _, height = report['crop']
        pair = paired[name] = {}
        replayed.append((row, pair))
        for key, line in [('before', a), ('after', b)]:
            tag, number, *values = line.split()
            center, w, h, x, y = map(float, values)
            if (tag != 'REPLAY' or int(number) != i or w <= 0
                    or not all(map(math.isfinite, (center, w, h, x, y)))
                    or abs(x+w/2-center) > .001 or not 0 <= y-y0 < y-y0+h <= height):
                raise ValueError(f'Invalid GPUI bounds at {name}')
            pair[key] = [x-x0, y-y0, w, h]
        if 'native' in row:
            center, width = row['native']
            record(name, row, rim_errors(pair, center-x0, width))
    # A partial replay can still drive the marked crops. Only offer a
    # second trace in the landing player if every release clock is paired.
    if not clocks:
        for row, pair in replayed:
            row['gpui'] = pair
    for mark in marks:
        pair = mark['gpui'] = paired[mark['file']]
        record(mark['file'], mark, {'height': [abs(box[3]-mark['height']) for box in pair.values()]})
        if 'traced' in mark:
            readings = rim_errors(pair, *mark['traced']['rim'])
            record(mark['file'], mark, {'traced '+key: value for key, value in readings.items()})
    # Pool individual frames. Groups with missing fits must not carry
    # the same weight as a group with a full set of observations.
    totals = {}
    for scores in errors.values():
        for metric, pairs in scores.items():
            totals.setdefault(metric, []).extend(pairs)
    errors['both', 'all'] = totals
    for (device, gesture), scores in errors.items():
        for metric, samples in scores.items():
            print('GPUI', device, gesture, metric, len(samples), 'MAE', *[round(mean(v), 3) for v in zip(*samples)])
    return [before.stem, after.stem]


def export_player(output, template, payload):
    encoded = json.dumps(payload, separators=(',', ':'), allow_nan=False)
    output.write_text((HERE / template).read_text().replace('__STUDY__', encoded.replace('<', r'\u003c')))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('receipts', type=Path)
    parser.add_argument('--crops', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--landings', action='store_true', help='Show sweeps and holds recorded with --landings --crops')
    parser.add_argument('--heights', type=Path, help='Check and display a marked subset of release heights')
    parser.add_argument('--widths', type=Path, help='Check edges traced independently on the same marked frames')
    parser.add_argument('--height-output', type=Path, help='Export every marked frame, including height-only observations')
    parser.add_argument('--gpui', nargs=2, type=Path, metavar=('BEFORE', 'AFTER'),
                        help='Check GPUI traces for marked frames and complete landing replays')
    args = parser.parse_args()
    if args.heights and not args.landings:
        parser.error('Use --heights with --landings')
    if args.widths and not args.heights:
        parser.error('Provide --heights for the traced widths')
    if args.gpui and not args.landings:
        parser.error('Use --gpui with --landings')
    if args.height_output and not args.heights:
        parser.error('Provide --heights for the height review')
    if args.height_output and args.height_output == args.output:
        parser.error('Choose separate files for the two players')
    if bool(args.crops) != bool(args.output):
        parser.error('Provide both --crops and --output, or neither to check measurements')
    data = {}
    kind = 'landings' if args.landings else 'turns'
    for device, os in [('iPad', 'iPadOS'), ('iPhone', 'iOS')]:
        record = json.loads((args.receipts / f'{device}-{kind}.json').read_text())
        if 'clocks' not in record:
            parser.error("Record the matched frames with --crops or --guard-release")
        if record['conditions']['platform'] != os or (data and data['iPad']['builds'] != record['builds']):
            raise ValueError('Device or Web builds differ')
        data[device] = review(record, args.crops and args.crops/device, args.landings)
        print(device, len(record['samples']), 'matched moves and',
              sum('native' in s for s in record['clocks']), 'matched press and release frames')
    if ("queue" in data["iPad"]) != ("queue" in data["iPhone"]):
        raise ValueError("Different delivery modes across devices")
    if ("releaseGuard" in data["iPad"]) != ("releaseGuard" in data["iPhone"]):
        raise ValueError("Different release guards across devices")
    marks = attach_heights(data, args.heights, args.crops) if args.heights else []
    if args.widths:
        attach_widths(marks, args.widths)
    gpui = attach_gpui(data, marks, args.gpui) if args.gpui else None
    if args.height_output:
        export_player(args.height_output, 'tab-heights.html', dict(marks=marks, builds=data['iPad']['builds'], gpui=gpui))
    if args.output:
        payload = dict(devices=data, paths=landings if args.landings else trips, landing=args.landings)
        if gpui and all('gpui' in r for d in data.values() for r in d['clocks'] if r['phase'] == 'release'):
            payload['gpui'] = gpui
        export_player(args.output, 'tab-turns.html', payload)


if __name__ == '__main__':
    main()

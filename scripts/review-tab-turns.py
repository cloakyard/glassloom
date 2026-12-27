#!/usr/bin/env python3
"""Check the recorded turn pairs and optionally embed their SwiftUI crops in an offline review."""
import argparse
import base64
import json
from pathlib import Path
import runpy

from PIL import Image

HERE = Path(__file__).resolve().parent
drag = runpy.run_path(str(HERE / 'measure-tab-drag.py'))
trips = drag['TURNS']


def review(report, crops=None):
    samples = report['samples']
    platform = report['conditions']['platform']
    seen = set()
    by_name = {}
    scale = report['conditions']['scale']
    if drag["side_summary"](report["clocks"], report["builds"]) != report["phases"]:
        raise ValueError("Changed press or release measurements")
    if "queue" in report:
        queue = report["queue"]
        if queue["maxMs"] != 80 or drag["queue_summary"](report) != queue["phases"]:
            raise ValueError("Changed delayed delivery measurements")
        if any("queued" not in s for s in samples):
            raise ValueError("Expected matching drag packets in both delivery modes")
    combined = samples + [s for s in report["clocks"] if "native" in s]
    for s in sorted(combined, key=lambda s: s["frame"]):
        theme, name, packet = s['theme'], s['sweep'], s['packet']
        if theme not in ('light', 'dark') or name not in trips or packet < 0:
            raise ValueError('Unexpected packet')
        initial, origin, end = trips[name]
        key = (theme, name)
        phase = s.get('phase', 'drag')
        direction = origin-initial if phase == 'press' else end-origin
        if (key, phase, packet) in seen or s['direction'] != (1 if direction > 0 else -1):
            raise ValueError('Repeated packet or wrong direction')
        seen.add((key, phase, packet))
        items = by_name.setdefault(key, [])
        if items and (s['delivered'] < items[-1]['delivered'] or s['frame'] <= items[-1]['frame']):
            raise ValueError('Movie frames and delivered clocks disagree')
        items.append(s)
        if crops:
            index = tuple(trips).index(name) + 29
            label = '' if phase == 'drag' else phase+'-'
            path = crops / theme / f'{index}-{label}{packet}.webp'
            with Image.open(path) as source:
                if source.size != tuple(round(x*scale) for x in report['crop'][2:]):
                    raise ValueError(f'Wrong scale for {path}')
                source.load()
            s['image'] = base64.b64encode(path.read_bytes()).decode('ascii')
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('receipts', type=Path)
    parser.add_argument('--crops', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if bool(args.crops) != bool(args.output):
        parser.error('Provide both --crops and --output, or neither to check measurements')
    data = {}
    for device, os in [('iPad', 'iPadOS'), ('iPhone', 'iOS')]:
        record = json.loads((args.receipts / f'{device}-turns.json').read_text())
        if record['conditions']['platform'] != os or (data and data['iPad']['builds'] != record['builds']):
            raise ValueError('Device or Web builds differ')
        data[device] = review(record, args.crops and args.crops/device)
        print(device, len(record['samples']), 'matched moves and',
              sum(s['used'] for s in record['phases'].values()), 'matched press and release frames')
    if ("queue" in data["iPad"]) != ("queue" in data["iPhone"]):
        raise ValueError("Different delivery modes across devices")
    if args.output:
        template = (HERE / 'tab-turns.html').read_text()
        encoded = json.dumps(dict(devices=data, paths=trips), separators=(',', ':'), allow_nan=False)
        args.output.write_text(template.replace('__STUDY__', encoded.replace('<', r'\u003c')))


if __name__ == '__main__':
    main()

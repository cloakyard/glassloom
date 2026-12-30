#!/usr/bin/env python3
"""Run the public label APIs against an offscreen Metal frame with the real desktop shader."""
import argparse
from collections import defaultdict
import fcntl
import json
import os
from pathlib import Path
import runpy
import subprocess

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def capture(out, short, adaptive=False):
    inspect = runpy.run_path(str(ROOT / 'scripts/inspect-macos.py'))
    cache = inspect['CACHE']
    build = inspect['CARGO']
    cache.mkdir(exist_ok=True, parents=True)
    workspace = cache / 'workspace'
    source = workspace / 'crates/glassloom/examples/luminance.rs'
    with (cache / 'lock').open('a') as lock, (out / 'build.log').open('wb') as log:
        fcntl.flock(lock, fcntl.LOCK_EX)
        inspect['prepare'](inspect['sources']()[1], log)
        source.write_bytes((ROOT / 'reference/luminance-metal.rs').read_bytes())
        try:
            obj = out / 'appearance.o'
            subprocess.run(['xcrun', 'clang', '-c', ROOT / 'reference/luminance-metal.m', '-o', obj], check=True)
            subprocess.run(['cargo', 'rustc', '--locked', '-p', 'glassloom', '--example', 'luminance',
                            '--target-dir', build, '--config', 'profile.dev.package.png.opt-level=2',
                            '--config', 'profile.dev.package.fdeflate.opt-level=2',
                            '--', '-C', f'link-arg={obj}'], cwd=workspace,
                           stdout=log, stderr=log, check=True)
        finally:
            source.unlink(missing_ok=True)
        for theme in ('Light', 'Dark'):
            dest = out / theme
            dest.mkdir()
            env = dict(os.environ, GLASS_OUT=str(dest))
            env.pop('GLASS_QUICK', None)
            if short:
                env['GLASS_QUICK'] = '1'
            flags = ['--adaptive'] if adaptive else []
            subprocess.run([build / 'debug/examples/luminance', theme, *flags],
                           env=env, check=True, stdout=log, stderr=log)
            result = json.loads((dest / 'frames.json').read_bytes())
            print(result['info'], len(result['frames']), flush=True)


def luminance(colors):
    encoded = colors.astype(np.float64) / 255
    linear = np.where(encoded <= .04045, encoded / 12.92, ((encoded + .055) / 1.055) ** 2.4)
    return linear @ np.array([.2126, .7152, .0722])


def compare_tones(info, rows, baseline):
    previous = json.loads((baseline / info["appearance"] / 'frames.json').read_bytes())
    if previous["info"] != info or len(previous["frames"]) != len(rows):
        raise ValueError("Adaptive and baseline runs require the same device, layout and case count")
    counts = dict(dark=0, light=0, opaque=0, changedInk=0, optOutMatches=0)
    for row, original in zip(rows, previous["frames"]):
        plain = {k: v for k, v in row.items() if k not in ("ink", "materialDark")}
        if plain != {k: v for k, v in original.items() if k != "ink"}:
            raise ValueError(f"Different baseline case {original}")
        if row["ink"][1] != original["ink"][0]:
            raise ValueError(f"Local opt-out changed ink {row}")
        counts["optOutMatches"] += 1
        counts["changedInk"] += row["ink"][0] != row["ink"][1]
        expected = None
        if not row["opaque"]:
            # Each cell starts with fresh history. Independently decode the
            # supplied sRGB channels in double precision before averaging.
            colors = [row["host"], row["right"]] if row["mixed"] else [row["host"]]
            rgb = np.array([list(c.to_bytes(3, 'big')) for c in colors])
            expected = bool(luminance(rgb).mean() < 0.101)
        if row["materialDark"] is not expected:
            raise ValueError(f"Unexpected material tone {row}")
        counts["opaque" if expected is None else "dark" if expected else "light"] += 1
    return counts


def compare_pixels(original, actual):
    if original.shape != actual.shape:
        raise ValueError("Mismatched label dimensions")
    for start in range(0, len(original), 64):
        before = original[start:start + 64]
        after = actual[start:start + 64]
        if not np.array_equal(before, after):
            index = start + int(np.flatnonzero((before != after).any(axis=(1, 2, 3)))[0])
            raise ValueError(f'Local opt-out pixels changed at row {index}')
    return len(actual) * actual.shape[1] * actual.shape[2]


def grade(folder, short, baseline=None):
    data = json.loads((folder / 'frames.json').read_bytes())
    info, rows = data['info'], data['frames']
    scale = info['scale']
    if (info['appearance'] != folder.name or info['increasedContrast']
            or info['reducedTransparency'] or scale not in (1, 2)):
        raise ValueError(f'Expected standard contrast and transparency on a 1x or 2x display, got {info}')
    if any(("materialDark" in row) != bool(baseline) for row in rows):
        raise ValueError("Use --adaptive-against only for a capture with adaptive material enabled")
    comparison = compare_tones(info, rows, baseline) if baseline else None
    cells = np.memmap(folder / 'labels.rgba', np.uint8, mode='r').reshape(
        len(rows), 3, 20 * scale, 50 * scale, 4)
    if baseline:
        # Require the local opt-out to reproduce the standard label and glass.
        raw = baseline / folder.name / 'labels.rgba'
        original = np.memmap(raw, np.uint8, mode='r').reshape(cells.shape)
        comparison["optOutPixels"] = compare_pixels(original[:, 1], cells[:, 2])
    # Find fully covered pixels using opposite ink polarities on Clear.
    def mask(host, ink):
        index = next(i for i, row in enumerate(rows)
                     if row['active'] and row['strength'] == row['backing'] == 0
                     and not row['opaque'] and row['right'] is None and row['host'] == host)
        if rows[index]['ink'][0] != ink:
            raise ValueError(f'Unexpected mask reference {rows[index]}')
        return (cells[index, 1, :, :, :3] == ink).all(axis=-1)

    core = mask(0, 255) & mask(0xffffff, 0)
    count = int(core.sum())
    if count < 50 * scale ** 2:
        raise ValueError(f'Only {count} fully covered pixels')
    groups = defaultdict(list)
    seen = set()
    for row, picture in zip(rows, cells):
        key = tuple(row[k] for k in ('host', 'right', 'offset', 'active', 'strength', 'backing', 'opaque', 'mixed'))
        if key in seen:
            raise ValueError(f'Duplicate frame {row}')
        seen.add(key)
        ink, default = row['ink']
        if ink not in (0, 255) or default not in (0, 255):
            raise ValueError(row)
        # Compare actual glyph interiors, including the comparison label,
        # against the public APIs' selected colors.
        if (not (picture[1, :, :, :3][core] == ink).all()
                or not (picture[2, :, :, :3][core] == default).all()):
            raise ValueError(f'Unexpected rendered ink {row}')
        face = luminance(picture[0, :, :, :3][core]) + .05
        black, white = float(face.min() / .05), float(1.05 / face.max())
        if row['opaque']:
            group = 'opaque'
        elif row['right'] is not None:
            group = 'mixed' if row['mixed'] else 'leftHintOnly'
        elif row['backing']:
            group = 'backed'
        else:
            group = 'uniform'
            # Only here does the unhinted label always have the same
            # underlying material as the blank after resolving the pair.
            if not baseline:
                groups['appearanceOnly'].append(white if default else black)
        groups[group].append(white if ink else black)

    expected = dict(uniform=170 if short else 2660, backed=340, opaque=620, mixed=1350,
                    leftHintOnly=1350, appearanceOnly=170 if short else 2660)
    if baseline:
        del expected['appearanceOnly']
    if {name: len(values) for name, values in groups.items()} != expected:
        raise ValueError('Incomplete background matrix')
    results = {}
    for group, scores in groups.items():
        below = sum(score < 4.5 for score in scores)
        results[group] = dict(cases=len(scores), minimum=round(min(scores), 4), below=below)
        if below and group not in ('appearanceOnly', 'leftHintOnly'):
            raise ValueError(f'{info["appearance"]} {group} failed {results[group]}')
    report = dict(info=info, fullyCoveredPixelsPerLabel=count, results=results)
    if comparison is not None:
        report["adaptive"] = comparison
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path, help='new capture directory or existing directory for --grade-only')
    parser.add_argument('--quick', action='store_true', help='skip the extended grayscale sweep')
    parser.add_argument('--keep', action='store_true', help='keep raw pixel data for regrading')
    parser.add_argument('--grade-only', action='store_true', help='regrade a capture saved with --keep')
    parser.add_argument('--report', type=Path, help='write a copy of the summary here')
    parser.add_argument('--adaptive-against', type=Path, metavar='BASELINE',
                        help='enable the global material policy and compare per-label opt-outs to a standard run')
    args = parser.parse_args()
    if args.adaptive_against and not all(
            (args.adaptive_against / theme / 'labels.rgba').is_file() for theme in ('Light', 'Dark')):
        parser.error("Use --adaptive-against with a standard capture saved using --keep")
    if not args.grade_only:
        args.out.mkdir(exist_ok=False, parents=True)
        capture(args.out.resolve(), args.quick, bool(args.adaptive_against))
    folders = [args.out / theme for theme in ('Light', 'Dark')]
    report = dict(quick=args.quick, minimumRequired=4.5, runs=[grade(f, args.quick, args.adaptive_against) for f in folders])
    payload = json.dumps(report, indent=2) + '\n'
    (args.report or args.out / 'contrast.json').write_text(payload)
    print(payload, end='')
    if not (args.keep or args.grade_only):
        for folder in folders:
            (folder / 'labels.rgba').unlink()


if __name__ == '__main__':
    main()

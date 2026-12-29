#!/usr/bin/env python3
"""Verify native viewport geometry before comparing safe-area backgrounds."""
import argparse
import json
from pathlib import Path
import runpy
import subprocess
import sys

import numpy as np
from studio_capture import rgb

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / 'evidence/verification/safe-area/visibility'
PHASES = ('coldHidden', 'automatic', 'hidden', 'soft', 'hideSoft', 'hideTop',
          'hideBottom', 'hard', 'hideHard', 'restored')
SCALES = {'mac': 2, 'iPhone-17': 3, 'iPad-A16': 2}
THEMES = ('light', 'dark')


def capture(out):
    import fcntl

    out.mkdir(parents=True)
    native = ROOT / "reference/interaction"
    inspector = runpy.run_path(str(ROOT / "scripts/inspect-macos.py"))
    cache = inspector["CACHE"]
    cache.mkdir(exist_ok=True)
    with (cache / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        example = "crates/glassloom/examples/edge_replay.rs"
        _, files = inspector["sources"]({example: ROOT / "reference/edge-study/EdgeReplay.rs"})
        files["crates/glassloom/src/button_access.m"] += b"\n" + (native / "EdgeAppearance.m").read_bytes()
        inspector["prepare"](files, sys.stderr)
        command = ["cargo", "build", "--locked", "--quiet", "-p", "glassloom", "--example",
                   "edge_replay", "--message-format=json-render-diagnostics"]
        messages = subprocess.check_output(command, text=True, cwd=cache / "workspace").splitlines()
        binary, = [m["executable"] for m in map(json.loads, messages)
                   if m.get("executable") and m["target"]["name"] == "edge_replay"]
        for theme in THEMES:
            (out / theme).mkdir()
            data = subprocess.check_output([binary, theme], cwd=out / theme, timeout=90)
            (out / theme / "frames.json").write_bytes(data)


def sample(pixels, scale):
    assert pixels.shape == (320*scale, 352*scale, 3), pixels.shape
    return [pixels[:, (88*k+6)*scale:(88*k+10)*scale].mean(axis=(1, 2)).round().astype(int).tolist()
            for k in range(4)]


def extract(base):
    entries = []
    for chart in ('original', 'alternate'):
        alt = chart == 'alternate'
        top, bottom = (72, 60) if alt else (56, 44)
        for device, scale in SCALES.items():
            for theme in THEMES:
                folder = base / chart / device / theme
                lines, states = {}, []
                for phase in PHASES:
                    row = json.loads((folder / (phase + '.json')).read_text())
                    assert row['scale'] == scale and row['dark'] == (theme == 'dark'), folder
                    assert not any(row[k] for k in ('reduced', 'contrast', 'motion')), folder
                    frames = row['frames']
                    assert frames['bounds'][2:] == [352, 320], row
                    for k in range(4):
                        a = top if k & 1 else 0
                        b = bottom if k & 2 else 0
                        assert frames[f'{k}content'] == [88*k, -190+(a-b)/2, 88, 720], row
                        assert frames.get(f'{k}top') == ([88*k, 0, 88, a] if a else None), row
                        assert frames.get(f'{k}bottom') == ([88*k, 320-b, 88, b] if b else None), row
                    states.append(row)
                    lines[phase] = sample(rgb(folder / (phase + '.png')), scale)
                assert all(row == states[0] for row in states), folder
                entries.append(dict(device=device, theme=theme, alternate=alt, scale=scale,
                                    os=row['os'], frames=frames, lines=lines))
    return entries


def check_visibility(row):
    # Geometry, content and bars must be stationary throughout the style changes.
    scale = row['scale']
    lines = {name: np.array(values) for name, values in row['lines'].items()}
    bare = lines['hidden']
    for name in ('coldHidden', 'automatic', 'restored'):
        assert np.array_equal(lines[name], bare), (row['device'], name)
    for name in ('hard', 'soft'):
        assert np.array_equal(lines[name][0], bare[0])
        for pane in (1, 2, 3):
            for bit, band in [(1, slice(0, 40*scale)), (2, slice(-40*scale, None))]:
                delta = np.abs(lines[name][pane, band] - bare[pane, band])
                if pane & bit:
                    assert delta.mean() > 5, (pane, name)
                else:
                    assert not delta.any(), (pane, name)
    for name, style, top, bottom in [('hideSoft', 'soft', True, True), ('hideHard', 'hard', True, True),
                                     ('hideTop', 'soft', True, False), ('hideBottom', 'soft', False, True)]:
        expected = lines[style].copy()
        if row['device'] != 'mac':
            if top:
                expected[:, :160*scale] = bare[:, :160*scale]
            if bottom:
                expected[:, 160*scale:] = bare[:, 160*scale:]
        assert np.array_equal(lines[name], expected), (name, row['device'])


def grade(refs, frames):
    # Compare the 2x Metal pass to the 2x iPad directly. No resampling.
    results = []
    for theme in THEMES:
        folder = frames / theme
        runs = json.loads((folder / 'frames.json').read_text())
        expected = {f'{chart}-{mode}-{style}.png'
                    for chart in ('original', 'alternate')
                    for mode in ('desktop', 'touch', 'overrideDesktop', 'overrideTouch')
                    for style in ('soft', 'hard', 'hidden', 'hideTop', 'hideBottom')}
        assert {r['file'] for r in runs} == expected and len(runs) == len(expected)
        for r in runs:
            assert r['appearance'].lower() == theme and r['scale'] == 2
            assert not r['contrast'] and not r['reduced']
        for alt, chart in enumerate(('original', 'alternate')):
            refs2 = {r['device']: r for r in refs if r['alternate'] == bool(alt) and r['theme'] == theme}
            top, bottom = (72, 60) if alt else (56, 44)
            for name in ('soft', 'hard', 'hidden', 'hideTop', 'hideBottom'):
                def read(mode):
                    return rgb(folder / f'{chart}-{mode}-{name}.png')
                ipad_baseline = None
                for mode in ('desktop', 'touch'):
                    pixels = read(mode)
                    assert np.array_equal(pixels, read('override' + mode.title())), (mode, name)
                    actual = np.array(sample(pixels, 2))
                    for device in ('mac', 'iPad-A16'):
                        if device == 'mac' and name in ('hideTop', 'hideBottom'):
                            continue  # macOS keeps the explicit soft style on both edges.
                        ref = np.array(refs2[device]['lines'][name])
                        diff = abs(actual - ref)
                        bands = np.concatenate([diff[[1, 3], :2*(top+36)],
                                                diff[[2, 3], -2*(bottom+36):]], axis=1)
                        mean = round(float(bands.mean()), 3)
                        if name == 'hidden':
                            assert bands.max() <= 1, (theme, name, mode, device)
                        elif device == 'iPad-A16':
                            if mode == 'desktop':
                                ipad_baseline = bands.sum()
                            else:
                                assert bands.sum() < ipad_baseline, (chart, theme, name, mean)
                                assert bands.max() <= (130 if name == 'hard' else 65), (chart, theme, name)
                        if (mode, device) in [('desktop', 'mac'), ('touch', 'iPad-A16')]:
                            assert mean < (2 if mode == 'desktop' else 12), (chart, theme, mode, name, mean)
                        results.append(dict(theme=theme, chart=chart, style=name, mode=mode, reference=device,
                                            pixels=bands.size, mean=mean, peak=int(bands.max())))
    return results


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run without -O to verify the samples')
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--write', action='store_true')
    mode.add_argument('--capture', type=Path)
    args = parser.parse_args()
    if args.capture:
        capture(args.capture.resolve())
    refs = extract(STUDY)
    lines = STUDY / 'lines.json'
    for row in refs:
        check_visibility(row)
    scores = grade(refs, args.capture or STUDY / 'metal')
    if args.write:
        lines.write_text(json.dumps(refs, separators=(',', ':')) + '\n')
        (STUDY / 'metal.json').write_text(json.dumps(scores, indent=2) + '\n')
    else:
        assert json.loads(lines.read_text()) == refs
        assert json.loads((STUDY / 'metal.json').read_text()) == scores
    print(len(refs)*10, 'native frames, 80 Metal frames,', len(scores), 'edge comparisons')
    for style in ['soft', 'hard']:
        for mode in ['desktop', 'touch']:
            subset = [s for s in scores if s['reference'] == 'iPad-A16' and s['mode'] == mode and s['style'] == style]
            print(style, mode, round(sum(s['mean']*s['pixels'] for s in subset)/sum(s['pixels'] for s in subset), 3))

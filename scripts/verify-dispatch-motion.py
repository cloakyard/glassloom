#!/usr/bin/env python3
"""Compare painted Dispatch grip positions with held inputs and native action frames."""
import argparse
import json
from pathlib import Path
import shutil

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SAVED = ROOT / 'evidence/verification/dispatch-replay/motion'
STEPS = (
    'start',
    'open:310:153:wait:130:catch:Read full:-128:-21',
    'hold:wait:320',
    'drag:move:352:250',
    'release:release:352:250:wait:315',
    'expand:end:wait:315',
    'shrink:home:wait:55:catch:Read full:-128:-21',
    'again:wait:300',
    'move:move:352:200',
    'interrupt:escape:wait:300',
    'late:release:352:75:wait:300',
    'cancel:escape:wait:125',
    'done:wait:310',
)


def require(test, detail):
    if not test:
        raise ValueError(detail)


def grade(rows, atlas):
    require([s['step'] for s in rows] == [s.split(':')[0] for s in STEPS], 'Unexpected step order')
    require(atlas.shape == (1024, len(rows) * 208, 3), 'Expected 104 pt columns at 2x')
    centers = {}
    picked = {}
    for row, crop in zip(rows, np.split(atlas, len(rows), axis=1)):
        name = row['step']
        require(row['scale'] == 2 and not row['contrast'] and not row['reduced'], name)
        state = row['state']
        showing = name not in ('start', 'done')
        require(state['sheet'] is showing and not state['cover'], name + ' presentation')
        detent = {'release': 350, 'expand': 456}.get(name, 176)
        require(state['detent'] == detent, name + ' detent')
        # The selected inbox row also uses blue, but the grip spans 60 pt.
        mask = np.max(np.abs(crop.astype(np.int16) - [24, 126, 250]), axis=2) <= 24
        width = mask.sum(axis=1)
        y = np.flatnonzero((width >= 110) & (width <= 122))
        read = [n for n in row['ax'] if n['label'] == 'Read full']
        if not showing:
            require(not read and not y.size, name + ' retained sheet content')
            continue
        require(len(y) in (7, 8, 9) and np.all(np.diff(y) == 1), name + ' grip height')
        x = np.flatnonzero(mask[y].any(axis=0))
        require(abs(len(x) - 120) <= 2 and abs(x.mean() - 103.5) <= 1, name + ' grip width')
        center = (y[0] + y[-1] + 1) / 4
        require(len(read) == 1 and abs(read[0]['frame'][1] - center - 21) <= 0.5,
                name + ' accessible action moved independently of the grip')
        centers[name] = float(center)
        if name in ('open', 'shrink'):
            px, py = row['hold']
            require(px == 352 and abs(py - center) <= 0.5, name + ' missed the painted grip')
            picked[name] = py
    require(350 < centers['open'] < 490 and 70 < centers['shrink'] < 350, 'Missed moving entry')
    require(350 < centers['cancel'] < 490, 'Missed exit frame')
    for name, expected in {'hold': picked['open'], 'drag': 250, 'release': 176,
                           'expand': 70, 'again': picked['shrink'], 'move': 200,
                           'interrupt': 350, 'late': 350}.items():
        require(abs(centers[name] - expected) <= 0.5, name + ' position')
    return centers


def verify(folder, archive=None):
    results = {}
    if archive:
        archive.mkdir(parents=True)
        shutil.copyfile(folder / 'host.txt', archive / 'host.txt')
    for theme in ('light', 'dark'):
        source = folder / theme
        rows = json.loads((source / 'states.json').read_bytes())
        require(all(row['appearance'] == theme.title() for row in rows), theme)
        if (source / 'grips.png').exists():
            with Image.open(source / 'grips.png') as img:
                atlas = np.asarray(img.convert('RGB'))
        else:
            strips = []
            for step in STEPS:
                with Image.open(source / (step.split(':')[0] + '.png')) as img:
                    require(img.size == (1408, 1024), 'Wrong window size')
                    strips.append(np.asarray(img.crop((600, 0, 808, 1024)).convert('RGB')))
            atlas = np.concatenate(strips, axis=1)
        results[theme] = grade(rows, atlas)
        if archive:
            dest = archive / theme
            dest.mkdir()
            shutil.copyfile(source / 'states.json', dest / 'states.json')
            Image.fromarray(atlas).save(dest / 'grips.png')
    if archive:
        require(verify(archive) == results, 'Archive changed measurements')
    return results


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--capture', type=Path)
    parser.add_argument('--archive', type=Path)
    args = parser.parse_args()
    if args.capture:
        import control_replay
        control_replay.capture(args.capture, 'dispatch', '\n'.join(STEPS))
    print(json.dumps(verify(args.capture or SAVED, args.archive), indent=2))

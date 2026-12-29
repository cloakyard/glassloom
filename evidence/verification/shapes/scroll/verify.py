"""Regrade the shape path and scroll samples without opening a browser."""
import json
from pathlib import Path
import runpy
import sys

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
study = runpy.run_path(str(HERE.parents[3] / 'scripts' / 'verify-shapes.py'))
SIZES = [[128, 64], [96, 64], [65, 64], [64, 64], [64, 65], [64, 80], [44, 80], [120, 44], [128, 64]]


def check_scroll(rows, home, origin, touch=False):
    frames = [row for row in rows if row[0] == 'frame']
    assert len(frames) >= 4, 'Short scroll recording'
    for _, _, offset, y in frames:
        assert abs(offset+y-origin) < .1, 'Lens drifted relative to the document'
    assert all(x[1] < y[1] and x[2] <= y[2] for x, y in zip(frames, frames[1:])), 'Reversal or invalid clock'
    events = [row for row in rows if row[0] != 'frame']
    assert all(row[3] is True for row in events)
    if not touch:
        assert [row[0] for row in events] == ['wheel']
        assert abs(frames[-1][2] - home - 112) < .1
        return
    assert [row[0] for row in events] == ['pointerdown', 'touchstart', 'pointercancel', 'touchend']
    assert all(row[4] == 'lens' for row in events)
    start, end = events[1], events[-1]
    assert abs(end[5] - start[5] - 224) < 1 and abs(start[6] - end[6] - 120) < 1
    assert start[2] == home and end[2] > home
    tail = [row[2] for row in frames if row[1] > end[1]]
    assert len(set(tail)) >= 4 and len(set(tail[-3:])) == 1 and tail[-1] - end[2] >= 16, 'Missing inertia'
    return {'lift': end[2], 'inertia': tail[-1] - end[2], 'stop': tail[-1],
            'positionsAfterLift': len(set(tail)), 'maxGapMs': round(max(np.diff([row[1] for row in frames])), 2)}


def overlap(native, actual):
    score = float((native & actual).sum() / (native | actual).sum())
    assert score > .96, f'Low overlap {score}'
    return round(score, 5)


def grade(root):
    assert json.loads((root/'sizes.json').read_text()) == SIZES
    assert (root/'swiftui.txt').read_text().strip()
    assert any('/shapes.astro' in path for path in json.loads((root/'scripts.json').read_text()))
    masks = {}
    for scale in (1, 2):
        with Image.open(root/f'swiftui-{scale}.png') as native:
            assert native.size == (152*scale, 96*scale*len(SIZES))
            masks[scale] = np.split(np.asarray(native.convert('L')) > 127, len(SIZES))
    results = {}
    for engine in ('chromium', 'firefox', 'webkit'):
        for theme in ('light', 'dark'):
            for s in (1, 2):
                path = root/f'{engine}-{theme}-{s}'
                run = json.loads((path/'trace.json').read_text())
                assert (run['engine'], run['theme'], run['scale']) == (engine, theme, s)
                assert run['os'] and run['version'] and run['reduced'] == (theme == 'dark')
                assert run['renderer'].startswith('WebGL 2' if engine == 'firefox' else 'WebGPU')
                assert run['tab'] in ('Tab', 'Alt+Tab')
                assert run['frames'] == [[(152-w)/2, (96-h)/2, w, h] for w, h in SIZES]
                home = run['home']
                states = run['states']
                top = states['size-0']['clip']['y']
                origin = top + 16 + home
                assert states['size-0']['scroll'] == home
                for name, reading in states.items():
                    assert reading['active'] and not reading['artwork']
                    assert reading['mode'] == ('Opaque' if name.startswith('solid') else run['renderer'])
                    assert abs(reading['clip']['y'] + reading['scroll'] - home - top) < .1
                def image(name):
                    with Image.open(path/(name+'.png')) as im:
                        assert im.size == (152*s, 96*s)
                        return np.asarray(im.convert('RGB'), dtype=np.int16)
                initial = image('size-0')
                report = results[path.name] = {'iou': [], 'sameScaleIoU': []}
                for i in range(len(SIZES)):
                    tile = image('size-'+str(i))
                    assert np.array_equal(tile[0, 0], [31, 92, 117])
                    # The desktop comparator measures the lighter face, excluding its dark shadow.
                    aligned = tile if s == 2 else tile.repeat(2, 0).repeat(2, 1)
                    face = study['glass_mask'](aligned, 92, theme, str(i), 'default')
                    same = face if s == 2 else face[::2, ::2]
                    report['iou'].append(overlap(masks[2][i], face))
                    report['sameScaleIoU'].append(overlap(masks[s][i], same))
                for name in ('wheel', 'returned', 'size-8'):
                    assert np.array_equal(image(name), initial), (path.name, name)
                assert states['wheel']['scroll'] == home + 112 and states['returned']['scroll'] == home
                check_scroll(run['wheel'], home, origin)
                if engine == 'chromium':
                    assert not np.array_equal(image('solid'), initial)
                    for key, state in [('pan', 'stopped'), ('opaque', 'solid-stopped')]:
                        report[key] = check_scroll(run[key], home, origin, True)
                        assert report[key]['stop'] == states[state]['scroll']
                    assert abs(report['pan']['stop'] - report['opaque']['stop']) <= 2
                    for name in ('stopped', 'after-touch', 'restored'):
                        assert np.array_equal(image(name), initial), (path.name, name)
                    for name in ('solid-stopped', 'solid-returned'):
                        assert np.array_equal(image(name), image('solid'))
                    for name in ('after-touch', 'solid-returned', 'restored'):
                        assert states[name]['scroll'] == home
    return results


def check_repeat(path):
    runs = list(map(json.loads, path.read_text().splitlines()))
    assert [row['opaque'] for row in runs] == [False, True, True, False] * 2
    for row in runs:
        pointer = row['pointer']['contacts'][0]
        assert pointer['matched'] and pointer['pointerEnd'] == 'pointercancel'
        assert pointer['touchEnd'] == 'touchend'
        assert pointer['start'][1] - pointer['latestTouch'][2] == 120
        frames = row['trace']
        assert frames[-1][1] - frames[0][1] > 120
        assert all(a[1] <= b[1] for a, b in zip(frames, frames[1:])), 'Reversal in unpaced repeat'


if __name__ == '__main__':
    scores = grade(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE)
    if len(sys.argv) == 1:
        check_repeat(HERE/'host.jsonl')
        assert scores == json.loads((HERE/'results.json').read_text())
    print(json.dumps(scores, indent=2))

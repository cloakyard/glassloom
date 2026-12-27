"""Regrade or capture paired ordered wheel trials of the Metal backdrop planner."""
from pathlib import Path
import json
import os
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / 'scripts'))
from frame_study import environment
from paired_frames import paired_cases, run_study, check_receipts
from ordered_depth import measure


def sequence():
    return paired_cases([(w, mode, hz) for w in (1920, 3840)
                         for mode in ('independent', 'shared') for hz in (120, 60)])


def capture(path, binary, width, mode, hz):
    env = dict(os.environ, GLASS_FRAME_DRAWABLES="3", GLASS_FRAME_PACING="standard",
               GLASS_FRAME_WHEEL="1", GLASS_FRAME_LAYER="ordered", GLASS_FRAME_LINK="0",
               GLASS_EXP_PRESENT="default")
    subprocess.run([binary, "--frame-study", path.resolve(), str(width), "24", mode, str(hz)],
                   env=env, check=True, timeout=40, cwd=ROOT)
    data = json.loads(path.read_text())
    if data.get("interrupted"):
        raise InterruptedError(path.name)
    data["case"] = dict(width=width, count=24, mode=mode, hz=hz)
    path.write_text(json.dumps(data, separators=(",", ":")) + "\n")


def verify(folder):
    hashes = check_receipts(folder, sequence)
    rows, work, conditions = [], {}, None
    for name, order, width, mode, hz, build in sequence():
        data = json.loads((folder / name).read_text())
        if conditions is None:
            conditions = environment(data)
        assert environment(data) == conditions, name
        r = measure(data, width, mode, hz, 3)
        assert r['order_valid'] and not r['missing_callbacks'], name
        assert r['lenses'] == (24 if mode == 'independent' else 3), name
        key = (build, width, mode)
        counts = (r['copies'], r['pixels_per_draw'])
        assert work.setdefault(key, counts) == counts, name
        expected = {
            (1920, 'independent'): ((8, 884736), (1, 552960)),
            (3840, 'independent'): ((8, 811008), (1, 476160)),
            (1920, 'shared'): ((3, 1575936), (3, 1492992)),
            (3840, 'shared'): ((3, 1400832), (3, 1234944)),
        }
        assert counts == expected[width, mode][build == 'after'], (name, counts)
        warm = {int(-row['x'] / data['scale']) for row in data['drawables'] if row.get('presented')}
        rows.append(dict(order=order, build=build, warmup_missing=sorted(set(range(1, 25)) - warm), **r))
    summary = []
    for width in (1920, 3840):
        for mode in ('independent', 'shared'):
            assert work['after', width, mode][1] < work['before', width, mode][1]
            for hz in (120, 60):
                for build in ('before', 'after'):
                    group = [r for r in rows if (r['width'], r['mode'], r['target_hz'], r['build']) ==
                             (width, mode, hz, build)]
                    assert len(group) == 2
                    gpu, enqueue = [[r[m] for r in group] for m in ('first_gpu_p95_ms', 'queue_to_screen_p95_ms')]
                    summary.append(dict(width=width, mode=mode, hz=hz, build=build,
                                        passes=group[0]['copies'], pixels=group[0]['pixels_per_draw'],
                                        shown=sum(r['presented'] for r in group), gpu=gpu, enqueue=enqueue))
    return dict(probes=hashes, conditions=conditions, summary=summary, runs=rows)


if __name__ == "__main__":
    results = run_study(__doc__, sequence, capture, verify)
    for row in results['summary']:
        print(row)

"""Paired release study of speculative repeat work during 60 and 120 Hz animation."""
import json
import os
from pathlib import Path
from statistics import median
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / 'scripts'))
from frame_study import capture_case, grade, check_pacing, p95
from paired_frames import paired_cases, run_study, verify_runs

# Both builds use the identical 450 ms startup timer and triple buffering.
def sequence():
    return paired_cases([(w, mode, hz) for w, mode in ((1920, 'independent'), (3840, 'shared'))
                         for hz in (60, 120)])


def capture(path, binary, width, mode, hz):
    os.environ['GLASS_EXP_PRESENT'] = 'default'
    capture_case(path, binary, width, 24, mode, hz)


def measure(t, width, mode, hz):
    check_pacing(t, 'standard')
    row = grade(t, width, 24, mode, hz)
    records = t['drawables']
    work = {(r['lenses'],r['copies'],r['copied_pixels']) for r in records}
    assert len(work) == 1
    lenses, copies, pixels = work.pop()
    assert (lenses, copies, pixels) == {(1920,'independent'):(24,1,552960),
                                        (3840,'shared'):(3,3,1234944)}[width,mode]
    presented = set()
    submitted = set()
    repeated = []
    warm = []
    measured = []
    for r in records:
        assert r.get('policy', 'default') == 'default'
        assert 'presented' in r, 'missing drawable callback'
        i = int(-r['x']/t['scale'])
        if r['presented']:
            presented.add(i)
        if i <= 24:
            warm.append(r)
        else:
            measured.append(r)
            if i in submitted:
                repeated.append(r)
        submitted.add(i)
    assert len(measured) == row['submissions']
    assert len(measured)-len(repeated) == 120-row['unsubmitted']
    return dict(**row, lenses=lenses, copies=copies, pixels_per_draw=pixels,
                pre_input=t.get('pre_input'), warm_missing=sorted(set(range(1,25))-presented),
                warm_repeated=len(warm)-len(set(range(1,25)) & submitted),
                warm_gpu_ms=round(sum(r['gpu_ms'] for r in warm),4),
                repeated=len(repeated), repeated_updates=[int(-r['x']/t['scale']) for r in repeated],
                repeated_gpu_ms=round(sum(r['gpu_ms'] for r in repeated),4),
                total_gpu_ms=round(sum(r['gpu_ms'] for r in measured),4),
                all_updates_gpu_ms=round(sum(r['gpu_ms'] for r in records),4),
                drawable_wait_p95_ms=p95([r['drawable_wait_ms'] for r in measured]))


def verify(root):
    result = verify_runs(root, sequence, measure)
    for group in ('forward','reverse'):
        for hz in (60,120):
            for width in (1920,3840):
                pair=[r for r in result['runs'] if (r['order'],r['target_hz'],r['width'])==(group,hz,width)]
                assert len(pair)==2 and pair[0]['pixels_per_draw']==pair[1]['pixels_per_draw']
    return result


if __name__ == '__main__':
    result = run_study(__doc__, sequence, capture, verify)
    for hz in (60,120):
        for build in ('before','after'):
            rows=[r for r in result['runs'] if r['target_hz']==hz and r['build']==build]
            fields=['repeated','warm_repeated','repeated_gpu_ms','total_gpu_ms','all_updates_gpu_ms','presented',
                    'over_budget','estimated_missed_slots','idle_submissions']
            print(hz, build, json.dumps({f:round(sum(r[f] for r in rows),4) for f in fields}),
                  'warm misses',sum(len(r['warm_missing']) for r in rows),
                  'median window p95',round(median(r['latency_p95_ms'] for r in rows),4))

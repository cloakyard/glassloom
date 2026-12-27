"""Read final positions independently of the first image of each pair."""
from collections import Counter
import json
from math import ceil, isfinite
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent


def times(values):
    assert all(isfinite(t) and t >= 0 for t in values)
    if not values:
        return dict(count=0)
    return dict(count=len(values), median_ms=round(median(values), 3),
                p95_ms=round(sorted(values)[ceil(.95*len(values))-1], 3),
                maximum_ms=round(max(values), 3))


def study(folder):
    data = json.loads((folder/'results.json').read_text())
    assert data['independent_processes'] == 8 and not data['capture_outside']
    report = {}
    for app in ('swiftui', 'layer'):
        runs = {k: v for k, v in data['runs'].items() if k.split('/')[1] == app}
        assert len(runs) == 4 and all(not v['outside'] for v in runs.values())
        pulses = [t for r in runs.values() for t in r['pulses']]
        assert len(pulses) == 36 and all(t['idle_ms'] >= 2000 for t in pulses)
        totals = {}
        report[app] = totals
        for stage in (['stream', 'metal'] if app == 'layer' else ['stream']):
            first = Counter(t[stage]['first'] for t in pulses)
            settled = times([t[stage]['settled_ms'] for t in pulses if t[stage]['settled']])
            totals[stage] = dict(first=dict(first), settled=settled)
        if app == 'swiftui':
            continue

        attempts, retries, recovered, sweep = [], [], [], {}
        for key, run in runs.items():
            raw = json.loads((folder/key/'timeline.json').read_text())
            active = [r for r in raw['drawables'] if 1 <= r['step'] <= 384]
            visible = {r['step'] for r in active if r['presented_ms'] > 0}
            sweep[key] = dict(submissions=len(active), displayed=len(visible),
                              missing=sorted(set(range(1, 385))-visible))
            for t in run['pulses']:
                last = t['step'] + int(t['minimum_gap_ms'] is not None)
                frames = [r for r in raw['drawables'] if r['step'] == last]
                assert frames and all(r['transaction'] == 0 for r in frames)
                shown = [(r['presented_ms'], i) for i, r in enumerate(frames, 1) if r['presented_ms'] > 0]
                stamp, attempt = min(shown)
                event = raw['events'][last-1]['ms']
                assert round(stamp-event, 3) == t['metal']['settled_ms']
                attempts.append(attempt)
                if frames[0]['presented_ms'] == 0:
                    # The first drawable was skipped. Compare its callback
                    # with the next encode, even if that retry was in flight.
                    retries.append(frames[1]['encoded_ms'] - frames[0]['callback_ms'])
                    recovered.append(stamp-event)
        totals['first_displayed_submission'] = dict(Counter(attempts))
        totals['after_first_skipped'] = times(recovered)
        totals['already_retrying_at_callback'] = sum(t < 0 for t in retries)
        totals['callback_to_next_encode'] = times([t for t in retries if t >= 0])
        totals['pulse_draws'] = sum(t[k]['submissions'] for t in pulses
                                    for k in ('initial_draw', 'follow_up_draw') if k in t)
        totals['idle_repeats_after_sweep'] = sum(r['restart']['idle_repeats'] for r in runs.values())
        totals['sweep'] = sweep
    return report


if __name__ == '__main__':
    print(json.dumps({name: study(ROOT/name) for name in ('pulses', 'fast-pulses')}, indent=2))

"""Run python3 evidence/performance/button-lift/measure.py in the checkout.

These are GPUI controller requests at fixed input and display times, not
delivered frames, a rendered image comparison, power or wall timings.
A contact starts at zero. See work.rs for the event times in microseconds.
"""
import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
BEFORE = '6b3e896e9'
AFTER = 'dce312446'


def recorded_contacts(*, include_holdout=False):
    records = []
    root = HERE.parents[1] / 'interaction/apple-27/buttons'
    studies = ['retaps/initial', 'retaps', 'retaps/validation', 'retaps/brief', 'dwell', 'transitions']
    if include_holdout:
        studies.append('retaps/holdout')
    for study in studies:
        for device in ['phone', 'tablet']:
            for mode in ['light', 'dark']:
                name = f'{study}/{device}-{mode}'
                groups = json.loads((root / f'{name}.json').read_text())['groups']
                assert len(groups) == (9 if study.startswith('retaps') else 18)
                assert sum(len(group['taps']) for group in groups) == 18
                for i, group in enumerate(groups):
                    times = [round(tap[event] * 1000) for tap in group['taps'] for event in ('down', 'up')]
                    assert times[0] == 0 and times == sorted(times)
                    records.append(' '.join([f'{name}/{i}', *map(str, times[1:])]))
    return '\n'.join(records)


def run(revision, records):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        shutil.copy(HERE / 'work.rs', root)
        for name in ['spring', 'button/pressure']:
            path = f'crates/glassloom/src/{name}.rs'
            source = (Path(path).read_bytes() if revision == 'current' else
                      subprocess.check_output(['git', 'show', f'{revision}:{path}']))
            (root / Path(path).name).write_bytes(source)
        subprocess.run(['rustc', '--edition=2024', 'work.rs'], cwd=root, check=True)
        out = subprocess.check_output([root / 'work'], input=records, text=True)
    ticks, events, requests = [], [], {}
    for line in out.splitlines():
        if line.startswith('requests '):
            _, name, hz, held, release = line.split()
            requests[name, hz] = int(held), int(release)
        elif line.startswith('tick '):
            ticks.append(line)
        else:
            events.append(line)
    return ticks, events, requests


def compare(before, after, records=''):
    ticks, events, old = run(before, records)
    matched, turns, new = run(after, records)
    if not old or not ticks or ticks != matched or not events or events != turns or old.keys() != new.keys():
        raise RuntimeError('Scheduled pose or analytical state mismatch')
    counts = {}
    recorded = {}
    record_ticks = sum('/' in line for line in ticks)
    record_turns = sum('/' in line for line in events)
    for (name, hz), (held, release) in old.items():
        revised, returned = new[name, hz]
        if revised > held or returned != release:
            raise RuntimeError(f'Extra hold requests or changed return for {name} at {hz} Hz')
        if '/' in name:
            study = name.rsplit('/', 2)[0]
            total = recorded.setdefault(hz, {}).setdefault(study, [0, 0, 0])
            for i, n in enumerate([held, revised, release]):
                total[i] += n
        else:
            counts.setdefault(hz, {})[name] = [held, revised, release]
    return dict(before=before, after=after, matchedScheduledTicks=len(ticks)-record_ticks,
                matchedEventStates=len(events)-record_turns, columns=['heldBefore', 'heldAfter', 'releaseBoth'],
                controllerRequestsByHz=counts,
                recorded=dict(sequences=len(records.splitlines()), matchedScheduledTicks=record_ticks,
                              matchedEventStates=record_turns, controllerRequestsByHz=recorded))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--before', default=BEFORE)
    parser.add_argument('--after', default=AFTER)
    parser.add_argument('--include-holdout', action='store_true', help='Also replay the December 28 simulator launches')
    args = parser.parse_args()
    print(json.dumps(compare(args.before, args.after, recorded_contacts(include_holdout=args.include_holdout)), indent=2))

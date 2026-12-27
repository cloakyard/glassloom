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


def run(revision):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        shutil.copy(HERE / 'work.rs', root)
        for name in ['spring', 'button/pressure']:
            path = f'crates/glassloom/src/{name}.rs'
            source = (Path(path).read_bytes() if revision == 'current' else
                      subprocess.check_output(['git', 'show', f'{revision}:{path}']))
            (root / Path(path).name).write_bytes(source)
        subprocess.run(['rustc', '--edition=2024', 'work.rs'], cwd=root, check=True)
        out = subprocess.check_output([root / 'work'], text=True)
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


def compare(before, after):
    ticks, events, old = run(before)
    matched, turns, new = run(after)
    if not old or not ticks or ticks != matched or not events or events != turns or old.keys() != new.keys():
        raise RuntimeError('Scheduled pose or analytical state mismatch')
    counts = {}
    for (name, hz), (held, release) in old.items():
        revised, returned = new[name, hz]
        if revised > held or returned != release:
            raise RuntimeError(f'Extra hold requests or changed return for {name} at {hz} Hz')
        counts.setdefault(hz, {})[name] = [held, revised, release]
    return dict(before=before, after=after, matchedScheduledTicks=len(ticks),
                matchedEventStates=len(events), columns=['heldBefore', 'heldAfter', 'releaseBoth'],
                controllerRequestsByHz=counts)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--before', default=BEFORE)
    parser.add_argument('--after', default=AFTER)
    args = parser.parse_args()
    print(json.dumps(compare(args.before, args.after), indent=2))

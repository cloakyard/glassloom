"""Compare fast and original lift using the archived slider, switch and toolbar inputs."""
from hashlib import sha256
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
REPLAY = runpy.run_path(str(HERE.parents[1] / 'control-samples/measure.py'))
BEFORE, AFTER = '90ad65732', '1f56969b6'


def touch(hz):
    root = REPLAY['INPUT'] / 'apple-27/slider-returns-0.3'
    lines = []
    actions = frames = 0
    for study in [root, root / 'repeat']:
        groups = json.loads((study / 'contacts.json').read_text())
        for name, gestures in sorted(groups.items()):
            for key in ['hold', 'beyond', 'return', 'steps', 'steps-return']:
                # Use sampled time, including intermediate coalesced positions.
                fields = {'down': 'press', 'move': 'move', 'up': 'release'}
                contacts = gestures[key]
                events = [(round(p['seconds'] * 1e9), fields[p['phase']], p['x']) for p in contacts]
                if events[0][:2] != (0, 'press') or events[-1][1] != 'release':
                    raise ValueError(f'Unpaired contact in {name} {key}')
                actions += len(events)
                n = int((contacts[-1]['seconds'] + 0.5) * hz) + 1
                frames += n
                events.extend((round(i * 1e9 / hz), 'frame', 0) for i in range(n))
                lines.append('slider ' + name.split('-')[-1])
                lines.extend(f'{ns} {action} {x}' for ns, action, x in sorted(events, key=lambda e: e[0]))
                lines.append('end')
    return '\n'.join(lines) + '\n', frames, actions


def compare(work, stream):
    inputs, frames, actions = stream
    old, new = (subprocess.check_output([work / rev], input=inputs, text=True) for rev in [BEFORE, AFTER])
    if old != new or len(old.splitlines()) != frames + inputs.count('\nend\n'):
        raise ValueError('Different sampled states or incomplete stream')
    return dict(inputs=actions, frames=frames, digest=sha256(old.encode()).hexdigest())


def main():
    report = dict(before=BEFORE, after=AFTER)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        for rev, side in [(BEFORE, 'before'), (AFTER, 'after')]:
            REPLAY['build'](rev, work)
            (work / f'{side}.rs').write_text(REPLAY['source'](rev, 'spring'))
        shutil.copy(HERE / 'boundaries.rs', work)
        subprocess.run(['rustc', '--edition=2024', '-O', 'boundaries.rs'], cwd=work, check=True)
        report['limits'] = subprocess.check_output([work / 'boundaries'], text=True).strip()
        groups = {'switch': ['switch/braking'], 'toolbar': ['library-toolbar-motion'],
                  'slider': [f'apple-27/{name}' for name in REPLAY['SLIDERS']]}
        for family, roots in groups.items():
            paths = sorted(p for d in roots for p in (REPLAY['INPUT'] / d).rglob('swiftui/timeline.json'))
            if len(paths) != (60 if family == 'slider' else 6):
                raise ValueError(f'Unexpected {family} input set')
            report[family] = compare(work, REPLAY['stream'](family, paths))
        for hz in [60, 120]:
            report[f'touch_{hz}'] = compare(work, touch(hz))
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()

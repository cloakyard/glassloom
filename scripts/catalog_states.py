"""Compare repeated XCTest attachments on one SwiftUI simulator model."""
import argparse
import hashlib
import json
from pathlib import Path

from PIL import Image

import catalog_repeatability as pages


def index(folder, family):
    """Return only named attachments bound to a passing launch on this device."""
    model, platform, width, height, scale, *_ = pages.DEVICES[family]
    report = json.loads((folder / 'interactions.json').read_text())
    if (report['device'] != 'com.apple.CoreSimulator.SimDeviceType.' + model
            or report['input'] != 'XCTest simulated touch and typing'):
        raise ValueError(f'Incompatible device or input in {folder}')
    captures = {}
    manifest = json.loads((folder / 'screenshots.json').read_text())
    for mode, files in manifest.items():
        if mode not in pages.MODES:
            raise ValueError(f'Unknown appearance in {folder}')
        for name in files:
            test, _, title = name.removesuffix('.png').partition(' ')
            if (not name.endswith('.png') or not title or name != Path(name).name
                    or test not in pages.PLAN['TESTS'] or (mode, name) in captures):
                raise ValueError(f'Invalid attachment {name} in {folder}')
            page, targets = pages.PLAN['TESTS'][test]
            launch = report['modes'][mode]
            expected = dict(page=page, appearance=mode, platform=platform, os=pages.OS,
                            width=width, height=height, scale=scale, increaseContrast=False,
                            reduceMotion=False, reduceTransparency=False)
            receipt = launch['conditions'].get(test, {})
            if (report['plan'].get(test) != dict(page=page, targets=targets)
                    or launch['tests'].get(test) != 'Passed'
                    or any(receipt.get(k) != v for k, v in expected.items())):
                raise ValueError(f'Unmatched launch for {name} in {folder}')
            path = folder / mode / name
            if not path.is_file() or path.resolve() != folder.resolve() / mode / name:
                raise ValueError(f'Missing original {path}')
            captures[mode, name] = path
    return captures, report.get('simulatorLocale')


def flat(image):
    """Flag empty or very low-contrast bodies for review, even in a passed case."""
    return max(high - low for low, high in image.getextrema()) < 20


def read(path, family):
    _, _, width, height, scale, top, _ = pages.DEVICES[family]
    with Image.open(path) as image:
        if (image.format != 'PNG' or image.mode != 'RGB' or image.info.get('srgb') != 0
                or image.size != (width * scale, height * scale)):
            raise ValueError(f'Unexpected screenshot {path}')
        body = image.crop((0, top * scale, image.width, (height - 28) * scale))
    return body


def compare(family, original, retries):
    folders = [original, *retries]
    if len(set(p.resolve() for p in folders)) != len(folders):
        raise ValueError('Use a separate folder for each run')
    model, _, _, _, scale, top, _ = pages.DEVICES[family]
    baseline, locale = index(original, family)
    if not baseline:
        raise ValueError('Missing original state images')
    low = [key for key, path in sorted(baseline.items()) if flat(read(path, family))]
    attempts = []
    for folder in retries:
        captures, current_locale = index(folder, family)
        if current_locale != locale:
            raise ValueError('Keep locale overrides separate')
        rows, unmatched, weak, blocked = [], [], [], []
        for key, new in sorted(captures.items()):
            mode, name = key
            b = read(new, family)
            if flat(b):
                weak.append(key)
            if key not in baseline:
                unmatched.append([mode, name])
                continue
            if key in weak or key in low:
                blocked.append(key)
                continue
            old = baseline[key]
            a = read(old, family)
            digests = [hashlib.sha256(p.read_bytes()).hexdigest() for p in (old, new)]
            rows.append(dict(appearance=mode, state=name, pngSHA256=digests,
                             difference=pages.score(a, b, a.width * a.height, scale, top)))
        attempts.append(dict(folder=folder.name, states=len(captures), lowContrast=weak,
                             compared=rows, withoutBaseline=unmatched, unscoredLowContrast=blocked))
    return dict(device=model, os=pages.OS, original=original.name, originalStates=len(baseline),
                originalLowContrast=low, simulatorLocale=locale, omittedTopPt=top, omittedBottomPt=28, attempts=attempts)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('family', choices=pages.DEVICES)
    parser.add_argument('original', type=Path)
    parser.add_argument('repeats', type=Path, nargs='+')
    args = parser.parse_args()
    print(json.dumps(compare(args.family, args.original, args.repeats), indent=2))

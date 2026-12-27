"""Compare two complete native SwiftUI catalog runs from each 27.3 simulator.

Run python3 scripts/catalog_repeatability.py PHONE_A PHONE_B PAD_A PAD_B.
Use unmodified scripts/compare-catalog page directories with results.json.
This measures run-to-run reference drift, never product fidelity.
"""
import argparse
import hashlib
import json
import runpy
from pathlib import Path

from PIL import Image, ImageChops

PLAN = runpy.run_path(str(Path(__file__).with_name('compare-catalog')))
PRIMARY = list(PLAN['PAGES'])
PAGES = PRIMARY + ['files']  # configured-only route in both complete runs
MODES = ['light', 'dark']
DEVICES = {
    # model, platform, width, height, scale, top strip, art clock center Y
    'iPhone': ('iPhone-17', 'iOS', 402, 874, 3, 52, 505),
    'iPad': ('iPad-A16', 'iPadOS', 820, 1180, 2, 28, 650),
}
OS = 'Version 27.3 (Build 24C64)'
INPUT = 'Programmatic page launch, no touch or keyboard'


def check(report, family):
    model, platform, width, height, scale, *_ = DEVICES[family]
    if (report.get('device') != 'com.apple.CoreSimulator.SimDeviceType.' + model
            or report.get('runtime') != 'com.apple.CoreSimulator.SimRuntime.iOS-27-3'
            or report.get('input') != INPUT or report.get('failures') != {}
            or report.get('inventory') != PLAN['inventory']() or report.get('pages') != PAGES):
        raise ValueError(f'{family}: failed or incompatible catalog run')
    captures = report['captures']
    if set(captures) != {f'{mode}-{page}.png' for mode in MODES for page in PAGES}:
        raise ValueError(f'{family}: incomplete or unexpected capture set')
    for mode in MODES:
        for page in PAGES:
            name = f'{mode}-{page}.png'
            presented = page in PLAN['MODALS'] or (page == 'inspector' and family == 'iPhone')
            expected = dict(page=page, appearance=mode, platform=platform, os=OS, width=width,
                            height=height, scale=scale, presented=presented, increaseContrast=False,
                            reduceMotion=False, reduceTransparency=False)
            if any(captures[name].get(k) != v for k, v in expected.items()):
                raise ValueError(f'{family}: unexpected window conditions for {name}')


def read(path, family, page, digest):
    _, _, width, height, scale, top, clock = DEVICES[family]
    if not path.is_file() or path.is_symlink():
        raise ValueError(f'Missing original {path}')
    with Image.open(path) as image:
        if (image.format != 'PNG' or image.size != (width * scale, height * scale)
                or image.mode != 'RGBA' or image.info.get('srgb') != 0
                or image.getchannel('A').getextrema() != (255, 255)
                or not PLAN['has_content'](image, page)):
            raise ValueError(f'Unexpected or blank screenshot {path}')
        rgb = image.crop((0, top * scale, image.width, (height - 28) * scale)).convert('RGB')
    digest.update(path.name.encode())
    digest.update(hashlib.sha256(path.read_bytes()).digest())
    pixels = rgb.width * rgb.height
    if page == 'art':
        # TimelineView renders the system clock between the canvas and symbols.
        x, y = width // 2, clock - top
        rgb.paste(0, tuple(v * scale for v in (x - 68, y - 14, x + 68, y + 14)))
        pixels -= 136 * 28 * scale ** 2
    return rgb, pixels


def score(a, b, pixels, scale, top):
    delta = ImageChops.difference(a, b)
    if not delta.getbbox():
        return [0, 0, 0, 0, None]
    error = sum(i % 256 * count for i, count in enumerate(delta.histogram()))
    r, g, b = delta.split()
    peak = ImageChops.lighter(ImageChops.lighter(r, g), b)
    hist = peak.histogram()
    box = peak.point([0] * 8 + [255] * 248).getbbox()
    if box:
        x, y, right, bottom = box
        box = [x // scale, top + y // scale, -(-right // scale), top - (-bottom // scale)]
    return [round(error / (3 * pixels), 7), sum(hist[1:]), sum(hist[8:]), peak.getextrema()[1], box]


def check_labels(old, new):
    # Detect swapped files even if the receipts were left untouched. Never
    # relabel or exclude a high-error pair to improve the comparison.
    for name, image in new.items():
        def distance(candidate):
            histogram = ImageChops.difference(image, candidate).histogram()
            return sum(i % 256 * n for i, n in enumerate(histogram))

        assigned = distance(old[name])
        for other, candidate in old.items():
            if name != other and distance(candidate) < assigned:
                raise ValueError(f'Check labels: {name} resembles {other} more than its own baseline')


def compare(family, older, newer):
    if older.resolve() == newer.resolve():
        raise ValueError('Expected two different native runs')
    _, _, width, height, scale, top, clock = DEVICES[family]
    runs = [older, newer]
    receipts = [json.loads((folder / 'results.json').read_text()) for folder in runs]
    for report in receipts:
        check(report, family)
    digests = [hashlib.sha256(), hashlib.sha256()]
    previews = [{}, {}]
    pages, extra, exact, worst = {}, {}, {}, {}
    for mode in MODES:
        rows = pages[mode] = {}
        for page in PAGES:
            images = [read(folder / f'{mode}-{page}.png', family, page, digest)
                      for folder, digest in zip(runs, digests)]
            for preview, (image, _) in zip(previews, images):
                preview[f'{mode}-{page}'] = image.resize((32, 64), Image.Resampling.BOX)
            row = score(images[0][0], images[1][0], images[0][1], scale, top)
            if page == 'files':
                extra[mode] = row
            else:
                rows[page] = row
        exact[mode] = sum(row[1] == 0 for row in rows.values())
        worst[mode] = sorted((p for p in rows if rows[p][1]), key=lambda p: -rows[p][0])[:3]
    check_labels(*previews)
    return dict(model=DEVICES[family][0], platform=DEVICES[family][1],
                runs=[p.name for p in runs], pngSetSHA256=[d.hexdigest() for d in digests],
                catalogSwiftSHA256=[hashlib.sha256((p / 'Catalog.swift').read_bytes()).hexdigest()
                                    for p in runs],
                documentsBlankFrames=[[r['captures'][f'{m}-documents.png']['blankFrames'] for m in MODES]
                                      for r in receipts],
                points=[width, height], scale=scale, bodyPixels=width * (height - top - 28) * scale**2,
                omittedTopPt=top, artClockCenterY=clock, exact=exact, worstByMAE=worst,
                primary=pages, configuredFiles=extra)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ['phone_a', 'phone_b', 'pad_a', 'pad_b']:
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    report = dict(
        scope='Native SwiftUI catalog repeatability only. No product, interaction or parity measurement.',
        os=OS, input=INPUT, primaryPairs=len(PRIMARY) * 4, configuredPairs=4,
        masks='Exclude the top status strip and bottom 28 pt. On art also exclude a centered '
              '136 by 28 pt live clock at the given y. Score original pixels without alignment. '
              'Use thumbnails only to flag mislabeled files.',
        columns=['meanAbsoluteRGB', 'changedPixels', 'pixelsAtLeast8', 'maxChannel', 'boxAtDelta8InPt'],
        units='Mean per unmasked sRGB channel in 0..255. Count each pixel by its largest '
              'absolute channel delta. Bounds enclose deltas >=8, in original points, right/bottom exclusive.',
        limits='The Swift fixture changed between runs. Calendar date, animation phase and system '
               'presentation state can also vary. Exact counts and worst pages exclude configured files.',
        iPhone=compare('iPhone', args.phone_a, args.phone_b),
        iPad=compare('iPad', args.pad_a, args.pad_b))
    rows = [row for family in DEVICES for mode in report[family]['primary'].values()
            for row in mode.values()]
    report['primaryTotals'] = dict(exact=sum(r[1] == 0 for r in rows),
                                   peak1to7=sum(0 < r[3] < 8 for r in rows),
                                   peak8plus=sum(r[3] >= 8 for r in rows))
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()

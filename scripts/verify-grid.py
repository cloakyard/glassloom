"""Compare the intrinsic GPUI grid against SwiftUI at 2× and the same editing contacts."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms
from io import BytesIO

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT/'evidence/verification/grid/web/swiftui'


def scenes():
    for theme in ['light','dark']:
        for direction in ['ltr', 'rtl']:
            for mode in ['center','overhang','centered-overhang']:
                for step in ['initial','inserted','restored']:
                    tag = f'{direction}-{step}-{mode}'
                    name = f'{theme}-{tag.replace("restored", "initial")}'
                    yield theme, tag, name


def points(rgb):
    # Read hit centers from the native image independently of either renderer.
    masks = {}
    for i in range(11):
        mask = (rgb[:,:,0] == 40+20*i) & (rgb[:,:,1] == 120)
        ys, xs = np.where(mask)
        if len(xs):
            masks[i] = (float(xs.min()+xs.max()+1)/4, float(ys.min()+ys.max()+1)/4)
    if 6 in masks:
        masks[None] = (masks[5][0],masks[6][1])
    return {f'{x} {y}': key for key,(x,y) in masks.items()}


def run(folder, prepare):
    hits, frames, result = {}, {}, {}
    for theme, tag, name in scenes():
        dest = folder/theme
        dest.mkdir(exist_ok=True, parents=True)
        if theme not in hits:
            hits[theme] = {}
            if not prepare:
                for line in (dest/'events.log').read_text().splitlines():
                    if line.startswith('probe '):
                        _, scene, position = line.split(' ',2)
                        active = (scene,position)
                        assert active not in hits[theme]
                        hits[theme][active] = None
                    elif line.startswith('hit '):
                        assert hits[theme][active] is None
                        hits[theme][active] = int(line.split()[1])
        ref = np.asarray(Image.open(REF/(name+'.png')).convert('RGB'))
        samples = points(ref)
        if prepare:
            (dest/(tag+'.points')).write_text('\n'.join(samples)+'\n')
            continue
        with Image.open(dest/(tag+'.png')) as window:
            profile = ImageCms.getOpenProfile(BytesIO(window.info['icc_profile']))
            content = window.crop((80, 68, 960, 692)).convert('RGB')
            actual = np.asarray(ImageCms.profileToProfile(content,profile,ImageCms.createProfile("sRGB")))
        assert actual.shape == ref.shape, (tag, actual.shape, ref.shape)
        mismatch = np.abs(ref.astype('int16')-actual).max(axis=2)
        wrong = [(point,n,hits[theme].get((tag,point),'absent')) for point,n in samples.items() if hits[theme].get((tag,point),'absent') != n]
        frames[theme+'-'+tag] = dict(points=len(samples),wrong=wrong,changed=int((mismatch>1).sum()),peak=int(mismatch.max()))
    if prepare:
        return
    native = json.loads((REF/'fields.json').read_text())
    fields = json.loads((folder/'fields.json').read_text())
    result.update(frames=frames, fields=fields)
    (folder/'results.json').write_text(json.dumps(result,indent=2)+'\n')
    # The AppKit peer describes the editable rectangle inside the 1 pt
    # field border. Compare every edge explicitly as well as focus and values.
    for state, target in zip(fields['states'], native['states'], strict=True):
        for field, reference in zip(state['controls'], target['controls'], strict=True):
            x,y,w,h = reference['bounds']
            assert field['bounds'] == [x+1, y+1, w-2, h-2], (field, reference)
            reference['bounds'] = field['bounds']
    assert fields == native, "field, focus or host conditions changed"
    assert len(frames)==36 and sum(len(x) for x in hits.values())==360
    assert all(not row['wrong'] and not row['changed'] for row in frames.values()), folder
    print("36 frames, 360 pointer contacts and 12 editor observations matched SwiftUI")


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    parser.add_argument("--prepare",action="store_true")
    args=parser.parse_args()
    run(args.folder,args.prepare)

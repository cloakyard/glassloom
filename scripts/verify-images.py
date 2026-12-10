"""Grade bitmap sizing, clipped and unclipped artwork, straight alpha and template tint."""
import argparse
import json
from pathlib import Path

import numpy as np

from drawing_capture import mac_conditions, read

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "evidence/interaction/images"
SOURCE = ROOT / "crates/glassloom/examples/images/coast.rgba"
STATES = ("center", "start", "end", "overflow", "glass", "restored")
TILES = dict(original=(24, 28, 152, 80), retina=(204, 28, 152, 80), stretch=(384, 28, 152, 80),
             fit=(24, 136, 152, 72), tall_fill=(232, 124, 96, 96), wide_fill=(384, 136, 152, 72),
             template=(24, 268, 152, 64), half_template=(204, 268, 152, 64), backdrop=(384, 268, 152, 64))
# Include the overhang beyond each parent when looking for the edges of a fill.
PROBES = {**TILES, "tall_fill": (194, 122, 174, 100), "wide_fill": (382, 112, 156, 120)}


def crop(image, rect):
    x, y, w, h = rect
    return image[2*y:2*(y+h), 2*x:2*(x+w)]


def check_crop(image, region, anchor, source, background):
    """Sample flat parts of the actual source reached by an aspect-fill crop."""
    x, y, w, h = region
    zoom = max(w/64, h/40)
    left, top = x + (w-64*zoom)*anchor, y + (h-40*zoom)*anchor
    checked = 0
    for j in range(y+3, y+h-2, 7):
        for i in range(x+3, x+w-2, 7):
            u, v = int((i+.25-left)/zoom), int((j+.25-top)/zoom)
            if not (2 <= u < 62 and 2 <= v < 38):
                continue
            rgba = source[v, u]
            if not np.all(source[v-2:v+3, u-2:u+3] == rgba):
                continue
            alpha = rgba[3] / 255
            expected = alpha*rgba[:3] + (1-alpha)*background
            assert abs(image[2*j, 2*i]-expected).max() <= 4, (i, j, "wrong source crop")
            checked += 1
    assert checked >= 35, "too few flat source samples"
    return checked


def inspect(folder, scale, theme, metal=False):
    bg, tile_bg, ink = (np.array(rgb) for rgb in (
        ([238, 241, 248], [215, 220, 228], [137, 70, 189]) if theme == "light"
        else ([25, 35, 54], [48, 56, 71], [240, 181, 89])))
    source = np.fromfile(SOURCE, dtype=np.uint8).reshape(40, 64, 4)
    images, geometry, crop_samples = {}, {}, {}
    for state in STATES:
        image = read(folder/(state+".png"), scale, metal)
        assert abs(image[80:640, 30]-bg).max() <= 3, (folder, state, "wrong appearance")
        images[state] = image
        anchor = {"start": 0, "end": 1}.get(state, .5)
        boxes = {}
        for name, (w, h) in dict(original=(64, 40), retina=(32, 20), fit=(115.2, 72),
                                  tall_fill=(153.6, 96), wide_fill=(152, 95)).items():
            x, y, cw, ch = TILES[name]
            if name.endswith("_fill") and state != "overflow":
                w, h = cw, ch
            left, top = x+(cw-w)*anchor, y+(ch-h)*anchor
            px, py, _, _ = probe = PROBES[name]
            region = crop(image, probe)
            mask = (abs(region-tile_bg).max(2) > 18) & (abs(region-bg).max(2) > 18)
            yy, xx = np.nonzero(mask)
            assert len(xx), (name, "missing artwork")
            edges = np.array([px+xx.min()/2, py+yy.min()/2, px+(xx.max()+1)/2, py+(yy.max()+1)/2])
            assert abs(edges-[left, top, left+w, top+h]).max() <= 1, (folder, state, name, edges)
            boxes[name] = edges.tolist()
        geometry[state] = boxes
        crop_samples[state] = sum(check_crop(image, TILES[name], anchor, source, tile_bg)
                                  for name in ("tall_fill", "wide_fill"))

    # Flat swatches prove RGBA order and alpha independently of any other renderer.
    probes = [(46, 11, [255,178,77], 255), (8, 9, [245,99,80], 160),
              (50, 30, [234,208,119], 88), (22, 9, [132,55,146], 0)]
    worst = 0
    for name in ("stretch", "template", "half_template"):
        x,y,w,h = TILES[name]
        for u,v,rgb,alpha in probes:
            a = alpha / 255 * (.5 if name == "half_template" else 1)
            foreground = np.array(rgb) if name == "stretch" else ink
            expected = a*foreground + (1-a)*tile_bg
            color = images["center"][int(2*(y+(v+.5)*h/40)), int(2*(x+(u+.5)*w/64))]
            difference = float(abs(color-expected).max())
            assert difference <= 4, (folder, name, alpha, color, expected)
            worst = max(worst, difference)
    restore = int(abs(images["center"]-images["restored"])[40:680,40:1080].max())
    assert restore <= (3 if folder.name == "swiftui" else 0), (folder, "restoration", restore)
    return images, dict(bounds_pt=geometry, crop_samples=crop_samples, max_swatch_channel_error=round(worst, 2), restored_max=restore)


def compare(native, trial, scale):
    native_images, native_stats = native
    images, result = trial
    states, worst, max_edge = {}, 0., 0.
    for state in STATES:
        difference = abs(native_images[state]-images[state])
        states[state] = {}
        for name in TILES:
            if state == "glass" and name == "backdrop":
                continue
            mae = float(crop(difference, PROBES[name]).mean())
            assert mae <= (3 if scale == 1 else 2), (state, name, mae)
            states[state][name] = round(mae, 3)
            worst = max(worst, mae)
        for name, bounds in result["bounds_pt"][state].items():
            error = abs(np.array(bounds)-native_stats["bounds_pt"][state][name]).max()
            assert error <= 1, (state, name, "edge difference", error)
            max_edge = max(max_edge, float(error))

    # Measure the material separately from image layout. Check that applying it
    # really changes the interior and that the surrounding artwork stays put.
    y, x = np.mgrid[:720, :1120]
    x, y = (x+.5)/2-460, (y+.5)/2-300
    dist = np.hypot(np.maximum(abs(x)-20, 0), y)-16
    glass_error = abs(images["glass"]-native_images["glass"])
    for frames in (native_images, images):
        change = abs(frames["center"]-frames["glass"])
        assert change[dist < -3].mean() > 10, "missing glass over image"
        assert np.percentile(change[(dist > 8) & (abs(x)<72) & (abs(y)<29)], 99) <= 3, "backdrop moved"
    return dict(**result, states=states, max_edge_error_pt=max_edge, worst_tile_mae=round(worst,3),
                glass_face_mae=round(float(glass_error[dist < -3].mean()),3),
                glass_rim_mae=round(float(glass_error[abs(dist) < 2].mean()),3))


def grade(root, theme, linux, reference):
    native_root = (reference if linux else root)/theme
    conditions = mac_conditions(native_root, theme, STATES)
    native = inspect(native_root/"swiftui", 2, theme)
    if not linux:
        return dict(os=conditions["os"], **compare(native, inspect(native_root/"gpui", 2, theme, True), 2))
    reports = {}
    for backend in ("x11", "wayland"):
        for scale in (1, 2):
            path = root/f"{backend}-{scale}"
            adapter, = [line.split("=", 1)[1].strip() for line in (path/"vulkan.txt").read_text().splitlines()
                        if "deviceName" in line]
            reports[path.name] = dict(adapter=adapter, **compare(native, inspect(path, scale, theme), scale))
    return reports


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--linux", choices=("light", "dark"))
    parser.add_argument("--reference", type=Path, default=REFERENCE)
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    result = (grade(args.root, args.linux, True, args.reference) if args.linux else
              {t: grade(args.root, t, False, args.reference) for t in ("light", "dark")})
    path = args.root/"results.json"
    if args.check_recorded:
        assert result == json.loads(path.read_text())
    else:
        path.write_text(json.dumps(result, indent=2)+"\n")
    for name, row in result.items():
        print(name, {k: row[k] for k in ("max_edge_error_pt", "worst_tile_mae", "glass_rim_mae")})

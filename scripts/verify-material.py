#!/usr/bin/env python3
"""Compare standard materials with SwiftUI solids and measure live backdrop response."""
import numpy as np

from studio_capture import ROOT, load, read_rows, rgb, run, step_list

ARCHIVE = ROOT / "evidence/interaction/material"
STEPS = step_list("material")
THEMES = ("light", "dark")
ROWS = (48, 144, 240, 336, 432)


def sample(frame, x, y):
    scale = len(frame) // 480
    region = frame[(y-2)*scale:(y+2)*scale, (x-2)*scale:(x+2)*scale]
    return np.median(region, axis=(0, 1)).astype(int)


def swatches(frame):
    return np.array([[sample(frame, 344, y), sample(frame, 216, y-14), sample(frame, 216, y+14)]
                     for y in ROWS])


def check_backdrop(frame, shifted=False):
    for x, a, b in [(5, [24, 54, 80], [243, 235, 224]), (344, [3, 133, 102], [232, 81, 66]),
                    (452, [232, 81, 66], [3, 133, 102]), (628, [16]*3, [255]*3)]:
        actual = sample(frame, x, 4)
        assert abs(actual - (b if shifted else a)).max() <= 2, (x, actual, shifted)


def reference(theme):
    folder = ARCHIVE / "swiftui"
    settings = load(folder / "conditions.json")
    frames = {}
    for state in ("bare", "normal", "shift", "restored"):
        name = f"{theme}-{state}.png"
        info = settings[name]
        assert info["scale"] == 1 and info["keyWindow"] and info["reduceTransparency"]
        assert ("Dark" in info["appearance"]) == (theme == "dark") and not info["increaseContrast"]
        frames[state] = frame = rgb(folder / name)
        assert frame.shape == (480, 640, 3)
        check_backdrop(frame, state == "shift")
    samples = swatches(frames["normal"])
    assert np.array_equal(samples, swatches(frames["shift"]))
    # The Aqua capture dithered 127 text pixels by one level after redraw.
    delta = abs(frames["normal"].astype(int)-frames["restored"])
    assert delta.max() <= 1
    delta[:, 40:140] = 0
    assert not delta.any()
    assert (np.diff(samples[:, 0, 0]) > 0).all()
    assert (np.ptp(samples, axis=2) == 0).all()
    return samples


def stripe_contrast(frame):
    # Peak-to-peak on eight-point alternating bars away from the edges.
    scale = len(frame) // 480
    return np.array([int(np.ptp(frame[y*scale, 535*scale:606*scale, 0])) for y in ROWS])


def measure(theme, frames, other, reduced):
    normal = frames["normal"]
    for state in ("restored", "reset", "visible", "live", "blur-reset", "tint-reset", "tone-reset"):
        assert np.array_equal(normal, frames[state]), (theme, state, "surface failed to restore")
    assert np.array_equal(other, frames["other"]), (theme, "appearance leaked")
    assert np.array_equal(frames["gray"], frames["gray-back"]), (theme, "appearance lost")
    assert np.array_equal(frames["opaque"], frames["opaque-restored"]), theme
    return measure_chart(theme, frames, reduced)


def measure_chart(theme, frames, reduced):
    normal = frames["normal"]
    native = reference(theme)
    solid = swatches(frames["opaque"])
    error = int(abs(solid-native).max())
    assert error <= 1, (theme, "SwiftUI solid channels", error)
    assert np.array_equal(solid, swatches(frames["opaque-shift"]))
    assert not stripe_contrast(frames["opaque"]).any()
    for y in ROWS:
        for x in (136, 260, 340, 460, 584):
            assert abs(sample(frames["opaque"], x, y)-sample(frames["opaque-shift"], x, y)).max() <= 1
    scale = len(normal) // 480
    for y in ROWS:
        # Require both lines of lettering and uncovered rounded corners.
        for start, stop in ((-22, -4), (3, 21)):
            label = frames["opaque"][(y+start)*scale:(y+stop)*scale, 35*scale:136*scale]
            background = sample(frames["opaque"], 135, y)
            assert (abs(label-background).max(2) > 48).sum() > 85 * scale**2, (theme, y, start)
        assert np.array_equal(sample(normal, 18, y-38), sample(frames["bare"], 18, y-38))
        assert abs(sample(frames["bare"], 344, y) - [3, 133, 102]).max() <= 2
    report = dict(solidRGB=solid[:, :, 0].tolist(), swiftuiMaxChannelError=error,
                  normalStripeContrast=stripe_contrast(normal).tolist())
    if reduced:
        for state in ("normal", "gray", "tint", "tone", "sharp"):
            assert np.array_equal(frames[state], frames["opaque"]), (theme, state, "reduced")
        assert np.array_equal(frames["shift"], frames["opaque-shift"])
        return report

    baseline = swatches(normal)[:, 0]
    change = abs(baseline-swatches(frames["shift"])[:, 0]).mean(1)
    assert (np.diff(change) < -3).all() and change[-1] > 5, (theme, "backdrop", change)
    filtered = stripe_contrast(normal)
    sharp = stripe_contrast(frames["sharp"])
    assert (np.diff(filtered) <= 1).all() and filtered[-1] <= 2, (theme, "stripe return", filtered)
    assert (sharp-filtered > 12).all(), (theme, "blur", sharp, filtered)
    gray = swatches(frames["gray"])[:, 0]
    assert np.ptp(gray, axis=1).max() <= 1 and np.ptp(baseline, axis=1).min() > 8, (theme, "chroma")
    tint = swatches(frames["tint"])[:, 0]
    assert (abs(tint-baseline).mean(1) > 16).all(), (theme, "tint")
    tone = swatches(frames["tone"])[:, 0]
    delta = (tone-baseline).mean(1) * (1 if theme == "dark" else -1)
    assert (delta > 10).all() and (np.diff(delta) > 0).all(), (theme, "brightness", delta)
    return dict(report, sharpStripeContrast=sharp.tolist(), backdropChange=change.round(2).tolist(),
                brightnessChange=delta.round(2).tolist())


def replay(folder, host, scale):
    rows, settings = read_rows(folder, host, STEPS)
    themes = {name: {} for name in THEMES}
    reduced = host == "mac" and settings["light-normal.png"]["reduceTransparency"]
    for row in rows:
        step = row["state"]
        name = step + ".png"
        assert row["title"] == "Materials" and row["windows"] == 1
        if host == "mac":
            info = settings[name]
            assert info["keyWindow"] and info["applicationActive"] and info["scale"] == scale
            assert info["reduceTransparency"] == reduced
        elif host == "windows":
            assert row["size"] == [640, 480] and row["dpi"] == 96
        else:
            assert not row["assisted"]
        frame = rgb(folder/name)[32 if host == "mac" else 0:]
        assert frame.shape == (480*scale, 640*scale, 3), (name, frame.shape)
        check_backdrop(frame, step.endswith("-shift"))
        theme, state = step.split("-", 1)
        themes[theme][state] = frame
    print(host, scale, "solid" if reduced else "live + solid", flush=True)
    return dict(frames=len(rows), scale=scale, reduceTransparency=reduced,
                light=measure("light", themes["light"], themes["dark"]["normal"], reduced),
                dark=measure("dark", themes["dark"], themes["light"]["normal"], reduced))


def verify(folder, host):
    if host == "linux":
        return {f"{name}/{scale}": replay(folder/name/str(scale), name, scale)
                for name in ("x11", "wayland") for scale in (1, 2)}
    return replay(folder, host, 1)


if __name__ == "__main__":
    run(ARCHIVE, verify)

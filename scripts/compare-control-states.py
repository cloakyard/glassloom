#!/usr/bin/env python3
"""Build a self-contained comparison of the macOS control-tracking artifact."""
import argparse
import base64
import io
import json
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms

# Fixed regions in points, centered on the control. Include the lifted
# silhouette. Do not dilute small control differences with a whole window.
REGIONS = {"Picker": (160, 24), "Checkbox": (16, 16), "Switch": (70, 34),
           "Toggle": (92, 28), "Stepper": (20, 26), "Slider": (284, 40),
           "Glass": (92, 28), "Prominent": (92, 28), "Plain": (72, 20), "Bordered": (92, 28),
           "Progress": (240, 8), "ProgressRing": (32, 32),
           "Capacity": (240, 16), "CapacityRing": (58, 58)}
INDICATOR_Y = {"Progress": 70, "ProgressRing": 130, "Capacity": 190, "CapacityRing": 270}
POINTER = """rest held lifted outside cancelled returned returned-hold released
             selected-hold selected-lifted reverse forward settled crossed crossed-early
             crossed-limit crossed-release""".split()
CONTACT = """rest held outside cancelled repeat-press steady cancel-press one-left blocked-move after-press ready
             preview regrip redrag aborted before-second interrupted
             both-up after-recoil forward reverse middle returned released""".split()
TAIL = "mixed selected minimum maximum middle disabled disabled-held blocked disabled-mixed disabled-off".split()
TAIL += ["plum-off", "plum", "plum-disabled"]
BUTTON_FIELDS = {"black": 0x000000, "gray": 0x808080, "white": 0xffffff,
                 "amber": 0xd59f36, "blue": 0x4261c7, "teal": 0x388fa3}
REVISITS = ("white-return", "black-return")
ENABLED = ("plum-ready", "black-ready")
for field in (*BUTTON_FIELDS, *REVISITS):
    TAIL.extend((field, field + "-later", field + "-press", field + "-cancel"))
TAIL.extend(("plum-ready", "plum-ready-later", "black-ready", "black-ready-later",
             "black-ready-press", "black-ready-cancel"))
SRGB = ImageCms.createProfile("sRGB")


@lru_cache(maxsize=4)
def to_srgb(profile):
    # ScreenCaptureKit tags thousands of stills with the same display
    # profile. Reuse only the conversion table, never a previous frame.
    source = ImageCms.ImageCmsProfile(io.BytesIO(profile))
    return ImageCms.buildTransformFromOpenProfiles(source, SRGB, "RGB", "RGB")


def read_image(path, scale, control):
    with Image.open(path) as source:
        if source.width != 360 * scale or source.height not in (340 * scale, 341 * scale):
            raise ValueError(f"Unexpected window size in {path}: {source.size}")
        # AppKit may add a row above the content. Align to the bottom.
        x = source.width // 2
        # The four indicators use absolute offsets from the top of the scene.
        y = INDICATOR_Y[control] * scale if control in INDICATOR_Y else source.height - 170 * scale
        tile = source.crop((0, y - 48 * scale, source.width, y + 48 * scale)).convert("RGB")
        profile = source.info.get("icc_profile")
        if profile:
            tile = ImageCms.applyTransform(tile, to_srgb(profile))
    field = path.stem.partition("-")[0]
    if field in BUTTON_FIELDS or path.stem.startswith("plum-ready"):
        # A stale frame can have the correct binding but the previous backdrop.
        rgb = 0xa3617a if field == "plum" else BUTTON_FIELDS[field]
        expected = [(rgb >> shift) & 255 for shift in (16, 8, 0)]
        if any(abs(a - b) > 2 for a, b in zip(tile.getpixel((4, 4)), expected)):
            raise ValueError(f"Wrong button backdrop in {path}")
    data = io.BytesIO()
    tile.save(data, format="PNG")
    dx, dy = (n * scale // 2 for n in REGIONS[control])
    y = tile.height // 2
    region = np.array(tile.crop((x-dx, y-dy, x+dx, y+dy)), dtype=np.int16)
    return base64.b64encode(data.getvalue()).decode(), region


def first_press(pixels, scale, control, times, baseline, exit_time):
    """Isolate the visible press from a focus ring, later drag or cancellation."""
    # Centers relative to the window midpoint. The slider starts at 60%
    # and the switch starts off. Keep the rail strip clear of the thumb.
    patches = {"Slider": {"Rail": (-48, 0, 12), "Thumb": (25, 0, 3)},
               "Switch": {"Thumb": (-9, 0, 3)}, "Checkbox": {"Face": (0, 0, 3)},
               "Stepper": {"Upper half": (-6, -6, 1)}, "Picker": {"Segment": (-67, 0, 3)}}
    # Avoid the label, focus outline and rim, including on the capsule.
    if control in ("Glass", "Toggle", "Prominent", "Bordered"):
        patches[control] = {"Face": (-35, 0, 3)}
    height, width = pixels.shape[1:3]
    held = (times >= 0) & (times < exit_time)
    result = {}
    if control == "Plain":
        # A plain action has no filled face. Track the original lettering
        # against an empty strip outside the label, excluding the focus ring.
        x, y = width // 2, height // 2
        box = pixels[:, y-8*scale:y+8*scale, x-33*scale:x+33*scale, :3].astype(np.int16)
        field = pixels[baseline, y, x-48*scale, :3]
        ink = np.max(np.abs(box[baseline] - field), axis=2) > 32
        result["Label"] = None
        if ink.any():
            delta = np.abs(box[held][:, ink] - box[baseline, ink])
            hits = np.flatnonzero(np.median(delta, axis=1).max(axis=1) > 2)
            if hits.size:
                result["Label"] = round(float(times[held][hits[0]]) * 1000, 2)
    for label, (cx, cy, radius) in patches.get(control, {}).items():
        x, y, dx = width // 2 + cx * scale, height // 2 + cy * scale, radius * scale
        strip = pixels[:, y-scale:y+scale, x-dx:x+dx, :3]
        rgb = np.median(strip, axis=(1, 2))
        changed = np.max(np.abs(rgb - rgb[baseline]), axis=1) > 2
        hits = np.flatnonzero(held & changed)
        result[label] = round(float(times[hits[0]]) * 1000, 2) if hits.size else None
    return result


def lift_timing(pixels, scale, control, times, baseline, end):
    """Limit both holds to the same 200 ms window, before exit or cancellation."""
    end = min(end, 0.2)
    held = times[(times >= 0) & (times < end)]
    dt = np.diff(held)
    return dict(onset=first_press(pixels, scale, control, times, baseline, end),
                frames=len(held), duration=round(end * 1000, 2),
                first=round(float(held[0]) * 1000, 2) if held.size else None,
                last=round(float(held[-1]) * 1000, 2) if held.size else None,
                gap=round(float(dt.max()) * 1000, 2) if dt.size else None)


def recorded_stream(path, width, height):
    log = json.loads((path / "clock.json").read_text())
    times = np.asarray(log["times"])
    if ((log["width"], log["height"]) != (width, height) or not times.size
            or not np.isfinite(times).all() or (np.diff(times) < 0).any()):
        raise ValueError(f"Invalid presentation trace in {path}")
    pixels = np.fromfile(path / "frames.bgra", dtype=np.uint8).reshape(len(times), height, width, 4)
    return times, pixels, log["events"]


def filmstrip(control, scale, pixels, times, start, stop, duration):
    """A real baseline and each subsequent presentation. Never fill in a missing frame."""
    if not start < stop:
        raise ValueError(f"Invalid {control} recording interval")
    first = np.searchsorted(times, start) - 1
    if first < 0:
        return None
    end = min(stop, start + duration)
    last = np.searchsorted(times, end, side="right" if end < stop else "left")
    half = (REGIONS[control][0] // 2 + 5) * scale
    x = pixels.shape[2] // 2
    frames = []
    last_image = None
    for index in range(first, last):
        crop = pixels[index, :, x-half:x+half, 2::-1]
        if last_image is not None and np.array_equal(crop, last_image):
            # Preserve the presentation time of a repeated image without
            # embedding an identical PNG for every display tick.
            image = None
        else:
            data = io.BytesIO()
            Image.fromarray(crop).save(data, format="PNG")
            image = base64.b64encode(data.getvalue()).decode()
            last_image = crop
        frames.append([round(float(times[index] - start) * 1000, 3), image])
    return dict(duration=round((end - start) * 1000, 3), frames=frames)


def motion(folder, channels, control, scale):
    """Measure completed frames on the host clock, independent of still capture time."""
    traces = {}
    bar = control == "Progress"
    for channel in channels:
        path = folder / channel / "motion"
        if not path.is_dir():
            continue  # Artifacts predating continuous capture.
        width, height = (240 * scale, 1) if bar else (300 * scale, 40 * scale)
        stamps, pixels, marks = recorded_stream(path, width, height)
        times = stamps - marks["start"]
        before = np.flatnonzero(times < 0)
        if not before.size:
            # Never call a late first sample a resting reference.
            traces[channel] = None
            continue
        baseline = before[-1]
        clips = {}
        if not bar:
            clips["press"] = filmstrip(control, scale, pixels, stamps, marks["start"], marks["exit"], .2)
        if not bar and channel != "contact":
            clips["exit"] = filmstrip(control, scale, pixels, stamps, marks["exit"], marks["up"], .6)
            if stamps[-1] > marks["up"]:
                # The stream ends on its final presentation. Include that
                # frame even when the window stops drawing after release.
                clips["cancel"] = filmstrip(control, scale, pixels, stamps, marks["up"],
                                            np.nextafter(stamps[-1], np.inf), .5)
        if control in ("Switch", "Slider"):
            travel = path.parent / "travel/motion"
            if travel.is_dir():
                clock, images, legs = recorded_stream(travel, width, height)
                for name, end in (("reverse", "forward"), ("forward", "release")):
                    clips[name] = filmstrip(control, scale, images, clock, legs[name], legs[end], .7)
        if control == "Stepper" and channel != "contact" and (path.parent / "crossing").is_dir():
            clock, images, legs = recorded_stream(path.parent / "crossing/motion", width, height)
            clips["cross"] = filmstrip(control, scale, images, clock, legs["cross"], legs["release"], 1.4)
        repeat = "repeatStart" in marks
        if repeat:
            if (channel != "contact" or bar
                    or not marks["up"] < marks["repeatStart"] < marks["repeatExit"]):
                raise ValueError(f"Invalid second lift in {path}")
            # Keep the existing plot and peak confined to the first gesture.
            split = marks["repeatStart"] - marks["start"]
            cutoff = np.searchsorted(times, split)
            second = times - split
            reset = np.flatnonzero((times >= marks["up"] - marks["start"]) & (times < split))
            if clips and reset.size:
                clips["repeat"] = filmstrip(control, scale, pixels, stamps, marks["repeatStart"],
                                            marks["repeatExit"], .2)
            holds = [lift_timing(pixels, scale, control, times, baseline, marks["exit"] - marks["start"]),
                     lift_timing(pixels, scale, control, second, reset[-1], marks["repeatExit"] - marks["repeatStart"])
                     if reset.size else None]
            if any(k in marks for k in ("pressEntered", "pressReturned", "repeatEntered", "repeatReturned")):
                for hold, prefix, start, end in zip(holds, ("press", "repeat"), ("start", "repeatStart"),
                                                     ("exit", "repeatExit"), strict=True):
                    submitted = marks[start]
                    entered = marks.get(prefix + "Entered", np.nan)
                    returned = marks.get(prefix + "Returned", np.nan)
                    if not submitted <= entered <= returned <= marks[end]:
                        raise ValueError(f"Invalid {prefix} contact clock in {path}")
                    if hold is not None:
                        hold.update(queue=round((entered - submitted) * 1000, 2),
                                    responder=round((returned - entered) * 1000, 2))
            times, pixels = times[:cutoff], pixels[:cutoff]
        if bar:
            # Amber fill has a high red channel against the teal field.
            values = (pixels[:, 0, :, 2] > 180).sum(axis=1) / scale
        else:
            w, h = (n * scale // 2 for n in REGIONS[control])
            roi = pixels[:, height//2-h:height//2+h, width//2-w:width//2+w, :3]
            reference = roi[baseline].astype(np.int16)
            values = [np.count_nonzero(np.any(np.abs(frame-reference) > 1, axis=2)) for frame in roi]
        events = {k: round((v-marks["start"])*1000, 2) for k, v in marks.items()
                  if not k.startswith(("repeat", "pressEntered", "pressReturned"))}
        traces[channel] = dict(events=events, samples=[
            [round(float(t)*1000, 2), float(v)] for t, v in zip(times[baseline:], values[baseline:], strict=True)])
        if repeat:
            traces[channel]["holds"] = holds
        if clips:
            traces[channel]["clips"] = clips
        if not bar:
            onset = first_press(pixels, scale, control, times, baseline, marks["exit"] - marks["start"])
            if onset:
                traces[channel]["onset"] = onset
    if traces and traces.keys() != set(channels):
        raise ValueError(f"Incomplete motion comparison in {folder}")
    return traces


def indicators(folder):
    """Pair host updates, keeping the early linear animation visible."""
    channels = ("swiftui", "gpui")
    settings, other = [json.loads((folder / c / "input.json").read_text()) for c in channels]
    if settings != other:
        raise ValueError(f"Mismatched indicator inputs in {folder}")
    tints = settings.pop("tints", [])
    follow_up = settings.pop("followUpMS", None)
    levels = settings.pop("levels")
    if levels != [0, 1, 25, 50, 73, 99, 100, 37, 0, 73, 25, 0] + [73] * len(tints):
        raise ValueError(f"Unexpected indicator levels in {folder}")
    colors = [0xffb333] * 9 + [0xf04f7a] * 2 + [0xffb333] + tints
    times = {"frame": "450 ms"}
    if follow_up:
        times["late"] = f"+{follow_up} ms"
    samples = [(i, f"{phase}-{i}", phase) for i in range(len(levels)) for phase in times]
    states = {key: [levels[i]] for i, key, _ in samples}
    titles = {key: f"{levels[i]}% · #{colors[i]:06X} · {times[phase]}" for i, key, phase in samples}
    scale = settings["scale"]
    for control in INDICATOR_Y:
        frames = {c: {} for c in channels}
        previous = {}
        errors = {}
        widths = {}
        for i, key, phase in samples:
            crops = []
            for channel in channels:
                path = folder / channel / f"{key}.png"
                frames[channel][key], region = read_image(path, scale, control)
                crops.append(region)
                # The capacity bar visibly changes even between 0 and 1%.
                # Unlike progress it has no minimum cap. Catch stale frames
                # from a busy compositor even if the host reports the new value.
                if control == "Capacity":
                    if (phase == "frame" and i and levels[i] != levels[i - 1]
                            and np.array_equal(region, previous[channel])):
                        raise ValueError(f"Unchanged capacity after a value change in {path}")
                    if phase == "late" and not np.array_equal(region, previous[channel]):
                        raise ValueError(f"Capacity changed under a fixed value in {path}")
                    previous[channel] = region
                if control == "Progress":
                    # The leading cap exists even at zero. A sample farther
                    # along the track can see the unfilled part during motion.
                    expected = [(colors[i] >> n) & 255 for n in (16, 8, 0)]
                    line = abs(region[4 * scale] - expected).max(axis=1)
                    if line[2 * scale] > 4:
                        raise ValueError(f"Stale indicator fill in {path}")
                    width = float(np.count_nonzero(line <= 8)) / scale
                    widths.setdefault(key, []).append(width)
                    target = max(4, 2.4 * levels[i] - 1)
                    if phase == "late" and abs(width - target) > 3:
                        raise ValueError(f"Late progress width {width} pt for {levels[i]}% in {path}")
            errors[key] = round(float(np.abs(crops[0] - crops[1]).mean()), 2)
        trace = motion(folder, channels, control, scale) if control == "Progress" else {}
        yield control, dict(settings=settings, pointer="Programmatic updates", titles=titles, motion=trace,
                            frames=frames, values={c: states for c in channels}, errors=errors,
                            region=REGIONS[control], widths=widths, match=True)


def control_edges(regions, scale, control, settings):
    """Compare both sides of a known contour without diluting the rim with the face."""
    if control in ("Switch", "Slider"):
        if (settings["reduceMotion"] or settings["reduceTransparency"] or settings["increaseContrast"]
                or not settings["os"].startswith("Version 26.")):
            return {}
    elif control not in ("Glass", "Toggle", "Prominent"):
        return {}
    height, width = next(iter(regions["swiftui"].values())).shape[:2]
    y, x = np.ogrid[:height, :width]
    x = (x + 0.5 - width / 2) / scale
    dy = np.abs((y + 0.5 - height / 2) / scale)
    button = np.hypot(np.maximum(abs(x) - 38, 0), np.maximum(dy - 6, 0)) - 6
    edges = {}
    for stage, native in regions["swiftui"].items():
        distance = button
        if control == "Switch":
            # Only the steady 50 × 30 pt hold has a fixed centre and no stretch.
            offset = {"lifted": -9, "selected-lifted": 9}.get(stage)
            if offset is None:
                continue
            distance = np.hypot(np.maximum(abs(x - offset) - 10, 0), dy) - 15
        elif control == "Slider":
            # Quartz presses the 60% stop, 25 pt to the right of center.
            # The vertical exit keeps this position until mouse-up.
            if stage not in ("lifted", "outside"):
                continue
            distance = np.hypot(np.maximum(abs(x - 25) - 3, 0), dy) - 10
        bands = ((distance > -2) & (distance <= 0), (distance > 0) & (distance <= 2))
        delta = np.abs(native - regions["gpui"][stage])
        edges[stage] = [round(float(delta[band].mean()), 2) for band in bands]
    return edges


def accent_sides(regions, settings, control):
    # On the regular 1× Mac 26 button the top and both vertical edges of
    # the accent agree. Mac 27 has directional reflections instead.
    if (settings["scale"] != 1 or not settings["os"].startswith("Version 26.")
            or settings["increaseContrast"]):
        return {}
    errors = {}
    for stage in {"Prominent": ("rest", "held"), "Toggle": ("selected",)}.get(control, ()):
        if stage not in regions["swiftui"]:
            continue
        native = regions["swiftui"][stage]
        actual = regions["gpui"][stage]
        # The 92 × 28 crop includes a two-point margin on every side.
        # Use a strip away from the radius and text on each side separately.
        for x in (2, -3):
            side = np.median(native[10:18, x], axis=0)
            if np.max(np.abs(side - native[2, 46])) > 3:
                continue
            delta = np.max(np.abs(side - np.median(actual[10:18, x], axis=0)))
            errors[f"{stage} {'left' if x == 2 else 'right'}"] = float(delta)
    return errors


def sample(folder, control):
    frames, regions, values, settings = {}, {}, {}, None
    pointer = None
    for channel in ("swiftui", "gpui", "contact"):
        root = folder / channel
        if channel == "contact" and not root.exists():
            continue  # Early artifacts only recorded the pointer pair.
        report = json.loads((root / "tracking.json").read_text())
        if control in ("Glass", "Prominent", "Plain", "Bordered") and report["control"] != control:
            raise ValueError(f"Wrong action style in {root}")
        values[channel] = report.pop("valueAndChanges")
        source = report.pop("input", "AppKit mouse events")
        if channel != "contact" and pointer is None:
            pointer = source
        expected = "simulated GPUIView contacts" if channel == "contact" else pointer
        if source != expected or pointer not in ("AppKit mouse events", "Quartz mouse events"):
            raise ValueError(f"Mislabeled input in {root}")
        if settings is not None and settings != report:
            raise ValueError(f"Cannot compare different display settings in {folder}")
        settings = report
        paths = {path.stem: path for path in root.glob("*.png")}
        order = CONTACT if channel == "contact" else POINTER
        if not set(values[channel]) <= paths.keys() or not paths or set(paths) - set(order + TAIL):
            raise ValueError(f"Missing or unexpected screenshot in {root}")
        if channel == "contact" and paths.keys() != values[channel].keys():
            raise ValueError(f"Missing contact observation in {root}")
        frames[channel], regions[channel] = {}, {}
        for state in dict.fromkeys(order + TAIL):
            if state in paths:
                frames[channel][state], regions[channel][state] = read_image(
                    paths[state], report["scale"], control)
    if frames["swiftui"].keys() != frames["gpui"].keys():
        raise ValueError(f"Unpaired pointer capture in {folder}")
    drift, interior, revisits = {}, {}, {}
    reference = frames["swiftui"]
    if control == "Stepper" and {"crossed-early", "crossed-limit"} & reference.keys():
        for channel in ("swiftui", "gpui"):
            # A correct final binding can hide a stuck pressed face. Check
            # the lower half while held, before mouse-up can clear it.
            states = regions[channel]
            y = states["minimum"].shape[0] // 2
            early = min(np.abs(states["crossed-early"][y:] - states[base][y:]).mean()
                        for base in ("middle", "minimum"))
            limit = np.abs(states["crossed-limit"][y:] - states["minimum"][y:]).mean()
            if early < 3 or limit > 2:
                raise ValueError(f"Missing stepper response or stuck repeat in {folder}/{channel}: "
                                 f"early {early:.2f}, limit {limit:.2f}")
    if any(k.endswith("-later") for k in reference):
        # Early prominent captures only visited black and white.
        extended = control in ("Glass", "Toggle") or (
            control == "Prominent" and "gray" in reference)
        fields = list(BUTTON_FIELDS) if extended else ["black", "white"]
        if any(key.startswith(REVISITS) for key in reference):
            fields.extend(REVISITS)
        if any(key.startswith(ENABLED) for key in reference):
            fields.extend(ENABLED)
        # The earliest toggle studies only have the two stationary samples.
        presses = control != "Toggle" or "black-press" in reference or "black-cancel" in reference
        for field in fields:
            later = field + "-later"
            stages = [field, later]
            if presses and field not in ("blue", "teal", "plum-ready"):
                stages.extend((field + "-press", field + "-cancel"))
            if not set(stages) <= reference.keys():
                raise ValueError(f"Incomplete {field} sequence in {folder}")
            drift[later] = [round(float(np.abs(regions[c][later] - regions[c][field]).mean()), 2)
                            for c in ("swiftui", "gpui")]
            if control != "Plain":
                # Same 3 × 12 pt strip as the original 1× toggle study.
                s = settings["scale"]
                for stage in stages:
                    interior[stage] = [
                        np.median(regions[c][stage][8*s:20*s, 8*s:11*s], axis=(0, 1)).round().astype(int).tolist()
                        for c in ("swiftui", "gpui")]
                    if field in REVISITS or field == "black-ready":
                        # Compare each host with itself, including held and
                        # cancelled samples, without counting label pixels.
                        first = stage.replace("-return", "").replace("-ready", "")
                        revisits[stage] = [int(np.abs(np.subtract(now, old)).max())
                                           for now, old in zip(interior[stage], interior[first])]
    errors = {state: round(float(np.abs(reference - regions["gpui"][state]).mean()), 2)
              for state, reference in regions["swiftui"].items()}
    feedback = {}
    contact = regions.get("contact", {})
    focus = {}
    focus_file = folder / "contact/focus.json"
    if focus_file.exists():
        focus = json.loads(focus_file.read_text())
        if contact.keys() != focus.keys() or not {"one-left", "blocked-move"} <= contact.keys():
            raise ValueError(f"Incomplete surviving contact study in {folder}")
    for key, tile in contact.items():
        # Compare like input to like input. Ignore one-level rounding noise.
        base = "disabled" if key in ("disabled-held", "blocked") else "rest"
        feedback[key] = int(np.count_nonzero(np.abs(tile - contact[base]).max(axis=2) > 1))
    edges = control_edges(regions, settings["scale"], control, settings)
    reflection = {}
    if control == "Switch" and {"lifted", "selected-lifted"} <= edges.keys():
        reflection = switch_reflection(regions, settings["scale"])
    return dict(settings=settings, pointer=pointer, frames=frames, values=values, errors=errors,
                reflection=reflection,
                accentSides=accent_sides(regions, settings, control),
                edges=edges, lipErrors=thumb_lip_errors(regions, edges, control, settings["scale"]),
                feedback=feedback, focus=focus, drift=drift, interior=interior, revisits=revisits,
                motion=motion(folder, frames, control, settings["scale"]),
                region=REGIONS[control], match=values["swiftui"] == values["gpui"])


def thumb_lip_errors(regions, edges, control, scale):
    """Measure the single shadowed row separately from the larger face."""
    if scale != 1 or control not in ("Switch", "Slider"):
        return {}
    # Only stable holds eligible for the Mac 26 contour comparison. Keep
    # the median strip within the straight portion of each cap.
    strips = ({"lifted": (-9, 15, 6), "selected-lifted": (9, 15, 6)}
              if control == "Switch" else {"lifted": (25, 10, 2)})
    errors = {}
    for state, (offset, radius, half) in strips.items():
        if state not in edges:
            continue
        colors = []
        for source in ("swiftui", "gpui"):
            tile = regions[source][state]
            x, y = tile.shape[1] // 2 + offset, tile.shape[0] // 2 - radius
            colors.append(np.median(tile[y, x-half:x+half], axis=0))
        errors[state] = round(float(np.abs(colors[0]-colors[1]).mean()), 2)
    return errors


def switch_reflection(regions, scale):
    """Follow the rail's color from the rim into the face, relative to the cap."""
    def strip(source, state, offset):
        tile = regions[source][state]
        x = tile.shape[1] // 2 + offset * scale
        y = tile.shape[0] // 2 - 14 * scale
        rows = tile[y:y+5*scale, x-6*scale:x+6*scale]
        return np.median(rows.reshape(5, -1, 3), axis=1)

    native, glass = [strip(source, "selected-lifted", 9) - strip(source, "lifted", -9)
                     for source in ("swiftui", "gpui")]
    return dict(native=native.tolist(), glass=glass.tolist(),
                error=round(float(np.abs(native-glass).mean()), 2))


def check_feedback(studies, controls_to_check):
    """Guard actual contact feedback even if every binding is correct."""
    failures = []
    for mode, themes in studies.items():
        for theme, controls in themes.items():
            for control in controls_to_check:
                label = f"{mode} {theme} {control}"
                sample = controls.get(control)
                if not sample or not sample.get("feedback"):
                    raise ValueError(f"Missing contact recording for {label}")
                pixels = sample["feedback"]
                for stage, delta in sample.get("lipErrors", {}).items():
                    print(f"{label} {stage} upper rim RGB difference {delta}/255")
                    if delta > 18:
                        failures.append(f"{label} {stage} upper rim differs by {delta}/255")
                for side, delta in sample.get("accentSides", {}).items():
                    if delta > 8:
                        failures.append(f"{label} {side} accent differs by {delta:.0f}/255")
                # Ignore isolated rounding differences. A real press must
                # affect at least 1% of the crop at either display scale.
                w, h = sample["region"]
                area = w * h * sample["settings"]["scale"] ** 2
                presses = ["held", "repeat-press", "steady", "ready"]
                if control == "Stepper":
                    presses.append("returned")
                    trace = sample["motion"].get("contact")
                    for number, hold in enumerate(trace.get("holds", []) if trace else [], 1):
                        if not hold or not hold["frames"]:
                            continue
                        onset = hold["onset"]["Upper half"]
                        # The paired press still is requested 100 ms after
                        # the responder returns. Earlier frames alone cannot
                        # establish that the movie missed the same state.
                        deadline = 100 + hold.get("queue", 0) + hold.get("responder", 0)
                        if onset is None and hold["last"] >= deadline:
                            failures.append(f"{label} no pressed frame during hold {number}")
                        elif onset is not None and "queue" in hold:
                            print(f"{label} hold {number} queue {hold['queue']} ms, "
                                  f"responder {hold['responder']} ms, visible at {onset} ms")
                    # A frozen enabled face can pass all the checks against
                    # the disabled baseline if that baseline is stale too.
                    for stage in ("minimum", "maximum", "disabled"):
                        if pixels.get(stage, 0) < .01 * area:
                            failures.append(f"{label} still shows the resting face at {stage}")
                for stage in presses:
                    if pixels.get(stage, 0) < .01 * area:
                        focus = sample.get("focus", {}).get(stage, "unrecorded")
                        failures.append(f"{label} has no visible response at {stage} (focus {focus})")
                clear = ["cancelled", "cancel-press", "after-press", "disabled-held", "blocked"]
                if control == "Stepper":
                    clear.extend(("released", "middle"))
                if "one-left" in pixels or "blocked-move" in pixels:
                    clear.extend(("one-left", "blocked-move"))
                if control == "Switch":
                    if reflection := sample.get("reflection"):
                        native, glass = (np.array(reflection[key])[:, 2] for key in ("native", "glass"))
                        print(f"{label} reflected rail change (blue / 255): SwiftUI {native}, Glassloom {glass}")
                        if native[0] >= 40 and glass[0] < native[0] / 2:
                            failures.append(f"{label} upper lip lost the selected rail")
                        # One bright line alone can hide an abrupt, empty band below it.
                        if sample["settings"]["scale"] == 1 and native[0] >= 40:
                            if np.max(np.abs(native-glass)) > 14 or reflection["error"] > 5:
                                failures.append(f"{label} reflected rail falls off differently from SwiftUI")
                    # Older traces end during recoil. Never grade an
                    # in-flight thumb against a stationary one.
                    if "after-recoil" in pixels:
                        clear.append("after-recoil")
                else:
                    clear.extend(("aborted", "both-up"))
                for stage in clear:
                    if stage not in pixels or pixels[stage] > .002 * area:
                        failures.append(f"{label} failed to clear feedback at {stage}")
    if failures:
        raise ValueError("\n".join(failures))


def check_tracks(studies, controls_to_check):
    """Compare the effect of Reduce Transparency at rest, independently of label rasterization."""
    if "standard" not in studies or "initial" not in studies:
        print("No second accessibility pass. Skipping flat track comparison.")
        return
    for theme in ("light", "dark"):
        for control in ("Picker", "Stepper", "Switch"):
            if control not in controls_to_check:
                continue
            first, second = [studies[key][theme][control] for key in ("initial", "standard")]
            a, b = first["settings"], second["settings"]
            if a["reduceTransparency"] == b["reduceTransparency"] or a["increaseContrast"] or b["increaseContrast"]:
                continue
            if any(a[k] != b[k] for k in ("scale", "os", "control")):
                raise ValueError(f"Mismatched track settings for {theme} {control}")
            for state in ("rest", "disabled", "plum", "plum-disabled"):
                if state not in first["errors"] and state not in second["errors"]:
                    continue  # Older replays only have the teal backdrop.

                def region(sample, channel):
                    raw = base64.b64decode(sample["frames"][channel][state])
                    with Image.open(io.BytesIO(raw)) as tile:
                        x, y = tile.width // 2, tile.height // 2
                        w, h = (v * a["scale"] // 2 for v in sample["region"])
                        return np.array(tile.crop((x-w, y-h, x+w, y+h)), dtype=np.int16)

                native, glass = [float(np.abs(region(first, k) - region(second, k)).mean())
                                 for k in ("swiftui", "gpui")]
                # Only enforce invariance when SwiftUI itself keeps the same face.
                if native <= 1 and glass > 2:
                    raise ValueError(f"{theme} {control} {state} changed with reduced effects: "
                                     f"SwiftUI {native:.2f}, Glassloom {glass:.2f} / 255")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact", type=Path)
    parser.add_argument("output", type=Path)
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--thumbs", action="store_true", help="Require just the switch and slider replay")
    scope.add_argument("--stepper", action="store_true", help="Require just the stepper replay")
    parser.add_argument("--touch", type=Path, help="Optional appkit-touch/touch.json from the same commit")
    parser.add_argument("--check-tracks", action="store_true",
                        help="Require flat tracks to stay stable when the native reference does")
    parser.add_argument("--check-feedback", action="store_true",
                        help="Check visible contact feedback, cancellation and disabled states")
    args = parser.parse_args()
    revision = (args.artifact / "host.txt").read_text().splitlines()[-1]
    studies = {}
    for folder in sorted(args.artifact.glob("*/*/*")):
        if not folder.is_dir():
            continue
        group, theme, control = folder.relative_to(args.artifact).parts
        if theme not in ("light", "dark"):
            raise ValueError(f"Unexpected fixture {folder}")
        controls = studies.setdefault(group, {}).setdefault(theme, {})
        if control == "Indicators":
            controls.update(indicators(folder))
        elif control in REGIONS and control not in INDICATOR_Y:
            controls[control] = sample(folder, control)
        else:
            raise ValueError(f"Unexpected fixture {folder}")
    if not studies:
        parser.error("No captures found")
    touch = {}
    if args.touch:
        touch = json.loads(args.touch.read_text())
        if touch["revision"] != revision:
            parser.error("Use contact and tracking artifacts from the same commit")
    payload = json.dumps(dict(revision=revision, studies=studies, touch=touch),
                         separators=(",", ":")).replace("<", r"\u003c")
    template = Path(__file__).with_name("control-states.html").read_text()
    args.output.write_text(template.replace("/*DATA*/", payload))
    samples = [s for modes in studies.values() for controls in modes.values() for s in controls.values()]
    print(len(samples), "runs,", sum(len(s["errors"]) for s in samples), "paired frames,",
          sum(len(s["frames"].get("contact", {})) for s in samples), "contact frames,",
          sum(not s["match"] for s in samples), "runs with different pointer values or counts")
    required = REGIONS.keys() - INDICATOR_Y.keys()
    if args.thumbs:
        required = {"Switch", "Slider"}
    elif args.stepper:
        required = {"Stepper"}
    if args.check_tracks or args.check_feedback:
        for group, themes in studies.items():
            if set(themes) != {"light", "dark"}:
                raise ValueError(f"Missing appearance in {group}")
    if args.check_tracks:
        check_tracks(studies, required)
    if args.check_feedback:
        check_feedback(studies, required)


if __name__ == "__main__":
    main()

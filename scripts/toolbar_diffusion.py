"""Measure the optional edge treatment on the same input positions as the default."""
from functools import partial
import json

import numpy as np
from PIL import Image

from stripe_metrics import check_displacement
from toolbar_layers import replay_layers
from toolbar_motion import FACE, MASKS, measure, replay


def compare(before, after, scene, theme):
    # Keep the isolated face and the exterior shadow outside the edit.
    for mask in (FACE, MASKS["shadow"]):
        np.testing.assert_array_equal(before[:, mask], after[:, mask])
    rows = [measure(frames, scene, theme) for frames in (before, after)]
    for metric in ("rim", "rim_change", "highlight_change"):
        assert rows[1][metric] < rows[0][metric], (theme, scene, metric, rows)
    return dict(default=rows[0], diffusion=rows[1])


def capture_theme(render, theme, output=None):
    edited = partial(render, group_diffusion=1.)
    motion = {}
    if output:
        output.mkdir(parents=True, exist_ok=True)
    for scene in ("text", "photo"):
        before = replay(render, scene, theme)
        after = replay(edited, scene, theme)
        motion[scene] = compare(before, after, scene, theme)
        if output:
            # The full default sequence is already in the parent directory.
            change = (before ^ after).reshape(-1, 320, 3)
            Image.fromarray(change).save(output/(scene+"-xor.webp"), lossless=True)
    return dict(motion=motion, layers=replay_layers(theme, edited, output),
                stripes=check_displacement(edited, theme))


def record(metal, folder):
    report = {}
    for theme in ("light", "dark"):
        render = partial(metal.render, dark=theme == "dark")
        report[theme] = capture_theme(render, theme, folder/theme)
    (folder/"results.json").write_text(json.dumps(report, indent=2) + "\n")

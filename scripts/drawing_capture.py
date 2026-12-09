"""Read the fixed 560 × 360 pt drawing studies on a common 2× sRGB grid."""
import io
import json

import numpy as np
from PIL import Image, ImageCms


def read(path, scale, metal=False):
    with Image.open(path) as im:
        assert im.width == 560*scale and im.height in (360*scale, (360+int(metal))*scale), path
        rgb = im.convert("RGB")
        if "icc_profile" in im.info:
            profile = ImageCms.getOpenProfile(io.BytesIO(im.info["icc_profile"]))
            rgb = ImageCms.profileToProfile(rgb, profile, ImageCms.createProfile("sRGB"))
        image = np.array(rgb, dtype=np.int16)[:360*scale]
    # Duplicate 1× pixels without inventing intermediate colors.
    return image if scale == 2 else image.repeat(2, axis=0).repeat(2, axis=1)


def mac_conditions(folder, theme, states):
    conditions = json.loads((folder/"swiftui/conditions.json").read_text())
    assert conditions["scale"] == 2 and conditions["keyWindow"]
    assert conditions["appearance"] == ("NSAppearanceNameDarkAqua" if theme == "dark" else "NSAppearanceNameAqua")
    assert not any(conditions[k] for k in ("increaseContrast", "reduceTransparency", "reduceMotion"))
    windows = json.loads((folder/"gpui/conditions.json").read_text())
    for state in states:
        window = windows[state+".png"]
        assert window["applicationActive"] and window["mainWindow"]
        assert all(window[k] == v for k, v in conditions.items())
    return conditions

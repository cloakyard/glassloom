"""Regrade paired SwiftUI sidebar controls and retained AppKit row actions."""
import json
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sidebar = runpy.run_path(str(ROOT / "scripts/verify-sidebar.py"))
navigation = runpy.run_path(str(ROOT / "scripts/verify-outline-navigation.py"))
data = HERE / "appearance"


def error(a, b):
    return max(abs(x - y) for key in a for x, y in zip(a[key], b[key], strict=True))


def check(theme):
    colors = sidebar["colors"]
    recent = data / "sidebar" / theme
    native = colors(recent / "swiftui", False, 2)
    new = colors(recent / "gpui", True, 2)
    old = colors(data / "before" / theme, True, 2)
    for backdrop in ("light", "dark", "red", "blue"):
        assert colors(data / "backdrop" / (theme + "-" + backdrop), False, 2) == native
    assert error(native, old) == 6
    assert error(native, new) == 3
    assert native["active"] == new["active"] == old["active"]
    # The earlier standard palette in verification/outline-menu matched
    # the previous renderer. Regrade every new frame against it as well.
    assert error(old, new) == 3
    sidebar["inspect"](recent / "gpui", 2, theme, metal=True, palette=old)
    assert sidebar["mac"](data / "sidebar", theme) == json.loads(
        (data / "sidebar/results.json").read_text()
    )[theme]
    report = navigation["grade"](
        data / "navigation/sidebar" / theme / "gpui", False, theme == "dark", retina=True
    )
    assert report == dict(states=19, actions=13, visible=96, offscreen=58)
    print(theme, native, new, report)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O to enable checks")
    for theme in ("light", "dark"):
        check(theme)

"""Use the same DirectWrite inputs before and after fixing logical-to-visual placement."""
from pathlib import Path
import runpy
import unittest


BIDI = runpy.run_path(str(Path(__file__).with_name("verify-toolbar-bidi.py")))
ROOT = BIDI["ROOT"]


class MixedTitles(unittest.TestCase):
    def test_windows_run_order_is_visible_in_both_appearances(self):
        for theme in ("light", "dark"):
            for language in ("ar", "he"):
                with self.subTest(theme=theme, language=language):
                    def check(folder):
                        names = (f"{language}-long", f"{language}-city", "trip", f"{language}-mixed", "dots")
                        ink = {}
                        for key, name in zip(BIDI["TITLES"], names):
                            frame = BIDI["pixels"](folder / f"{name}.png")
                            ink[key] = BIDI["title_ink"](frame[-280:], 1)[0]
                        BIDI["check_order"](ink, 1, language)

                    # The old title has the expected width and all characters.
                    # It puts Paris on the right and the ellipsis at the wrong end.
                    with self.assertRaisesRegex(AssertionError, "ellipsis"):
                        check(ROOT / "before" / theme)
                    check(ROOT / "windows" / theme / "bidi")

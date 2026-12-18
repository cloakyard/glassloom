"""Rebuild the tiny original OpenType fixture used by touch_edit --check-text.

Requires fontTools only to regenerate. The test font uses three vertical bars
for ffi and two for ff, with cuts in the gaps. A required substitution keeps
this probe independent of the platform's default optional ligature settings.
"""
from pathlib import Path

from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen


def bars(width, cuts):
    pen = TTGlyphPen(None)
    for left, right in zip([0, *cuts], [*cuts, width]):
        pen.moveTo((left + 40, 0))
        pen.lineTo((left + 40, 650))
        pen.lineTo((right - 40, 650))
        pen.lineTo((right - 40, 0))
        pen.closePath()
    return pen.glyph()


glyphs = {".notdef": (500, []), "space": (250, []), "m": (600, []),
          "f": (400, []), "i": (300, []), "ff": (900, [240]), "ffi": (1200, [240, 820])}
font = FontBuilder(1000, isTTF=True)
font.setupGlyphOrder(list(glyphs))
font.setupCharacterMap({32: "space", **{ord(c): c for c in "mfi"}})
font.setupGlyf({name: TTGlyphPen(None).glyph() if name == "space" else bars(w, cuts)
                for name, (w, cuts) in glyphs.items()})
font.setupHorizontalMetrics({name: (w, 0 if name == "space" else 40)
                             for name, (w, _) in glyphs.items()})
font.setupHorizontalHeader(ascent=800, descent=-200)
font.setupNameTable(dict(familyName="Glassloom Stops", styleName="Regular",
                         fullName="Glassloom Stops Regular", psName="GlassloomStops-Regular"))
font.setupOS2(sTypoAscender=800, sTypoDescender=-200, usWinAscent=800, usWinDescent=200)
font.setupPost()
addOpenTypeFeaturesFromString(font.font, """
languagesystem DFLT dflt;
languagesystem latn dflt;
feature rlig { sub f f i by ffi; sub f f by ff; } rlig;
table GDEF {
    GlyphClassDef [m f i], [ff ffi], [], [];
    LigatureCaretByPos ff 240;
    LigatureCaretByPos ffi 240 820;
} GDEF;
""")
font.font.recalcTimestamp = False
font.font["head"].created = font.font["head"].modified = 3800000000
font.save(Path(__file__).resolve().parents[1] / "crates/glassloom/examples/touch_edit/stops.ttf")

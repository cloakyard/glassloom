"""Check whole windows from compare-paths and compare-shapes across both builds."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from PIL import Image


def check(base, revised, theme, count):
    old, new = (root/theme/"gpui" for root in (base, revised))
    hits = (old/"hits.txt").read_text()
    assert hits and hits == (new/"hits.txt").read_text()
    settings, active = [json.loads((root/"conditions.json").read_text()) for root in (old, new)]
    assert settings == active and len(settings) == count
    for root in (old, new):
        assert {p.name for p in root.glob("*.png")} == set(settings)
    digests = {}
    for name, conditions in sorted(settings.items()):
        assert conditions["scale"] == 2 and conditions["keyWindow"] and conditions["applicationActive"]
        assert ("Dark" in conditions["appearance"]) == (theme == "dark")
        assert not any(conditions[key] for key in ("reduceMotion", "increaseContrast", "reduceTransparency"))
        with Image.open(old/name) as a, Image.open(new/name) as b:
            assert a.size == b.size
            rgba = a.convert("RGBA").tobytes()
            assert rgba == b.convert("RGBA").tobytes(), (theme, name)
            digests[name] = sha256(rgba).hexdigest()
    assert len(set(digests.values())) > 1
    assert all(c == conditions for c in settings.values())
    return dict(conditions=conditions, dimensions=a.size, hits=hits.splitlines(), rgbaSha256=digests)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paths", nargs=2, type=Path, required=True, metavar=("BEFORE", "AFTER"))
    parser.add_argument("--shapes", nargs=2, type=Path, required=True, metavar=("BEFORE", "AFTER"))
    args = parser.parse_args()
    out = {}
    for label, pair, count in (("paths", args.paths, 4), ("shapes", args.shapes, 18)):
        assert pair[0].resolve() != pair[1].resolve()
        reports = [(root/"results.json").read_bytes() for root in pair]
        assert reports[0] == reports[1], label
        out[label] = dict(gradeSha256=sha256(reports[0]).hexdigest(),
                          **{t: check(*pair, t, count) for t in ("light", "dark")})
    print(json.dumps(out, indent=2))

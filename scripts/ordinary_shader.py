"""Build the Linux standalone surface variant from the shared glass shader."""
from pathlib import Path
import sys


def ordinary_shader(source):
    # Keep the portable shader valid WGSL. The CPU pipeline still enables
    # ordinary_surface, but Naga needn't parse the largest unreachable blocks.
    output = []
    # Native layout_flags only carries vertical/button bits. The standalone
    # predicate also excludes lenses with a positive reading zoom. Web ports
    # can request both effects and keep these blocks in their own variants.
    stops = {"// @general-only": "// @end-general", "// @button-only": "// @end-general",
             "// @skip-native-single": "// @end-skip"}
    skipping = None
    for number, line in enumerate(source.splitlines(keepends=True), 1):
        marker = line.strip()
        if marker in stops:
            if skipping:
                raise ValueError(f"nested shader block at line {number}")
            skipping = stops[marker]
        elif marker in stops.values():
            if skipping != marker:
                raise ValueError(f"unmatched {marker} at line {number}")
            skipping = None
        elif not skipping:
            output.append(line)
    if skipping:
        raise ValueError("unclosed shader block")
    return "".join(output)


if __name__ == "__main__":
    source, dest = map(Path, sys.argv[1:])
    dest.write_text(ordinary_shader(source.read_text()))

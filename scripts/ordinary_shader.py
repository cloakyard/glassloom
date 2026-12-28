"""Build the Linux standalone surface variant from the shared glass shader."""
from pathlib import Path
import sys


def ordinary_shader(source):
    # Keep the portable shader valid WGSL. The CPU pipeline still enables
    # ordinary_surface, but Naga needn't parse the largest unreachable blocks.
    output = []
    skipping = False
    for number, line in enumerate(source.splitlines(keepends=True), 1):
        if line.strip() in ("// @general-only", "// @button-only"):
            if skipping:
                raise ValueError(f"nested general-only block at line {number}")
            skipping = True
        elif line.strip() == "// @end-general":
            if not skipping:
                raise ValueError(f"unmatched end-general at line {number}")
            skipping = False
        elif not skipping:
            output.append(line)
    if skipping:
        raise ValueError("unclosed general-only block")
    return "".join(output)


if __name__ == "__main__":
    source, dest = map(Path, sys.argv[1:])
    dest.write_text(ordinary_shader(source.read_text()))

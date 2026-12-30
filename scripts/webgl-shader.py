"""Translate the shared glass fragment for WebGL 2."""
from difflib import SequenceMatcher
from hashlib import sha256
import json
import re
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "shaders/glass.wgsl"
OUTPUT = ROOT / "ports/web/glass-glsl.mjs"


def translate(source):
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "glass.frag"
        wgsl = path.with_suffix(".wgsl")
        wgsl.write_text(source)
        subprocess.run(["naga", "--profile", "es300", "--entry-point", "fragment", wgsl, path], check=True)
        code = path.read_text()
    # Keep WGSL and all sampled textures top-first. A direct overlay has
    # no presentation blit to flip the rows, so map its fragment center.
    entry = "void main() {\n    vec4 position = gl_FragCoord;"
    if not code.startswith("#version 300 es") or code.count(entry) != 1:
        raise ValueError("Unexpected GLSL profile or coordinate convention")
    code = code.replace(entry, "uniform float canvasHeight;\n" + entry +
                        "\n    if (canvasHeight > 0.0) position.y = canvasHeight - position.y;")
    if "layout(std140) uniform Material_block_0Fragment" not in code:
        raise ValueError("Expected the shared material uniform block")
    code = code.replace("Material_block_0Fragment", "GlassParameters").rstrip()
    if "`" in code or "${" in code or "\\" in code:
        raise ValueError("Unexpected template literal syntax in GLSL")
    return code


def mark_dock(source):
    # The Web dock uses circular lenses, buttons and the tab bevel. Mark the
    # other branches before Naga assigns temporary numbers. Leave the shared
    # WGSL (including the native standalone surface) untouched.
    # Require a complete, uniquely indented branch. An added else or a
    # changed condition must stop generation instead of trimming live work.
    body = r"(?:\1 .*\n|\n)+"
    for condition in (
        "if material.members == 1.0 && material.diameters.z < 0.0 && material.inactive < 0.5",
        "if material.members == 0.0",
        "if continuous && corner > 0.0",
        "if continuous && material.inactive < 0.5 && material.increased_contrast < 0.5",
        "if continuous",
        "if !tab",
    ):
        block = r"^( +)" + re.escape(condition) + r" \{\n" + body + r"\1\}$"
        source, count = re.subn(block, r"// @except-dock\n\g<0>\n// @end-general", source, flags=re.M)
        if count != 1:
            raise ValueError("Unexpected dock shader branch: " + condition)
    # The alternative to the tab bevel integrates switch/slider samples.
    block = (r"^( +)if tab && turn > 0\.0 \{\n" + body + r"\1\} else if turn > 0\.0 \{\n"
             + r"(" + body + r")\1\}$")
    matches = list(re.finditer(block, source, flags=re.M))
    if len(matches) != 1:
        raise ValueError("Unexpected non-tab bevel")
    start, end = matches[0].span(2)
    return source[:start] + "// @except-dock\n" + source[start:end] + "// @end-general\n" + source[end:]


def sections(source, compact):
    # Naga folds override values and renumbers temporaries. Carry both
    # boundaries through translation so all variants can share the same
    # text, even when a button and group block are adjacent.
    override = "override ordinary_surface: bool = false;"
    if source.count(override) != 1:
        raise ValueError("Missing ordinary surface override")
    flag = override.replace("false", "true") if compact else override
    names = {"general-only": "glGeneralBegin", "button-only": "glButtonBegin",
             "except-dock": "glDockBegin", "end-general": "glGeneralEnd"}
    keys = re.findall(r"// @(" + "|".join(names) + r")", source)
    if len(keys) % 2 or any((key == "end-general") != (i % 2 == 1) for i, key in enumerate(keys)):
        raise ValueError("Nested or unpaired shader boundaries")
    tagged = source.replace(override, flag + "".join(f"\nfn {name}() {{}}" for name in names.values()))
    for marker, name in names.items():
        tagged = tagged.replace("// @" + marker, name + "();")
    code = translate(tagged)
    for name in names.values():
        declaration = "void " + name + "() {\n    return;\n}\n\n"
        if code.count(declaration) != 1:
            raise ValueError("Unexpected GLSL marker declaration for " + name)
        code = code.replace(declaration, "")
    markers = "|".join(name[2:] for name in names.values())
    parts = re.split(r"^ *gl(" + markers + r")\(\);\n", code, flags=re.M)
    if parts[1::2] != [names[key][2:] for key in keys]:
        raise ValueError("Lost or reordered boundaries in generated GLSL")
    return parts


def generate():
    source = mark_dock(SOURCE.read_text())
    full, compact = sections(source, False), sections(source, True)
    pieces = []
    # Plain surfaces have the ordinary override. Active controls keep
    # button shading from the full source but omit groups and inactivity.
    omit = {"GeneralBegin": "standalone", "ButtonBegin": "plain", "DockBegin": "dock"}
    for i in range(0, len(full), 2):
        section = full[i-1] if i else None
        if section in omit:
            if section == "DockBegin" and full[i] != compact[i]:
                raise ValueError("Dock cuts must preserve the plain shader")
            pieces.append("${" + omit[section] + " ? `` : `" + full[i] + "`}")
            continue
        left, right = (code[i].splitlines(keepends=True) for code in (full, compact))
        for op, a, b, c, d in SequenceMatcher(None, left, right, autojunk=False).get_opcodes():
            general = "".join(left[a:b])
            if op == "equal":
                pieces.append(general)
            else:
                pieces.append("${plain ? `" + "".join(right[c:d]) + "` : `" + general + "`}")
    code = "".join(pieces)
    for helper in ("continuous_member", "material_row"):
        block = r"^vec3 " + helper + r"\(.*?^\}\n\n"
        code, count = re.subn(block, r"${dock ? `` : `\g<0>`}", code, flags=re.M | re.S)
        if count != 1:
            raise ValueError("Unexpected dock helper: " + helper)
    if len(code) > len("".join(full[::2])) * 1.05:
        raise ValueError("Standalone GLSL no longer shares the full shader efficiently")
    return ("// Generated by scripts/webgl-shader.py from shaders/glass.wgsl.\n"
            f"export const sourceHash = {json.dumps(sha256(SOURCE.read_bytes()).hexdigest())};\n"
            "export function glassFragment(standalone = false) {\n"
            '  const dock = standalone === "dock";\n'
            '  const plain = standalone && !dock && standalone !== "controls";\n'
            f"  return `{code}`;\n}}\n")


if __name__ == "__main__":
    from shaders import main

    main([(OUTPUT, generate)])

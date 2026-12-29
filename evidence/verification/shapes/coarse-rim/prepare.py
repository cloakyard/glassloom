import os
import runpy
import sys
from hashlib import sha256
from pathlib import Path

q = Path(sys.argv[1])
q.mkdir(exist_ok=True, parents=True)
(src,) = Path(os.environ["GLASSLOOM_WEB_PACKAGE"]).glob("glassloom-*/glass-*.wgsl")
src = src.read_text()
assert (
    sha256(src.encode()).hexdigest()
    == "3f159e38a5e2b1338655f3a6bb317be113b431f253035baf5bde1cee115ff61c"
)
s = src.replace(
    """            // Keep a partially covered shoulder visible beside the dark keyline.
            coverage += 0.42 * coarse * compact * coverage * (1.0 - coverage);""",
    """            // A coarse pixel blends a wider reflection with its dark keyline.
            // Limit that blend where the ray crosses a strong boundary.
            let contrast = abs(dot(color - original.rgb, luma));
            let blend = coarse * (1.0 - 0.75 * smoothstep(0.05, 0.16, contrast));
            coverage += 0.80 * blend * compact * coverage * (1.0 - coverage);""",
)
s = s.replace(
    "reflection *= mix(1.0, n2, compact);",
    """reflection *= mix(1.0, n2, compact * (1.0 - 0.40 * blend)) * (1.0 - 0.15 * compact * blend);""",
)
assert (
    sha256(s.encode()).hexdigest()
    == "48696004e8374d48895b3450e8e64f30e22b500b884e446dedef872b8c977cac"
)
p = q / "candidate.wgsl"
p.write_text(s)
g = runpy.run_path("scripts/webgl-shader.py")["generate"]
g.__globals__["SOURCE"] = p
(q / "candidate.mjs").write_text(g())

# Alternative using only the existing broad sample and a directional shadow.
only = src.replace("if regular_mix > 0. {", "var edgeluma = 0.0; if regular_mix > 0. {")
only = only.replace(
    "let detail_luma = dot(detail, luma);",
    "let detail_luma = dot(detail, luma); edgeluma = wide_luma;",
)
only = only.replace(
    "0.42 * coarse * compact",
    "(0.8 + 0.8 * (coverage - 0.5) - 0.6 * roll) * coarse * compact",
)
only = only.replace(
    "let compact = select(0.0, gray * roundness, material.dark > 0.5);",
    """let compact = select(0.0, gray * roundness, material.dark > 0.5);
            let roll = smoothstep(0.05, 0.16, abs(dot(color, luma) - edgeluma));
            let zoom = coarse * (1.0 - 0.75 * roll);""",
)
only = only.replace(
    "under = mix(original, vec4f(0, 0, 0, 1), shadow);",
    """if continuous && material.dark > 0.5 {
            let compact = 1.0 - smoothstep(1.0, 1.55, max(member_half.x, member_half.y) / radius);
            let fade = saturate(2.0 - material.scale);
            let drop = 0.027 * rim_weight * fade * compact * saturate(normal.y) * saturate(2.5 - distance);
            shadow += (1.0 - shadow) * drop;
        }
        under = mix(original, vec4f(0, 0, 0, 1), shadow);""",
    1,
)
only = only.replace(
    "reflection *= mix(1.0, n2, compact);",
    "reflection *= mix(1.0, n2, compact * (1.0 - 0.4 * zoom)) * (1.0 - 0.15 * compact * zoom);",
)
(q / "shadow.wgsl").write_text(only)

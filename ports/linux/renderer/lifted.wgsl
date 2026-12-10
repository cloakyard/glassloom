// Active, ungrouped minifying lenses only. The full-material reference is
// shaders/glass.wgsl. The renderer supplies its common declarations and vertex.
@fragment fn fragment(@builtin(position) position: vec4f) -> @location(0) vec4f {
    let uv_scale = vec2f(textureDimensions(backdrop));
    let original = textureSampleLevel(backdrop, filtering, position.xy / uv_scale, 0.0);
    let screen = position.xy - material.center;
    let member = glass_member(screen, material.half_size, material.radius);
    let normal = member.xy;
    let distance = member.z;
    if distance > 0.5 { return original; }
    let ray = screen / max(material.half_size, vec2f(1.0));
    let sample_at = position.xy - ray * material.bend;
    let lod = log2(max(material.frost, 1));
    let spread = material.frost;
    var color = vec3f(0);
    for (var y = -1; y <= 1; y++) {
        for (var x = -1; x <= 1; x++) {
            let weight = select(1., 2., x == 0) * select(1., 2., y == 0) / 16.;
            let uv = (sample_at + vec2f(f32(x), f32(y)) * spread) / uv_scale;
            let tap = textureSampleLevel(backdrop, filtering, uv, lod).rgb;
            color += weight * tap;
        }
    }
    let line = saturate(2.8 * (1.12 + distance / material.scale));
    let glow = 0.66 * exp(min(distance, 0) / (2 * material.scale));
    let facing = pow(abs(normal.y), 2.4);
    let regular_mix = saturate(2.0 * material.strength);
    let frosted_mix = saturate(2.0 * material.strength - 1.0);
    var strength = mix(1., 0.58 - 0.06 * normal.y, regular_mix);
    let luma = vec3f(0.2126, 0.7152, 0.0722);
    let clear = 0.90 * color + select(0.0, 0.092, material.dark > 0.5);
    strength *= 0.20;
    if regular_mix > 0. {
        let detail = textureSampleLevel(backdrop, filtering, sample_at / uv_scale, 0.5).rgb;
        var regular: vec3f;
        var frosted: vec3f;
        if material.dark > 0.5 {
            let wide_luma = dot(color, luma);
            let detail_luma = dot(detail, luma);
            regular = saturate(0.217 * detail + 0.882 * color - 0.083 * detail_luma
                               + 0.124 - (0.047 + 0.417 * wide_luma) * wide_luma);
            frosted = saturate(0.054 * detail + 0.745 * color - 0.006 * detail_luma
                               + 0.161 - (0.379 + 0.165 * wide_luma) * wide_luma);
            strength = mix(1.0, mix(0.249 - 0.034 * normal.y, 0.206 - 0.011 * normal.y, frosted_mix), regular_mix);
        } else {
            regular = saturate(0.41 * detail + 0.62 * color
                                  - 0.14 * dot(detail, luma) - 0.29 * dot(color, luma) + 0.421);
            frosted = saturate(0.177 * detail + 0.514 * color
                                  - 0.089 * dot(detail, luma) - 0.353 * dot(color, luma) + 0.704);
        }
        color = mix(mix(clear, regular, regular_mix), frosted, frosted_mix);
    } else {
        color = clear;
    }
    color *= 1.0 - 0.06 * (1.0 - facing) * line;
    var lit = mix(color, vec3f(1), strength * facing * max(line, glow));
    // The dark side rim opens into a bright reflection along the horizontal edges.
    let inset = -distance / material.scale;
    let edge = 1.0 - smoothstep(0.65, 1.1, inset);
    let crest = 1.0 - smoothstep(0.25, 1.0, abs(inset - 1.0));
    lit = mix(lit, vec3f(1.0), 0.30 * facing * crest);
    lit *= 1.0 - edge * mix(0.65, select(0.38, 0.04, material.dark > 0.5), facing);
    return mix(original, vec4f(saturate(lit + material.brightness), 1), saturate(0.5 - distance));
}

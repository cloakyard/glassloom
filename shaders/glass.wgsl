// Offscreen portability probe. Geometry and lengths are in device pixels.
struct Material {
    center: vec2f,
    half_size: vec2f,
    radius: f32,
    scale: f32,
    bend: f32,
    frost: f32,
    regular: u32,
}
@group(0) @binding(0) var backdrop: texture_2d<f32>;
@group(0) @binding(1) var filtering: sampler;
@group(0) @binding(2) var<uniform> material: Material;

@vertex fn vertex(@builtin(vertex_index) index: u32) -> @builtin(position) vec4f {
    let corners = array(vec2f(-1, -1), vec2f(3, -1), vec2f(-1, 3));
    return vec4f(corners[index], 0, 1);
}

@fragment fn fragment(@builtin(position) position: vec4f) -> @location(0) vec4f {
    let uv_scale = vec2f(textureDimensions(backdrop));
    let original = textureSampleLevel(backdrop, filtering, position.xy / uv_scale, 0.0);
    let local = position.xy - material.center;
    let q = abs(local) - material.half_size + material.radius;
    let arc = max(q, vec2f(0));
    let distance = length(arc) + min(max(q.x, q.y), 0) - material.radius;
    if distance > 0.5 { return original; }
    var normal = select(vec2f(0, 1), vec2f(1, 0), q.x > q.y);
    if dot(arc, arc) > 1e-6 { normal = normalize(arc); }
    normal *= sign(local);
    let depth = saturate(-distance / max(0.55 * material.radius, material.scale));
    let reach = 1 - sqrt(depth * (2 - depth));
    let sample_at = position.xy - normal * material.bend * reach;
    let lod = log2(max(material.frost, 1));
    var color = vec3f(0);
    for (var y = -1; y <= 1; y++) {
        for (var x = -1; x <= 1; x++) {
            let weight = select(1., 2., x == 0) * select(1., 2., y == 0) / 16.;
            let uv = (sample_at + vec2f(f32(x), f32(y)) * material.frost) / uv_scale;
            color += weight * textureSampleLevel(backdrop, filtering, uv, lod).rgb;
        }
    }
    let line = saturate(2.8 * (1.12 + distance / material.scale));
    let glow = 0.66 * exp(min(distance, 0) / (2 * material.scale));
    let facing = pow(abs(normal.y), 2.4);
    let strength = select(1., 0.58 - 0.06 * normal.y, material.regular != 0u);
    let luma = vec3f(0.2126, 0.7152, 0.0722);
    if material.regular != 0u {
        let detail = textureSampleLevel(backdrop, filtering, sample_at / uv_scale, 0.5).rgb;
        color = saturate(0.41 * detail + 0.62 * color
                        - 0.14 * dot(detail, luma) - 0.29 * dot(color, luma) + 0.421);
    } else {
        color = saturate(1.04 * color - 0.15 * dot(color, luma) + 0.16);
    }
    color *= 1 - 0.06 * (1 - facing) * line;
    color = mix(color, vec3f(1), strength * facing * max(line, glow));
    return vec4f(mix(original.rgb, color, saturate(0.5 - distance)), 1);
}

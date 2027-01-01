// Shared by the Linux window renderer and the offscreen portability probe. Geometry and lengths are in device pixels.
struct Material {
    center: vec2f,
    half_size: vec2f,
    radius: f32,
    scale: f32,
    bend: f32,
    frost: f32,
    strength: f32,
    dark: f32,
    inactive: f32,
    increased_contrast: f32,
    brightness: f32,
    center_offset: f32,
    spacing: f32, // single: negative for continuous, positive for menu detail or tab support
    members: f32,
    diameters: vec3f, // single: (dispersion, 1 - opacity, 1 - 1/zoom or negative sheet depth)
    layout_flags: f32, // vertical 1, button 2, bevel 4 switch / 8 selection / 12 slider / 16 tab
    group_diffusion: f32,
    rim_width: f32,
    highlight: f32,
    halo: f32,
    saturation: f32,
    group_falloff: f32, // single circular tab: left end exposure
    group_filter: f32, // single circular tab: right end exposure
    group_shadow: f32,
}
@group(0) @binding(0) var backdrop: texture_2d<f32>;
@group(0) @binding(1) var filtering: sampler;
@group(0) @binding(2) var<uniform> material: Material;

@vertex fn vertex(@builtin(vertex_index) index: u32) -> @builtin(position) vec4f {
    let corners = array(vec2f(-1, -1), vec2f(3, -1), vec2f(-1, 3));
    return vec4f(corners[index], 0, 1);
}

// xy is the outward normal, z is signed distance from this member.
fn glass_member(local: vec2f, half_size: vec2f, radius: f32) -> vec3f {
    let q = abs(local) - half_size + radius;
    let arc = max(q, vec2f(0));
    var normal = select(vec2f(0, 1), vec2f(1, 0), q.x > q.y);
    if dot(arc, arc) > 1e-6 { normal = normalize(arc); }
    return vec3f(normal * sign(local), length(arc) + min(max(q.x, q.y), 0) - radius);
}

// SwiftUI's continuous corner has three cubic segments per quadrant.
// Fold around the diagonal so only a shoulder or the center arc is needed.
// Coordinates are in radii, measured from the circular corner's center.
fn continuous_member(local: vec2f, half_size: vec2f, radius: f32, circular: vec3f) -> vec3f {
    let q = (abs(local) - half_size) / radius + 1.0;
    let swap_axes = q.x > q.y;
    let p = select(q, q.yx, swap_axes);
    let room = select(half_size.x, half_size.y, swap_axes);
    let extension = clamp(room / radius - 1.0, 0.0, 0.528665);
    if p.x <= -extension || p.y < 0.30 { return circular; }

    let join = vec2f(0.368506, 0.925089);
    let middle = (p.x - join.x) * 0.925089 > (p.y - join.y) * 0.368506;
    let a = select(vec2f(-extension, 1.0), join, middle);
    let b = select(vec2f(0.04 - 0.24307 * extension, 1.0), vec2f(0.627176, 0.83094), middle);
    let c = select(vec2f(0.18 - 0.09154 * extension, 1.0), vec2f(0.83094, 0.627176), middle);
    let d = select(join, join.yx, middle);
    // Project onto the cubic, starting at the chord and refining twice.
    let u = 3.0 * (b - a);
    let v = 3.0 * (c - b) - u;
    let w = d - a - u - v;
    let chord = d - a;
    let t0 = clamp(dot(p - a, chord) / dot(chord, chord), 0.0, 1.0);
    let g0 = u + t0 * (2.0 * v + t0 * 3.0 * w);
    let e0 = p - a - t0 * (u + t0 * (v + t0 * w));
    let t1 = clamp(t0 + dot(e0, g0) / dot(g0, g0), 0.0, 1.0);
    let g1 = u + t1 * (2.0 * v + t1 * 3.0 * w);
    let e1 = p - a - t1 * (u + t1 * (v + t1 * w));
    let t = clamp(t1 + dot(e1, g1) / dot(g1, g1), 0.0, 1.0);
    let g = u + t * (2.0 * v + t * 3.0 * w);
    let n = normalize(vec2f(-g.y, g.x));
    let delta = p - a - t * (u + t * (v + t * w));
    let normal = select(n, n.yx, swap_axes) * sign(local);
    return vec3f(normal, dot(delta, n) * radius);
}

// SwiftUI Dark Regular at increased contrast compresses the gray ramp
// independently of color detail. Focus changes the balance of the two samples.
fn dark_contrast_regular(wide: vec3f, detail: vec3f, w: f32, d: f32, inactive: bool) -> vec3f {
    let curve = 0.040 * d + 0.358 + (0.339 - 0.145 * w) * w;
    if (inactive) {
        return saturate(curve - 0.025 + 1.141 * (wide - w) + 0.083 * (detail - d));
    }
    return saturate(curve + 1.009 * (wide - w) + 0.236 * (detail - d));
}

// Increase Contrast retains its measured edge and color response.
fn glass_saturation(color: vec3f) -> vec3f {
    if material.saturation == 1.0 || material.increased_contrast > 0.5 { return color; }
    let gray = dot(color, vec3f(0.2126, 0.7152, 0.0722));
    return mix(vec3f(gray), color, material.saturation);
}

// A separable 1:3:3:1 filter. Half-step taps avoid revisiting the same
// stripe when the requested footprint exceeds the coarsest scene mip.
fn material_row(uv: vec2f, dx: vec2f, lod: f32, original: vec4f) -> vec3f {
    // Reuse the center sample for a zero-radius filter. Full tint ignores
    // the filtered color but still needs the original at antialiased edges.
    if material.frost == 0.0 || material.strength == 1.0 { return original.rgb; }
    let outside = textureSampleLevel(backdrop, filtering, uv - 3.0 * dx, lod).rgb
                + textureSampleLevel(backdrop, filtering, uv + 3.0 * dx, lod).rgb;
    let inside = textureSampleLevel(backdrop, filtering, uv - dx, lod).rgb
               + textureSampleLevel(backdrop, filtering, uv + dx, lod).rgb;
    return (outside + 3.0 * inside) * 0.125;
}

// Shared by the full material and Linux's specialized lifted-thumb shader.
// Only scale reflected light. Keep coverage, sampling and refraction fixed.
struct GlassRim {
    inset: f32,
    highlight: f32,
    halo: f32,
    line: f32,
    light: f32,
}

fn glass_rim(distance: f32) -> GlassRim {
    let contrast = material.increased_contrast > 0.5;
    let scale = material.scale * select(material.rim_width, 1.0, contrast);
    let highlight = select(material.highlight, 1.0, contrast);
    let halo = select(material.halo, 1.0, contrast);
    let line = saturate(2.8 * (1.12 + distance / scale));
    let glow = 0.66 * exp(min(distance, 0) / (2 * scale));
    return GlassRim(-distance / scale, highlight, halo, line, max(line * highlight, glow * halo));
}

fn lifted_edge(lit: vec3f, facing: f32, rim: GlassRim) -> vec3f {
    // The dark side rim opens into a bright reflection along the horizontal edges.
    let edge = 1.0 - smoothstep(0.65, 1.1, rim.inset);
    let crest = 1.0 - smoothstep(0.25, 1.0, abs(rim.inset - 1.0));
    let color = mix(lit, vec3f(1.0), 0.30 * facing * crest * rim.highlight);
    return color * (1.0 - edge * mix(0.65, select(0.38, 0.04, material.dark > 0.5), facing));
}

const contrast_clear_inset: f32 = 0.086;

// The clear transfer still changes the backdrop at zero displacement.
// Fade the whole lens, including its contrast rim, into the original pixel.
fn lens_coverage(value: f32) -> f32 {
    let fade = select(0.0, material.diameters.y, material.members == 1.0);
    return saturate(value) * (1.0 - fade);
}

// The full, ordinary and prewarmed lifted paths share the measured active
// contrast response. The inactive material has its own fit.
fn active_finish(under: vec4f, lit: vec3f, distance: f32, facing: f32,
                 regular_mix: f32, frosted_mix: f32, mask: f32) -> vec4f {
    var coverage = mask;
    var color = lit;
    if material.increased_contrast > 0.5 {
        let regular_fit = select(vec2f(0.38221, 152.344/255.0), vec2f(0.33419, -2.472/255.0), material.dark > 0.5);
        let frosted_fit = select(vec2f(0.18936, 195.239/255.0), vec2f(0.17025, 19.152/255.0), material.dark > 0.5);
        let fit = mix(mix(vec2f(0.41967, -7.288/255.0), regular_fit, regular_mix), frosted_fit, frosted_mix);
        color = saturate(color * fit.x + fit.y);
        let regular_edge = select(vec3f(1, 0.685, 0.012), vec3f(0.304, 0.671, 0.027), material.dark > 0.5);
        let frosted_edge = select(vec3f(1, 1.56, 0), vec3f(0.317, 0.709, 0), material.dark > 0.5);
        let edge = mix(mix(vec3f(0.294, 0.247, contrast_clear_inset), regular_edge, regular_mix), frosted_edge, frosted_mix);
        color = mix(color, vec3f(1), edge.x * facing * exp(min(distance, 0.0) / (material.scale * edge.y)));
        coverage = saturate(0.5 - distance - edge.z * material.scale);
    }
    return mix(under, vec4f(saturate(glass_saturation(color) + material.brightness), 1), lens_coverage(coverage));
}

// The separable 1:2:1 filter has variance 1/2 on each axis. Opposite
// first moments shift red and blue by half the requested separation each.
// Restrict the shift to the bevel and keep the tap weights nonnegative.
fn bevel_bias(normal: vec2f, distance: f32, radius: f32, spread: f32) -> f32 {
    if material.members != 1.0 || material.diameters.x <= 0.0 || material.bend == 0.0 ||
       material.inactive > 0.5 || material.increased_contrast > 0.5 || spread <= 0.0 {
        return 0.0;
    }
    let width = max(1.0, min(5.0 * material.scale, 0.42 * radius));
    let turn = 2.0 * normal.x * normal.y;
    let separation = min(material.diameters.x, abs(material.bend));
    return turn * smoothstep(-width, 0.0, distance) * min(0.5, separation / spread);
}

fn disperse(mean: vec3f, moment: vec2f, bias: f32) -> vec3f {
    let delta = clamp(moment * bias, vec2f(-0.05), vec2f(0.05));
    return mean + vec3f(-delta.x, 0.0, delta.y);
}

// @skip-native-single
// Raised controls narrow the rail vertically. Along the rail the slider
// preserves spacing while a switch or selection compresses it slightly.
// At the bevel the ray turns back into the rail, including at the two
// round ends. A straight label stroke on the face costs only one tap.
fn touch_control(pixel: vec2f, texture_size: vec2f, normal: vec2f, distance: f32, bevel: u32) -> vec3f {
    let tab = bevel == 16u;
    let selection = bevel == 8u || tab;
    let slider = bevel == 12u;
    let screen = pixel - material.center;
    let bend = -material.bend;
    // Match the spacing between opposite stripe edges under a held lens.
    // Keep this separate from zoom so custom magnification still works.
    let track = select(0.51, 0.70, slider);
    let power = select(vec2f(track, 1.0), vec2f(0.60, 0.91), selection);
    // Tabs carry the lettering at full magnification through the center.
    // At a crossing the sloped wall stretches the nearest stroke out to
    // the crest. A track's central compression would shrink the label.
    let travel = select(power * bend * screen / max(material.half_size, vec2f(1)), vec2f(0), tab);
    let offset = travel - screen * material.diameters.z;
    let lip = select(0.0, smoothstep(0.72, 1.0, abs(normal.y)), tab);
    // Let a deep tab wall carry the entering symbol to the crest. A
    // fixed 10 pt footprint clipped the ray at 8.5 pt on the phone.
    // Keep the same 13 pt fold over the exposed top and bottom edges.
    let wall = clamp(1.2 * bend, 10.0 * material.scale, 12.0 * material.scale);
    let band = select(5.0 * material.scale, mix(wall, 13.0 * material.scale, lip), tab);
    let width = max(1.0, min(band,
                             (0.35 + 0.08 * lip) * material.radius));
    let depth = select(bend * 0.45, min(bend, 0.85 * width), tab);
    // A raised tab extends past its bar. The round ends fold the
    // lettering inward. At the top and bottom the bend reverses and
    // peaks early, carrying the exposed backdrop inside the plate.
    // Keep the face zoom through the ends of a tab. Replacing it with
    // the bevel alone can cancel the bend entirely on a wide symbol.
    let shoulder = select(0.0, offset.x * (1.0 - lip), tab);
    // When the lip rides on the plate, its vertical ray still bends
    // inward. Folding the bare backdrop over this seam would introduce
    // a second high-contrast edge just inside the reflection.
    let support = select(0.0, max(0.0, material.spacing), tab);
    // A shallow lens can clear just one end of its plate. Roll that
    // wall outward over the exposed artwork, preserving the inward
    // lettering ray on the opposite side. The flat lips stay supported.
    let shoulder_weight = support * (1.0 - lip);
    let exposed = select(material.group_falloff, material.group_filter, normal.x > 0.0) * shoulder_weight;
    let turn = smoothstep(-width * (1.0 + 1.12 * exposed), -width * (0.42 * lip + 0.78 * exposed), distance);
    let fold = 1.0 - (1.88 - 1.16 * support) * lip;
    let ray = mix(offset, vec2f(shoulder, 0.0) - normal * depth * vec2f(1.0 - 2.32 * exposed, fold), turn);
    let uv = (pixel + ray) / texture_size;
    var color = textureSampleLevel(backdrop, filtering, uv, 0.0).rgb;
    if tab && turn > 0.0 {
        // A vertical stripe shifts right in red at the upper lip and
        // left at the lower one. The roll-off in colour starts before
        // the main ray leaves the plate. Keep the opening smaller where
        // the rounded ends meet lettering.
        let aperture = mix(min(0.30 * depth, 2.0 * material.scale),
                           min(0.80 * depth, 0.15 * material.radius), lip);
        let footprint = aperture * smoothstep(-width, 0.12 * width, distance);
        let span = normal.yx * footprint / texture_size;
        let inner = textureSampleLevel(backdrop, filtering, uv - span, 0.0).rgb;
        let outer = textureSampleLevel(backdrop, filtering, uv + span, 0.0).rgb;
        let middle = 0.75 * color + 0.125 * (inner + outer);
        let split = material.diameters.x / material.scale;
        color = mix(middle, vec3f(outer.r, middle.g, inner.b), split);
    } else if turn > 0.0 {
        // The footprint widens toward the crest. Reuse its opposite
        // samples for the spectrum, so a flat field stays achromatic.
        // Stagger the taps in both axes so a horizontal rail or vertical
        // stroke cannot alias three taps onto the same side of its edge.
        let aperture = min(bend, 2.5 * material.scale);
        let span = sqrt(turn) * aperture / texture_size;
        let tangent = vec2f(-normal.y, normal.x);
        let u = (0.92 * tangent + 0.38 * normal) * span;
        let v = (0.38 * tangent - 0.92 * normal) * span;
        let a = textureSampleLevel(backdrop, filtering, uv + u, 0.0).rgb;
        let b = textureSampleLevel(backdrop, filtering, uv - u, 0.0).rgb;
        let c = textureSampleLevel(backdrop, filtering, uv + v, 0.0).rgb;
        let d = textureSampleLevel(backdrop, filtering, uv - v, 0.0).rgb;
        // Project the paired differences onto the normal. Red samples
        // inward and blue outward, including around the rounded ends.
        // Each ray moves half the separation. Limit the weight transfer
        // to one tap so even a tiny bend cannot produce negative weights.
        let split = turn * turn * min(0.2, 0.25 * material.diameters.x / max(aperture, 0.0001));
        let gradient = 0.38 * (a - b) - 0.92 * (c - d);
        let fringe = split * gradient.rb;
        color = 0.2 * (color + a + b + c + d) + vec3f(-fringe.x, 0, fringe.y);
    }
    // The plate and its lettering brighten together. Light crossing the
    // exposed lip travels farther through the glass, losing transmission
    // before the outer reflection. Keep this independent of dispersion.
    color = 0.90 * color + select(0.0, 0.092, material.dark > 0.5);
    color -= 0.042 * lip * turn * (1.0 - support);
    color -= exposed * turn * select(0.06, 0.05, material.dark > 0.5);
    let rim = glass_rim(distance);
    // A custom rim can extend past the bevel. Skip the lighting only
    // where both the bevel and the entire halo have fallen to zero.
    if turn == 0.0 && rim.inset >= 4.0 {
        return color;
    }
    let edge = 1.0 - smoothstep(0.55, select(1.35, 1.48, selection), rim.inset);
    // The ends catch light in a narrower arc than the straight lips.
    let side = normal.x * normal.x;
    let tint = color - color.ggg;
    let light = dot(normal, vec2f(0.55, 0.835));
    let halo = (1.0 - smoothstep(0.0, 4.0, rim.inset)) * rim.halo;
    let dark = material.dark > 0.5;
    let upper = max(0.0, -normal.y);
    let lower = max(0.0, normal.y);

    if !tab {
        // The playhead folds a narrow strip of the local rail into its
        // upper edge. Sample at the current x so reversed fills still
        // meet directly over the value. Keep the lighting shared.
        if slider && upper > 0.0 && rim.inset < 1.0 {
            let rail_uv = vec2f(pixel.x, material.center.y) / texture_size;
            let rail = textureSampleLevel(backdrop, filtering, rail_uv, 0.0).rgb;
            color = mix(color, rail, 0.14 * upper * (1.0 - smoothstep(0.55, 1.0, rim.inset)));
        }
        // A common reflection on both horizontal lips. The lower lip
        // carries a broader glow toward the face. Fade to a shaded arc
        // through the end caps without changing the refracted sample.
        let shoulder = normal.y * normal.y;
        let facing = shoulder * shoulder;
        let roll = smoothstep(-0.05, 0.50, rim.inset);
        let crest = (1.0 - smoothstep(0.65, 1.60, rim.inset)) * rim.highlight;
        let glow = 0.06 + select(0.32, 0.04, dark) * lower * (1.0 - edge);
        let reflection = facing * (0.17 * roll * crest + glow * halo);
        let shade = 0.12 * (1.0 - roll) + 0.08 * side * side * turn;
        return mix(color * (1.0 - shade), vec3f(1), saturate(reflection))
             + tint * (0.14 * saturate(crest));
    }
    // Tabs carry the reflection around the raised plate and its ends.
    let shine = 0.04 + 0.50 * light * light + 0.22 * side * side + lip * select(0.45, 0.0, dark);
    let glow = 0.07 * shine;
    color *= 1.0 - 0.09 * upper * upper * turn * (1.0 - edge) * (1.0 - lip);
    let crest = edge * rim.highlight;
    let reflection = saturate(shine * crest + glow * halo) * (1.0 - support * (1.0 - 0.28 * lip));
    color *= 1.0 - edge * (0.24 * shoulder_weight + 0.42 * exposed);
    return mix(color, vec3f(1), reflection) + tint * (select(0.14, 0.52, dark) * saturate(crest));
}
// @end-skip
// Linux CPU adapters use the ordinary path only for active standalone lenses.
// scripts/ordinary_shader.py strips marked blocks before module creation.
// Keep shared calibration outside those blocks (including lifted lenses).
override ordinary_surface: bool = false;

@fragment fn fragment(@builtin(position) position: vec4f) -> @location(0) vec4f {
    let uv_scale = vec2f(textureDimensions(backdrop));
    let original = textureSampleLevel(backdrop, filtering, position.xy / uv_scale, 0.0);
    let flags = u32(material.layout_flags);
    let vertical = (flags & 1u) != 0u;
    let screen = position.xy - material.center;
    let local = select(screen, screen.yx, vertical);
    let half_size = select(material.half_size, material.half_size.yx, vertical);
    // Uniform groups carry a half-span. Explicit circles carry the middle shift instead.
    let trio = !ordinary_surface && material.members > 1.0 && material.diameters.x > 0.0;
    let offset = vec2f(select(material.center_offset, 0.0, trio), 0);
    var member_half = half_size - offset;
    // Evaluate the adjacent pair, independent of the total number of tools.
    var relative = local + offset;
    // @general-only
    var pitch = 2.0 * offset.x / max(material.members - 1.0, 1.0);
    if material.members > 2.0 && pitch > 0.0 {
        let index = clamp(floor(relative.x / pitch), 0.0, material.members - 2.0);
        relative.x -= index * pitch;
    }
    // @end-general
    var radius = material.radius;
    // @general-only
    var other_radius = radius;
    var other_half = member_half;
    if trio {
        // The outer circles touch opposite ends. Only the middle moves with the gap difference.
        let r = material.diameters * 0.5;
        let center = r.x - r.z + material.center_offset;
        let left = local.x < center;
        radius = select(r.y, r.x, left);
        other_radius = select(r.z, r.y, left);
        member_half = vec2f(radius);
        other_half = vec2f(other_radius);
        let start = select(center, r.x - half_size.x, left);
        relative.x = local.x - start;
        pitch = select(half_size.x - r.z, center, left) - start;
    }
    // @end-general
    var corner = radius;
    // @general-only
    // Shape flags are exclusive to single lenses. Their four unused
    // group fields hold the TL, TR, BR, BL radii. Do not change the optical
    // depth at the axes when adjacent corners have different radii.
    if (flags & 64u) != 0u {
        let top = select(material.group_diffusion, material.group_falloff, local.x >= 0.0);
        let bottom = select(material.group_shadow, material.group_filter, local.x >= 0.0);
        corner = select(top, bottom, local.y >= 0.0);
    }
    // @end-general
    var member = glass_member(relative, member_half, corner);
    // A single lens has no join. Negative spacing requests continuous corners.
    let continuous = material.members == 1.0 && material.spacing < 0.0 && radius > 0.0;
    if continuous && corner > 0.0 {
        member = continuous_member(relative, member_half, corner, member);
    }
    // @general-only
    if (flags & 128u) != 0u {
        // A circular arc can cross both axes. Intersect the four corner
        // constraints, keeping the normal of the closest boundary.
        let radii = vec4f(material.group_diffusion, material.group_falloff, material.group_filter, material.group_shadow);
        let dx = radii - half_size.x + local.x * vec4f(-1, 1, 1, -1);
        let dy = radii - half_size.y + local.y * vec4f(-1, -1, 1, 1);
        let ax = max(dx, vec4f(0));
        let ay = max(dy, vec4f(0));
        let d = sqrt(ax * ax + ay * ay) + min(max(dx, dy), vec4f(0)) - radii;
        let nearest = max(max(d.x, d.y), max(d.z, d.w));
        let sign_x = select(-1.0, 1.0, max(d.y, d.z) > max(d.x, d.w));
        let sign_y = select(-1.0, 1.0, max(d.z, d.w) > max(d.x, d.y));
        let corner_sign = vec2f(sign_x, sign_y);
        let top = select(radii.x, radii.y, sign_x > 0.0);
        let bottom = select(radii.w, radii.z, sign_x > 0.0);
        let q = local * corner_sign - half_size + select(top, bottom, sign_y > 0.0);
        let arc = max(q, vec2f(0));
        var n = select(vec2f(0, 1), vec2f(1, 0), q.x > q.y);
        if dot(arc, arc) > 1e-6 { n = normalize(arc); }
        member = vec3f(n * corner_sign, nearest);
    } else if (flags & 32u) != 0u {
        // Convert distance in unit-circle space to device pixels using
        // the local gradient. A flat center has no preferred direction.
        let unit = local / half_size;
        let gradient = unit / half_size;
        let k = length(unit);
        let slope = max(length(gradient), 1e-8);
        member = vec3f(gradient / slope, select(-radius, k * (k - 1.0) / slope, k > 0.0));
    }
    // @end-general
    let group = !ordinary_surface && material.members > 1.0 && material.inactive < 0.5 && material.increased_contrast < 0.5;
    let clear_group = select(0.0, saturate(1.0 - 2.0 * material.strength), group);
    var distance = member.z;
    var normal = select(member.xy, member.yx, vertical);
    // @general-only
    if !ordinary_surface && (material.center_offset > 0.0 || trio) {
        let other = glass_member(relative - vec2f(pitch, 0), other_half, other_radius);
        // Keep lens depth continuous across the join, with lighting in screen coordinates.
        radius = mix(radius, other_radius, smoothstep(-material.scale, material.scale, member.z - other.z));
        // Scale the smooth minimum's support as well as its depth. This cancels the
        // slope discontinuity where the two distances tie, even on oblique edges.
        let facing = saturate(0.5 - 0.5 * dot(member.xy, other.xy));
        let span = material.spacing * facing;
        let h = saturate(1.0 - abs(member.z - other.z) / max(span, 1e-5));
        distance = min(member.z, other.z) - 0.25 * span * h * h;
        let gradient = vec2f(dpdx(distance), dpdy(distance));
        normal = select(vec2f(0, 1), normalize(gradient), dot(gradient, gradient) > 1e-6);
        // Restore a pixel-wide antialiased contour near the saddle between members.
        distance /= clamp(length(gradient), 0.15, 1.0);
        // The long Clear ray magnifies pixel-quad differences. Outside the join
        // use the nearer member's exact normal, including on vertical toolbars.
        if clear_group > 0.0 && h == 0.0 {
            let near_member = select(other, member, member.z <= other.z);
            normal = mix(normal, select(near_member.xy, near_member.yx, vertical), clear_group);
            distance = mix(distance, near_member.z, clear_group);
        }
    }
    // @end-general
    let group_weight = select(0.0, saturate(1.0 - abs(2.0 * material.strength - 1.0)), group);
    let button = !ordinary_surface && (flags & 2u) != 0u && material.inactive < 0.5 && material.increased_contrast < 0.5;
    // Continuous Regular glass keeps the backdrop hue in the narrow crest.
    var rim_weight = select(group_weight, 1.0, button);
    if continuous && material.inactive < 0.5 && material.increased_contrast < 0.5 {
        rim_weight = saturate(1.0 - abs(2.0 * material.strength - 1.0));
    }
    // The outside keyline is strongest on vertical sides. Only the uncovered fraction shows.
    var coverage = saturate(0.5 - distance);
    var under = original;
    if rim_weight > 0.0 && distance > -0.5 {
        var edge = mix(0.49, select(0.14, 0.015, material.dark > 0.5), abs(normal.y));
        if button && material.dark < 0.5 {
            edge *= 1.0 - 0.44 * smoothstep(0.55, 0.88, dot(original.rgb, vec3f(0.2126, 0.7152, 0.0722))) * (1.0 - abs(normal.y));
        }
        var shadow = rim_weight * edge * saturate(0.5 + 0.55 * material.scale - distance);
        // @button-only
        // The neutral keyline has zero weight at both strength endpoints.
        if button && material.strength > 0.0 && material.strength < 1.0 && abs(normal.y) < 0.75 {
            // A neutral keyline transmits the local one-point average. Convert
            // that target back to shadow opacity over the sharp background.
            let filtered = textureSampleLevel(backdrop, filtering, position.xy / uv_scale, log2(max(1.0, material.scale))).rgb;
            let weights = vec3f(0.2126, 0.7152, 0.0722);
            let level = dot(filtered, weights);
            let raw = dot(original.rgb, weights);
            let transmission = min(0.30 + 0.46 * level, select(1.0, 0.66 - 0.19 * level, material.dark > 0.5));
            let shade = 1.0 - saturate(level * transmission / max(raw, 0.001));
            let chroma = max(filtered.r, max(filtered.g, filtered.b)) - min(filtered.r, min(filtered.g, filtered.b));
            let falloff = saturate(1.0 + (0.5 - distance) / (0.53 * material.scale));
            let side = (1.0 - smoothstep(0.30, 0.75, abs(normal.y))) * (1.0 - smoothstep(0.02, 0.09, chroma));
            let amount = smoothstep(0.0, 0.35, min(material.strength, 1.0 - material.strength));
            shadow = mix(shadow, shade * falloff * (1.0 - 0.80 * abs(normal.y)), amount * side);
        }
        // @end-general
        if group_weight > 0.0 && material.group_shadow > 0.0 && distance > 0.0 {
            // The lower contour casts downwards even on vertical toolbars.
            // Leave the narrow keyline intact and fade out by 10 logical points.
            let d = distance / material.scale;
            let lower = smoothstep(0.1, 0.8, normal.y);
            let fade = 1.0 - smoothstep(-2.0, 5.0, d - 5.0 * normal.y);
            let drop_shadow = 0.0125 * material.group_shadow * group_weight * lower * fade * smoothstep(0.0, 1.0, d);
            shadow += (1.0 - shadow) * drop_shadow;
        }
        under = mix(original, vec4f(0, 0, 0, 1), shadow);
    }
    if distance > 0.5 { return under; }
    // @skip-native-single
    if (flags & 28u) != 0u {
        let face = touch_control(position.xy, uv_scale, normal, distance, flags & 28u);
        return mix(original, vec4f(saturate(glass_saturation(face) + material.brightness), 1.0), lens_coverage(coverage));
    }
    // @end-skip
    // Pull sheets transmit the face intact. The backdrop folds over a
    // quadratic edge even on the straight run. Only the outer quarter
    // separates colours, with the red ray farther inside on every side.
    if material.members == 1.0 && material.diameters.z < 0.0 && material.inactive < 0.5 {
        let band = -material.diameters.z;
        let t = saturate(1.0 + distance / band);
        var sheet = original.rgb;
        if t > 0.0 {
            let uv = (position.xy - normal * (material.bend * t * t)) / uv_scale;
            sheet = textureSampleLevel(backdrop, filtering, uv, 0.0).rgb;
            let edge = max(0.0, 4.0 * t - 3.0);
            if edge > 0.0 && material.diameters.x > 0.0 && material.increased_contrast < 0.5 {
                // Integrate the steep spectral rays along the normal only.
                // Three subpixel centres, capped to converge at small scales.
                let slope = material.diameters.x * edge * edge;
                let shift = slope * edge;
                let span = min(min(shift, max(0.0, material.bend * t * t - shift)), 4.0 * slope / band);
                let axis = normal / uv_scale;
                var rb = vec2f(0);
                for (var i = -1; i <= 1; i++) {
                    let delta = axis * (shift + f32(i) * span);
                    rb += vec2f(textureSampleLevel(backdrop, filtering, uv - delta, 0.0).r,
                                textureSampleLevel(backdrop, filtering, uv + delta, 0.0).b);
                }
                sheet = vec3f(rb.x / 3.0, sheet.g, rb.y / 3.0);
            }
        }
        let face = saturate(glass_saturation(sheet) + material.brightness);
        return mix(original, vec4f(face, 1.0), lens_coverage(coverage));
    }
    // Standard material has zero refracting members and no rim or shadow.
    if material.members == 0.0 {
        let uv = position.xy / uv_scale;
        let step_uv = 0.25 * material.frost / uv_scale;
        let dx = vec2f(step_uv.x, 0.0);
        let dy = vec2f(0.0, step_uv.y);
        let level = log2(max(material.frost, 1.0));
        let outer = material_row(uv - 3.0 * dy, dx, level, original) + material_row(uv + 3.0 * dy, dx, level, original);
        let inner = material_row(uv - dy, dx, level, original) + material_row(uv + dy, dx, level, original);
        let blurred = (outer + 3.0 * inner) * 0.125;
        let face = mix(glass_saturation(blurred), vec3f(material.brightness), material.strength);
        return mix(original, vec4f(saturate(face), 1.0), coverage);
    }
    let depth = saturate(-distance / max(0.55 * radius, material.scale));
    var reach = 1 - sqrt(depth * (2 - depth));
    // @general-only
    // Clear samples a broader bevel than Regular. Limit the displacement
    // by the local radius and retain the application's refraction scale.
    if clear_group > 0.0 {
        let t = saturate(-distance / max(0.73 * radius, material.scale));
        let limit = min(1.0, 1.30 * radius / (45.0 * material.scale));
        reach = limit * (1.0 - sqrt(t * (2.0 - t)));
    }
    if group_weight > 0.0 {
        // A shared Regular toolbar bends near the edge on the scale of its smallest circle.
        let sizes = material.diameters;
        let r = select(radius, 0.5 * min(sizes.x, min(sizes.y, sizes.z)), trio);
        let t = saturate(-distance / max(0.48 * r, material.scale));
        var bend = min(1.0, 1.07 * r / (45.0 * material.scale));
        if material.group_falloff > 0.0 && material.bend > 0.0 {
            // Mixed circles share a little of the largest radius at the very edge.
            let largest = 0.5 * max(sizes.x, max(sizes.y, sizes.z));
            let spread = clamp(largest / max(r, material.scale) - 1.0, 0.0, 0.8);
            let tip = spread * (1.0 - smoothstep(0.0, 0.08, t));
            let shoulder = smoothstep(0.07, 0.16, t) * (1.0 - smoothstep(0.18, 0.48, t));
            bend = min(1.0, bend * (1.0 + material.group_falloff * (0.20 * tip - 0.04 * shoulder)));
        }
        reach = mix(reach, bend * (1.0 - sqrt(t * (2.0 - t))), group_weight);
    }
    // @end-general
    // @button-only
    // The bend of a standalone button tracks its height, including the square-ended sizes.
    if button {
        let r = min(half_size.x, half_size.y);
        let t = saturate(-distance / max(0.49 * r, material.scale));
        reach = min(1.0, r / (45.0 * material.scale)) * (1.0 - sqrt(t * (2.0 - t)));
    }
    // @end-general
    // Exclude buttons (2), ellipses (32) and both uneven masks (64, 128)
    // even when their optical radius coincides with the short half-axis.
    let capsule_shape = material.members == 1.0 && (flags & 226u) == 0u && material.bend > 0.0
        && radius == min(member_half.x, member_half.y) && material.inactive < 0.5;
    let capsule = capsule_shape && material.increased_contrast < 0.5;
    let horizontal = capsule_shape && !continuous && !vertical && radius > 0.0;
    // Both shoulders need room to turn. Keep the crest on the edge
    // when the capsule is shallow or the straight run is short.
    let flat = half_size.x - radius;
    let shoulder_room = smoothstep(20.0 * material.scale, 38.0 * material.scale, min(radius, 0.5 * flat));
    let contrast_span = select(0.0, shoulder_room, horizontal && material.increased_contrast > 0.5);
    let capsule_weight = select(0.0, saturate(1.0 - abs(2.0 * material.strength - 1.0)), capsule);
    if capsule && continuous && material.strength < 0.5 && material.bend > 1.25 * radius {
        // Clear has a shorter edge ray and a broader transition into the flat face.
        let limit = 1.25 * radius / material.bend;
        let t = saturate(-distance * sqrt(limit) / max(0.55 * radius, material.scale));
        let clear_reach = limit * (1.0 - sqrt(t * (2.0 - t)));
        reach = mix(clear_reach, reach * radius / material.bend, 2.0 * material.strength);
    } else if capsule_weight > 0.0 {
        // At Regular strength a small capsule samples at most one cap radius away.
        reach *= mix(1.0, min(1.0, radius / material.bend), capsule_weight);
    }
    // On circular Clear capsules the native edge ray reaches farther than
    // the face ray. Fade out for compact lenses and toward Regular. Clamp
    // to the existing snapshot bounds even at fractional pixel coverage.
    let circular_clear = (capsule || contrast_span > 0.0) && !continuous && radius > 0.0 && material.strength < 0.5;
    if circular_clear {
        let room = smoothstep(0.50 * material.bend, 0.80 * material.bend, radius);
        let amount = room * (1.0 - 2.0 * material.strength) * select(contrast_span, 1.0, capsule);
        reach = saturate(reach * (1.0 + (0.10 - 0.20 * depth) * amount));
        // On broad viewing lenses the bevel stops growing with the radius.
        // Keep the full ray at the rim and taper into the shallow face over
        // 12 points. Compact controls and Regular keep their existing curve.
        let broad = smoothstep(64.0 * material.scale, 108.0 * material.scale, radius);
        let face = smoothstep(0.0, 12.0 * material.scale, -distance);
        reach *= 1.0 - 0.82 * broad * face * amount;
    }
    // Negative bend specifies outward displacement at the edge of a minifying lens.
    let minify = material.bend < 0.0;
    let ray = select(normal * reach, screen / max(material.half_size, vec2f(1.0)), minify);
    var sample_at = position.xy - ray * material.bend;
    // @skip-native-single
    // A reading lens enlarges the track or glyph under its center. Ease
    // back into the edge ray across the bevel. A single screen pixel can
    // sweep several source texels there, especially between two labels.
    let reading = minify && material.members == 1.0 && material.diameters.z > 0.0;
    var sweep = vec2f(0);
    if reading {
        let bevel = max(1.0, min(5.0 * material.scale, 0.42 * radius));
        let t = saturate(-distance / bevel);
        let center_ray = position.xy - screen * material.diameters.z;
        // Derivative of the smoothstep blend along the surface normal.
        sweep = (sample_at - center_ray) * (6.0 * t * (1.0 - t) / bevel);
        sample_at = mix(sample_at, center_ray, t * t * (3.0 - 2.0 * t));
    }
    // @end-skip
    // On a horizontal capsule the crest turns inward before the normal
    // leaves the straight edge. Fade this displacement out toward a circle.
    var straight = 0.0;
    var shoulder = 0.0;
    var regular_span = 0.0;
    var regular_shift = 0.0;
    if horizontal && (circular_clear || distance > -2.0 * material.scale * max(1.0, material.rim_width)) {
        let along = (abs(local.x) - flat) / radius;
        straight = smoothstep(0.0, 0.52 * radius, flat);
        shoulder = 0.70 * smoothstep(-0.52, 0.30, along) * (1.0 - smoothstep(0.12, 0.56, along));
        regular_shift = shoulder * shoulder_room;
        regular_span = straight * select(1.0, mix(0.35, 1.0, shoulder_room), material.dark > 0.5);
    }
    // The fine ray keeps the contour lines bent. The broader blur picks
    // up nearby color at the crest and rejoins that ray within two points.
    var diffuse_at = sample_at;
    if horizontal && capsule_weight > 0.0 && shoulder_room > 0.0 && distance > -2.0 * material.scale {
        let inset_pt = max(-distance / material.scale, 0.0);
        let fade = 1.0 - smoothstep(1.25, 2.0, inset_pt);
        let local_color = (1.0 - 0.4 * saturate(inset_pt)) * (1.0 - 1.4 * regular_shift);
        diffuse_at = mix(sample_at, position.xy, capsule_weight * shoulder_room * fade * local_color);
    }
    // Keep the sharper response of small controls at the default glass strength.
    var frost = material.frost;
    // @button-only
    if button {
        let amount = 1.0 - 0.91 * (1.0 - saturate(2.0 * material.strength - 1.0));
        frost = max(0.45 * material.scale, frost * amount);
        if material.dark < 0.5 { frost = max(frost, 0.75 * material.scale * saturate(material.strength / 0.35)); }
    }
    // @end-general
    let lod = log2(max(frost, 1));
    let spread = frost * (1.0 + 0.5 * group_weight);
    var color = vec3f(0);
    var energy = 0.0;
    // @general-only
    var chroma_luma = vec3f(0.0);
    // @end-general
    // @skip-native-single
    if reading && frost == 0.0 {
        // The zero-spread kernel repeats one sample. Keep that single
        // sample on the face. Integrate along the bent ray at the rim
        // without blurring across strokes or requiring another mip.
        let uv = sample_at / uv_scale;
        color = textureSampleLevel(backdrop, filtering, uv, 0.0).rgb;
        let span2 = dot(sweep, sweep);
        if span2 > 0.25 {
            let step_uv = 0.25 * sweep / uv_scale;
            let a = textureSampleLevel(backdrop, filtering, uv - step_uv, 0.0).rgb;
            let b = textureSampleLevel(backdrop, filtering, uv + step_uv, 0.0).rgb;
            let c = textureSampleLevel(backdrop, filtering, uv - 2.0 * step_uv, 0.0).rgb;
            let d = textureSampleLevel(backdrop, filtering, uv + 2.0 * step_uv, 0.0).rgb;
            let mean = 0.2 * (color + a + b + c + d);
            // Bias the existing weights in opposite directions along the
            // ray. Each channel still sums to one. The two centroids are
            // 1.25 * bias * |sweep| apart, capped in source pixels.
            // The two shoulders have opposite colour order. Straight
            // edges stay neutral. Reversing the backdrop gradient also
            // reverses the split, without a light/dark palette.
            let turn = 2.0 * normal.x * normal.y;
            let bias = turn * min(0.14, 0.8 * material.diameters.x * inverseSqrt(span2));
            let gradient = (d - c) + 0.5 * (b - a);
            // Bound the residual on high-contrast text and symbols.
            let refracted = disperse(mean, gradient.rb, bias);
            // A slow drag can cross this threshold several times per
            // stroke. Ease in the filter instead of switching on four taps.
            color = mix(color, refracted, smoothstep(0.25, 1.0, span2));
        }
    } else
    // @end-skip
    {
        let bias = bevel_bias(normal, distance, radius, spread);
        var moment = vec2f(0);
        for (var y = -1; y <= 1; y++) {
            for (var x = -1; x <= 1; x++) {
                let weight = select(1., 2., x == 0) * select(1., 2., y == 0) / 16.;
                let uv = (diffuse_at + vec2f(f32(x), f32(y)) * spread) / uv_scale;
                let tap = textureSampleLevel(backdrop, filtering, uv, lod).rgb;
                color += weight * tap;
                if bias != 0.0 {
                    moment += weight * dot(normal, vec2f(f32(x), f32(y))) * tap.rb;
                }
                // @general-only
                if group && material.strength > 0.0 {
                    let chroma = tap - dot(tap, vec3f(1.0 / 3.0));
                    energy += weight * dot(chroma, chroma);
                    chroma_luma += weight * chroma * dot(tap, vec3f(0.2126, 0.7152, 0.0722));
                }
                // @end-general
            }
        }
        color = disperse(color, moment, bias);
    }
    // @general-only
    if !ordinary_surface && material.inactive > 0.5 {
        let luma = vec3f(0.2126, 0.7152, 0.0722);
        let detail = textureSampleLevel(backdrop, filtering, sample_at / uv_scale, log2(max(4.0 * material.scale, 1.0))).rgb;
        let w = dot(color, luma);
        let d = dot(detail, luma);
        var clear: vec3f;
        var regular: vec3f;
        var frosted: vec3f;
        if material.dark > 0.5 {
            clear = 0.935 * color - 0.259 * w + 0.110;
            if (material.increased_contrast > 0.5) {
                regular = dark_contrast_regular(color, detail, w, d, true);
            } else {
                regular = 0.074 * detail + 1.013 * color + 0.026 * d - (0.125 + 0.421 * w) * w + 0.090;
            }
            frosted = 0.078 * detail + 0.712 * color - 0.018 * d - (0.358 + 0.160 * w) * w + 0.146;
        } else {
            clear = 0.888 * color - 0.246 * w + 0.292;
            regular = 0.357 * detail + 0.781 * color - 0.222 * d - (0.358 + 0.046 * w) * w + 0.405;
            frosted = 0.161 * detail + 0.557 * color - 0.087 * d - (0.388 + 0.022 * w) * w + 0.678;
        }
        color = mix(mix(saturate(clear), saturate(regular), saturate(2.0 * material.strength)),
                    saturate(frosted), saturate(2.0 * material.strength - 1.0));
        if material.increased_contrast > 0.5 {
            let regular_fit = select(vec2f(0.3527, 156.43/255.0), vec2f(0.3263, -1.38/255.0), material.dark > 0.5);
            let frosted_fit = select(vec2f(0.1696, 198.99/255.0), vec2f(0.1520, 20.33/255.0), material.dark > 0.5);
            let fit = mix(mix(vec2f(1, 0), regular_fit, saturate(2.0 * material.strength)),
                          frosted_fit, saturate(2.0 * material.strength - 1.0));
            color = saturate(color * fit.x + fit.y);
        }
        return mix(original, vec4f(saturate(glass_saturation(color) + material.brightness), 1), lens_coverage(0.5 - distance));
    }
    // @end-general
    let rim = glass_rim(distance);
    var facing = pow(abs(normal.y), 2.4);
    let regular_mix = saturate(2.0 * material.strength);
    let frosted_mix = saturate(2.0 * material.strength - 1.0);
    var strength = mix(1., 0.58 - 0.06 * normal.y, regular_mix);
    let luma = vec3f(0.2126, 0.7152, 0.0722);
    var clear = saturate(1.04 * color - 0.15 * dot(color, luma) + 0.16);
    let clear_rim = !button && !minify && material.increased_contrast < 0.5 && regular_mix < 1.0;
    if clear_rim {
        // The SwiftUI gray ramp retains more contrast than the colored chart.
        let chroma = max(color.r, max(color.g, color.b)) - min(color.r, min(color.g, color.b));
        clear = mix(clear, saturate(0.955 * color + 0.126), 1.0 - smoothstep(0.025, 0.18, chroma));
    } else if contrast_span > 0.0 && regular_mix < 1.0 {
        // Preserve color separation before the contrast transform compresses the face.
        clear = mix(clear, 1.22 * color - 0.15 * dot(color, vec3f(1.0)) + 0.222, contrast_span);
    }
    if minify {
        clear = 0.90 * color + select(0.0, 0.092, material.dark > 0.5);
        strength *= 0.20;
    }
    if regular_mix > 0. {
        // Broaden fine strokes over light and dark paper without softening colored boundaries.
        let range = max(color.r, max(color.g, color.b)) - min(color.r, min(color.g, color.b));
        let tone = dot(color, luma);
        let neutral = (1.0 - smoothstep(0.04, 0.16, range)) * smoothstep(0.10, 0.22, abs(tone - 0.5));
        var detail_lod = 0.5 + group_weight * neutral * (log2(max(material.scale, 1.0)) - 0.25);
        // @general-only
        // Filter the interior over at least one logical point. Keep the
        // calibrated detail ray and independent edge filter on the outer rim.
        let group_face = group_weight * smoothstep(2.0, 3.0, -distance / material.scale);
        let point_lod = log2(max(material.scale, 1.0));
        detail_lod = mix(detail_lod, max(detail_lod, point_lod), group_face);
        if group_weight > 0.0 && material.bend > 0.0 && (material.group_filter > 0.0 || material.group_diffusion > 0.0) {
            // Broaden the footprint where the refracted ray moves fastest.
            // A flat lens needs no extra filtering. Preserve the explicit filter endpoint.
            let edge = group_weight * (1.0 - smoothstep(0.3, 2.0, -distance / material.scale));
            let ray = saturate(material.bend / max(radius, material.scale));
            detail_lod = mix(detail_lod, max(detail_lod, point_lod + 0.6), edge * ray * material.group_diffusion);
            detail_lod = mix(detail_lod, 1.25 + point_lod, edge * material.group_filter);
        }
        // @end-general
        // @button-only
        if button && material.dark < 0.5 { detail_lod = log2(max(material.scale, 1.0)); }
        // @end-general
        // One menu has no join. Its positive spacing carries the share
        // of the broad footprint used in place of a separate detail read.
        // Keep the ordinary path for tab support and increased contrast.
        let menu_diffusion = select(0.0, saturate(material.spacing / material.scale),
            material.members == 1.0 && (flags & 30u) == 0u && material.inactive < 0.5 && material.increased_contrast < 0.5);
        var detail = color;
        if menu_diffusion < 1.0 {
            detail = textureSampleLevel(backdrop, filtering, sample_at / uv_scale, detail_lod).rgb;
            if menu_diffusion > 0.0 { detail = mix(detail, color, menu_diffusion); }
        }
        var regular: vec3f;
        var frosted: vec3f;
        if material.dark > 0.5 {
            let wide_luma = dot(color, luma);
            let detail_luma = dot(detail, luma);
            if (material.increased_contrast > 0.5 && !minify) {
                regular = dark_contrast_regular(color, detail, wide_luma, detail_luma, false);
            } else {
                regular = saturate(0.217 * detail + 0.882 * color - 0.083 * detail_luma
                                   + 0.124 - (0.047 + 0.417 * wide_luma) * wide_luma);
            }
            frosted = saturate(0.054 * detail + 0.745 * color - 0.006 * detail_luma
                               + 0.161 - (0.379 + 0.165 * wide_luma) * wide_luma);
            strength = mix(1.0, mix(0.249 - 0.034 * normal.y, 0.206 - 0.011 * normal.y, frosted_mix), regular_mix);
        } else {
            regular = saturate(0.41 * detail + 0.62 * color
                                  - 0.14 * dot(detail, luma) - 0.29 * dot(color, luma) + 0.421);
            frosted = saturate(0.177 * detail + 0.514 * color
                                  - 0.089 * dot(detail, luma) - 0.353 * dot(color, luma) + 0.704);
        }
        // @button-only
        if button {
            // Small glass faces compress the tonal extremes of quiet backdrops.
            let quiet = 1.0 - smoothstep(0.09, 0.22, range);
            var shift = select(0.15 * (0.52 - tone), 0.08 * max(tone - 0.5, 0.0), material.dark > 0.5);
            // Leave the pale outer reflection intact as the bright face darkens.
            if shift < 0.0 { shift *= smoothstep(0.8, 2.0, -distance / material.scale); }
            regular = saturate(regular + quiet * shift);
            if material.dark < 0.5 {
                let vivid = smoothstep(0.43, 0.64, range) * (1.0 - smoothstep(0.42, 0.76, tone));
                let dim = smoothstep(0.08, 0.22, range) * (1.0 - smoothstep(0.18, 0.43, tone));
                regular = saturate(regular + max(vivid, dim) * (0.090 + 0.27 * (color - tone)));
                // Estimate local color from a broader neighborhood. A per-pixel
                // contrast gate shimmers as fine detail crosses the sampling grid.
                let level_width = log2(max(4.0 * material.scale, 1.0));
                let span = vec2f(4.0, 3.0) * material.scale;
                let low = textureSampleLevel(backdrop, filtering, (sample_at - span) / uv_scale, level_width).rgb;
                let high = textureSampleLevel(backdrop, filtering, (sample_at + span) / uv_scale, level_width).rgb;
                let field = 0.5 * (low + high);
                let value = dot(field, luma);
                let chroma = max(field.r, max(field.g, field.b)) - min(field.r, min(field.g, field.b));
                let shadow = (1.0 - smoothstep(0.09, 0.22, value)) * smoothstep(0.045, 0.11, chroma)
                             * (1.0 - smoothstep(0.15, 0.26, chroma));
                let textured = smoothstep(0.00001, 0.00055, dot(high - low, high - low));
                let mid = smoothstep(0.21, 0.34, value) * (1.0 - smoothstep(0.61, 0.78, value));
                let interior = smoothstep(0.8, 2.4, -distance / material.scale);
                regular = saturate(regular + interior * (shadow * (0.062 + 1.25 * (field - value))
                                   + (0.043 + 0.085 * (field - value)) * mid * textured));
            }
            // Broad neutral edges change the apparent brightness of the entire
            // button. Sample across its face so moving detail can't toggle the fit.
            let arm = vec2f(0.70 * half_size.x, 0.0);
            let broad = log2(max(1.0, min(8.0 * material.scale, 0.60 * half_size.y)));
            let a = textureSampleLevel(backdrop, filtering, (material.center - arm) / uv_scale, broad).rgb;
            let b = textureSampleLevel(backdrop, filtering, material.center / uv_scale, broad).rgb;
            let c = textureSampleLevel(backdrop, filtering, (material.center + arm) / uv_scale, broad).rgb;
            let levels = vec3f(dot(a, luma), dot(b, luma), dot(c, luma));
            let contrast = max(levels.x, max(levels.y, levels.z)) - min(levels.x, min(levels.y, levels.z));
            let field = (a + b + c) / 3.0;
            let chroma = max(field.r, max(field.g, field.b)) - min(field.r, min(field.g, field.b));
            var weight = smoothstep(0.18, 0.48, contrast) * (1.0 - smoothstep(0.06, 0.17, chroma));
            // Opposing hues can average to gray. Keep a saturated part of the
            // backdrop from being mistaken for a neutral edge.
            let spread_rgb = max(abs(a - a.yzx), max(abs(b - b.yzx), abs(c - c.yzx)));
            weight *= 1.0 - smoothstep(0.12, 0.20, max(spread_rgb.x, max(spread_rgb.y, spread_rgb.z)));
            let inside = smoothstep(1.0, 2.6, -distance / material.scale);
            let bias = select(0.058 - 0.024 * tone, -0.042 * tone, material.dark > 0.5);
            // Match the neutral tone curve and displaced side sample in Metal.
            let saturation = max(spread_rgb.x, max(spread_rgb.y, spread_rgb.z));
            let gray = (1.0 - smoothstep(0.006, 0.045, saturation)) * smoothstep(0.025, 0.14, contrast);
            let midtones = smoothstep(0.365, 0.735, tone) * (1.0 - smoothstep(0.79, 1.0, tone));
            let neutral_bias = select(0.104 * (1.0 - smoothstep(0.025, 0.40, tone)) + 0.007 - 0.015 * midtones,
                                      -0.118 * midtones - 0.019 * tone, material.dark > 0.5);
            let correction = mix(weight * bias, neutral_bias, gray);
            regular = saturate(regular + mix(inside, 1.0, gray) * correction);
            let flank = gray * abs(normal.x) * (1.0 - smoothstep(0.6, 2.4, -distance / material.scale));
            let soft_lod = log2(max(1.0, select(2.5, 8.0, material.dark > 0.5) * material.scale));
            let soft = dot(textureSampleLevel(backdrop, filtering, sample_at / uv_scale, soft_lod).rgb, luma);
            // Blend reflected detail into the broad sample at the silhouette.
            let inset = -distance / material.scale;
            let sharp = smoothstep(0.0, 1.25, inset);
            let fine = dot(detail, luma);
            // Use the same face-wide exposure as Metal, independent of the refracted ray.
            let left = textureSampleLevel(backdrop, filtering, (material.center - 0.5 * arm) / uv_scale, broad).rgb;
            let right = textureSampleLevel(backdrop, filtering, (material.center + 0.5 * arm) / uv_scale, broad).rgb;
            let spread_inner = max(abs(left - left.yzx), abs(right - right.yzx));
            let chromatic = max(saturation, max(spread_inner.x, max(spread_inner.y, spread_inner.z)));
            let low = min(min(levels.x, levels.y), min(levels.z, min(dot(left, luma), dot(right, luma))));
            let high = max(max(levels.x, levels.y), max(levels.z, max(dot(left, luma), dot(right, luma))));
            let exposure = dot((a + b + c + left + right) * 0.2, luma);
            let neutral_field = 1.0 - smoothstep(0.006, 0.045, max(chromatic, range));
            let bright = smoothstep(0.39, 0.47, exposure) * smoothstep(0.19, 0.27, low)
                       * smoothstep(0.54, 0.63, high) * smoothstep(0.055, 0.15, high - low)
                       * neutral_field;
            let response = select(0.83 + tone * (-0.32 + 0.51 * tone) + 0.38 * (fine - tone),
                                  0.076 + tone * (1.35 + tone * (-1.176 + 0.386 * tone)) + 0.40 * (fine - tone),
                                  material.dark > 0.5);
            regular = mix(regular, vec3f(response) + (regular - dot(regular, luma)), bright * inside);
            let edge_tone = select(0.76 + 0.15 * soft + mix(-0.20, 0.07, sharp) * fine,
                                   0.19 + 0.23 * soft + 0.15 * (1.0 - sharp) + mix(0.08, 0.32, sharp) * fine,
                                   material.dark > 0.5);
            let broad_bias = select(0.36 * (soft - tone), 0.68 * (0.12 + 0.62 * soft - dot(regular, luma)), material.dark > 0.5);
            regular = saturate(regular + flank * mix(vec3f(broad_bias), vec3f(edge_tone) - regular, 0.65));
            // Fine detail is reflected more strongly just inside the silhouette.
            let shoulder = smoothstep(0.13, 0.84, inset);
            let glint = select(0.815 - 0.12 * shoulder + (-0.07 + 0.25 * shoulder) * fine,
                               0.385 - 0.108 * shoulder + (0.205 + 0.18 * shoulder) * fine, material.dark > 0.5);
            // The highlight sees a broad patch outside the silhouette as well
            // as the inward ray. Its exposure stays stable as narrow bars pass.
            let field_light = smoothstep(0.18, 0.40, exposure) * smoothstep(0.095, 0.23, high - low) * neutral_field;
            let reflectance = field_light * abs(normal.x) * (1.0 - smoothstep(0.8, 1.9, inset));
            regular = mix(regular, vec3f(glint), reflectance);
            if reflectance > 0.0 && inset < 1.30 && material.bend > 0.0 {
                let outward = min(material.bend, max(0.0, min(half_size.x, half_size.y) + 5.0 * distance));
                let reflected = textureSampleLevel(backdrop, filtering, (position.xy + normal * outward) / uv_scale, broad).rgb;
                let gain = select(0.43, 0.30, material.dark > 0.5) * saturate(1.0 - inset / 1.30);
                regular += vec3f((dot(reflected, luma) - 0.43) * gain * reflectance * rim.highlight);
            }
            coverage = saturate(coverage - 0.10 * regular_mix * (1.0 - frosted_mix)
                                * reflectance * (1.0 - smoothstep(0.05, 0.35, inset)));
            coverage = saturate(coverage - 0.078 * regular_mix * (1.0 - frosted_mix)
                                * flank * (1.0 - smoothstep(0.10, 0.40, inset)));
        }
        // @end-general
        // @general-only
        // Active Regular toolbars: fit side falloff on flat colors and detail on shifted stripes.
        if group {
            let interior = saturate(-distance / (12.0 * material.scale));
            let chroma = regular - dot(regular, luma);
            let correction = select(0.12 * chroma + (-7.0 + 3.0 * interior) / 255.0,
                                    0.03 * chroma + (-1.25 + 3.0 * interior) / 255.0, material.dark > 0.5);
            let contrast = detail - color;
            // Retain the solid material on quiet backdrops. Fine detail follows the displaced sample.
            var amount = smoothstep(0.0025, 0.04, dot(contrast, contrast));
            let d = dot(detail, luma);
            let w = dot(color, luma);
            var textured = select(0.61 * detail - 0.39 * d + 0.58 * color - 0.22 * w + 0.453,
                                  0.72 * detail - 0.30 * d - 0.07 * color + 0.14 * w + 0.228, material.dark > 0.5);
            // Saturated surrounds contribute more broad color in dark mode and finer detail in light mode.
            let rich = select(1.04 * detail - 0.56 * d + 0.17 * color - 0.03 * w + 0.438,
                              0.48 * detail - 0.12 * d + 0.62 * color - 0.30 * w + 0.126, material.dark > 0.5);
            // Keep the original response where several different hues cross the lens.
            let mean_chroma = color - dot(color, vec3f(1.0 / 3.0));
            let variance = energy - dot(mean_chroma, mean_chroma);
            let uniform_hue = 1.0 - smoothstep(0.008, 0.026, variance);
            textured = mix(textured, rich, uniform_hue * smoothstep(0.22, 0.35, range));
            amount = mix(amount, smoothstep(0.0002, 0.005, dot(contrast, contrast)), neutral);
            let ink = select(0.32 * d + 0.69, 0.42 * d + 0.185, material.dark > 0.5);
            textured = mix(textured, ink + 0.7 * (detail - d) + 0.4 * (color - w), neutral);
            regular = saturate(mix(regular + correction, textured, amount));
            // Preserve broad color through repeated filtering in dim, textured regions.
            // Flat fills and boundaries with opposing hues keep their calibrated response.
            if material.dark > 0.5 {
                let dim = 1.0 - smoothstep(0.28, 0.42, w);
                let texture_weight = uniform_hue * smoothstep(0.0002, 0.002, variance);
                let gain = dim * texture_weight * smoothstep(0.10, 0.22, range) * (1.0 - smoothstep(0.28, 0.40, range));
                regular = saturate(regular + gain * (0.32 * mean_chroma - 0.018));
            }
            // The same narrow highlight carries more color in Aqua and less in Dark Aqua.
            // Compare local chroma to the broad sample, preserving paper and multi-hue edges.
            let delta_chroma = contrast - dot(contrast, vec3f(1.0 / 3.0));
            let isolated = uniform_hue * (1.0 - neutral) * smoothstep(0.007, 0.055, dot(delta_chroma, delta_chroma));
            let polarity = 0.54 * smoothstep(0.08, 0.32, d - w) - 0.27 * smoothstep(0.08, 0.32, w - d);
            regular = saturate(regular + select(1.0, -1.0, material.dark > 0.5) * isolated * polarity * (contrast - 0.68 * (d - w)));
            // A bright and a dark patch can average to grey. Recover the
            // chroma of the brighter patch in Aqua and the darker one in Dark
            // Aqua from the covariance of the same nine blur samples.
            let covariance = chroma_luma - mean_chroma * w;
            let muted = uniform_hue * (1.0 - smoothstep(0.06, 0.26, range));
            let tint = select(4.0, -6.0, material.dark > 0.5) * muted * covariance;
            regular = saturate(regular + group_face * clamp(tint, vec3f(-0.08), vec3f(0.08)));
            // Diffusion extends the existing outward ray across the shoulder.
            let extent = select(1.1, 2.0, material.group_diffusion > 0.0);
            if group_weight > 0.0 && rim.inset < extent && material.bend > 0.0 && rim.highlight > 0.0 {
                let outward = min(material.bend, 0.70 * radius);
                let broad = log2(max(1.0, 8.0 * material.scale));
                let reflected = textureSampleLevel(backdrop, filtering, (position.xy + normal * outward) / uv_scale, broad).rgb;
                let delta = reflected - detail;
                let level = dot(delta, luma);
                let gain = select(0.16 - 0.09 * neutral, 0.21, material.dark > 0.5);
                // Where opposing hues meet, soften the refracted color instead
                // of moving a second colored edge across the original stripe.
                let agreement = 1.0 - smoothstep(0.003, 0.012, variance);
                let diffuse = -0.10 * (regular - dot(regular, luma));
                let response = mix(diffuse, gain * level + 0.34 * (delta - level), agreement);
                let amount = saturate(material.bend / max(radius, material.scale));
                let weight = (1.0 - smoothstep(0.2, 1.1, rim.inset)) * rim.highlight * amount;
                var reflection = weight * response;
                if material.group_diffusion > 0.0 {
                    // Both broad samples see the same color on a flat field.
                    // Fade across opposing hues and reserve a narrower crest for ink.
                    let bounce = reflected - color;
                    let light = dot(bounce, luma);
                    let fill = select(0.14 * light + 0.17 * (bounce - light), 0.10 * bounce, material.dark > 0.5);
                    let shoulder = (1.0 - smoothstep(0.0, 2.0, rim.inset)) * agreement * (1.0 - neutral);
                    let ink = neutral * smoothstep(0.0, 0.02, abs(w - d) + abs(level));
                    let crest = ink * select(-0.004, 0.036, material.dark > 0.5) * (1.0 - smoothstep(0.3, 0.9, rim.inset));
                    reflection += material.group_diffusion * rim.highlight * amount * (shoulder * fill + crest);
                }
                regular = saturate(regular + reflection);
            }
        }
        // @end-general
        color = mix(mix(clear, regular, regular_mix), frosted, frosted_mix);
    } else {
        color = clear;
    }
    if !continuous && capsule_weight > 0.0 {
        rim_weight = capsule_weight * (1.0 - smoothstep(1.0 + 0.6 * regular_span, 2.0, rim.inset));
    }
    var edge_shift = 0.0;
    let face_color = color;
    color *= 1.0 - 0.06 * (1.0 - rim_weight) * (1.0 - facing) * rim.line;
    var lit = mix(color, vec3f(1), strength * facing * rim.light);
    var finish_distance = distance;
    if material.increased_contrast > 0.5 && !minify && frosted_mix < 1.0 {
        // Move the reflection and antialiased outline together. Replace
        // the fixed Clear inset only where the shoulders can turn.
        let dark = material.dark > 0.5;
        let clear_weight = (1.0 - regular_mix) * contrast_span;
        let regular_weight = regular_mix * (1.0 - frosted_mix);
        let regular_turn = shoulder * (1.0 - smoothstep(1.5, 2.0, rim.inset));
        let turn = 0.93 * shoulder * clear_weight + select(0.97, 0.69, dark) * regular_turn * contrast_span * regular_weight;
        let inset = max(rim.inset - turn, 0.0);
        finish_distance += (turn - contrast_clear_inset * clear_weight) * material.scale;
        let flank = 1.0 - abs(normal.y);
        let shade = select(0.15 * coverage, 0.57 * flank * flank, dark);
        let shadow = 0.57 * flank * flank * clear_weight + shade * contrast_span * regular_weight;
        under = mix(under, vec4f(0, 0, 0, 1), shadow);
        var falloff = 0.0;
        if !dark || regular_mix < 1.0 { falloff = exp(-0.5 * inset); }
        if regular_mix < 1.0 {
            let crest = facing * saturate(2.0 * (mix(1.05, 1.0, contrast_span) - inset));
            let halo = facing * facing * falloff;
            let peak = mix(0.02 + 0.40 * face_color, 0.25 * (1.0 + face_color), contrast_span);
            let glow = mix(vec3f(0.25), 0.125 * (1.0 + face_color), contrast_span);
            let weight = (1.0 - regular_mix) * mix(saturate(2.0 * (1.75 - inset)), 1.0, contrast_span);
            lit = mix(lit, face_color + peak * crest + glow * halo, weight);
        }
        if !dark && regular_weight > 0.0 {
            let weight = regular_weight * saturate(4.0 * (2.0 - rim.inset));
            let peak = mix(0.125 + 0.22 * face_color, 0.15 + 0.35 * face_color, contrast_span);
            let glow = mix(0.03 + 0.175 * face_color, 0.05 + 0.15 * face_color, contrast_span);
            let crest = peak * saturate(2.0 * (mix(1.12, 0.99, contrast_span) - inset));
            let halo = glow * falloff;
            lit = mix(lit, face_color + facing * facing * facing * (crest + halo), weight);
            facing *= 1.0 - weight;
        }
        // The colored Clear crest replaces the neutral finish highlight.
        facing *= 1.0 - clear_weight - select(0.0, contrast_span * regular_weight * (0.08 + 0.42 * regular_turn), dark);
    } else if clear_rim {
        // The Clear crest follows the hue beneath it. Its broad halo peaks at mid-gray.
        let n = abs(normal.y);
        let n2 = n * n;
        let n8 = n2 * n2 * n2 * n2;
        // A circle has no shoulders. Fade the angular inset out with the
        // straight run so neither the crest nor coverage pinches at the poles.
        let span = smoothstep(0.0, max(1.0, 0.55 * radius), max(member_half.x, member_half.y) - radius);
        let round_shift = 0.53 * smoothstep(0.84, 0.99, n) * (1.0 - smoothstep(0.99, 1.0, n));
        let shift = select(mix(span * round_shift, shoulder, straight), 0.0, group);
        let inset = rim.inset - shift;
        let crest = 0.5 * n2 * (1.0 + n8) * saturate(2.0 * (1.05 - inset));
        let peak = (vec3f(0.315) + 0.565 * face_color) * crest;
        let halo = (vec3f(0.064) + 0.47 * min(face_color, vec3f(1.0) - face_color)) * n8 * exp(-max(inset, 0.0) / 2.0);
        lit = mix(saturate(face_color + max(peak * rim.highlight, halo * rim.halo)), lit, regular_mix);
        edge_shift = shift * (1.0 - regular_mix);
        let shadow = 0.57 * (1.0 - n) * (1.0 - n) * (1.0 - regular_mix);
        under = mix(original, vec4f(0, 0, 0, 1), shadow);
    }
    let amount = regular_span * capsule_weight;
    if edge_shift > 0.0 || amount > 0.0 {
        // Keep the antialiased edge continuous through Clear and Regular.
        let side = 1.0 - abs(normal.y);
        let shade = select(0.115, 0.075, material.dark > 0.5) + 0.48 * side * side;
        let shadow = mix(select(0.13, 0.0, material.dark > 0.5), shade, shoulder_room) * amount * coverage;
        under = mix(under, vec4f(0, 0, 0, 1), shadow);
        coverage = saturate(0.5 - distance - material.scale * (edge_shift + amount * regular_shift));
    }
    if rim_weight > 0.0 {
        // The narrow reflection preserves the underlying hue. Its halo is more directional.
        let inset = max(rim.inset, 0.0);
        var peak = select(0.245, 0.36 - 0.025 * normal.y, material.dark > 0.5);
        if button { peak = select(0.31, 0.47, material.dark > 0.5); }
        var reflection = peak * normal.y * normal.y * saturate(2.5 * (1.10 - inset));
        var halo_gain = select(0.11, 0.16, material.dark > 0.5);
        var decay = inset / 3.0;
        var tint = select(color, mix(color, vec3f(0.42), 0.28), material.dark > 0.5 && !button);
        if regular_span > 0.0 {
            // The broader crest carries the face hue and softens as it turns.
            let dark = material.dark > 0.5;
            let crest_inset = max(inset - regular_shift, 0.0);
            let chroma = color - dot(color, luma);
            let compact = select(vec3f(0.135) + 0.10 * color, vec3f(0.205), dark);
            // A wide light crest carries more of the local hue without
            // brightening pale backdrops twice. Dark crests fade into the turn.
            let wide = select(vec3f(0.165) + 0.03 * color, vec3f(0.205), dark);
            let turn = 1.0 - select(0.17, 0.60, dark) * regular_shift;
            let glint = mix(compact, (wide + select(0.30, 0.18, dark) * chroma) * turn, shoulder_room);
            let crest = saturate(1.25 * (1.18 + 0.02 * shoulder_room - crest_inset));
            reflection = mix(reflection, facing * facing * crest, regular_span);
            halo_gain = mix(halo_gain, 0.33, regular_span);
            decay = mix(decay, 0.5 * crest_inset, regular_span);
            tint = mix(tint, glint, regular_span);
            color += select(0.16, 0.03, dark) * regular_span * chroma;
        }
        var halo = halo_gain * facing * facing * exp(-decay);
        if continuous {
            // Short shoulders spread the neutral crest over the first point.
            // At 1x the first pixel integrates the full width of the crest.
            let chroma = max(color.r, max(color.g, color.b)) - min(color.r, min(color.g, color.b));
            let gray = 1.0 - smoothstep(0.015, 0.105, chroma);
            let roundness = 1.0 - smoothstep(1.0, 1.55, max(member_half.x, member_half.y) / radius);
            let coarse = saturate(2.0 - material.scale);
            let level = select(-0.020, 0.009, material.dark > 0.5);
            let compact = select(0.0, gray * roundness, material.dark > 0.5);
            // Keep a partially covered shoulder visible beside the dark keyline.
            coverage += 0.42 * coarse * compact * coverage * (1.0 - coverage);
            let n2 = normal.y * normal.y;
            color += vec3f(gray * level - compact * 0.008 * saturate(2.5 - inset));
            tint = mix(tint, color, gray);
            peak = select(0.35, 0.58, material.dark > 0.5);
            let neutral_peak = select(0.37 - 0.13 * roundness, 0.54 - 0.13 * roundness, material.dark > 0.5);
            peak = mix(peak, neutral_peak * (1.0 - 0.17 * coarse * (1.0 - roundness)), gray);
            reflection = peak * normal.y * normal.y * saturate(2.0 * (1.05 + 0.11 * gray * roundness - inset));
            reflection *= mix(1.0, n2, compact);
            halo = select(0.095, 0.21, material.dark > 0.5) * facing * facing * exp(-inset / 2.1) * mix(1.0, n2, compact);
        }
        if button && material.dark > 0.5 {
            // A neutral reflection stays visible on charcoal. Colored faces carry
            // their hue into the crest, which falls away inside the first point.
            let chroma = max(color.r, max(color.g, color.b)) - min(color.r, min(color.g, color.b));
            tint = mix(vec3f(0.55), color, smoothstep(0.04, 0.24, chroma));
            reflection = peak * normal.y * normal.y * saturate(2.0 * (1.04 - inset));
        }
        // @button-only
        if button {
            // As the surface turns, the outer edge loses the sky reflection
            // before the inner halo. Fade out at both material endpoints.
            let regular = regular_mix * (1.0 - frosted_mix);
            let turn = abs(normal.x);
            let shoulder = smoothstep(0.0, 0.12, turn) * facing * facing;
            let edge = shoulder * (1.0 - smoothstep(0.20, 0.52, inset));
            let roll = smoothstep(0.15, 0.64, turn);
            reflection *= 1.0 - regular * (0.40 * roll + select(0.86, 0.60, material.dark > 0.5) * edge);
            if material.dark < 0.5 {
                // The brightest part reflects diffuse light, softening moving detail.
                let diffuse = regular * facing * (1.0 - smoothstep(0.20, 1.0, inset));
                tint = mix(tint, vec3f(0.91), diffuse);
                halo += regular * facing * 0.058 * (1.0 - smoothstep(1.2, 2.0, inset));
            }
        }
        // @end-general
        lit = mix(lit, saturate(color + tint * max(reflection * rim.highlight, halo * rim.halo)), rim_weight);
    }
    if minify {
        lit = lifted_edge(lit, facing, rim);
    }
    return active_finish(under, lit, finish_distance, facing, regular_mix, frosted_mix, coverage);
}

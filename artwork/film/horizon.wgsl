// The album is a little stage. Three depth planes drift behind an orbital
// track. Reflect them in the moving water before Glassloom samples the shot.
@group(0) @binding(0) var landscape: texture_2d_array<f32>;
@group(0) @binding(1) var linear: sampler;
struct Camera { size: vec2f, time: f32, palette: f32, focus: vec2f, zoom: f32, shade: f32 }
@group(0) @binding(2) var<uniform> camera: Camera;
@group(0) @binding(3) var swell: texture_2d<f32>;
@group(0) @binding(4) var tile: sampler;

fn hills(p: vec2f, album: i32) -> vec3f {
    let delta = sin(camera.time * .23) * .013;
    let st = vec2f((p.x + .09) / 1.18, p.y / .59);
    let sky = textureSampleLevel(landscape, linear, st + vec2f(delta * .3, 0), album, 0.);
    let mid = textureSampleLevel(landscape, linear, st + vec2f(delta, 0), album + 1, 0.);
    let fore = textureSampleLevel(landscape, linear, st + vec2f(delta * 2.7, 0), album + 2, 0.);
    // One moving light above the forest and the same source in the lake.
    let noon = 1. - abs(min(2., camera.palette) - 1.);
    let blue = saturate(camera.palette - 2.);
    let sun = vec2f(.576 - delta * .354, .343 - noon * .116 - blue * .042);
    let path = (p - sun) * vec2f(1.77778, 1.);
    let r = length(path);
    let radius = mix(.082, .043, max(noon, blue));
    let glow = mix(vec3f(1., .62, .27), vec3f(.22, .55, 1.), blue);
    let halo = exp(-max(0., r-radius) * 11.) + .27 * exp(-max(0., r-radius) * 79.);
    let light = halo * (1. - .57 * noon) * (1. - .55 * blue);
    var color = sky.rgb + (1. - sky.rgb) * (1. - exp(-1.6 * glow * light));
    color = mix(color, vec3f(1., .995, .946), 1. - smoothstep(radius - .001, radius, r));
    return mix(mix(color, mid.rgb, mid.a), fore.rgb, fore.a);
}

@fragment fn scene(@builtin(position) position: vec4f) -> @location(0) vec4f {
    let uv = (position.xy - .5 * camera.size) / vec2f(1920., 1080.) + .5;
    let p = camera.focus + (uv - .5) / camera.zoom;
    let t = camera.time;
    let depth = max(0., (p.y - .563) / .437);
    var pt = p;
    var glitter = 0.;
    if depth > 0. {
        let line = vec2f(p.x - .576, 1.) / (.35 + depth);
        let a = textureSampleLevel(swell, tile, line * vec2f(.40, 1.6) + t*vec2f(.015, -.034), 0.).rg;
        let b = textureSampleLevel(swell, tile, line * vec2f(.93, 2.75) + t*vec2f(-.027, .046), 0.).gb;
        let slope = (a - .5) * 1.85 + (b - .5);
        pt.y = clamp(.563 - depth * .45 + slope.y * (.016 + .255 * depth), .002, .563);
        pt.x += slope.x * (.013 + .18 * depth);
        let dx = pt.x - .577;
        glitter = exp(-dx*dx*130.) * smoothstep(.18, .43, slope.y) * .57;
    }
    let phase = i32(floor(camera.palette));
    var rgb = hills(pt, phase * 3);
    if fract(camera.palette) > 0. {
        rgb = mix(rgb, hills(pt, (phase + 1) * 3), fract(camera.palette));
    }
    if depth > 0. {
        let daylight = 1. - abs(min(camera.palette, 2.) - 1.);
        let deep = mix(vec3f(.018,.044,.11), vec3f(.043,.29,.26), daylight);
        rgb = mix(rgb * vec3f(.91, .89, .92), deep, .05 + .68 * depth);
        rgb += glitter * mix(vec3f(1.,.77,.43), vec3f(.32,.80,1.), saturate(camera.palette - 2.));
    }
    rgb *= 1. - .43 * smoothstep(.2,.8,length(uv-.50));
    rgb *= 1. - camera.shade * .60 * (1. - smoothstep(.04, .36, uv.y));
    // Keep the benchmark and platform credits legible over the moving reflections.
    rgb *= 1. - .44 * smoothstep(.74, 1., camera.shade) * smoothstep(.61, .81, uv.y);
    return vec4f(rgb,1.);
}

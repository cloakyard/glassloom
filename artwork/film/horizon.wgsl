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
    var color = sky.rgb;
    let path = (p - vec2f(.576 - delta * .354, .349)) * vec2f(1.77778, 1.);
    let q = vec2f(path.x*.954 - path.y*.30, path.x*.30 + path.y*.954);
    let d = length(q * vec2f(1., 3.45));
    let ring = saturate(1.0 - abs(d - .665) * 390.);
    let a = camera.time * .35 - 1.;
    let body = length(q - .665 * vec2f(cos(a), sin(a) / 3.45));
    let far = smoothstep(.14, .19, length(path));
    color += (.55 * ring + .8 * saturate(1. - 420. * (body - .005))) * max(far, step(0., q.y));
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
    var rgb = hills(pt, select(0, 3, camera.palette >= 1.));
    if camera.palette > 0. && camera.palette < 1. {
        rgb = mix(rgb, hills(pt, 3), camera.palette);
    }
    if depth > 0. {
        rgb = mix(rgb * vec3f(.91, .77, .92), vec3f(.018,.022,.106), .05 + .70 * depth);
        rgb += glitter * mix(vec3f(1.,.69,.30),vec3f(.20,.80,1.),camera.palette);
    }
    rgb *= 1. - .43 * smoothstep(.2,.8,length(uv-.50));
    rgb *= 1. - camera.shade * .60 * (1. - smoothstep(.04, .36, uv.y));
    return vec4f(rgb,1.);
}

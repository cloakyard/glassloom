//! Public label APIs in a hidden GPUI window. The three cells use the
//! same artwork and geometry. The first two use the resolved backing.
//! The third uses the appearance-based API or, with --adaptive, a local opt-out.
use glassloom::{
    GlassAdaptiveMaterial, GlassMaterialHistory, GlassSurface,
    gpui::{
        App, Application, Bounds, Context, FontWeight, Render, Window, WindowBounds, WindowOptions,
        div, point, prelude::*, px, rgb, size,
    },
};
use serde_json::json;
use std::{
    env, fs,
    io::{BufWriter, Write},
    path::PathBuf,
};

const W: u32 = 240;
const H: u32 = 128;
#[derive(Clone, Copy, Default)]
struct Scene {
    host: u32,
    right: Option<u32>,
    offset: i32,
    mixed: bool,
    strength: f32,
    backing: f32,
    opaque: bool,
    ink: [u8; 2],
    adaptive: bool,
    tone: Option<bool>,
}

impl Render for Scene {
    fn render(&mut self, window: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let mut row = div().size_full().flex().bg(rgb(self.host));
        for i in 0..3 {
            let base = GlassSurface::at_strength(self.strength, px(24.))
                .content_backing(self.backing)
                .opaque(self.opaque);
            let (surface, color) = if self.adaptive {
                let samples = [rgb(self.host), rgb(self.right.unwrap_or(self.host))];
                let samples = &samples[..if self.mixed { 2 } else { 1 }];
                // The third cell explicitly opts out of the application policy.
                let mut history = GlassMaterialHistory::default();
                let base = if i == 2 {
                    base.adaptive_material(false)
                } else {
                    base
                };
                let result = base.with_material_over_samples(samples, &mut history, window, cx);
                match i {
                    0 => self.tone = history.is_dark(),
                    1 => assert_eq!(self.tone, history.is_dark()),
                    _ => assert_eq!(history.is_dark(), None),
                }
                result
            } else if i == 2 {
                base.with_adaptive_foreground(window)
            } else if let Some(right) = self.right.filter(|_| self.mixed) {
                base.with_foreground_over_samples(&[rgb(self.host), rgb(right)], window, cx)
            } else {
                base.with_foreground_over(rgb(self.host), window, cx)
            };
            if i != 0 {
                self.ink[i - 1] = (255. * color.r).round() as u8;
                assert!(color.r == color.g && color.g == color.b && color.a == 1.);
            }
            row = row.child(
                div()
                    .relative()
                    .w(px(W as f32))
                    .h(px(H as f32))
                    .flex()
                    .justify_center()
                    .items_center()
                    .when_some(self.right, |cell, right| {
                        cell.child(
                            div()
                                .absolute()
                                .right(px(0.))
                                .h_full()
                                .w(px(W as f32 / 2. - self.offset as f32))
                                .bg(rgb(right)),
                        )
                    })
                    .child(
                        div()
                            .relative()
                            .w(px(160.))
                            .h(px(48.))
                            .flex()
                            .justify_center()
                            .items_center()
                            .child(surface)
                            .when(i != 0, |face| {
                                face.child(
                                    div()
                                        .font_weight(FontWeight::SEMIBOLD)
                                        .text_size(px(17.))
                                        .text_color(color)
                                        .child("Glass"),
                                )
                            }),
                    ),
            );
        }
        row
    }
}

fn main() {
    let out = PathBuf::from(env::var_os("GLASS_OUT").unwrap());
    let short = env::var_os("GLASS_QUICK").is_some();
    Application::new().run(move |cx| capture(cx, out, short));
}

unsafe extern "C" {
    fn luminance_appearance(dark: bool);
}

fn capture(cx: &mut App, out: PathBuf, short: bool) {
    // GPUI invokes this on the main thread after AppKit has launched.
    unsafe { luminance_appearance(env::args().nth(1).as_deref() == Some("Dark")) };
    let adaptive = env::args().nth(2).as_deref() == Some("--adaptive");
    if adaptive {
        GlassAdaptiveMaterial::Enabled.apply(cx);
    }
    let bounds = Bounds::new(
        point(px(128.), px(128.)),
        size(px((3 * W) as f32), px(H as f32)),
    );
    let window: glassloom::gpui::AnyWindowHandle = cx
        .open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                show: false,
                focus: false,
                titlebar: None,
                ..Default::default()
            },
            |_, cx| cx.new(|_| Scene::default()),
        )
        .unwrap()
        .into();
    let mut pixels = BufWriter::new(fs::File::create(out.join("labels.rgba")).unwrap());
    let mut rows = Vec::new();
    let mut info = None;
    let mut targets: Vec<_> = [
        0x000000, 0x404040, 0x808080, 0xbfbfbf, 0xffffff, 0x1264de, 0xffd84d, 0x757575, 0x767676,
        0xff0000, 0x00ff00, 0x0000ff, 0xff00ff, 0x00ffff, 0x193342, 0x72bab1, 0x663657,
    ]
    .into_iter()
    .map(|v| (v, None, 0))
    .collect();
    for (left, right) in [
        (0, 0xffffff),
        (0xffffff, 0),
        (0x1264de, 0xffd84d),
        (0x193342, 0x72bab1),
        (0xff0000, 0x00ff00),
        (0x757575, 0x767676),
        // Additional pairs held out while choosing the contrast margin.
        (0x0b1841, 0xffb41c),
        (0x00ff00, 0x0000ff),
        (0x775563, 0xaaa69c),
    ] {
        for offset in [0, -16, -8, 8, 16] {
            targets.push((left, Some(right), offset));
        }
    }
    let controls = targets.len();
    if !short {
        for v in 0..=255 {
            let field = (v * 0x010101, None, 0);
            if !targets.contains(&field) {
                targets.push(field)
            }
        }
    }
    for active in [true, false] {
        for strength in [0., 0.5, 1., 0.25, 0.75] {
            for (opaque, backing) in [(false, 0.), (true, 0.), (false, 0.35), (false, 1.)] {
                for (id, &(host, right, offset)) in targets.iter().enumerate() {
                    if (opaque || backing > 0.) && id >= controls {
                        break;
                    }
                    for mixed in [false, true] {
                        if mixed && (right.is_none() || opaque) {
                            continue;
                        }
                        let (
                            rgba,
                            device,
                            _,
                            width,
                            height,
                            count,
                            _,
                            scale,
                            theme,
                            contrast,
                            reduced,
                            ink,
                            tone,
                        ) = window
                            .update(cx, |_, w, cx| {
                                let model = w.root::<Scene>().flatten().unwrap();
                                model.update(cx, |scene, cx| {
                                    *scene = Scene {
                                        adaptive,
                                        host,
                                        right,
                                        offset,
                                        mixed,
                                        strength,
                                        opaque,
                                        backing,
                                        ..Scene::default()
                                    };
                                    cx.notify()
                                });
                                w.inspect_activation(active, cx);
                                let (a, b, c, d, e, f, g) = w.inspect_frame(cx);
                                (
                                    a,
                                    b,
                                    c,
                                    d,
                                    e,
                                    f,
                                    g,
                                    w.scale_factor(),
                                    format!("{:?}", w.appearance()),
                                    w.inspect_contrast(),
                                    w.reduced_transparency(),
                                    model.read(cx).ink,
                                    model.read(cx).tone,
                                )
                            })
                            .unwrap();
                        let scale = scale as u32;
                        assert_eq!((width, height), (3 * W * scale, H * scale));
                        assert_eq!(count, if opaque || reduced { 0 } else { 3 });
                        if info.is_none() {
                            info = Some(json!({"device":device,"scale":scale,"appearance":theme,
                                        "increasedContrast":contrast,"reducedTransparency":reduced}));
                        }
                        let stride = W * scale;
                        // Store only the three matching 50 × 20 pt regions used
                        // in blank, hinted and comparison order.
                        for i in 0..3 {
                            for y in 54 * scale..74 * scale {
                                let start = ((y * width + i * stride + 95 * scale) * 4) as usize;
                                pixels
                                    .write_all(&rgba[start..start + (50 * scale * 4) as usize])
                                    .unwrap();
                            }
                        }
                        let save = active
                            && !opaque
                            && backing == 0.
                            && offset == 0
                            && strength <= 0.5
                            && id < controls
                            && strength != 0.25;
                        if save {
                            image::save_buffer(
                                out.join(format!("{}.png", rows.len())),
                                &rgba,
                                width,
                                height,
                                image::ColorType::Rgba8,
                            )
                            .unwrap();
                        }
                        let mut row = json!({"active":active, "strength":strength,"opaque":opaque,"backing":backing,
                        "host":host,"right":right,"offset":offset,"mixed":mixed,"ink":ink, "saved":save});
                        if adaptive {
                            row["materialDark"] = json!(tone);
                        }
                        rows.push(row);
                    }
                }
            }
        }
    }
    pixels.flush().unwrap();
    fs::write(
        out.join("frames.json"),
        serde_json::to_vec(&json!({"info":info,"frames":rows})).unwrap(),
    )
    .unwrap();
    cx.quit();
}

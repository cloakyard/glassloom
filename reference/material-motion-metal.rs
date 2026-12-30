// Two identical rows of moving artwork in a hidden Metal window. Only the
// top row has text. The window receives local NSWorkspace notifications.
use glassloom::{
    GlassMaterialSurface, GlassMaterialThickness,
    gpui::{
        self, Application, Bounds, Context, FontWeight, Render, RenderImage, Window,
        WindowAppearance, WindowBounds, WindowOptions, div, img, point, prelude::*, px, rgb, size,
    },
};
use serde_json::json;
use std::{
    env, fs,
    hint::black_box,
    io::{BufWriter, Write},
    path::PathBuf,
    sync::Arc,
    time::Instant,
};

unsafe extern "C" {
    fn install_test_preferences();
    fn set_test_preferences(high: bool, solid: bool);
    fn take_contrast_reads() -> u32;
}

#[derive(Default)]
struct Scene {
    n: u32,
    dark: bool,
    photo: Option<Arc<RenderImage>>,
    offset: f32,
    mask: Option<bool>,
}

impl Render for Scene {
    fn render(&mut self, w: &mut Window, _: &mut Context<Self>) -> impl IntoElement {
        let mut chart = div().relative().size_full();
        for row in [0, 1] {
            let top = px(80. * row as f32);
            for (i, thickness) in GlassMaterialThickness::ALL.into_iter().enumerate() {
                let mut panel = div()
                    .absolute()
                    .overflow_hidden()
                    .top(top)
                    .left(px(160. * i as f32))
                    .w(px(160.))
                    .h(px(80.));
                if let Some(reverse) = self.mask {
                    panel = panel.bg(rgb(if reverse { 0xffffff } else { 0 }));
                } else if let Some(photo) = &self.photo {
                    let dims = photo.size(0);
                    panel = panel.child(
                        img(photo.clone())
                            .absolute()
                            .left(px(-self.offset))
                            .top(px(-((dims.height.0 - 80) / 2) as f32))
                            .w(px(dims.width.0 as f32))
                            .h(px(dims.height.0 as f32)),
                    );
                } else {
                    panel = panel
                        .bg(rgb(0xffffff))
                        .child(div().absolute().h_full().w(px(self.offset)).bg(rgb(0)));
                }
                let appearance = if self.dark {
                    WindowAppearance::Dark
                } else {
                    WindowAppearance::Light
                };
                let surface = GlassMaterialSurface::new(thickness, px(16.))
                    .appearance(appearance)
                    .protect_text(true);
                let mut face = div()
                    .absolute()
                    .top(px(8.))
                    .left(px(8.))
                    .w(px(144.))
                    .h(px(64.));
                if self.mask.is_none() {
                    face = face.child(surface);
                }
                if row == 0 {
                    let ink = surface.foreground(w);
                    for (y, text, font, weight, color) in [
                        (12., "Day trip", 15., FontWeight::SEMIBOLD, ink.primary),
                        (32., "Today", 13., FontWeight::MEDIUM, ink.secondary),
                    ] {
                        let color = self
                            .mask
                            .map(|reverse| rgb(if reverse { 0 } else { 0xffffff }))
                            .unwrap_or(color);
                        face = face.child(
                            div()
                                .absolute()
                                .top(px(y))
                                .w_full()
                                .text_center()
                                .text_size(px(font))
                                .line_height(px(20.))
                                .font_weight(weight)
                                .text_color(color)
                                .child(text),
                        );
                    }
                }
                chart = chart.child(panel.child(face));
            }
            for bit in 0..16 {
                chart = chart.child(
                    div()
                        .absolute()
                        .top(top)
                        .left(px(4. * bit as f32))
                        .size(px(4.))
                        .bg(rgb(if self.n & (1 << bit) != 0 {
                            0xffffff
                        } else {
                            0
                        })),
                );
            }
        }
        chart
    }
}

fn main() {
    let out = PathBuf::from(env::var_os("GLASS_OUT").unwrap());
    let source = PathBuf::from(env::var_os("GLASS_IMAGES").unwrap());
    Application::new().run(move |cx| run(cx, out, source));
}

fn run(cx: &mut gpui::App, out: PathBuf, source: PathBuf) {
    let images = ["coffee", "camera", "rocket", "chelsea"].map(|name| {
        let bytes = fs::read(source.join(format!("{name}.png"))).unwrap();
        let image = gpui::Image::from_bytes(gpui::ImageFormat::Png, bytes)
            .to_image_data(cx.svg_renderer())
            .unwrap();
        (name, image)
    });
    let window = cx
        .open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(Bounds::new(
                    point(px(128.), px(128.)),
                    size(px(800.), px(160.)),
                ))),
                show: false,
                focus: false,
                titlebar: None,
                ..Default::default()
            },
            |_, cx| cx.new(|_| Scene::default()),
        )
        .unwrap();

    // Measure only the public foreground resolver, before simulating any
    // preference. Black-box both inputs and outputs, and skip warmup.
    let timings = window
        .update(cx, |_, w, _| {
            assert!(
                !w.inspect_contrast() && !w.reduced_transparency(),
                "Time the live foreground with standard contrast and transparency"
            );
            let surfaces = GlassMaterialThickness::ALL
                .map(|t| GlassMaterialSurface::new(t, px(16.)).protect_text(true));
            (0..18)
                .map(|_| {
                    let start = Instant::now();
                    for _ in 0..10000 {
                        for face in &surfaces {
                            black_box(black_box(face).foreground(black_box(&*w)));
                        }
                    }
                    start.elapsed().as_nanos() as f64 / 50000.
                })
                .skip(2)
                .collect::<Vec<_>>()
        })
        .unwrap();
    fs::write(
        out.join("foreground.json"),
        serde_json::to_vec(&timings).unwrap(),
    )
    .unwrap();

    let window: gpui::AnyWindowHandle = window.into();
    cx.spawn(async move |cx| replay(cx, window, images, out))
        .detach();
}

fn replay(
    cx: &mut gpui::AsyncApp,
    window: gpui::AnyWindowHandle,
    images: [(&str, Arc<RenderImage>); 4],
    out: PathBuf,
) {
    // The production observer must be able to borrow the app during
    // notification delivery. Post outside every window update.
    unsafe { install_test_preferences() };
    let mut pixels = BufWriter::new(fs::File::create(out.join("frames.rgba")).unwrap());
    let mut draws = vec![];
    let mut previous = None;
    for n in 0_u32..130 {
        let step = n.saturating_sub(2);
        let stamp = step + 1;
        let dark = step >= 64;
        let (name, high, solid) = [
            ("coffee", false, false),
            ("split", false, false),
            ("camera", true, false),
            ("camera", false, false),
            ("rocket", false, true),
            ("rocket", false, false),
            ("chelsea", true, true),
            ("chelsea", false, false),
        ][(step / 8 % 8) as usize];
        if previous != Some((high, solid)) {
            unsafe { set_test_preferences(high, solid) };
            previous = Some((high, solid));
        }
        let photo = images
            .iter()
            .find(|(key, _)| *key == name)
            .map(|(_, image)| image.clone());
        let phase = stamp as f64 * std::f64::consts::PI;
        let offset = match &photo {
            Some(image) => (1. - (phase / 45.).cos()) * (image.size(0).width.0 - 160) as f64 / 2.,
            None => 80. + 30. * (phase * 2. / 41.).sin(),
        }
        .round() as f32;
        window
            .update(cx, |_, w, cx| {
                assert_eq!(
                    (w.inspect_contrast(), w.reduced_transparency()),
                    (high, solid)
                );
                w.root::<Scene>()
                    .flatten()
                    .unwrap()
                    .update(cx, |scene, cx| {
                        *scene = Scene {
                            n: stamp,
                            photo,
                            dark,
                            offset,
                            mask: (n < 2).then_some(n == 1),
                        };
                        cx.notify();
                    });
                w.inspect_activation(true, cx);
                unsafe { take_contrast_reads() };
                let (rgba, device, _, width, height, lenses, _) = w.inspect_frame(cx);
                let reads = unsafe { take_contrast_reads() };
                assert_eq!((width, height), (1600, 320));
                assert_eq!(lenses, if n < 2 || high || solid { 0 } else { 10 });
                pixels.write_all(&rgba).unwrap();
                if n >= 2 {
                    draws.push(json!({
                        "n": stamp, "scene": name, "dark": dark, "high": w.inspect_contrast(),
                        "solid": w.reduced_transparency(), "x": offset, "lenses": lenses,
                        "reads": reads, "device": device,
                    }));
                }
            })
            .unwrap();
    }
    pixels.flush().unwrap();
    fs::write(out.join("draws.json"), serde_json::to_vec(&draws).unwrap()).unwrap();
    cx.update(|cx| cx.quit()).unwrap();
}

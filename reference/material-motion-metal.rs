// Two identical rows of moving artwork in a hidden Metal window. Only the
// top row has text. The window receives local NSWorkspace notifications.
#[path = "material/motion.rs"]
mod motion;
use glassloom::{
    GlassMaterialSurface, GlassMaterialThickness,
    gpui::{self, Application, Bounds, WindowBounds, WindowOptions, point, prelude::*, px, size},
};
use motion::{Images, Scene};
use serde_json::json;
use std::{
    env, fs,
    hint::black_box,
    io::{BufWriter, Write},
    path::PathBuf,
    time::Instant,
};

unsafe extern "C" {
    fn install_test_preferences();
    fn set_test_preferences(high: bool, solid: bool);
    fn take_contrast_reads() -> u32;
}

fn main() {
    let out = PathBuf::from(env::var_os("GLASS_OUT").unwrap());
    let source = PathBuf::from(env::var_os("GLASS_IMAGES").unwrap());
    Application::new().run(move |cx| run(cx, out, source));
}

fn run(cx: &mut gpui::App, out: PathBuf, source: PathBuf) {
    let reversal = env::var_os("GLASS_REVERSAL");
    let window = cx
        .open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(Bounds::new(
                    point(px(128.), px(128.)),
                    size(px(800.), px(if reversal.is_some() { 80. } else { 160. })),
                ))),
                show: false,
                focus: false,
                titlebar: None,
                ..Default::default()
            },
            |_, cx| cx.new(|_| Scene::default()),
        )
        .unwrap();

    if let Some(folder) = reversal {
        let window: gpui::AnyWindowHandle = window.into();
        let mut pixels = BufWriter::new(fs::File::create(out.join("plates.rgba")).unwrap());
        for i in 0..128 {
            // The browser writes stamped artwork only for live material.
            if matches!(i / 8 % 8, 2 | 4 | 6) {
                continue;
            }
            let file = PathBuf::from(&folder).join(format!("source-{i}.png"));
            let image = gpui::Image::from_bytes(gpui::ImageFormat::Png, fs::read(file).unwrap())
                .to_image_data(cx.svg_renderer())
                .unwrap();
            window
                .update(cx, |_, w, cx| {
                    assert!(!w.inspect_contrast() && !w.reduced_transparency());
                    for protect in [true, false] {
                        w.replace_root(cx, |_, _| Plates {
                            image: image.clone(),
                            dark: i >= 64,
                            protect,
                        });
                        w.inspect_activation(true, cx);
                        let (rgba, _, _, width, height, lenses, _) = w.inspect_frame(cx);
                        assert_eq!((width, height, lenses), (1600, 160, 5));
                        pixels.write_all(&rgba).unwrap();
                    }
                })
                .unwrap();
        }
        pixels.flush().unwrap();
        cx.quit();
        return;
    }
    let images = motion::load(cx, &source);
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

// Use the same 800 × 80 pt viewport as SwiftUI for each policy. Stacking
// two charts lets the second counter bleed into the first chart's blur.
struct Plates {
    image: std::sync::Arc<gpui::RenderImage>,
    dark: bool,
    protect: bool,
}

impl Render for Plates {
    fn render(&mut self, _: &mut gpui::Window, _: &mut gpui::Context<Self>) -> impl IntoElement {
        use gpui::{WindowAppearance, div, img};
        let appearance = if self.dark {
            WindowAppearance::Dark
        } else {
            WindowAppearance::Light
        };
        let mut chart = div()
            .relative()
            .size_full()
            .child(img(self.image.clone()).absolute().size_full());
        for (i, thickness) in GlassMaterialThickness::ALL.into_iter().enumerate() {
            chart = chart.child(
                div()
                    .absolute()
                    .top(px(8.))
                    .left(px(160. * i as f32 + 8.))
                    .w(px(144.))
                    .h(px(64.))
                    .child(
                        GlassMaterialSurface::new(thickness, px(16.))
                            .appearance(appearance)
                            .protect_text(self.protect),
                    ),
            );
        }
        chart
    }
}

fn replay(cx: &mut gpui::AsyncApp, window: gpui::AnyWindowHandle, images: Images, out: PathBuf) {
    // The production observer must be able to borrow the app during
    // notification delivery. Post outside every window update.
    unsafe { install_test_preferences() };
    let mut pixels = BufWriter::new(fs::File::create(out.join("frames.rgba")).unwrap());
    let mut draws = vec![];
    let mut previous = None;
    for n in 0_u32..130 {
        let frame = Scene::frame(n, &images);
        let Scene {
            n: stamp,
            high,
            solid,
            name,
            dark,
            offset,
            ..
        } = frame;
        if previous != Some((high, solid)) {
            unsafe { set_test_preferences(high, solid) };
            previous = Some((high, solid));
        }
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
                        *scene = frame;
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

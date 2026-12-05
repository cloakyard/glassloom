#[cfg(target_os = "macos")]
mod mac;

use gpui::{
    App, Application, Bounds, Context, FontWeight, PathBuilder, Pixels, Render, SharedString,
    TitlebarOptions, Window, WindowBounds, WindowOptions, canvas, div, fill, point, prelude::*, px,
    rgb, rgba, size,
};

#[derive(Clone, Copy, PartialEq)]
enum Mode {
    Bare,
    Flat,
    Glass,
    Native,
    SwiftUI,
}

impl Mode {
    fn label(self) -> &'static str {
        match self {
            Self::Bare => "Backdrop",
            Self::Flat => "Zero bend",
            Self::Glass if cfg!(target_os = "macos") => "GPUI glass",
            Self::Glass => "Opaque fallback",
            Self::Native => "AppKit",
            Self::SwiftUI => "SwiftUI",
        }
    }
}

struct Probe {
    mode: Mode,
    shifted: bool,
    regular: bool,
    neutral: bool,
    has_native: bool,
    timing_frame: Option<u32>,
}

// Bathymetric contours are actual GPUI path and quad primitives. Shifting the
// survey changes only the scene below the stationary material.
fn draw_chart(bounds: Bounds<Pixels>, shifted: bool, neutral: bool, window: &mut Window) {
    let width = f32::from(bounds.size.width);
    let height = f32::from(bounds.size.height);
    let offset = if shifted { 39.0 } else { 0.0 };
    let at = |x: f32, y: f32| bounds.origin + point(px(x), px(y));
    if neutral {
        // Held out of the material fit: abrupt light/dark transitions and flat color.
        let steps = [0x101218, 0x45474a, 0xbfc1c0, 0xf1f2ed, 0xd6948d, 0x5e6083];
        for column in 0..=(width / 43.) as usize {
            window.paint_quad(fill(
                Bounds::new(
                    at(column as f32 * 43., 0.),
                    size(px(43.), bounds.size.height),
                ),
                rgb(steps[column % steps.len()]),
            ));
        }
        return;
    }
    let contour = |x: f32, band: i32| {
        let t = x + offset;
        height * 0.37
            + band as f32 * 8.5
            + (t / 87.0 + band as f32 * 0.048).sin() * 32.0
            + (t / 156.0 - band as f32 * 0.036).cos() * 43.0
            - (t - width / 2.0) * 0.25
    };
    let fills = [
        0xbedccd, 0x8acac1, 0x58afa9, 0x359491, 0x227e80, 0x16696e, 0x10555f, 0x0c4651,
    ];
    window.paint_quad(fill(bounds, rgb(fills[0])));
    for band in -30..60 {
        let filled = (band + 12) % 6 == 0 && (-12..=24).contains(&band);
        let mut path = if filled {
            PathBuilder::fill()
        } else {
            PathBuilder::stroke(px(0.9))
        };
        path.move_to(at(0., contour(0., band)));
        let steps = (width / 6.).ceil() as usize;
        for step in 1..=steps {
            let x = (6. * step as f32).min(width);
            path.line_to(at(x, contour(x, band)));
        }
        if filled {
            path.line_to(at(width, height + 600.));
            path.line_to(at(0., height + 600.));
            path.close();
        }
        let color = if filled {
            rgb(fills[((band + 12) / 6 + 1) as usize])
        } else {
            rgba(0xf0ffe8a0)
        };
        window.paint_path(path.build().unwrap(), color);
    }
    // A broad contrasting survey transect survives strong frosting.
    let track = |stroke, color| {
        let mut path = PathBuilder::stroke(px(stroke));
        path.move_to(at(width * 0.39 + offset, -12.));
        path.cubic_bezier_to(
            at(width * 0.64 + offset, height + 12.),
            at(width * 0.43 + offset, height * 0.38),
            at(width * 0.64 + offset, height * 0.53),
        );
        (path.build().unwrap(), rgb(color))
    };
    for (stroke, color) in [(22., 0xb76e48), (18., 0xf9bb87), (1.5, 0xffe8c3)] {
        let (path, color) = track(stroke, color);
        window.paint_path(path, color);
    }
    // Narrow survey lines make edge displacement and blur measurable.
    for column in 0..=(width as usize / 48) {
        let origin = at(column as f32 * 48. + offset, 0.);
        window.paint_quad(fill(
            Bounds::new(origin, size(px(1.5), bounds.size.height)),
            rgba(0xf7ffecb0),
        ));
    }
}

impl Render for Probe {
    fn render(&mut self, window: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        if let Some(frame) = &mut self.timing_frame {
            *frame += 1;
            self.shifted = *frame % 2 == 0;
            if *frame <= 140 {
                window.request_animation_frame();
            } else {
                cx.quit();
            }
        }
        let mode = self.mode;
        let shifted = self.shifted;
        let regular = self.regular;
        let neutral = self.neutral;
        let chart = div()
            .relative()
            .w_full()
            .flex_1()
            .overflow_hidden()
            .child(
                canvas(
                    |_, _, _| (),
                    move |b, _, w, _| draw_chart(b, shifted, neutral, w),
                )
                .absolute()
                .inset_0()
                .size_full(),
            )
            .child(
                div()
                    .absolute()
                    .left(px(if shifted { 263. } else { 224. }))
                    .top(px(123.))
                    .text_size(px(12.))
                    .text_color(rgb(0x123d47))
                    .child("−120 m"),
            )
            .child(
                div()
                    .absolute()
                    .left(px(26.))
                    .top(px(20.))
                    .text_color(rgb(0x123d47))
                    .font_weight(FontWeight::SEMIBOLD)
                    .child(if neutral {
                        "Tonal steps"
                    } else {
                        "Depth contours"
                    }),
            )
            .child(
                div()
                    .absolute()
                    .inset_0()
                    .flex()
                    .items_center()
                    .justify_center()
                    .child(
                        div()
                            .relative()
                            .w(px(248.))
                            .h(px(76.))
                            .flex()
                            .items_center()
                            .justify_center()
                            .child(
                                canvas(
                                    |_, _, _| (),
                                    move |b, _, w, _| {
                                        #[cfg(target_os = "macos")]
                                        {
                                            mac::place_native(w, b, mode, regular);
                                            if matches!(mode, Mode::Glass | Mode::Flat) {
                                                let bend =
                                                    if mode == Mode::Glass { 45. } else { 0. };
                                                let frost = if regular {
                                                    8.0
                                                } else if w.is_window_active() {
                                                    0.45
                                                } else {
                                                    4.5
                                                };
                                                w.paint_glass(
                                                    b,
                                                    px(38.),
                                                    px(frost),
                                                    px(bend),
                                                    regular,
                                                );
                                            }
                                        }
                                        #[cfg(not(target_os = "macos"))]
                                        if matches!(mode, Mode::Glass | Mode::Flat) {
                                            w.paint_quad(
                                                fill(b, rgb(0x214e58)).corner_radii(px(38.)),
                                            );
                                        }
                                    },
                                )
                                .absolute()
                                .inset_0()
                                .size_full(),
                            )
                            .when(matches!(mode, Mode::Flat | Mode::Glass), |el| {
                                el.child(
                                    div()
                                        .text_color(rgb(if cfg!(target_os = "macos") {
                                            0x000000
                                        } else {
                                            0xffffff
                                        }))
                                        .text_size(px(20.))
                                        .font_weight(FontWeight::SEMIBOLD)
                                        .child("Soundings"),
                                )
                            }),
                    ),
            );
        let mut controls = div().flex().items_center().gap(px(4.));
        for item in [
            Mode::Bare,
            Mode::Flat,
            Mode::Glass,
            Mode::Native,
            Mode::SwiftUI,
        ] {
            if item == Mode::Flat && !cfg!(target_os = "macos") {
                continue;
            }
            if matches!(item, Mode::Native | Mode::SwiftUI) && !self.has_native {
                continue;
            }
            controls = controls.child(
                div()
                    .id(item.label())
                    .px(px(10.))
                    .py(px(7.))
                    .rounded_full()
                    .cursor_pointer()
                    .when(item == mode, |el| {
                        el.bg(rgb(0x194c53)).text_color(rgb(0xffffff))
                    })
                    .hover(|el| el.bg(rgb(0xd3e3de)).text_color(rgb(0x143f44)))
                    .on_click(cx.listener(move |view, _, _, cx| {
                        view.mode = item;
                        cx.notify();
                    }))
                    .child(item.label()),
            );
        }
        div()
            .flex()
            .flex_col()
            .size_full()
            .bg(rgb(0xf3f7f2))
            .text_color(rgb(0x153e44))
            .child(chart)
            .child(
                div()
                    .flex()
                    .items_center()
                    .justify_between()
                    .w_full()
                    .h(px(64.))
                    .px(px(18.))
                    .text_size(px(14.))
                    .child(controls)
                    .when(cfg!(target_os = "macos"), |bar| {
                        bar.child(
                            div()
                                .id("material")
                                .cursor_pointer()
                                .px(px(10.))
                                .py(px(7.))
                                .rounded_full()
                                .border_1()
                                .border_color(rgb(0xabc4bd))
                                .on_click(cx.listener(|view, _, _, cx| {
                                    view.regular = !view.regular;
                                    cx.notify();
                                }))
                                .child(if regular { "Regular ⇄" } else { "Clear ⇄" }),
                        )
                    })
                    .child(
                        div()
                            .id("shift")
                            .cursor_pointer()
                            .px(px(12.))
                            .py(px(7.))
                            .rounded_full()
                            .border_1()
                            .border_color(rgb(0xabc4bd))
                            .hover(|el| el.bg(rgb(0xdceae5)))
                            .on_click(cx.listener(|view, _, _, cx| {
                                view.shifted = !view.shifted;
                                cx.notify();
                            }))
                            .child("Shift contours"),
                    ),
            )
    }
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let capture = match args.as_slice() {
        [flag, dir] if flag == "--capture" => Some(std::path::PathBuf::from(dir)),
        _ => None,
    };
    let timing = match args.as_slice() {
        [flag, name] if flag == "--timing" && name == "bare" => Some(Mode::Bare),
        [flag, name] if flag == "--timing" && name == "glass" => Some(Mode::Glass),
        _ => None,
    };
    if !args.is_empty() && (capture.is_none() && timing.is_none() || !cfg!(target_os = "macos")) {
        eprintln!(
            "Usage: gpui-glass-probe [--capture DIR | --timing bare|glass] (measurement requires macOS)"
        );
        std::process::exit(2);
    }

    Application::new().run(move |cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(700.), px(364.)), cx);
        let has_native = {
            #[cfg(target_os = "macos")]
            {
                mac::has_native()
            }
            #[cfg(not(target_os = "macos"))]
            {
                false
            }
        };
        let handle = cx
            .open_window(
                WindowOptions {
                    window_bounds: Some(WindowBounds::Windowed(bounds)),
                    titlebar: Some(TitlebarOptions {
                        title: Some(SharedString::new_static("Glass material probe")),
                        ..Default::default()
                    }),
                    window_min_size: Some(size(px(620.), px(300.))),
                    ..Default::default()
                },
                |_, cx| {
                    cx.new(|_| Probe {
                        mode: timing.unwrap_or(Mode::Glass),
                        shifted: false,
                        regular: false,
                        neutral: false,
                        has_native,
                        timing_frame: timing.map(|_| 0),
                    })
                },
            )
            .unwrap();
        cx.on_window_closed(|cx| {
            if cx.windows().is_empty() {
                cx.quit();
            }
        })
        .detach();
        cx.activate(true);
        #[cfg(target_os = "macos")]
        if let Some(dir) = capture {
            std::fs::create_dir_all(&dir).unwrap();
            cx.spawn(async move |cx| {
                for (name, mode, shifted, regular) in [
                    ("backdrop", Mode::Bare, false, false),
                    ("flat", Mode::Flat, false, false),
                    ("glass", Mode::Glass, false, false),
                    ("shifted", Mode::Glass, true, false),
                    ("backdrop-shifted", Mode::Bare, true, false),
                    ("appkit", Mode::Native, false, false),
                    ("appkit-shifted", Mode::Native, true, false),
                    ("swiftui-clear", Mode::SwiftUI, false, false),
                    ("swiftui-clear-shifted", Mode::SwiftUI, true, false),
                    ("gpui-regular", Mode::Glass, false, true),
                    ("gpui-regular-shifted", Mode::Glass, true, true),
                    ("swiftui-regular", Mode::SwiftUI, false, true),
                    ("swiftui-regular-shifted", Mode::SwiftUI, true, true),
                    ("steps-backdrop", Mode::Bare, false, false),
                    ("steps-gpui-clear", Mode::Glass, false, false),
                    ("steps-swiftui-clear", Mode::SwiftUI, false, false),
                    ("steps-gpui-regular", Mode::Glass, false, true),
                    ("steps-swiftui-regular", Mode::SwiftUI, false, true),
                ] {
                    if matches!(mode, Mode::Native | Mode::SwiftUI) && !has_native {
                        continue;
                    }
                    handle
                        .update(cx, |view, _, cx| {
                            view.mode = mode;
                            view.shifted = shifted;
                            view.regular = regular;
                            view.neutral = name.starts_with("steps-");
                            cx.notify();
                        })
                        .unwrap();
                    cx.background_executor()
                        .timer(std::time::Duration::from_millis(650))
                        .await;
                    let path = dir.join(format!("{name}.png"));
                    let written = handle
                        .update(cx, |_, w, _| {
                            println!("{name}: key window = {}", w.is_window_active());
                            mac::capture(w, &path)
                        })
                        .unwrap();
                    if !written.await.unwrap_or(false) {
                        eprintln!("Could not capture {}", path.display());
                        std::process::exit(1);
                    }
                    println!("Captured {}", path.display());
                }
                cx.update(|cx| cx.quit()).unwrap();
            })
            .detach();
        }
        #[cfg(not(target_os = "macos"))]
        let _ = handle;
    });
}

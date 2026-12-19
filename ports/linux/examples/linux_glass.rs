#[path = "../../../src/chart.rs"]
mod chart;
#[path = "../../../src/probe_profile.rs"]
mod probe_profile;

use glassloom::GlassSurface;
use gpui::{
    App, Application, Axis, Bounds, ContentMask, Context, FocusHandle, FontWeight, KeyDownEvent,
    Render, Window, WindowBounds, WindowDecorations, WindowOptions, canvas, div, fill, point,
    prelude::*, px, rgb, size,
};

#[derive(Clone, Copy)]
struct Fixture {
    percent: u8,
    bare: bool,
    steps: bool,
    shifted: bool,
    clipped: bool,
    overlap: bool,
    marker: bool,
    labels: bool,
    groups: bool,
    continuous: bool,
    flat_inactive: bool,
    flat: bool,
}

struct Lab {
    fixture: Fixture,
    focus: FocusHandle,
}

impl Render for Lab {
    fn render(&mut self, window: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let state = self.fixture;
        let dark = matches!(
            window.appearance(),
            gpui::WindowAppearance::Dark | gpui::WindowAppearance::VibrantDark
        );
        if std::env::var_os("GLASS_TRACE_FIXTURE").is_some() {
            eprintln!(
                "fixture strength={} active={} scale={} bare={} dark={dark}",
                state.percent,
                window.is_window_active(),
                window.scale_factor(),
                state.bare
            );
        }
        if std::env::var_os("GLASS_PREFERENCES").is_some() {
            eprintln!(
                "desktop contrast={} dark={dark}",
                window.increased_contrast()
            );
        }
        let material = canvas(
            |_, _, _| (),
            move |b, _, w, cx| {
                let profile = glassloom::GlassCalibration::for_window(w, cx);
                let center = b.center();
                let lens = Bounds::new(center - point(px(124.), px(38.)), size(px(248.), px(76.)));
                let strength = f32::from(state.percent) / 100.;
                let surface = GlassSurface::at_strength(strength, px(38.));
                if state.groups && !state.bare {
                    // All groups use the same material and the same live profile.
                    let mut paint = |glass: GlassSurface, x, y, width, height| {
                        let bounds =
                            Bounds::new(center + point(px(x), px(y)), size(px(width), px(height)));
                        glass.paint_with_calibration(bounds, w, profile);
                    };
                    paint(
                        surface.horizontal_pair(px(8.), px(32.)),
                        -86.,
                        -60.,
                        96.,
                        44.,
                    );
                    paint(
                        surface.circle_trio_with_gaps(
                            Axis::Horizontal,
                            [px(36.), px(44.), px(32.)],
                            [px(-4.), px(8.)],
                            px(32.),
                        ),
                        -96.,
                        16.,
                        116.,
                        44.,
                    );
                    paint(
                        surface.vertical_group(3, px(6.), px(26.)),
                        46.,
                        -66.,
                        40.,
                        132.,
                    );
                } else if !state.bare {
                    let mut calibration = *profile;
                    if state.flat_inactive {
                        calibration
                            .set(glassloom::GlassParameter::InactiveRefractionScale, 0.)
                            .unwrap();
                    }
                    let surface = if state.continuous {
                        GlassSurface::default_shape_at_strength(strength)
                    } else {
                        surface
                    }
                    .refraction(!state.flat);
                    let mask = state.clipped.then(|| ContentMask {
                        bounds: Bounds::new(lens.origin, size(px(124.), lens.size.height)),
                    });
                    w.with_content_mask(mask, |w| {
                        surface.paint_with_calibration(lens, w, &calibration);
                    });
                }
                if state.overlap {
                    let second =
                        Bounds::new(center + point(px(34.), px(-22.)), size(px(140.), px(58.)));
                    GlassSurface::at_strength(0.25, px(29.))
                        .paint_with_calibration(second, w, profile);
                }
                if state.marker {
                    w.paint_quad(fill(
                        Bounds::new(center - point(px(5.), px(50.)), size(px(10.), px(100.))),
                        rgb(0xf52460),
                    ));
                }
            },
        )
        .absolute()
        .inset_0()
        .size_full();
        let chart = div()
            .font_family("Nimbus Sans")
            .relative()
            .w_full()
            .flex_1()
            .overflow_hidden()
            .child(
                canvas(
                    |_, _, _| (),
                    move |bounds, _, window, _| {
                        chart::draw_chart(bounds, state.shifted, state.steps, window)
                    },
                )
                .absolute()
                .inset_0()
                .size_full(),
            )
            .when(state.labels, |chart| {
                chart.child(
                    div()
                        .absolute()
                        .left(px(if state.shifted { 263. } else { 224. }))
                        .top(px(123.))
                        .text_size(px(12.))
                        .text_color(rgb(0x123d47))
                        .child("−120 m"),
                )
            })
            .child(material)
            .when(state.labels && !state.bare, |chart| {
                chart.child(
                    div()
                        .absolute()
                        .size_full()
                        .flex()
                        .items_center()
                        .justify_center()
                        .text_size(px(20.))
                        .font_weight(FontWeight::SEMIBOLD)
                        .text_color(rgb(if dark { 0xffffff } else { 0 }))
                        .child("Soundings"),
                )
            });

        div().size_full().flex().flex_col().bg(rgb(0x122e34)).text_color(rgb(0xffffff))
            .font_family("DejaVu Sans")
            .track_focus(&self.focus)
            .on_key_down(cx.listener(|lab, key: &KeyDownEvent, _, cx| {
                let state = &mut lab.fixture;
                match key.keystroke.key.as_str() {
                    k @ ("1" | "2" | "3" | "4" | "5") => {
                        state.percent = (k.as_bytes()[0] - b'1') * 25;
                        state.bare = false;
                    }
                    "left" | "right" => {
                        state.percent = if key.keystroke.key == "left" {
                            state.percent.saturating_sub(1)
                        } else {
                            (state.percent + 1).min(100)
                        };
                        state.bare = false;
                    }
                    "b" => state.bare = !state.bare,
                    "g" => state.groups = !state.groups,
                    "d" => state.continuous = !state.continuous,
                    "i" => state.flat_inactive = !state.flat_inactive,
                    "u" => state.flat = !state.flat,
                    "t" => state.steps = !state.steps,
                    "l" => state.labels = !state.labels,
                    position @ ("a" | "z") => {
                        state.shifted = position == "z";
                        gpui_wgpu::WgpuRenderer::mark_control_for_probe();
                    }
                    fault @ ("r" | "x" | "v") => {
                        use gpui_wgpu::SurfaceFault;
                        gpui_wgpu::WgpuRenderer::inject_surface_fault(match fault {
                            "x" => SurfaceFault::Outdated,
                            "v" => SurfaceFault::Suboptimal,
                            _ => SurfaceFault::Lost,
                        });
                        state.shifted = !state.shifted;
                    }
                    "s" => state.shifted = !state.shifted,
                    "c" => state.clipped = !state.clipped,
                    "o" => state.overlap = !state.overlap,
                    "f" => state.marker = !state.marker,
                    _ => return,
                }
                cx.notify();
            }))
            .child(chart)
            .child(div().h(px(64.)).p(px(8.)).text_size(px(13.))
                .child(if state.bare { "Backdrop".to_owned() } else { format!("Glass   {}%",state.percent) })
                .child(div().child("1–5 Presets   ← → Strength   B Backdrop   T Steps   S Shift   C Clip   O Overlap   F Marker   L Labels   G Groups")))
    }
}

fn main() {
    env_logger::init();
    Application::with_platform(gpui_linux::current_platform(false)).run(|cx: &mut App| {
        probe_profile::install(cx);
        let bounds = Bounds::centered(None, size(px(700.), px(364.)), cx);
        cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                window_decorations: Some(WindowDecorations::Server),
                ..Default::default()
            },
            |window, cx| {
                window.set_window_title("GPUI Linux Glass");
                cx.new(|cx| {
                    let focus = cx.focus_handle();
                    window.focus(&focus, cx);
                    Lab {
                        focus,
                        fixture: Fixture {
                            percent: 50,
                            bare: false,
                            steps: false,
                            shifted: false,
                            clipped: false,
                            overlap: false,
                            marker: false,
                            labels: true,
                            groups: false,
                            continuous: false,
                            flat_inactive: false,
                            flat: false,
                        },
                    }
                })
            },
        )
        .detach_and_log_err(cx);
        cx.on_window_closed(|cx, _| {
            if cx.windows().is_empty() {
                cx.quit();
            }
        })
        .detach();
    });
}

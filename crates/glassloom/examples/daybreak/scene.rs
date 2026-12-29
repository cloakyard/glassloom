use glassloom::{
    GlassAsyncImage, GlassButton, GlassColor, GlassImageData, GlassImagePhase,
    GlassInterpolation::*,
    GlassKeyframeAnimator, GlassMeshGradient, GlassPhaseAnimator, GlassProgressView,
    GlassRefreshable, GlassSurface, GlassText, GlassTimelineView, GlassWindow,
    gpui::{
        App, Bounds, Context, Div, Entity, FocusHandle, KeyDownEvent, Pixels, Render, Window,
        WindowBounds, WindowOptions, div, point, prelude::*, px, rgb, size,
    },
};
use std::{
    io,
    time::{Duration, Instant},
};

const W: usize = 704;
const H: usize = 304;
const DAWN: [f32; 4] = [112., 158., 0.34, 0.58];
const NOON: [f32; 4] = [352., 80., 0.5, 0.36];
const DUSK: [f32; 4] = [592., 158., 0.66, 0.58];

fn ms(n: u64) -> Duration {
    Duration::from_millis(n)
}

fn orbit() -> GlassKeyframeAnimator<4> {
    GlassKeyframeAnimator::new(DAWN)
        .then(NOON, ms(600), Smooth)
        .then(DUSK, ms(600), Smooth)
}

fn sky(x: f32, y: f32) -> GlassMeshGradient {
    let colors = [
        0x192955, 0x3979a3, 0x484984, 0xff907a, 0xffda8c, 0xe77382, 0xfcb161, 0xff906d, 0x755a92,
    ];
    GlassMeshGradient::new(
        3,
        3,
        colors.into_iter().enumerate().map(|(i, c)| {
            let at = if i == 4 {
                point(x, y)
            } else {
                point((i % 3) as f32 * 0.5, (i / 3) as f32 * 0.5)
            };
            (at, GlassColor::rgb(c))
        }),
    )
    .unwrap()
    .max_raster_edge(256)
}

#[derive(Clone, Copy, PartialEq)]
enum Landscape {
    Coast,
    Peaks,
}

impl Landscape {
    fn other(self) -> Self {
        if self == Self::Coast {
            Self::Peaks
        } else {
            Self::Coast
        }
    }
    fn title(self) -> &'static str {
        if self == Self::Coast {
            "Coast"
        } else {
            "Peaks"
        }
    }

    // An alpha layer with a clear sky. Generate the two assets on a worker
    // so the sample needs neither network access nor a bundled image file.
    fn draw(self) -> io::Result<GlassImageData> {
        let mut data = vec![0; W * H * 4];
        for x in 0..W {
            let u = x as f32;
            let profile = |period: f32| (u / period).sin();
            let wave = 4. * profile(19.) + 2. * profile(6.) + profile(2.1);
            let peaks = self == Self::Peaks;
            let far = if peaks {
                173. + ((u - 338.).abs() * 0.30).min(48.) + 13. * profile(32.) + wave
            } else {
                214. + 15. * profile(65.) + wave
            };
            let middle = if peaks {
                203. + 32. * profile(102.) + wave * 0.8
            } else {
                230. + 14. * profile(78.) + wave
            };
            let shore = if peaks {
                250. + 22. * profile(86.) - wave
            } else {
                266. + 38. * profile(111.) + wave * 0.4
            };
            for y in 0..H {
                let v = y as f32;
                let mut color = if v >= far {
                    Some([104, 80, 127, 205])
                } else {
                    None
                };
                if v >= middle {
                    color = Some([59, 70, 111, 242]);
                }
                if !peaks && y >= 232 {
                    let glint = (u / 10. + v * 11.).sin() + (v * 8.).cos();
                    color = Some(if glint > 1.65 {
                        [253, 193, 140, 208]
                    } else {
                        [63, 130, 152, 241]
                    });
                }
                if v >= shore {
                    color = Some(if peaks {
                        [20, 48, 65, 255]
                    } else {
                        [17, 60, 78, 255]
                    });
                }
                if let Some(rgba) = color {
                    let i = (y * W + x) * 4;
                    data[i..i + 4].copy_from_slice(&rgba);
                }
            }
        }
        GlassImageData::from_rgba8(W as u32, H as u32, 1., data)
    }
}

pub(crate) struct Daybreak {
    study: bool,
    elastic: bool,
    requests: usize,
    timeline: GlassTimelineView,
    track: GlassKeyframeAnimator<4>,
    phases: GlassPhaseAnimator<&'static str>,
    reverse: Option<Duration>,
    reduce: bool,
    strength: f32,
    artwork: Entity<GlassAsyncImage>,
    current: Option<Landscape>,
    requested: Landscape,
    focus: FocusHandle,
}

fn row() -> Div {
    div().w_full().h(px(60.)).flex_none().flex().items_center()
}

impl Daybreak {
    pub(crate) fn new(w: &mut Window, cx: &mut Context<Self>) -> Self {
        let artwork = cx.new(|_| GlassAsyncImage::default());
        cx.observe(&artwork, |s, loader, cx| {
            if loader.read(cx).phase() == GlassImagePhase::Ready {
                s.current = Some(s.requested);
            }
            cx.notify();
        })
        .detach();
        let focus = cx.focus_handle().tab_stop(true);
        #[cfg(gpui_accesskit)]
        w.focus(&focus, cx);
        #[cfg(not(gpui_accesskit))]
        w.focus(&focus);
        let mut timeline = GlassTimelineView::new(ms(1200));
        timeline.set_interval(Some(ms(50)));
        Self {
            study: std::env::args().any(|arg| arg == "--daybreak-study"),
            elastic: std::env::args().any(|arg| arg == "--elastic"),
            requests: 0,
            timeline,
            track: orbit(),
            reverse: None,
            reduce: false,
            strength: 0.5,
            phases: GlassPhaseAnimator::new("First light", ms(450))
                .then("High noon", ms(450))
                .then("Afterglow", ms(300)),
            artwork,
            current: None,
            requested: Landscape::Coast,
            focus,
        }
    }

    fn seek(&mut self, at: Duration) {
        let now = Instant::now();
        self.timeline.pause(now);
        self.timeline.seek(at, now);
    }
    fn reset_clock(&mut self) {
        self.timeline = GlassTimelineView::new(self.track.duration());
        self.timeline.set_interval(Some(ms(50)));
    }

    fn phase_time(&self, at: Duration) -> Duration {
        self.reverse.map_or(at, |from| {
            from.mul_f32(1. - at.div_duration_f32(self.track.duration()).min(1.))
        })
    }

    fn normal(&mut self, at: u64) {
        self.reverse = None;
        self.track = orbit();
        self.reset_clock();
        self.seek(ms(at));
    }

    fn request(
        &mut self,
        choice: Landscape,
        delay: u64,
        replace: bool,
        failed: bool,
        cx: &mut Context<Self>,
    ) {
        let tones = self.study && self.elastic;
        let wait = cx.background_executor().timer(ms(delay));
        let job = async move {
            wait.await;
            if failed {
                GlassImageData::from_encoded(b"invalid image", 1.)
            } else if tones {
                // Use the same 2× black and white halves as the native image replay.
                let bytes = (0..320 * 160).flat_map(|i| {
                    let v = if (i % 320 < 160) == (choice == Landscape::Coast) {
                        0
                    } else {
                        255
                    };
                    [v, v, v, 255]
                });
                GlassImageData::from_rgba8(320, 160, 2., bytes.collect())
            } else {
                choice.draw()
            }
        };
        if self.artwork.update(cx, |loader, cx| {
            if replace {
                loader.load(job, cx);
                true
            } else {
                loader.refresh(job, cx)
            }
        }) {
            self.requests += 1;
            self.requested = choice;
        }
    }

    fn refresh(&mut self, cx: &mut Context<Self>) {
        self.request(
            self.current.unwrap_or(Landscape::Peaks).other(),
            65,
            false,
            false,
            cx,
        );
    }

    fn action(&mut self, id: &str, cx: &mut Context<Self>) {
        let now = Instant::now();
        let at = self.timeline.frame_at(now).elapsed;
        match id {
            "Dawn" => self.normal(0),
            "Noon" => self.normal(600),
            "Dusk" => self.normal(1200),
            "Back" => {
                self.reverse = Some(self.phase_time(at));
                self.track = self.track.retarget(at, DAWN, ms(600), Smooth);
                self.reset_clock();
                self.seek(Duration::ZERO);
            }
            "Step" => self.seek((at + ms(300)).min(self.track.duration())),
            "Play" => {
                if at >= self.track.duration() {
                    self.normal(0);
                }
                self.timeline.play(now);
            }
            "Pause" => self.timeline.pause(now),
            "Reduce" => self.reduce = !self.reduce,
            "Coast" => self.request(Landscape::Coast, 0, true, false, cx),
            "Peaks" => self.request(Landscape::Peaks, 0, true, false, cx),
            "Slow" => self.request(
                self.current.unwrap_or(Landscape::Peaks).other(),
                4000,
                false,
                false,
                cx,
            ),
            "Missing" => self.request(Landscape::Peaks, 0, false, true, cx),
            "Refresh" => self.refresh(cx),
            "Cancel" => self.artwork.update(cx, |loader, cx| loader.cancel(cx)),
            "Clear" => self.strength = 0.,
            "Frost" => self.strength = 1.,
            _ => unreachable!(),
        }
        cx.notify();
    }

    fn controls(&self, labels: [&'static str; 8], busy: bool, cx: &Context<Self>) -> Div {
        row().children(labels.into_iter().map(|id| {
            let weak = cx.weak_entity();
            let mut button = GlassButton::new(id, id, move |_, cx| {
                let _ = weak.update(cx, |s, cx| s.action(id, cx));
            })
            .strength(self.strength)
            .disabled(match id {
                "Slow" | "Missing" | "Refresh" => busy,
                "Cancel" => !busy,
                _ => false,
            })
            .prominent(match id {
                "Reduce" => self.reduce,
                "Clear" => self.strength == 0.,
                "Frost" => self.strength == 1.,
                "Back" => self.reverse.is_some(),
                _ => false,
            });
            if id == "Dawn" {
                button = button.track_focus(&self.focus);
            }
            div()
                .w(px(88.))
                .flex_none()
                .flex()
                .items_center()
                .justify_center()
                .child(button)
        }))
    }
}

impl Render for Daybreak {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let frame = self.timeline.tick(self.reduce, w, cx);
        let [x, y, u, v] = self.track.sample(frame.elapsed);
        let phase_time = self.phase_time(frame.elapsed);
        let (&label, _) = self.phases.sample(phase_time);
        let loader = self.artwork.read(cx);
        let busy = loader.phase() == GlassImagePhase::Loading;
        let image = loader.image().cloned().map(|image| image.resizable());
        let current = self.current.map(Landscape::title).unwrap_or("Sky");
        let (text, color) = match loader.phase() {
            GlassImagePhase::Empty => ("Choose Coast or Peaks", 0x445770),
            GlassImagePhase::Loading => ("Loading", 0x695394),
            GlassImagePhase::Failed => ("Could not decode image", 0x9f4431),
            GlassImagePhase::Ready => ("Pull down to refresh", 0x205e5b),
            GlassImagePhase::Cancelled => ("Refresh cancelled", 0x445770),
        };
        let (glass, ink) =
            GlassSurface::at_strength(self.strength, px(22.)).with_adaptive_foreground(w);
        let weak = cx.weak_entity();
        let tones = self.study && self.elastic;
        if self.study {
            let mode = if self.elastic { "elastic" } else { "daybreak" };
            println!(
                "{mode} state {}",
                serde_json::json!({
                    "phase": format!("{:?}", loader.phase()),
                    "asset": loader.image().map(|_| current),
                    "error": loader.error().is_some(),
                    "requests": self.requests,
                    "reduce": self.reduce,
                    "elapsed": frame.elapsed.as_millis(),
                    "label": label,
                })
            );
        }
        let content = move |pull: f32, offset: Pixels| {
            div()
                .relative()
                .size_full()
                .overflow_hidden()
                .child(sky(u, v))
                .child(
                    div()
                        .absolute()
                        .left(px(x - 28.))
                        .top(px(y - 28.))
                        .size(px(56.))
                        .rounded_full()
                        .bg(rgb(0xfffbe1)),
                )
                .child(
                    div()
                        .absolute()
                        .left(px(0.))
                        .top(offset)
                        .size_full()
                        .when(tones, |el| {
                            el.left(px(272.))
                                .top(px(112.) + offset)
                                .w(px(160.))
                                .h(px(80.))
                        })
                        .children(image),
                )
                .child(
                    div()
                        .absolute()
                        .left(px(18.))
                        .top(px(18.))
                        .w(px(146.))
                        .h(px(44.))
                        .flex()
                        .items_center()
                        .justify_center()
                        .child(glass)
                        .text_color(ink)
                        .child(GlassText::new("phase", label)),
                )
                .when(pull > 0., |el| {
                    el.child(
                        div()
                            .absolute()
                            .left(px(0.))
                            .top(px(0.))
                            .w(px(W as f32 * pull))
                            .h(px(8.))
                            .bg(rgb(if pull >= 1. { 0x51f2c2 } else { 0xffffff })),
                    )
                })
        };
        let refresh = move |_: &mut Window, cx: &mut App| {
            let _ = weak.update(cx, |s, cx| s.refresh(cx));
        };
        let art = if self.elastic {
            // Retain the pull while the request runs. The loader rejects
            // concurrent refreshes without cancelling the return animation.
            GlassRefreshable::elastic("landscape", content, refresh).reduce_motion(self.reduce)
        } else {
            GlassRefreshable::new("landscape", move |pull| content(pull, px(0.)), refresh)
                .enabled(!busy)
        };
        div()
            .size_full()
            .on_key_down(cx.listener(|s, event: &KeyDownEvent, _, cx| {
                if event.keystroke.key == "x"
                    && !event.is_held
                    && event.keystroke.modifiers == Default::default()
                {
                    s.artwork.update(cx, |loader, cx| loader.clear(cx));
                    s.current = None;
                    cx.notify();
                }
            }))
            .bg(rgb(0xf2f4f5))
            .text_color(rgb(0x192f47))
            .text_size(px(14.))
            .flex()
            .flex_col()
            .items_center()
            .justify_center()
            .child(div().w(px(W as f32)).h(px(H as f32)).flex_none().child(art))
            .child(self.controls(
                [
                    "Dawn", "Noon", "Dusk", "Back", "Play", "Pause", "Step", "Reduce",
                ],
                busy,
                cx,
            ))
            .child(self.controls(
                [
                    "Coast", "Peaks", "Slow", "Cancel", "Missing", "Refresh", "Clear", "Frost",
                ],
                busy,
                cx,
            ))
            .child(
                row()
                    .bg(rgb(color))
                    .px(px(22.))
                    .text_color(rgb(0xffffff))
                    .justify_between()
                    .child(GlassText::new("status", format!("{current}   ·   {text}")))
                    .when(busy, |el| {
                        el.child(
                            GlassProgressView::indeterminate("loading", "Loading image").circular(),
                        )
                    })
                    .child(GlassText::new(
                        "time",
                        format!(
                            "{} ms   ·   Glass {}%",
                            frame.elapsed.as_millis(),
                            (self.strength * 100.) as u8
                        ),
                    )),
            )
    }
}

pub fn install(cx: &mut App, configure: fn(&Window)) {
    let study = std::env::args().any(|arg| arg == "--daybreak-study");
    let extent = size(px(W as f32), px(H as f32 + 180.));
    GlassWindow::new(
        move |cx| WindowOptions {
            window_bounds: Some(WindowBounds::Windowed(Bounds::centered(None, extent, cx))),
            window_min_size: Some(extent),
            titlebar: if study {
                None
            } else {
                WindowOptions::default().titlebar
            },
            app_id: Some("com.cloakyard.glassloom.Daybreak".into()),
            ..Default::default()
        },
        move |w, cx| {
            configure(w);
            w.set_window_title("Daybreak");
            cx.new(|cx| Daybreak::new(w, cx))
        },
    )
    .show(cx);
    cx.activate(true);
}

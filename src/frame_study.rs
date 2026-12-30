//! Release-build measurement of a GPUI update through drawable presentation.
use futures_channel::oneshot;
use glassloom::{GlassBuffering, GlassButton, GlassFramePacing, GlassMaterial, GlassSurface};
use gpui::{
    App, Application, Bounds, Context, Render, Window, WindowBounds, WindowOptions, canvas, div,
    point, prelude::*, px, size,
};
use std::{
    ffi::{CString, c_char, c_void},
    path::PathBuf,
    sync::Arc,
    time::{Duration, Instant},
};

unsafe extern "C" {
    fn probe_frame_link(event: u8);
    fn probe_frame_latency(latency: i32) -> bool;
    fn probe_frame_driver(
        host: *mut c_void,
        layer: *mut c_void,
        step: Option<unsafe extern "C" fn(*mut c_void)>,
    );
    fn probe_frame_acquire(layer: *mut c_void) -> *mut c_void;
    fn probe_frame_restart(milliseconds: u32);
    fn start_window_stream(host: *mut c_void);
    fn start_display_strip(host: *mut c_void) -> bool;
    fn probe_frame_wheel_queued(frame: u32);
    fn probe_frame_start(frame: u32, active: bool);
    fn probe_frame_display_start();
    fn probe_pressure_enable(relieve: bool);
    fn probe_pressure_tick(step: u32) -> bool;
    fn probe_frame_schedule(reason: *const c_char, elapsed_ns: u64, has_input: bool);
    fn probe_frame_receipt(requested: bool);
    fn probe_frame_wait(milliseconds: f64, confirmed: bool);
    fn probe_frame_backdrops(lenses: u32, copies: u32, pixels: u64);
    fn probe_frame_drawable(
        drawable: *mut c_void,
        commands: *mut c_void,
        transaction: bool,
        x: f32,
    );
    fn probe_frame_finish(host: *mut c_void, path: *const c_char) -> bool;
}

const LAST: u32 = 144;

#[derive(Clone, Copy, PartialEq)]
enum Wheel {
    Off,
    Ready,
    Pending,
    Interrupted,
}

struct Study {
    frame: u32,
    wheel: Wheel,
    holds: bool,
    layer_request: bool,
    hz: u32,
    deadline: Option<Instant>,
    pressure: bool,
    count: usize,
    shared: bool,
    travel: bool,
    opaque: bool,
    renderer: bool,
    image: Arc<gpui::RenderImage>,
    halfway: Option<oneshot::Sender<()>>,
    end: Option<oneshot::Sender<()>>,
}

impl Study {
    fn interrupt(&mut self) {
        self.halfway.take();
        self.wheel = Wheel::Interrupted;
        if let Some(end) = self.end.take() {
            let _ = end.send(());
        }
    }

    fn advance(&mut self, w: &mut Window, cx: &mut Context<Self>) {
        if self.end.is_none() {
            return;
        }
        // Request updates on real GPUI display callbacks. A late callback
        // advances once and skips elapsed deadlines instead of bursting.
        let now = Instant::now();
        let period = Duration::from_secs_f64(1. / self.hz as f64);
        let mut deadline = self.deadline.unwrap_or(now);
        if now + Duration::from_millis(2) < deadline {
            self.schedule(w, cx);
            return;
        }
        // Instrument both arms at the first eligible callback. Waiting
        // preserves the pending step and its original deadline.
        if self.pressure && self.frame != 0 && unsafe { probe_pressure_tick(self.frame + 1) } {
            self.schedule(w, cx);
            return;
        }
        while deadline <= now + Duration::from_millis(2) {
            deadline += period;
        }
        self.deadline = Some(deadline);
        if self.wheel == Wheel::Ready {
            // Route through this view's AppKit queue, outside GPUI's update.
            // The X coordinate identifies the event above the toolbar.
            let next = self.frame + 1;
            unsafe { probe_frame_wheel_queued(next) };
            self.wheel = Wheel::Pending;
            if !crate::mac::try_collection_wheel(w, 16. + f64::from(next), 48., -1, 0) {
                self.interrupt();
            }
        } else {
            self.update_scene(w, cx);
        }
    }

    fn update_scene(&mut self, w: &mut Window, cx: &mut Context<Self>) {
        self.frame += 1;
        unsafe { probe_frame_start(self.frame, w.is_window_active()) };
        cx.notify();
        if self.frame == LAST / 2
            && let Some(halfway) = self.halfway.take()
        {
            halfway.send(()).unwrap();
        } else if self.frame == LAST {
            self.end.take().unwrap().send(()).unwrap();
        } else if self.holds && self.frame.is_multiple_of(24) {
            let pause = [125, 250, 500, 750, 1500][self.frame as usize / 24 - 1];
            let timer = cx.background_executor().timer(Duration::from_millis(pause));
            self.deadline = None;
            cx.spawn_in(w, async move |view, cx| {
                timer.await;
                cx.update(|w, cx| view.update(cx, |v, cx| v.advance(w, cx)).unwrap())
                    .unwrap();
            })
            .detach();
        } else {
            self.schedule(w, cx);
        }
    }

    fn schedule(&self, w: &Window, cx: &Context<Self>) {
        let view = cx.weak_entity();
        let first = self.frame == 0;
        // Check reentry on the first warm-up tick, outside timing.
        let check_reentry =
            self.frame == 1 && self.layer_request && gpui::GLASS_REUSE_LINK.get().is_none();
        w.on_next_frame(move |w, cx| {
            if first {
                unsafe { probe_frame_display_start() };
            }
            if check_reentry {
                assert!(
                    !glassloom::request_glass_frame(w),
                    "nested input wake accepted"
                );
            }
            view.update(cx, |v, cx| v.advance(w, cx)).unwrap();
        });
    }
}

impl Render for Study {
    fn render(&mut self, window: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let image = self.image.clone();
        let offset = px(self.frame as f32);
        let viewport = window.viewport_size();
        // Use the one moving photo's encoded origin to match resubmitted scenes to their update.
        let mut root = div().relative().size_full().overflow_hidden().child(
            canvas(
                |_, _, _| (),
                move |b, _, w, _| {
                    let bounds = Bounds::new(
                        b.origin - point(offset, px(0.)),
                        size(b.size.width + px(LAST as f32), b.size.height),
                    );
                    w.paint_image(bounds, Default::default(), image, 0, false)
                        .unwrap();
                },
            )
            .absolute()
            .inset_0()
            .size_full(),
        );
        if self.wheel != Wheel::Off {
            root = root.on_scroll_wheel(cx.listener(|this, event: &gpui::ScrollWheelEvent, w, cx| {
                // Never panic across an AppKit callback on unrelated user input.
                if this.wheel != Wheel::Pending
                    || event.position != point(px(17. + this.frame as f32), px(48.))
                    || !matches!(event.delta, gpui::ScrollDelta::Pixels(d) if d == point(px(-1.), px(0.)))
                    || !w.is_window_active()
                {
                    this.interrupt();
                    return;
                }
                this.wheel = Wheel::Ready;
                this.update_scene(w, cx);
                if this.layer_request && glassloom::request_glass_frame(w) {
                    unsafe { probe_frame_link(3) };
                }
            }));
        }
        let diameter = px(48.);
        let gap = px(8.);
        let cols = self.count.min(8);
        let rows = self.count / cols;
        let pitch = diameter + gap;
        // Move faces and labels together by one device pixel at 2×. The
        // photograph still travels left and identifies the encoded step.
        let travel = if self.travel {
            self.frame as f32 * 0.5
        } else {
            0.
        };
        let x0 = (viewport.width - (pitch * cols as f32 - gap)) * 0.5 + px(travel);
        let y0 = (viewport.height - (px(84.) * (rows - 1) as f32 + diameter)) * 0.5;
        for i in 0..self.count {
            let x = x0 + pitch * (i % cols) as f32;
            let y = y0 + px(84.) * (i / cols) as f32;
            let group = self.shared && cols > 1;
            if self.renderer {
                // A renderer-only fixture for hosts that always request solid
                // controls. Keep GlassSurface's accessibility policy intact.
                root = root.child(
                    canvas(
                        |_, _, _| (),
                        |b, _, w, _| {
                            assert!(w.try_paint_glass_group(
                                b,
                                px(24.),
                                px(8.),
                                px(45.),
                                0.5,
                                0.,
                                px(0.),
                                px(-1.),
                                1,
                            ));
                        },
                    )
                    .absolute()
                    .left(x)
                    .top(y)
                    .size(diameter),
                );
            } else if !group || i % cols == 0 {
                let surface =
                    GlassSurface::new(GlassMaterial::Regular, diameter * 0.5).opaque(self.opaque);
                let (width, glass) = if group {
                    (
                        pitch * cols as f32 - gap,
                        surface.horizontal_group(cols as u8, gap, px(32.)),
                    )
                } else {
                    (diameter, surface)
                };
                root = root.child(
                    div()
                        .absolute()
                        .left(x)
                        .top(y)
                        .w(width)
                        .h(diameter)
                        .child(glass),
                );
            }
            root = root.child(div().absolute().left(x).top(y).child(
                GlassButton::new(i, format!("{}", i + 1), |_, _| {}).on_shared_circle(diameter),
            ));
        }
        root
    }
}

pub fn run(path: PathBuf, width: u32, count: usize, mode: &str, hz: u32) {
    assert!(matches!(hz, 60 | 120));
    assert!((960..=3840).contains(&width) && matches!(count, 1 | 8 | 24));
    assert!(
        matches!(
            mode,
            "opaque" | "independent" | "shared" | "renderer" | "travel" | "travel-shared"
        ) && !(count == 1 && matches!(mode, "shared" | "travel-shared"))
    );
    let buffering = match std::env::var("GLASS_FRAME_DRAWABLES").as_deref() {
        Err(std::env::VarError::NotPresent) => None,
        Ok("3") => Some(GlassBuffering::Triple),
        Ok("2") => Some(GlassBuffering::Double),
        _ => panic!("GLASS_FRAME_DRAWABLES must be 2 or 3"),
    };
    let pacing = match std::env::var("GLASS_FRAME_PACING").as_deref() {
        Err(std::env::VarError::NotPresent) | Ok("standard") => GlassFramePacing::Standard,
        Ok("confirmed") => GlassFramePacing::Confirmed,
        _ => panic!("GLASS_FRAME_PACING must be standard or confirmed"),
    };
    let renderer = mode == "renderer";
    let (wheel, holds) = match std::env::var("GLASS_FRAME_WHEEL").as_deref() {
        Err(std::env::VarError::NotPresent) | Ok("0") => (false, false),
        Ok("1") => (true, false),
        Ok("holds") => (true, true),
        _ => panic!("GLASS_FRAME_WHEEL must be 0, 1 or holds"),
    };
    let layer_request = match std::env::var("GLASS_FRAME_LAYER").as_deref() {
        Err(std::env::VarError::NotPresent) | Ok("0") => false,
        Ok("ordered") => {
            assert!(wheel && pacing == GlassFramePacing::Standard);
            assert!(buffering.is_some());
            gpui::GLASS_LINK_TRACE.set(probe_frame_link).unwrap();
            true
        }
        Ok(mode @ ("1" | "queued" | "recreate")) => {
            assert!(wheel && pacing == GlassFramePacing::Standard);
            assert_eq!(buffering, Some(GlassBuffering::Triple));
            gpui::GLASS_REUSE_LINK.set(mode != "recreate").unwrap();
            gpui::GLASS_QUEUE_LAYER.set(mode == "queued").unwrap();
            gpui::GLASS_LINK_TRACE.set(probe_frame_link).unwrap();
            true
        }
        _ => panic!("GLASS_FRAME_LAYER must be 0, 1, ordered, queued or recreate"),
    };
    match std::env::var("GLASS_FRAME_LINK").as_deref() {
        Err(std::env::VarError::NotPresent) | Ok("0") => {}
        Ok(n @ ("1" | "2")) => {
            assert!(!wheel && pacing == GlassFramePacing::Standard);
            assert_eq!(buffering, Some(GlassBuffering::Triple));
            gpui::GLASS_REUSE_LINK.set(true).unwrap();
            // The one-window delegate borrows exactly one drawable per
            // main-thread update and invalidates before window teardown.
            unsafe {
                assert!(
                    probe_frame_latency(n.parse().unwrap()),
                    "requires macOS 14+"
                );
                gpui::install_probe_link(probe_frame_driver, probe_frame_acquire);
            }
        }
        _ => panic!("GLASS_FRAME_LINK must be 0, 1 or 2"),
    }
    let shared = matches!(mode, "shared" | "travel-shared");
    let travel = matches!(mode, "travel" | "travel-shared");
    let pause = std::env::var("GLASS_FRAME_RESTART_MS").ok().map(|value| {
        let ms = value.parse::<u32>().expect("Invalid restart interval");
        assert!((100..=5000).contains(&ms) && wheel && layer_request && travel);
        assert!(
            gpui::GLASS_REUSE_LINK.get().is_none(),
            "Use ordered input for restarts"
        );
        unsafe { probe_frame_restart(ms) };
        Duration::from_millis(ms.into())
    });
    if holds {
        assert!(pause.is_none() && pacing == GlassFramePacing::Standard);
        assert!(gpui::GLASS_REUSE_LINK.get().is_none());
    }
    let stream_mode = std::env::var("GLASS_FRAME_WINDOW");
    let stream = match stream_mode.as_deref() {
        Err(std::env::VarError::NotPresent) | Ok("0") => false,
        Ok("1" | "paired") => {
            assert!(pause.is_some(), "The window observer requires a restart");
            true
        }
        _ => panic!("GLASS_FRAME_WINDOW must be 0, 1 or paired"),
    };
    let paired = stream_mode.as_deref() == Ok("paired");
    let photo = match std::env::var("GLASS_FRAME_PHOTO") {
        Err(std::env::VarError::NotPresent) => "coffee".to_owned(),
        Ok(name)
            if stream && matches!(name.as_str(), "coffee" | "brick" | "astronaut" | "chelsea") =>
        {
            name
        }
        _ => panic!("Use a built-in test photograph with a window trace"),
    };
    let opaque = mode == "opaque";
    let (display_start, pressure) = match std::env::var("GLASS_FRAME_SCHEDULE").as_deref() {
        Err(std::env::VarError::NotPresent) | Ok("0") => (false, false),
        Ok(mode @ ("1" | "display" | "observe" | "relieve")) => {
            assert!(pacing == GlassFramePacing::Standard);
            // A restart already requires the ordered wheel path. Never enable
            // animation startup or pressure experiments for wheel diagnostics.
            assert!(!wheel || (mode == "1" && pause.is_some()));
            gpui::GLASS_SCHEDULE_TRACE
                .set(probe_frame_schedule)
                .unwrap();
            let pressure = matches!(mode, "observe" | "relieve");
            if pressure {
                assert_eq!(hz, 120);
                assert!(gpui::GLASS_REUSE_LINK.get().is_none());
                assert_eq!(buffering, Some(GlassBuffering::Triple));
                assert!(!renderer && !travel && !layer_request);
                unsafe { probe_pressure_enable(mode == "relieve") };
            }
            (mode != "1", pressure)
        }
        _ => panic!("GLASS_FRAME_SCHEDULE must be 0, 1, display, observe or relieve"),
    };
    gpui::GLASS_RECEIPT_TRACE.set(probe_frame_receipt).unwrap();
    gpui::GLASS_DRAWABLE_WAIT_TRACE
        .set(probe_frame_wait)
        .unwrap();
    gpui::GLASS_BACKDROP_TRACE
        .set(probe_frame_backdrops)
        .unwrap();
    gpui::GLASS_PRESENTATION_TRACE
        .set(probe_frame_drawable)
        .unwrap();
    Application::new().run(move |cx: &mut App| {
        let (halfway, paused) = oneshot::channel();
        let (end, done) = oneshot::channel();
        let image = gpui::Image::from_bytes(
            gpui::ImageFormat::Png,
            std::fs::read(format!("reference/groups/{photo}.png")).unwrap(),
        )
        .to_image_data(cx.svg_renderer())
        .unwrap();
        // Round in drawable pixels, just as frame_study.py does. Resizing
        // even a single point can change the alignment of the mip chain.
        let height = (width * 9 / 16) as f32 / 2.;
        let width = width as f32 / 2.;
        let mut bounds = Bounds::centered(None, size(px(width), px(height)), cx);
        // AppKit rounds the top and bottom of a half-point frame independently.
        bounds.origin.x = bounds.origin.x.floor();
        bounds.origin.y = bounds.origin.y.floor();
        let handle = cx
            .open_window(
                WindowOptions {
                    window_bounds: Some(WindowBounds::Windowed(bounds)),
                    titlebar: None,
                    ..Default::default()
                },
                |_, cx| {
                    cx.new(|_| Study {
                        frame: 0,
                        holds,
                        wheel: if wheel { Wheel::Ready } else { Wheel::Off },
                        layer_request,
                        hz,
                        deadline: None,
                        pressure,
                        count,
                        shared,
                        travel,
                        opaque,
                        renderer,
                        image,
                        halfway: pause.map(|_| halfway),
                        end: Some(end),
                    })
                },
            )
            .unwrap();
        cx.activate(true);
        handle
            .update(cx, |_, w, _| {
                assert!(pacing.apply(w), "Metal redraw policy unavailable");
                assert_eq!(w.confirmed_redraws(), pacing == GlassFramePacing::Confirmed);
                if let Some(policy) = buffering {
                    assert!(policy.apply(w), "Metal buffering change was rejected");
                }
                w.resize(bounds.size);
                crate::mac::set_capture_appearance(w, false)
            })
            .unwrap();
        cx.spawn(async move |cx| {
            cx.background_executor()
                .timer(Duration::from_millis(450))
                .await;
            handle
                .update(cx, |v, w, cx| {
                    // ScreenCaptureKit can report the opening animation's
                    // scaled frame. Read both crops after the shared warm-up.
                    if paired && !unsafe { start_display_strip(crate::mac::host(w)) } {
                        eprintln!(
                            "A paired trace needs existing display capture access and a 2x display"
                        );
                        std::process::exit(2);
                    }
                    if stream {
                        unsafe { start_window_stream(crate::mac::host(w)) };
                    }
                    // A free-running timer can post step one just before a
                    // display callback posts step two, before either renders.
                    // Keep that path available for the original stress study.
                    if display_start {
                        v.schedule(w, cx);
                    } else {
                        v.advance(w, cx);
                    }
                })
                .unwrap();
            if let Some(duration) = pause
                && paused.await.is_ok()
            {
                // No polling, idle redraw request or change of drawable depth.
                // Resume the producer without catching up elapsed deadlines.
                cx.background_executor().timer(duration).await;
                handle
                    .update(cx, |v, w, cx| {
                        v.deadline = None;
                        v.advance(w, cx);
                    })
                    .unwrap();
            }
            done.await.unwrap();
            // A wheel event extends the keep-alive by one second. Observe a
            // separate full idle second after the last possible repeat.
            cx.background_executor()
                .timer(Duration::from_millis(if wheel { 2500 } else { 1500 }))
                .await;
            handle
                .update(cx, |view, w, _| {
                    if view.wheel == Wheel::Interrupted {
                        std::fs::write(&path, r#"{"interrupted":true}"#).unwrap();
                        return;
                    }
                    let path = CString::new(path.as_os_str().as_encoded_bytes()).unwrap();
                    assert!(unsafe { probe_frame_finish(crate::mac::host(w), path.as_ptr()) });
                })
                .unwrap();
            cx.update(|cx| cx.quit()).unwrap();
        })
        .detach();
    });
}

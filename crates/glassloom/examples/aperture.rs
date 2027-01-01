//! Aperture — a live lens above three scenes. See the keyboard controls in key_down.
#[path = "aperture/symbols.rs"]
mod symbols;
use glassloom::{
    GlassButton, GlassImage, GlassImageData, GlassMaterial, GlassMorph, GlassPairMotion,
    GlassPopover, GlassSegmentedPicker, GlassShape, GlassSlider, GlassSurface, GlassSwitch,
    gpui::{
        self, App, Application, Bounds, Context, CursorStyle, Div, Entity, FocusHandle, FontWeight,
        HitboxBehavior, KeyDownEvent, MouseButton, MouseDownEvent, MouseMoveEvent, MouseUpEvent,
        Pixels, Point, Render, SharedString, TouchDragEvent, TouchPhase, WeakEntity, Window,
        WindowBounds, WindowOptions, canvas, div, linear_color_stop, linear_gradient, point,
        prelude::*, px, rgb, rgba, size,
    },
};
use std::{
    env, fs,
    path::PathBuf,
    sync::mpsc,
    time::{Duration, Instant},
};
use symbols::{Symbol, icon};

const TITLES: [&str; 3] = ["Whitewater", "Blue hour", "Spectrum"];
const MATERIALS: [&str; 3] = ["Clear", "Regular", "Frosted"];
const SHAPES: [(&str, Symbol); 3] = [
    ("Circle", Symbol::Circle),
    ("Tile", Symbol::Tile),
    ("Capsule", Symbol::Capsule),
];
const LIFT: f32 = 8.;
const DOCK_Y: f32 = 30.;

// Optional film backdrop. Keep the original Whitewater art for normal launches.
// A bounded decoder can work ahead without keeping the whole film in RAM or
// blocking a pointer event on disk I/O. Each replaced GlassImage releases its tile.
struct Surf {
    frames: mpsc::Receiver<GlassImageData>,
    fps: f64,
    started: Instant,
    presented: u64,
    demo_material: Option<usize>,
    wake: Option<(Instant, gpui::Task<()>)>,
}

impl Surf {
    fn open() -> Option<Self> {
        let folder = PathBuf::from(env::var_os("GLASSLOOM_SURF")?);
        let fps = env::var("GLASSLOOM_SURF_FPS")
            .ok()
            .and_then(|value| value.parse::<f64>().ok())
            .filter(|fps| (1.0..=120.0).contains(fps))
            .unwrap_or(30.0);
        let (send, frames) = mpsc::sync_channel(3);
        std::thread::spawn(move || {
            let mut index = 1;
            loop {
                let path = folder.join(format!("{index:06}.jpg"));
                let encoded = match fs::read(&path) {
                    Err(e) if e.kind() == std::io::ErrorKind::NotFound && index > 2 => {
                        index = 1;
                        continue;
                    }
                    result => result,
                };
                match encoded.and_then(|bytes| GlassImageData::from_encoded(&bytes, 1.)) {
                    Ok(frame) => {
                        if send.send(frame).is_err() {
                            break;
                        }
                    }
                    Err(e) => {
                        eprintln!("Could not load {} — {e}", path.display());
                        break;
                    }
                }
                index += 1;
            }
        });
        Some(Self {
            frames,
            fps,
            started: Instant::now(),
            presented: 0,
            demo_material: (env::var("GLASSLOOM_SURF_MATERIALS").as_deref() == Ok("1"))
                .then_some(0),
            wake: None,
        })
    }

    // Change the same committed value as the Material picker. The ordinary
    // selection and strength springs still drive every intermediate frame.
    fn compare_materials(&mut self, settings: &mut Settings, seconds: u64) -> Option<Instant> {
        let previous = self.demo_material?;
        if settings.material != previous {
            self.demo_material = None; // A manual selection takes precedence.
            return None;
        }
        // Keep transitions on their original boundaries even for a slow or
        // fractional-rate source whose next image falls after the transition.
        let (material, next) = match seconds {
            0..=2 => (0, 3),
            3..=4 => (1, 5),
            5..=6 => (2, 7),
            7..=8 => (0, 9),
            9..=10 => (1, 11),
            11..=12 => (2, 13),
            _ => {
                settings.material = 0;
                self.demo_material = None;
                return None;
            }
        };
        settings.material = material;
        self.demo_material = Some(material);
        Some(self.started + Duration::from_secs(next))
    }

    fn advance(
        &mut self,
        now: Instant,
        settings: &mut Settings,
        upload: impl FnOnce(GlassImageData),
    ) -> Option<Instant> {
        let elapsed = now.duration_since(self.started);
        let material = self.compare_materials(settings, elapsed.as_secs());
        let due = (elapsed.as_nanos() as f64 * self.fps / 1e9) as u64 + 1;
        let mut latest = None;
        for _ in 0..due.saturating_sub(self.presented).min(3) {
            match self.frames.try_recv() {
                Ok(frame) => latest = Some(frame),
                Err(mpsc::TryRecvError::Empty) => break,
                Err(mpsc::TryRecvError::Disconnected) => return None,
            }
        }
        if let Some(frame) = latest {
            upload(frame);
            self.presented = due;
        }
        // Anchor deadlines to the source clock. A late draw skips expired
        // slots. While waiting for the decoder, avoid polling every refresh.
        let next = if self.presented < due {
            // Other animations can redraw while the decoder is empty.
            // Keep the outstanding retry instead of sliding it forward.
            let retry = now + Duration::from_millis(16);
            match &self.wake {
                Some((pending, _)) if *pending > now => retry.min(*pending),
                _ => retry,
            }
        } else {
            self.started + Duration::from_nanos((due as f64 * 1e9 / self.fps).ceil() as u64)
        };
        Some(material.map_or(next, |at| at.min(next)))
    }

    fn schedule(&mut self, at: Instant, w: &Window, cx: &App) {
        if self
            .wake
            .as_ref()
            .is_some_and(|(pending, _)| *pending == at && *pending > Instant::now())
        {
            return;
        }
        let view = w.current_view();
        let task = w.spawn(cx, async move |cx| {
            while let Some(delay) = at.checked_duration_since(Instant::now()) {
                cx.background_executor()
                    .timer(delay.max(Duration::from_millis(1)))
                    .await;
            }
            let _ = cx.update(|_, cx| cx.notify(view));
        });
        self.wake = Some((at, task));
    }
}

struct Photo {
    image: GlassImage,
    thumbnail: GlassImage,
}
impl Photo {
    fn new(jpeg: &[u8], cx: &mut App) -> Self {
        let image = image::load_from_memory(jpeg).expect("embedded artwork");
        // Only the small previews need a rounded crop. Decode both sizes just once.
        let mut preview = image
            .resize_to_fill(96, 96, image::imageops::FilterType::Triangle)
            .into_rgba8();
        for (x, y, pixel) in preview.enumerate_pixels_mut() {
            let radius = (x as f32 - 47.5).hypot(y as f32 - 47.5);
            pixel[3] = ((48. - radius).clamp(0., 1.) * 255.) as u8;
        }
        let mut into_image = |data: image::RgbaImage| {
            GlassImage::from_rgba8(data.width(), data.height(), 1., data.into_raw(), cx)
                .expect("RGBA artwork")
        };
        Self {
            image: into_image(image.into_rgba8()),
            thumbnail: into_image(preview),
        }
    }
}

struct Lens {
    frame: Bounds<Pixels>,
    radius: Pixels,
}

struct Settings {
    photo: usize,
    material: usize,
    shape: usize,
    diameter: f64,
    refraction: bool,
    grid: bool,
    marks: bool,
    position: Point<f32>,
}
impl Default for Settings {
    fn default() -> Self {
        Self {
            photo: 0,
            material: 0,
            shape: 0,
            diameter: 270.,
            refraction: true,
            grid: false,
            marks: true,
            position: point(0.54, 0.42),
        }
    }
}

impl Lens {
    fn dimensions(s: &Settings) -> [f32; 3] {
        let d = s.diameter as f32;
        match s.shape {
            0 => [d, d, d * 0.5],
            1 => [d, d, d * 0.25],
            _ => [d * 1.42, d * 0.64, d * 0.32],
        }
    }

    fn clamp(
        center: Point<Pixels>,
        viewport: gpui::Size<Pixels>,
        dimensions: [f32; 3],
    ) -> Point<Pixels> {
        let axis = |p: Pixels, length: Pixels, face: f32| {
            let inset = px(face / 2. + LIFT).min(length / 2.);
            p.clamp(inset, length - inset)
        };
        point(
            axis(center.x, viewport.width, dimensions[0]),
            axis(center.y, viewport.height, dimensions[1]),
        )
    }

    fn layout(viewport: gpui::Size<Pixels>, position: Point<f32>, dimensions: [f32; 3]) -> Self {
        let [width, height, radius] = dimensions.map(px);
        let center = Self::clamp(
            point(viewport.width * position.x, viewport.height * position.y),
            viewport,
            dimensions,
        );
        Self {
            frame: Bounds::new(center - point(width / 2., height / 2.), size(width, height)),
            radius,
        }
    }
}

struct Grip {
    dimensions: [f32; 3],
    before: Point<f32>,
    offset: Point<Pixels>,
    touch: Option<Point<Pixels>>,
}

struct Aperture {
    photos: [Photo; 3],
    surf: Option<Surf>,
    settings: Settings,
    focus: FocusHandle,
    opener: FocusHandle,
    done: FocusHandle,
    panel: GlassPopover,
    grab: Option<Grip>,
    playback: Option<(Instant, Point<f32>)>,
    lift: GlassPairMotion,
    morph: GlassMorph,
    strength: GlassPairMotion,
    heading_family: Option<SharedString>,
}

fn bind<T: 'static>(
    view: WeakEntity<Aperture>,
    set: impl Fn(&mut Settings, T) + 'static,
) -> impl Fn(T, &mut Window, &mut App) + 'static {
    move |value, _, cx| {
        let _ = view.update(cx, |v, cx| {
            set(&mut v.settings, value);
            cx.notify()
        });
    }
}

fn plate(diameter: f32, w: &Window) -> (Div, gpui::Rgba) {
    let (surface, ink) = GlassSurface::at_strength(0.42, px(diameter * 0.5))
        .content_backing(0.35)
        .with_adaptive_foreground(w);
    (
        div()
            .relative()
            .flex_none()
            .h(px(diameter))
            .flex()
            .items_center()
            .justify_center()
            .occlude()
            .text_color(ink)
            .text_size(px(15.))
            .font_weight(FontWeight::MEDIUM)
            .child(surface),
        ink,
    )
}

impl Aperture {
    fn toggle_playback(&mut self) {
        if self.playback.take().is_none() {
            self.grab = None;
            self.playback = Some((Instant::now(), self.settings.position));
        }
    }

    fn reset(&mut self) {
        self.grab = None;
        self.playback = None;
        self.settings = Settings::default();
    }

    fn drag(&mut self, cursor: Point<Pixels>, w: &Window) -> bool {
        let Some(grip) = &self.grab else { return false };
        if !self.focus.is_focused(w) {
            self.grab = None;
            return true;
        }
        let viewport = w.viewport_size();
        let p = Lens::clamp(cursor - grip.offset, viewport, grip.dimensions);
        self.settings.position = point(
            p.x / viewport.width.max(px(1.)),
            p.y / viewport.height.max(px(1.)),
        );
        true
    }

    fn pickup(
        &mut self,
        dimensions: [f32; 3],
        touch: Option<Point<Pixels>>,
        offset: Point<Pixels>,
        w: &mut Window,
        cx: &mut Context<Self>,
    ) {
        let [x, y, r] = dimensions.map(f64::from);
        self.morph.sample(x, y, r, Instant::now(), true);
        self.playback = None;
        self.grab = Some(Grip {
            dimensions,
            before: self.settings.position,
            offset,
            touch,
        });
        #[cfg(gpui_accesskit)]
        w.focus(&self.focus, cx);
        #[cfg(not(gpui_accesskit))]
        w.focus(&self.focus);
        self.drag(touch.unwrap_or_else(|| w.mouse_position()), w);
        w.prevent_default();
        cx.stop_propagation();
        cx.notify();
    }

    fn key_down(&mut self, e: &KeyDownEvent, w: &mut Window, cx: &mut Context<Self>) {
        if e.keystroke.key == "tab" {
            GlassButton::handle_tab(e, w, cx);
            return;
        }
        let m = e.keystroke.modifiers;
        let arrow = matches!(e.keystroke.key.as_str(), "left" | "right" | "up" | "down");
        if m.control || m.alt || m.platform || (!arrow && (m.shift || e.is_held)) {
            return;
        }
        let s = &mut self.settings;
        match e.keystroke.key.as_str() {
            "escape" if self.grab.is_some() => s.position = self.grab.take().unwrap().before,
            "escape" if self.panel.is_presented() => self.panel.dismiss(w, cx),
            "a" if self.panel.is_presented() => self.panel.dismiss(w, cx),
            "a" => self.panel.present(&self.opener, &self.done, w, cx),
            "escape" => self.playback = None,
            "1" => s.photo = 0,
            "2" => s.photo = 1,
            "3" => s.photo = 2,
            "m" => s.material = (s.material + 1) % 3,
            "s" => s.shape = (s.shape + 1) % 3,
            "g" => s.grid = !s.grid,
            "r" => self.reset(),
            "space" if self.focus.is_focused(w) => self.toggle_playback(),
            "p" => self.toggle_playback(),
            key @ ("left" | "right" | "up" | "down")
                if self.focus.is_focused(w) && self.grab.is_none() =>
            {
                self.playback = None;
                let viewport = w.viewport_size();
                let mut p = Lens::layout(viewport, s.position, Lens::dimensions(s))
                    .frame
                    .center();
                let step = px(if m.shift { 40. } else { 8. });
                match key {
                    "left" => p.x -= step,
                    "right" => p.x += step,
                    "up" => p.y -= step,
                    _ => p.y += step,
                }
                p = Lens::clamp(p, viewport, Lens::dimensions(s));
                s.position = point(p.x / viewport.width, p.y / viewport.height);
            }
            _ => return,
        }
        w.prevent_default();
        cx.stop_propagation();
        cx.notify();
    }
    fn track(
        &self,
        dimensions: [f32; 3],
        bounds: Bounds<Pixels>,
        lift: Pixels,
        cx: &Context<Self>,
    ) -> impl IntoElement + use<> {
        // A whole drag (or a second pickup) can arrive before another paint.
        // Capture only the live grab's moves and up. A new down must still
        // reach the topmost painted target even while the closed hand shows.
        let view = cx.weak_entity();
        canvas(
            |b, w, _| w.insert_hitbox(b, HitboxBehavior::Normal),
            move |_, hit, w, _| {
                let touch = view.clone();
                w.on_mouse_event(move |event: &TouchDragEvent, phase, w, cx| {
                    if !phase.capture() {
                        return;
                    }
                    let at = event.start_position;
                    let _ = touch.update(cx, |v, cx| {
                        if matches!(event.phase, TouchPhase::Started) {
                            if !w.is_window_active()
                                || v.grab.is_some()
                                || event.position != at
                                || !hit.is_hovered_at(at, w)
                            {
                                return;
                            }
                            let radius = px(dimensions[2]) + lift;
                            let offset = if GlassShape::RoundedRectangle(radius)
                                .contains(bounds.dilate(lift), at)
                            {
                                at - bounds.center()
                            } else {
                                Point::default()
                            };
                            v.pickup(dimensions, Some(at), offset, w, cx);
                        } else if let Some(grip) = &v.grab
                            && grip.touch == Some(at)
                        {
                            match event.phase {
                                TouchPhase::Cancelled => {
                                    v.settings.position = grip.before;
                                    v.grab = None;
                                }
                                TouchPhase::Ended => {
                                    v.drag(event.position, w);
                                    v.grab = None;
                                }
                                TouchPhase::Moved => {
                                    v.drag(event.position, w);
                                }
                                TouchPhase::Started => unreachable!(),
                            }
                            w.prevent_default();
                            cx.stop_propagation();
                            cx.notify();
                        }
                    });
                });
                let down = view.clone();
                w.on_mouse_event(move |e: &MouseDownEvent, phase, _, cx| {
                    if phase.capture() && e.button == MouseButton::Left {
                        let _ = down.update(cx, |v, cx| {
                            if v.grab.as_ref().is_some_and(|g| g.touch.is_none()) {
                                v.grab = None;
                                cx.notify();
                            }
                        });
                    }
                });
                let motion = view.clone();
                w.on_mouse_event(move |e: &MouseMoveEvent, phase, w, cx| {
                    if !phase.capture() {
                        return;
                    }
                    let Some(view) = motion
                        .upgrade()
                        .filter(|v| v.read(cx).grab.as_ref().is_some_and(|g| g.touch.is_none()))
                    else {
                        return;
                    };
                    view.update(cx, |v, cx| {
                        if e.pressed_button != Some(MouseButton::Left) {
                            v.grab = None;
                            cx.notify();
                        } else if v.drag(e.position, w) {
                            cx.notify();
                        }
                        cx.stop_propagation();
                    });
                });
                w.on_mouse_event(move |e: &MouseUpEvent, phase, w, cx| {
                    if phase.capture() && e.button == MouseButton::Left {
                        let _ = view.update(cx, |v, cx| {
                            if v.grab.as_ref().is_some_and(|g| g.touch.is_none()) {
                                v.drag(e.position, w);
                                v.grab = None;
                                cx.stop_propagation();
                                cx.notify();
                            }
                        });
                    }
                });
            },
        )
        .absolute()
        .inset_0()
        .size_full()
    }

    fn controls(&self, w: &Window, cx: &mut Context<Self>) -> Div {
        let view = cx.weak_entity();
        let (plate, ink) = plate(48., w);
        let reset = GlassButton::new("reset", "Reset view", move |_, cx| {
            let _ = view.update(cx, |v, cx| {
                v.reset();
                cx.notify()
            });
        })
        .on_shared_circle(px(44.))
        .content(icon(Symbol::Reset, 22., ink));
        let panel = self.panel.clone();
        let opener = self.opener.clone();
        let done = self.done.clone();
        let adjust = GlassButton::new("adjust", "Lens adjustments", move |w, cx| {
            panel.present(&opener, &done, w, cx)
        })
        .track_focus(&self.opener)
        .on_shared_circle(px(44.))
        .content(icon(Symbol::Adjust, 22., ink));
        plate
            .absolute()
            .right(px(24.))
            .top(px(24.))
            .px(px(4.))
            .gap(px(3.))
            .child(reset)
            .child(self.panel.anchor(adjust).size(px(44.)))
    }

    fn adjustments(&self, cx: &Context<Self>) -> Div {
        let s = &self.settings;
        let slider = GlassSlider::new(
            "diameter",
            "Lens size",
            140.0..=380.0,
            s.diameter,
            bind(cx.weak_entity(), |s, v| s.diameter = v),
        )
        .step(5.)
        .smooth_tracking(true)
        .touch_pickup(true);
        let marks = GlassSwitch::new(
            "marks",
            "Crosshair",
            s.marks,
            bind(cx.weak_entity(), |s, v| s.marks = v),
        );
        let grid = GlassSwitch::new(
            "grid",
            "Show grid",
            s.grid,
            bind(cx.weak_entity(), |s, v| s.grid = v),
        );
        let refraction = GlassSwitch::new(
            "refraction",
            "Refraction",
            s.refraction,
            bind(cx.weak_entity(), |s, v| s.refraction = v),
        );
        let panel = self.panel.clone();
        let row = || div().w_full().flex().items_center().justify_between();
        div()
            .size_full()
            .flex()
            .flex_col()
            .justify_between()
            .p(px(18.))
            .text_size(px(15.))
            .child(
                row()
                    .child(
                        div()
                            .font_weight(FontWeight::SEMIBOLD)
                            .text_size(px(18.))
                            .child("Lens settings"),
                    )
                    .child(
                        GlassButton::new("done", "Done", move |w, cx| panel.dismiss(w, cx))
                            .track_focus(&self.done),
                    ),
            )
            .child(
                div()
                    .w_full()
                    .child(
                        row()
                            .child("Lens size")
                            .child(format!("{:.0} pt", s.diameter)),
                    )
                    .child(slider),
            )
            .child(row().child("Refraction").child(refraction))
            .child(row().child("Show grid").child(grid))
            .child(row().child("Crosshair").child(marks))
            .child(div().h(px(1.)).w_full().bg(rgba(0x85858b55)))
            .child(div().text_size(px(13.)).line_height(px(18.)).child("Drag or use arrows to move the lens. Shift moves farther. Press M for material, S for shape or 1–3 to change scenes."))
    }

    fn film(&self, w: &Window, cx: &Context<Self>) -> Div {
        let (bar, ink) = plate(60., w);
        let view = cx.weak_entity();
        let (symbol, name) = if self.playback.is_some() {
            (Symbol::Pause, "Pause motion")
        } else {
            (Symbol::Play, "Play motion")
        };
        let play = GlassButton::new("motion", name, move |_, cx| {
            let _ = view.update(cx, |v, cx| {
                v.toggle_playback();
                cx.notify()
            });
        })
        .on_shared_circle(px(44.))
        .content(icon(symbol, 23., ink));
        let selected = self.settings.photo;
        let previews = self.photos.each_ref().map(|p| p.thumbnail.clone());
        let scenes = GlassSegmentedPicker::new(
            "scene",
            "Scene",
            TITLES,
            selected,
            bind(cx.weak_entity(), |s, value| s.photo = value),
        )
        .on_shared_surface(size(px(48.), px(48.)), ink, move |index, _| {
            div()
                .size(px(44.))
                .rounded_full()
                .p(px(4.))
                .when(index == selected, |el| el.bg(rgb(0xffffff)))
                .child(previews[index].clone().scaled_to_fit())
        });
        bar.pl(px(8.))
            .pr(px(6.))
            .gap(px(4.))
            .child(play)
            .child(div().h(px(26.)).w(px(1.)).mr(px(3.)).bg(ink).opacity(0.22))
            .child(scenes)
    }

    fn materials(&self, w: &Window, cx: &Context<Self>) -> Div {
        let (bar, ink) = plate(60., w);
        let selected = self.settings.material;
        let picker = GlassSegmentedPicker::new(
            "material",
            "Material",
            MATERIALS,
            selected,
            bind(cx.weak_entity(), |s, value| s.material = value),
        )
        .on_shared_surface(size(px(85.), px(48.)), ink, move |index, color| {
            div()
                .text_color(color)
                .text_size(px(15.))
                .font_weight(if index == selected {
                    FontWeight::SEMIBOLD
                } else {
                    FontWeight::MEDIUM
                })
                .child(MATERIALS[index])
        });
        bar.px(px(6.)).child(picker)
    }

    fn shapes(&self, w: &Window, cx: &Context<Self>) -> Div {
        let (bar, ink) = plate(60., w);
        let picker = GlassSegmentedPicker::new(
            "shape",
            "Lens shape",
            SHAPES.map(|(label, _)| label),
            self.settings.shape,
            bind(cx.weak_entity(), |s, value| s.shape = value),
        )
        .on_shared_surface(size(px(48.), px(48.)), ink, |index, color| {
            icon(SHAPES[index].1, 22., color)
        });
        bar.px(px(6.)).child(picker)
    }

    fn lens(&mut self, w: &Window, cx: &Context<Self>) -> impl IntoElement {
        let s = &self.settings;
        let dimensions = if let Some(grab) = &self.grab {
            grab.dimensions
        } else {
            let [width, height, radius] = Lens::dimensions(s).map(f64::from);
            let frame = self
                .morph
                .frame(width, height, radius, w, cx)
                .expect("bounded lens dimensions");
            [frame.width as f32, frame.height as f32, frame.radius as f32]
        };
        let Lens {
            frame: bounds,
            radius,
        } = Lens::layout(w.viewport_size(), s.position, dimensions);
        self.lift
            .set_target(px(if self.grab.is_some() { LIFT } else { 0. }));
        let lift = self.lift.gap(w, cx);
        let face = bounds.dilate(lift);
        let material = [
            GlassMaterial::Clear,
            GlassMaterial::Regular,
            GlassMaterial::Frosted,
        ][s.material];
        self.strength.set_target(px(material.strength() * 100.));
        let surface =
            GlassSurface::at_strength(f32::from(self.strength.gap(w, cx)) / 100., radius + lift)
                .refraction(s.refraction);
        let marker = |x: Pixels, y: Pixels, dx: f32, dy: f32| {
            div()
                .absolute()
                .left(x - px(dx / 2.))
                .top(y - px(dy / 2.))
                .w(px(dx))
                .h(px(dy))
                .rounded_full()
                .bg(rgba(0xffffffdc))
                .shadow_sm()
        };
        let center = point(face.size.width / 2., face.size.height / 2.);
        let lens = div()
            .absolute()
            .left(face.origin.x)
            .top(face.origin.y)
            .w(face.size.width)
            .h(face.size.height)
            .id("lens")
            .cursor(CursorStyle::OpenHand)
            .on_mouse_down(
                MouseButton::Left,
                cx.listener(move |v, e: &MouseDownEvent, w, cx| {
                    if GlassShape::RoundedRectangle(radius + lift).contains(face, e.position) {
                        v.pickup(dimensions, None, e.position - bounds.center(), w, cx);
                    }
                }),
            )
            .child(surface)
            .when(s.marks, |el| {
                el.child(marker(center.x, center.y, 14., 1.5))
                    .child(marker(center.x, center.y, 1.5, 14.))
                    .child(marker(center.x, px(16.), 2., 10.))
                    .child(marker(center.x, face.size.height - px(16.), 2., 10.))
                    .child(marker(px(16.), center.y, 10., 2.))
                    .child(marker(face.size.width - px(16.), center.y, 10., 2.))
            });
        div()
            .absolute()
            .inset_0()
            .id("photo")
            .cursor(CursorStyle::Crosshair)
            .on_mouse_down(
                MouseButton::Left,
                cx.listener(move |v, _: &MouseDownEvent, w, cx| {
                    v.pickup(dimensions, None, point(px(0.), px(0.)), w, cx);
                }),
            )
            .child(self.track(dimensions, bounds, lift, cx))
            .child(lens)
    }
}

impl Render for Aperture {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        if let Some(surf) = &mut self.surf {
            if self.settings.photo != 0 {
                surf.wake = None;
            } else if let Some(next) = surf.advance(Instant::now(), &mut self.settings, |frame| {
                self.photos[0].image = frame.into_image(cx);
            }) {
                if self.playback.is_some() {
                    // The moving lens already schedules a full-rate frame below.
                    surf.wake = None;
                } else {
                    surf.schedule(next, w, cx);
                }
            } else {
                self.surf = None;
            }
        }
        if let Some((start, from)) = self.playback {
            let t = start.elapsed().as_secs_f32();
            let mix = t.min(1.);
            let mix = mix * mix * (3. - 2. * mix);
            self.settings.position = point(
                from.x + (0.5 + 0.3 * (0.58 * t).sin() - from.x) * mix,
                from.y + (0.43 + 0.16 * (0.95 * t).sin() - from.y) * mix,
            );
            w.request_animation_frame();
        }
        let width = f32::from(w.viewport_size().width);
        let height = f32::from(w.viewport_size().height);
        let (brand, ink) = plate(48., w);
        let scene = self.settings.photo;
        let toolbar = div()
            .absolute()
            .bottom(px(DOCK_Y))
            .w_full()
            .flex()
            .justify_center()
            .items_center()
            .gap(px(12.))
            .child(self.film(w, cx))
            .child(self.materials(w, cx))
            .child(self.shapes(w, cx));
        div()
            .relative()
            .size_full()
            .overflow_hidden()
            .bg(rgb(0x10202b))
            .track_focus(&self.focus)
            .on_key_down(cx.listener(Self::key_down))
            .child(
                div()
                    .absolute()
                    .inset_0()
                    .child(self.photos[scene].image.clone().scaled_to_fill().clipped()),
            )
            .child(
                div()
                    .absolute()
                    .bottom_0()
                    .w_full()
                    .h(px(height * 0.5))
                    .bg(linear_gradient(
                        180.,
                        linear_color_stop(rgba(0x01051100), 0.),
                        linear_color_stop(rgba(0x010511c9), 1.),
                    )),
            )
            .when(self.settings.grid, |root| {
                root.children((1..(width / 44.).ceil() as usize).map(|i| {
                    div()
                        .absolute()
                        .left(px(i as f32 * 44.))
                        .top_0()
                        .h_full()
                        .w(px(1.))
                        .bg(rgba(0xffffff77))
                }))
                .children((1..(height / 44.).ceil() as usize).map(|i| {
                    div()
                        .absolute()
                        .top(px(i as f32 * 44.))
                        .left_0()
                        .w_full()
                        .h(px(1.))
                        .bg(rgba(0xffffff77))
                }))
            })
            .child(
                div()
                    .absolute()
                    .left(px(width * 0.044))
                    .bottom(px(128.))
                    .when_some(self.heading_family.clone(), |el, font| el.font_family(font))
                    .text_color(rgb(0xffffff))
                    .child(
                        div()
                            .flex()
                            .items_center()
                            .gap(px(10.))
                            .font_weight(FontWeight::MEDIUM)
                            .text_size(px(14.))
                            .child(format!("{:02}", scene + 1))
                            .child(div().w(px(38.)).h(px(1.)).bg(rgba(0xffffffab)))
                            .child("03"),
                    )
                    .child(
                        div()
                            .font_weight(FontWeight::SEMIBOLD)
                            .text_size(px((width * 0.058).clamp(44., 82.)))
                            .line_height(px((width * 0.067).clamp(50., 94.)))
                            .child(TITLES[scene]),
                    ),
            )
            .child(self.lens(w, cx))
            .child(
                brand
                    .absolute()
                    .left(px(24.))
                    .top(px(24.))
                    .px(px(18.))
                    .gap(px(9.))
                    .child(icon(Symbol::Iris, 24., ink))
                    .child(
                        div()
                            .font_weight(FontWeight::SEMIBOLD)
                            .text_size(px(17.))
                            .child("Aperture"),
                    ),
            )
            .child(self.controls(w, cx))
            .child(toolbar)
            .when(self.grab.is_some(), |root| {
                root.child(div().absolute().inset_0().cursor(CursorStyle::ClosedHand))
            })
            .child(self.panel.overlay("adjustments", || self.adjustments(cx)))
    }
}

fn open(w: &mut Window, cx: &mut App) -> Entity<Aperture> {
    w.set_window_title("Aperture — Glassloom 0.3");
    let photos = [
        include_bytes!("fieldwork/coast.jpg").as_slice(),
        include_bytes!("fieldwork/river.jpg").as_slice(),
        include_bytes!("aperture/prism.jpg").as_slice(),
    ]
    .map(|jpeg| Photo::new(jpeg, cx));
    let focus = cx.focus_handle().tab_stop(false);
    // The canvas owns movement keys even when macOS skips buttons in Tab order.
    #[cfg(all(target_os = "macos", gpui_accesskit))]
    w.focus(&focus, cx);
    #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
    w.focus(&focus);
    #[cfg(not(target_os = "macos"))]
    GlassButton::focus_for_navigation(&focus, w, cx);
    cx.new(|cx| {
        cx.observe_window_bounds(w, |v: &mut Aperture, w, cx| {
            if v.drag(w.mouse_position(), w) {
                cx.notify()
            }
        })
        .detach();
        cx.observe_window_activation(w, |v: &mut Aperture, w, cx| {
            if !w.is_window_active() {
                v.grab = None;
                v.playback = None;
                cx.notify();
            }
        })
        .detach();
        #[cfg(gpui_accesskit)]
        let heading_family = {
            let fonts = w.text_system();
            let id = fonts.resolve_font(&Default::default());
            fonts.get_font_for_id(id).map(|font| font.family)
        };
        #[cfg(not(gpui_accesskit))]
        let heading_family = None;
        let surf = Surf::open();
        let mut settings = Settings {
            marks: surf.is_none(),
            ..Settings::default()
        };
        let playback = surf.as_ref().and_then(|s| {
            if s.demo_material.is_some() {
                settings.position = point(0.51, 0.45);
                None
            } else {
                Some((s.started, settings.position))
            }
        });
        Aperture {
            photos,
            surf,
            focus,
            heading_family,
            settings,
            panel: GlassPopover::new(size(px(310.), px(350.)))
                .label("Lens adjustments")
                .strength(0.72)
                .content_backing(0.64),
            opener: cx.focus_handle(),
            done: cx.focus_handle(),
            grab: None,
            playback,
            lift: GlassPairMotion::new(px(0.)),
            morph: GlassMorph::default(),
            strength: GlassPairMotion::new(px(0.)),
        }
    })
}

fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx: &mut App| {
        let dimensions = env::var("GLASSLOOM_SURF_SIZE")
            .ok()
            .filter(|_| env::var_os("GLASSLOOM_SURF").is_some())
            .and_then(|value| {
                let (width, height) = value.split_once('x')?;
                Some((width.parse::<u16>().ok()?, height.parse::<u16>().ok()?))
            })
            .filter(|&(width, height)| width >= 724 && height >= 480)
            .unwrap_or((1120, 740));
        let bounds = Bounds::centered(
            None,
            size(px(dimensions.0 as f32), px(dimensions.1 as f32)),
            cx,
        );
        let options = WindowOptions {
            app_id: Some("com.cloakyard.glassloom.aperture".into()),
            window_bounds: Some(WindowBounds::Windowed(bounds)),
            window_min_size: Some(size(px(724.), px(480.))),
            ..Default::default()
        };
        #[cfg(gpui_accesskit)]
        cx.open_window(options, open).detach_and_log_err(cx);
        #[cfg(not(gpui_accesskit))]
        cx.open_window(options, open).expect("open Aperture");
        cx.activate(true);
    });
}

#[cfg(test)]
mod surf_tests {
    use super::*;

    fn player(fps: f64) -> (Surf, mpsc::SyncSender<GlassImageData>) {
        let (send, frames) = mpsc::sync_channel(3);
        (
            Surf {
                frames,
                fps,
                started: Instant::now(),
                presented: 0,
                demo_material: None,
                wake: None,
            },
            send,
        )
    }

    fn frame() -> GlassImageData {
        GlassImageData::from_rgba8(1, 1, 1., vec![255; 4]).unwrap()
    }

    #[test]
    fn stationary_lens_samples_the_due_image_without_redundant_draws() {
        for (fps, hz) in [
            (30., 120u64),
            (30., 60),
            (24., 120),
            (29.97, 120),
            (120., 60),
        ] {
            let (mut surf, send) = player(fps);
            let mut settings = Settings::default();
            let mut next = surf.started;
            let (mut draws, mut uploads) = (0, 0);
            for tick in 0..10 * hz {
                // First possible display opportunity at or after each tick.
                let elapsed = Duration::from_nanos((tick * 1_000_000_000).div_ceil(hz));
                let now = surf.started + elapsed;
                // Independent integer clock for these rates. In floating
                // seconds 4.1 × 30 falls just short of frame boundary 123.
                let expected = tick * (fps * 1000.).round() as u64 / (1000 * hz) + 1;
                if now >= next {
                    while send.try_send(frame()).is_ok() {}
                    next = surf.advance(now, &mut settings, |_| uploads += 1).unwrap();
                    assert!(next > now);
                    draws += 1;
                }
                assert_eq!(surf.presented, expected, "{fps} fps at {hz} Hz tick {tick}");
            }
            assert_eq!(draws, uploads);
            assert_eq!(draws, (fps * 10.).ceil().min((10 * hz) as f64) as usize);
            println!(
                "{fps} fps / {hz} Hz · {} display ticks · {draws} draws",
                10 * hz
            );
        }
    }

    #[test]
    fn decoder_retries_then_resumes_on_the_original_clock() {
        let (mut surf, send) = player(30.);
        let mut settings = Settings::default();
        let start = surf.started;
        let retry = surf
            .advance(start, &mut settings, |_| unreachable!())
            .unwrap();
        assert_eq!(retry - start, Duration::from_millis(16));
        assert_eq!(surf.presented, 0);
        surf.wake = Some((retry, gpui::Task::ready(())));
        let tick = start + Duration::from_millis(8);
        assert_eq!(
            surf.advance(tick, &mut settings, |_| unreachable!()),
            Some(retry)
        );
        let second = surf
            .advance(retry, &mut settings, |_| unreachable!())
            .unwrap();
        assert_eq!(second - retry, Duration::from_millis(16));
        surf.wake = Some((second, gpui::Task::ready(())));
        send.try_send(frame()).unwrap();
        let mut uploads = 0;
        let next = surf
            .advance(retry, &mut settings, |_| uploads += 1)
            .unwrap();
        assert_eq!(next - start, Duration::from_nanos(33_333_334));
        // Pointer work can render before the next movie slot.
        let early = retry + Duration::from_millis(3);
        assert_eq!(
            surf.advance(early, &mut settings, |_| unreachable!()),
            Some(next)
        );
        for _ in 0..3 {
            send.try_send(frame()).unwrap();
        }
        let late = start + Duration::from_secs(10);
        assert_eq!(
            surf.advance(late, &mut settings, |_| uploads += 1),
            Some(next + Duration::from_secs(10))
        );
        assert!(matches!(
            surf.frames.try_recv(),
            Err(mpsc::TryRecvError::Empty)
        ));
        assert_eq!(uploads, 2);
        drop(send);
        assert!(
            surf.advance(
                late + Duration::from_secs(1),
                &mut settings,
                |_| unreachable!()
            )
            .is_none()
        );
    }

    #[test]
    fn fractional_movie_does_not_delay_materials_or_override_manual_changes() {
        let (mut surf, send) = player(1.5);
        let mut settings = Settings::default();
        surf.demo_material = Some(0);
        let before = surf.started + Duration::from_millis(2900);
        send.try_send(frame()).unwrap();
        let transition = surf.advance(before, &mut settings, |_| {}).unwrap();
        assert_eq!(transition - surf.started, Duration::from_secs(3));
        let next = surf
            .advance(transition, &mut settings, |_| unreachable!())
            .unwrap();
        assert_eq!(settings.material, 1);
        assert_eq!(next - surf.started, Duration::from_nanos(3_333_333_334));
        settings.material = 2;
        surf.advance(transition, &mut settings, |_| unreachable!())
            .unwrap();
        assert_eq!(surf.demo_material, None);
        assert_eq!(settings.material, 2);
    }
}

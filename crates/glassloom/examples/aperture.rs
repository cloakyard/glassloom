//! Aperture — a live lens above three scenes. See the keyboard controls in key_down.
#[path = "aperture/symbols.rs"]
mod symbols;
use glassloom::{
    GlassButton, GlassImage, GlassMaterial, GlassMorph, GlassPairMotion, GlassPopover, GlassShape,
    GlassSlider, GlassSurface, GlassSwitch,
    gpui::{
        self, App, Application, Bounds, Context, CursorStyle, Div, Entity, FocusHandle, FontWeight,
        HitboxBehavior, KeyDownEvent, MouseButton, MouseDownEvent, MouseMoveEvent, MouseUpEvent,
        Pixels, Point, Render, SharedString, TouchDragEvent, TouchPhase, WeakEntity, Window,
        WindowBounds, WindowOptions, canvas, div, linear_color_stop, linear_gradient, point,
        prelude::*, px, rgb, rgba, size,
    },
};
use std::time::Instant;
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
    material_selection: GlassPairMotion,
    shape_selection: GlassPairMotion,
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
        bar.px(px(8.))
            .gap(px(4.))
            .child(play)
            .child(div().h(px(26.)).w(px(1.)).mr(px(5.)).bg(ink).opacity(0.22))
            .children(self.photos.iter().enumerate().map(|(i, photo)| {
                let set = bind(cx.weak_entity(), |s, value| s.photo = value);
                GlassButton::new(("scene", i), TITLES[i], move |w, cx| set(i, w, cx))
                    .on_shared_circle(px(44.))
                    .content(
                        div()
                            .size(px(44.))
                            .rounded_full()
                            .p(px(4.))
                            .when(i == self.settings.photo, |el| {
                                el.bg(rgb(0xffffff)).shadow_sm()
                            })
                            .child(photo.thumbnail.clone().scaled_to_fit()),
                    )
            }))
    }

    fn choices(&mut self, material: bool, w: &Window, cx: &Context<Self>) -> Div {
        let (plate, ink) = plate(60., w);
        let (id, motion, selected, width) = if material {
            (
                "material",
                &mut self.material_selection,
                self.settings.material,
                85.,
            )
        } else {
            ("shape", &mut self.shape_selection, self.settings.shape, 48.)
        };
        motion.set_target(px(selected as f32 * width));
        let offset = motion.gap(w, cx);
        let fill = if ink.r > 0.5 {
            rgba(0xffffff47)
        } else {
            rgba(0xffffffca)
        };
        plate
            .px(px(6.))
            .child(
                div()
                    .absolute()
                    .left(px(6.) + offset)
                    .top(px(6.))
                    .w(px(width))
                    .h(px(48.))
                    .rounded_full()
                    .bg(fill)
                    .shadow_sm(),
            )
            .children((0..3).map(|i| {
                let set = bind(cx.weak_entity(), move |s, value| {
                    if material {
                        s.material = value
                    } else {
                        s.shape = value
                    }
                });
                let label = if material { MATERIALS[i] } else { SHAPES[i].0 };
                let action = GlassButton::new((id, i), label, move |w, cx| set(i, w, cx))
                    .on_shared_surface(size(px(width), px(48.)));
                if material {
                    action.content(
                        div()
                            .text_color(ink)
                            .text_size(px(15.))
                            .font_weight(if i == selected {
                                FontWeight::SEMIBOLD
                            } else {
                                FontWeight::MEDIUM
                            })
                            .child(label),
                    )
                } else {
                    action.content(icon(SHAPES[i].1, 22., ink))
                }
            }))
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
            .child(self.choices(true, w, cx))
            .child(self.choices(false, w, cx));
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
    #[cfg(target_os = "macos")]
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
        Aperture {
            photos,
            focus,
            heading_family,
            settings: Settings::default(),
            panel: GlassPopover::new(size(px(310.), px(350.)))
                .label("Lens adjustments")
                .strength(0.72)
                .content_backing(0.64),
            opener: cx.focus_handle(),
            done: cx.focus_handle(),
            grab: None,
            playback: None,
            lift: GlassPairMotion::new(px(0.)),
            morph: GlassMorph::default(),
            strength: GlassPairMotion::new(px(0.)),
            material_selection: GlassPairMotion::new(px(0.)),
            shape_selection: GlassPairMotion::new(px(0.)),
        }
    })
}

fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(1120.), px(740.)), cx);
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

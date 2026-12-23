//! One moving optical selection for the whole bar, including section gaps.
//! Only the preview moves. A destination still belongs to the host.
use super::*;
use crate::{
    GlassCalibration, GlassSpring, GlassSpringSample, GlassSurface, Lens,
    pair_motion::reduced_motion,
};
use gpui::{
    Bounds, ContentMask, Entity, Hitbox, HitboxBehavior, MouseButton, MouseDownEvent,
    MouseMoveEvent, MouseUpEvent, Point, TouchDragEvent, TouchPhase, canvas, point, size,
};
use std::{
    cell::RefCell,
    time::{Duration, Instant},
};

/// Optical size and timing, independent of the tab hit targets and bar inset.
#[derive(Clone, Copy, Debug)]
pub struct GlassTabLens {
    /// Spring period. Zero disables animation.
    pub duration: Duration,
    /// Center magnification of lettering at full lift (1 to 2).
    pub magnification: f32,
    /// Additional width and height at full lift, as fractions of the tab.
    pub expansion: gpui::Size<f32>,
}

impl Default for GlassTabLens {
    fn default() -> Self {
        Self {
            duration: Duration::from_millis(350),
            magnification: 1.17,
            expansion: size(0.21, 0.37),
        }
    }
}

impl GlassTabLens {
    fn resolved(self) -> Self {
        let defaults = Self::default();
        let limit = |n: f32, lo: f32, fallback: f32| {
            if n.is_finite() {
                n.clamp(lo, lo + 1.)
            } else {
                fallback
            }
        };
        Self {
            duration: self.duration,
            magnification: limit(self.magnification, 1., defaults.magnification),
            expansion: size(
                limit(self.expansion.width, 0., defaults.expansion.width),
                limit(self.expansion.height, 0., defaults.expansion.height),
            ),
        }
    }
}

type Rect = Bounds<Pixels>;
type Position = Point<Pixels>;

// The floating lens is shared, but each layout has its own resting
// selection. Use the same palette on both sides of the handoff.
#[derive(Clone, Copy)]
pub(super) enum Landing {
    Flat,
    Dock { radius: Pixels, opaque: bool },
}

impl Landing {
    pub fn resting_radius(self) -> Pixels {
        match self {
            Self::Flat => px(5.),
            Self::Dock { radius, .. } => radius,
        }
    }

    fn radius(self, height: Pixels, lift: f32) -> Pixels {
        let round = height * 0.5;
        let rest = self.resting_radius().min(round);
        rest + (round - rest) * lift
    }

    pub fn tones(self, night: bool, lift: f32) -> [gpui::Rgba; 3] {
        let accent = rgb(if night { 0x72caff } else { 0x0050b4 });
        let mut face = rgba(if night { 0x00000070 } else { 0xffffff88 });
        face.a *= 1. - 0.76 * lift;
        if matches!(self, Self::Dock { .. }) {
            return [face, face, accent];
        }
        let (top, bottom) = if night {
            (0x515151, 0x595959)
        } else {
            (0xeeeeee, 0xeaeaea)
        };
        let ink = rgba(if night { 0xffffffdf } else { 0x000000d9 });
        let mix = |a: gpui::Rgba, b: gpui::Rgba| gpui::Rgba {
            r: a.r + (b.r - a.r) * lift,
            g: a.g + (b.g - a.g) * lift,
            b: a.b + (b.b - a.b) * lift,
            a: a.a + (b.a - a.a) * lift,
        };
        [
            mix(rgb(top), face),
            mix(rgb(bottom), face),
            mix(ink, accent),
        ]
    }
}

#[derive(Clone, Copy, Debug, PartialEq)]
struct Frame {
    rect: Rect,
    lift: f32,
    stretch: f32,
    pointer: bool,
}

// The Mac dock scales one complete destination about its own center. At
// the shared edge the incoming label owns the accent but neither grows.
fn pointer_focus(x: Pixels, tab: Rect) -> Option<f32> {
    if x < tab.left() || x >= tab.right() {
        return None;
    }
    let d = (2. * f32::from((x - tab.center().x).abs()) / f32::from(tab.size.width)).min(1.);
    Some(1. - d * d * (3. - 2. * d))
}

impl Frame {
    fn optical_bounds(self, style: GlassTabLens) -> Rect {
        let mut x = self.rect.size.width * style.expansion.width * self.lift * 0.5;
        let mut y = self.rect.size.height * style.expansion.height * self.lift * 0.5;
        // Share the Web lens's one-point shoulder pull. Keep it inside
        // the configured expansion when either axis is nearly disabled.
        let pull = px(self.stretch).min(x).min(y);
        x += pull;
        y -= pull * 0.35;
        Bounds::new(
            self.rect.origin - point(x, y),
            size(
                self.rect.size.width + x * 2.,
                self.rect.size.height + y * 2.,
            ),
        )
    }
}

#[derive(Clone, Copy)]
struct Grip {
    start: Position,
    index: usize,
    origin: Rect,
    at: Position,
    touch: bool,
    time: Instant,
}

impl Grip {
    fn left(self, boxes: &[Rect]) -> Pixels {
        let raw = self.origin.left() + (self.at.x - self.start.x);
        let end = boxes.last().unwrap().right() - self.origin.size.width;
        let edge = raw.min(end).max(boxes[0].left());
        let limit = f32::from(self.origin.size.width * 0.14).min(16.);
        if limit <= 0. {
            return edge;
        }
        edge + px(limit * (f32::from(raw - edge) / limit).tanh())
    }
}

// Pressure has its own clock. Selection changes can restart lateral travel
// without restarting the lift or shortening a hold to its last paint.
#[derive(Clone, Copy)]
struct Pressure {
    down: Instant,
    from: GlassSpringSample,
    up: Option<(Instant, GlassSpringSample)>,
}

impl Pressure {
    fn release(&mut self, now: Instant, period: Duration) {
        let minimum = (period / 4).min(Duration::from_millis(72));
        let up = now.max(self.down + minimum);
        // Compute the turn once, even if it falls between display ticks.
        self.up = Some((up, self.sample(up, period)));
    }

    fn sample(self, now: Instant, period: Duration) -> GlassSpringSample {
        let spring = GlassSpring::new(period.mul_f64(0.65), 0.25).unwrap();
        if let Some((up, peak)) = self.up
            && now >= up
        {
            return spring.sample(peak.value, 0., peak.velocity, now - up);
        }
        spring.sample(
            self.from.value,
            1.,
            self.from.velocity,
            now.saturating_duration_since(self.down),
        )
    }
}

#[derive(Default)]
struct Motion {
    keys: Vec<ElementId>,
    boxes: Vec<Rect>,
    current: usize,
    grip: Option<Grip>,
    // Keep the pointer's optical profile until the landing finishes,
    // including a cancellation or a release over a different-width tab.
    pointer_lens: Option<GlassTabLens>,
    press: Option<Pressure>,
    period: Duration,
    velocity: f64,
    last: Option<Frame>,
    leg: Option<(Instant, Frame)>,
}

impl Motion {
    fn style(&self, configured: Option<GlassTabLens>) -> GlassTabLens {
        configured
            .or(self.pointer_lens)
            .unwrap_or_default()
            .resolved()
    }

    fn target(&self, p: Position) -> Option<usize> {
        self.boxes
            .iter()
            .position(|b| b.contains(&p) && p.x < b.right() && p.y < b.bottom())
    }

    fn start(&mut self, now: Instant) {
        self.leg = self.last.map(|frame| (now, frame));
    }

    fn begin(&mut self, index: usize, at: Position, touch: bool, now: Instant) {
        // Catch the visible lens before the first movement sample. Grabbing
        // it halfway home should never snap to the nearest tab first.
        let origin = self
            .last
            .filter(|f| self.leg.is_some() && f.rect.contains(&at))
            .map_or(self.boxes[index], |f| f.rect);
        // The Mac reference adds three points per edge. An expansion
        // proportional to the full tab would overinflate wide labels.
        self.pointer_lens = (!touch).then(|| GlassTabLens {
            magnification: 1.14,
            expansion: size(
                6. / f32::from(origin.size.width).max(1.),
                6. / f32::from(origin.size.height).max(1.),
            ),
            ..GlassTabLens::default()
        });
        self.grip = Some(Grip {
            start: at,
            index,
            origin,
            at,
            touch,
            time: now,
        });
        self.velocity = 0.;
        let mut from = GlassSpringSample {
            value: self.last.map_or(0., |f| f.lift.into()),
            velocity: 0.,
        };
        if let Some(press) = self.press {
            // A re-grip catches the returning spring between paints. When
            // crossing a gap the travelling lens can already be higher.
            let mut point = press.sample(now, self.period);
            if !(0.0..=1.05).contains(&point.value) {
                // An invisible undershoot cannot pull the next press down.
                point.value = point.value.clamp(0., 1.05);
                point.velocity = 0.;
            }
            if self.last.is_none_or(|f| f.rect == self.boxes[self.current])
                || point.value >= from.value
            {
                from = point;
            }
        }
        self.press = Some(Pressure {
            down: now,
            from,
            up: None,
        });
        self.start(now);
    }

    fn release(&mut self, now: Instant) {
        if let Some(grip) = self.grip.take() {
            if let Some(press) = &mut self.press {
                press.release(now, self.period);
            }
            let paused = now.saturating_duration_since(grip.time).as_secs_f64();
            self.velocity *= (-paused / 0.04).exp();
            self.start(now);
        }
    }

    fn cancel(&mut self, now: Instant) {
        self.press = None;
        self.velocity = 0.;
        self.release(now);
    }

    fn track(&mut self, at: Position, now: Instant) {
        if let Some(grip) = &mut self.grip {
            let dx = (at.x - grip.start.x).abs();
            let dy = (at.y - grip.start.y).abs();
            if dy > px(6.) && dy > dx && (grip.at.x - grip.start.x).abs() < px(3.) {
                self.cancel(now);
            } else {
                // Measure travel of the resisted face, not travel of the
                // finger outside the track. Same 40 ms filter as Web.
                let previous = grip.left(&self.boxes);
                let dt = now.saturating_duration_since(grip.time).as_secs_f64();
                grip.at = at;
                if dt > 0. {
                    let velocity = f64::from(f32::from(grip.left(&self.boxes) - previous)) / dt;
                    self.velocity += (velocity - self.velocity) * -(-dt / 0.04).exp_m1();
                    grip.time = now;
                }
            }
        }
    }

    fn sync(&mut self, keys: Vec<ElementId>, current: usize, now: Instant) {
        if keys != self.keys {
            *self = Self {
                keys,
                current,
                ..Self::default()
            };
        } else if current != self.current {
            if self.grip.take().is_some() {
                self.velocity = 0.;
                self.press = None;
            }
            self.current = current;
            self.start(now);
        }
    }

    fn sample(&mut self, now: Instant, style: GlassTabLens) -> Frame {
        self.period = style.duration;
        let mut to = self.boxes[self.current];
        let mut lift = 0.;
        let mut drag = false;
        if let Some(grip) = self.grip {
            to = grip.origin;
            let delta = grip.at.x - grip.start.x;
            if delta.abs() >= px(3.) {
                drag = true;
                to.origin.x = grip.left(&self.boxes);
                if style.duration.is_zero() {
                    to = self.boxes[self.target(grip.at).unwrap_or(self.current)];
                }
            }
            if !style.duration.is_zero() {
                lift = 1.;
            }
        }
        // The deformation relaxes while the finger is stationary, even
        // after the press spring has settled. Keep it out of hit testing.
        let relax = |at| (-now.saturating_duration_since(at).as_secs_f32() / 0.065).exp();
        let mut stretch = self.grip.map_or(0., |grip| {
            (self.velocity.abs() as f32 / 650.).min(1.) * relax(grip.time)
        });
        if let Some((start, from)) = self.leg {
            stretch = stretch.max(from.stretch * relax(start));
        }
        if stretch < 0.01 || style.duration.is_zero() {
            stretch = 0.;
        }
        let mut next = Frame {
            rect: to,
            lift,
            stretch,
            pointer: self.pointer_lens.is_some(),
        };
        if let Some((start, from)) = self.leg {
            let t = now.saturating_duration_since(start);
            let period = style.duration;
            let progress = |factor: f64, bounce| {
                let spring = GlassSpring::new(period.mul_f64(factor), bounce).unwrap();
                spring.sample(0., 1., 0., t).value as f32
            };
            let distance = f64::from(f32::from(to.left() - from.rect.left()));
            let travel = if drag || to == from.rect {
                1.
            } else if self.grip.is_none() && distance != 0. {
                let spring = GlassSpring::smooth(period);
                let launch = spring.launch(distance, self.velocity, 0.16);
                spring.sample(0., 1., launch / distance, t).value as f32
            } else {
                progress(1., 0.)
            };
            let mix = |a: Pixels, b: Pixels| a + (b - a) * travel;
            next.rect.origin.x = mix(from.rect.left(), to.left());
            next.rect.size.width = mix(from.rect.size.width, to.size.width);
            let pressure = || progress(0.65, 0.25);
            next.lift = match self.press {
                Some(press) => press.sample(now, period).value as f32,
                None => from.lift + (lift - from.lift) * pressure(),
            }
            .clamp(0., 1.05);
            if self.grip.is_none() && next.rect != to && to.size.width > px(0.) {
                // Travel carries lift across the gap after a quick tap.
                let distance = f32::from((next.rect.center().x - to.center().x).abs())
                    / f32::from(to.size.width * 0.16);
                let u = distance.min(1.);
                next.lift = next.lift.max(u * u * (3. - 2. * u) * pressure());
            }
            if period.is_zero() || t.as_secs_f64() >= period.as_secs_f64() * 1.9 {
                self.leg = None;
                // A long stationary hold needs no paints. Keep its contact
                // clock for release and a possible catch between paints.
                if self.grip.is_none() || period.is_zero() {
                    self.press = None;
                }
                if self.grip.is_none() {
                    self.velocity = 0.;
                    self.pointer_lens = None;
                }
                next = Frame {
                    rect: to,
                    lift,
                    stretch: if drag { stretch } else { 0. },
                    pointer: self.pointer_lens.is_some(),
                };
            }
        }
        self.last = Some(next);
        next
    }
}

pub(super) struct BarLens {
    state: Entity<Motion>,
    hits: Rc<RefCell<Vec<Hitbox>>>,
    pub moving: bool,
    pub held: bool,
    style: GlassTabLens,
}

impl BarLens {
    pub fn new<K: Clone + Into<ElementId>>(
        id: &ElementId,
        keys: &[K],
        current: usize,
        configured: Option<GlassTabLens>,
        w: &mut Window,
        cx: &mut App,
    ) -> Self {
        let state = w.with_id(id.clone(), |w| {
            w.use_keyed_state("tab-lens", cx, |w, cx| {
                cx.observe_window_activation(w, |s: &mut Motion, w, cx| {
                    if !w.is_window_active() {
                        s.cancel(Instant::now());
                        cx.notify();
                    }
                })
                .detach();
                Motion::default()
            })
        });
        let moving = state.update(cx, |s, _| {
            s.sync(
                keys.iter().cloned().map(Into::into).collect(),
                current,
                Instant::now(),
            );
            s.grip.is_some() || s.leg.is_some()
        });
        let mut style = state.read(cx).style(configured);
        if reduced_motion(cx) {
            style.duration = Duration::ZERO;
        }
        Self {
            held: state.read(cx).grip.is_some(),
            state,
            hits: Rc::new(RefCell::new(Vec::with_capacity(keys.len()))),
            moving,
            style,
        }
    }

    pub fn target(&self) -> impl IntoElement + use<> {
        let hits = self.hits.clone();
        canvas(
            move |bounds, w, _| {
                hits.borrow_mut()
                    .push(w.insert_hitbox(bounds, HitboxBehavior::Normal))
            },
            |_, _, _, _| {},
        )
        .absolute()
        .inset_0()
        .size_full()
    }

    pub fn overlay<K: Clone + 'static>(
        self,
        tabs: Vec<(K, SharedString)>,
        select: Select<K>,
        focus: Option<FocusHandle>,
        landing: Landing,
    ) -> impl IntoElement + use<K> {
        canvas(
            |_, _, _| (),
            move |_, _, w, cx| {
                let Self {
                    state,
                    hits,
                    moving,
                    style,
                    ..
                } = self;
                if hits.borrow().len() != tabs.len() || tabs.is_empty() {
                    return;
                }
                let boxes: Vec<_> = hits.borrow().iter().map(|h| h.bounds).collect();
                let frame = state.update(cx, |s, _| {
                    if s.boxes != boxes {
                        s.boxes = boxes;
                        s.grip = None;
                        s.pointer_lens = None;
                        s.press = None;
                        s.velocity = 0.;
                        s.leg = None;
                    }
                    s.sample(Instant::now(), style)
                });
                if frame.stretch > 0.
                    || state.read(cx).leg.is_some()
                    || (moving && state.read(cx).grip.is_none())
                {
                    w.request_animation_frame();
                }
                if moving {
                    draw(frame, style, &hits.borrow(), &tabs, landing, w, cx);
                }
                let down = state.clone();
                let targets = hits.clone();
                w.on_mouse_event(move |e: &MouseDownEvent, phase, w, cx| {
                    if !phase.bubble() || e.button != MouseButton::Left || w.is_touch_tap() {
                        return;
                    }
                    if let Some(index) = targets
                        .borrow()
                        .iter()
                        .position(|hit| hit.is_hovered_at(e.position, w))
                    {
                        down.update(cx, |s, cx| {
                            s.begin(index, e.position, false, Instant::now());
                            cx.notify();
                        });
                        crate::request_glass_frame(w);
                    }
                });
                let mouse = state.clone();
                w.on_mouse_event(move |e: &MouseMoveEvent, phase, _, cx| {
                    if !phase.capture() || !mouse.read(cx).grip.is_some_and(|g| !g.touch) {
                        return;
                    }
                    mouse.update(cx, |s, cx| {
                        if e.pressed_button == Some(MouseButton::Left) {
                            s.track(e.position, Instant::now());
                        } else {
                            s.cancel(Instant::now());
                        }
                        cx.notify();
                    });
                });
                let release = Rc::new(
                    move |s: &Entity<Motion>,
                          at: Option<Position>,
                          w: &mut Window,
                          cx: &mut App| {
                        let next = s.update(cx, |s, cx| {
                            let next = at.and_then(|p| s.target(p));
                            let grip = s.grip?;
                            if next.is_some() {
                                s.release(Instant::now());
                            } else {
                                s.cancel(Instant::now());
                            }
                            cx.notify();
                            // Same-tab mouse clicks still follow GPUI's native click path.
                            next.filter(|&i| grip.touch || i != grip.index)
                        });
                        if let Some(i) = next
                            && w.is_window_active()
                        {
                            if let Some(handle) = &focus {
                                crate::focus::focus(handle, w, cx);
                            }
                            if i != s.read(cx).current {
                                select(tabs[i].0.clone(), w, cx);
                            }
                            cx.stop_propagation();
                        }
                    },
                );
                let mouse = state.clone();
                let done = release.clone();
                w.on_mouse_event(move |e: &MouseUpEvent, phase, w, cx| {
                    if phase.capture()
                        && e.button == MouseButton::Left
                        && mouse.read(cx).grip.is_some_and(|g| !g.touch)
                    {
                        done(&mouse, Some(e.position), w, cx);
                    }
                });
                w.on_mouse_event(move |e: &TouchDragEvent, phase, w, cx| {
                    if !phase.bubble() {
                        return;
                    }
                    if matches!(e.phase, TouchPhase::Started) {
                        if e.start_position != e.position {
                            return;
                        }
                        let Some(index) = hits
                            .borrow()
                            .iter()
                            .position(|h| h.is_hovered_at(e.position, w))
                        else {
                            return;
                        };
                        w.prevent_default();
                        state.update(cx, |s, cx| {
                            s.begin(index, e.position, true, Instant::now());
                            cx.notify();
                        });
                        crate::request_glass_frame(w);
                    } else {
                        if !state
                            .read(cx)
                            .grip
                            .is_some_and(|g| g.touch && g.start == e.start_position)
                        {
                            return;
                        }
                        if matches!(e.phase, TouchPhase::Moved) {
                            state.update(cx, |s, cx| {
                                s.track(e.position, Instant::now());
                                cx.notify();
                            });
                        } else {
                            release(
                                &state,
                                matches!(e.phase, TouchPhase::Ended).then_some(e.position),
                                w,
                                cx,
                            );
                        }
                    }
                    cx.stop_propagation();
                });
            },
        )
        .absolute()
        .inset_0()
        .size_full()
    }
}

fn draw<K>(
    frame: Frame,
    style: GlassTabLens,
    boxes: &[Hitbox],
    tabs: &[(K, SharedString)],
    landing: Landing,
    w: &mut Window,
    cx: &mut App,
) {
    let amount = frame.lift;
    let mut lens = frame.optical_bounds(style);
    let mask = w.content_mask().bounds;
    lens.origin.y = lens
        .top()
        .min(mask.bottom() - lens.size.height)
        .max(mask.top());
    lens.origin.x = lens
        .left()
        .min(mask.right() - lens.size.width)
        .max(mask.left());
    let lift = amount.min(1.);
    let radius = landing.radius(lens.size.height, lift);
    let night = dark(w);
    let opaque = matches!(landing, Landing::Dock { opaque: true, .. });
    if lift > 0. && !opaque && !crate::reduced_transparency(w) {
        let paint = |w: &mut Window, cx: &mut App| {
            GlassSurface::at_strength(0., radius).paint_lens(
                lens,
                Lens::Switch { lift: lift * 0.30 },
                w,
                GlassCalibration::for_window(w, cx),
            );
        };
        if lift >= 0.5 {
            paint(w, cx);
        } else {
            // Zero bend still changes the backdrop. Use GPUI's paint
            // opacity for just the glass during the final half of lift.
            // No extra layout, hitbox or opacity on the letters.
            let t = 2. * lift;
            div().opacity(t * t * (3. - 2. * t)).interactivity().paint(
                None,
                None,
                lens,
                None,
                w,
                cx,
                |_, w, cx| paint(w, cx),
            );
        }
    }
    // The held lens loses the opaque selection fill. Keep a narrow
    // specular shoulder so the clear face reads over a flat backdrop.
    let edge = rgba(if night { 0xffffff40 } else { 0xffffffaf });
    let [top, bottom, accent] = landing.tones(night, lift);
    let face = if matches!(landing, Landing::Flat) {
        gpui::fill(
            lens,
            linear_gradient(
                180.,
                linear_color_stop(top, 0.),
                linear_color_stop(bottom, 1.),
            ),
        )
    } else {
        gpui::fill(lens, top)
    };
    w.paint_quad(face.corner_radii(radius));
    if amount > 0. {
        let mut light = edge;
        light.a *= lift;
        let fade = gpui::Rgba { a: 0., ..light };
        w.paint_quad(
            gpui::fill(
                lens,
                linear_gradient(
                    180.,
                    linear_color_stop(light, 0.),
                    linear_color_stop(fade, 0.2),
                ),
            )
            .corner_radii(radius),
        );
    }
    let zoom = 1. + (style.magnification - 1.) * amount;
    // Shape each pointer label once. Only direct contact uses two clips
    // where the optical boundary cuts through the lettering.
    for (hit, (_, label)) in boxes.iter().zip(tabs) {
        let b = hit.bounds;
        if b.size.width <= px(0.) || b.size.height <= px(0.) {
            continue;
        }
        let label = match label.split_once('\n') {
            Some((first, _)) => SharedString::from(first.to_owned()),
            None => label.clone(),
        };
        // The lens often covers a whole tab. Shape just the visible
        // size in that case and reserve the second line for a crossing.
        let focus = if frame.pointer {
            pointer_focus(frame.rect.center().x, b)
        } else {
            (b.left() >= lens.left() && b.right() <= lens.right()).then_some(1.)
        };
        let mut text = w.text_style();
        if focus.is_some() {
            text.color = accent.into();
        }
        let line = w.text_system().shape_line(
            label.clone(),
            px(13. * (1. + (zoom - 1.) * focus.unwrap_or_default())),
            &[text.to_run(label.len())],
            None,
        );
        let paint = |line: &gpui::ShapedLine,
                     center: Pixels,
                     start: Pixels,
                     end: Pixels,
                     w: &mut Window,
                     cx: &mut App| {
            if end <= start {
                return;
            }
            let clip = Bounds::new(point(start, b.top()), size(end - start, b.size.height));
            let origin = point(center - line.width * 0.5, b.top());
            w.with_content_mask(Some(ContentMask { bounds: clip }), |w| {
                #[cfg(gpui_accesskit)]
                let _ = line.paint(origin, b.size.height, gpui::TextAlign::Left, None, w, cx);
                #[cfg(not(gpui_accesskit))]
                let _ = line.paint(origin, b.size.height, w, cx);
            });
        };
        if frame.pointer || focus.is_some() || b.right() <= lens.left() || b.left() >= lens.right()
        {
            paint(&line, b.center().x, b.left(), b.right(), w, cx);
            continue;
        }
        paint(
            &line,
            b.center().x,
            b.left(),
            lens.left().min(b.right()),
            w,
            cx,
        );
        paint(
            &line,
            b.center().x,
            lens.right().max(b.left()),
            b.right(),
            w,
            cx,
        );
        let reach = line.width * (zoom * 0.5) + px(2.);
        if b.center().x + reach > lens.left() && b.center().x - reach < lens.right() {
            text.color = accent.into();
            let magnified = w.text_system().shape_line(
                label.clone(),
                px(13. * zoom),
                &[text.to_run(label.len())],
                None,
            );
            // At the rim align the same point of the two shaped lines.
            // Magnifying around the bar's lens center instead would skip
            // letters on wide tabs. Recenter as the rim clears the word.
            let edge = if b.center().x < lens.center().x {
                lens.left()
            } else {
                lens.right()
            };
            let offset = b.center().x - edge;
            let width = f32::from(line.width).max(1.);
            let influence = (2. - 2. * f32::from(offset.abs()) / width).clamp(0., 1.);
            let center = b.center().x
                + offset * (influence * f32::from(magnified.width - line.width) / width);
            paint(
                &magnified,
                center,
                b.left().max(lens.left()),
                b.right().min(lens.right()),
                w,
                cx,
            );
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn two_tabs() -> Motion {
        Motion {
            keys: vec!["a".into(), "b".into()],
            boxes: vec![
                Bounds::new(point(px(8.), px(4.)), size(px(100.), px(44.))),
                Bounds::new(point(px(116.), px(4.)), size(px(120.), px(44.))),
            ],
            ..Motion::default()
        }
    }

    #[test]
    fn pointer_clearance_survives_release_and_yields_to_touch_or_custom_sizing() {
        let mut s = two_tabs();
        let now = Instant::now();
        let at = s.sample(now, s.style(None)).rect.center();
        s.begin(0, at, false, now);
        let held = now + Duration::from_secs(1);
        let style = s.style(None);
        let frame = s.sample(held, style);
        assert!(frame.pointer);
        let [a, b] = [s.boxes[0], s.boxes[1]];
        assert_eq!(pointer_focus(at.x, a), Some(1.));
        assert_eq!(pointer_focus(at.x + px(25.), a), Some(0.5));
        assert_eq!(pointer_focus(a.right(), a), None);
        assert_eq!(pointer_focus(a.right(), b), None);
        assert_eq!(pointer_focus(b.left(), b), Some(0.));
        assert_eq!(pointer_focus(b.center().x, b), Some(1.));
        let bounds = frame.optical_bounds(style);
        assert_eq!(bounds.size, size(px(106.), px(50.)));
        assert_eq!(bounds.center(), at);
        let custom = GlassTabLens {
            expansion: size(0., 0.),
            ..style
        };
        assert_eq!(frame.optical_bounds(s.style(Some(custom))), frame.rect);
        s.release(held);
        let landing = s.style(None);
        assert_eq!(s.sample(held, landing).optical_bounds(landing), bounds);
        s.begin(0, at, true, held);
        let touch = s.style(None);
        let raised = s.sample(held + Duration::from_secs(1), touch);
        assert!(raised.optical_bounds(touch).size.height > bounds.size.height);
        assert_eq!(raised.rect, frame.rect);
    }

    #[test]
    fn a_drag_spans_the_gap_without_committing_and_returns_to_the_host_selection() {
        let now = Instant::now();
        let style = GlassTabLens::default();
        let mut s = two_tabs();
        let home = s.sample(now, style);
        let start = home.rect.center();
        let gap = point(px(112.), start.y);
        s.begin(0, start, true, now);
        s.track(gap, now + Duration::from_millis(45));
        let held = now + Duration::from_millis(240);
        let frame = s.sample(held, style);
        assert_eq!(frame.rect.center(), gap);
        assert!(frame.lift > 0.98);
        assert_eq!(s.target(gap), None);
        assert_eq!(s.target(point(px(116.), start.y)), Some(1));
        assert_eq!(s.target(point(px(134.), px(49.))), None);
        s.cancel(held);
        assert_eq!(s.sample(held, style), frame);
        assert_eq!(s.sample(held + Duration::from_secs(1), style), home);
        assert!(s.leg.is_none() && s.grip.is_none());
    }

    #[test]
    fn flat_and_custom_dock_share_the_lift_but_land_on_their_own_selection() {
        let flat = Landing::Flat;
        let dock = Landing::Dock {
            radius: px(8.),
            opaque: false,
        };
        let mut motion = two_tabs();
        let now = Instant::now();
        let style = GlassTabLens::default();
        let at = motion.sample(now, style).rect.center();
        motion.begin(0, at, true, now);
        let held = now + Duration::from_millis(350);
        motion.sample(held, style);
        motion.release(held);
        let lift = |motion: &mut Motion, ms| {
            motion
                .sample(held + Duration::from_millis(ms), style)
                .lift
                .min(1.)
        };
        let (start, mid, end) = (
            lift(&mut motion, 0),
            lift(&mut motion, 50),
            lift(&mut motion, 700),
        );
        assert!(start > 0.99 && mid > 0. && mid < start && end == 0.);
        let height = px(28.);
        assert_eq!(dock.radius(height, end), px(8.));
        assert!(flat.radius(height, mid) < dock.radius(height, mid));
        assert!(dock.radius(height, mid) < dock.radius(height, start));
        for night in [false, true] {
            let idle = flat.tones(night, end)[2];
            let moving = flat.tones(night, mid)[2];
            let accent = dock.tones(night, end)[2];
            let tint = (moving.g - idle.g) / (accent.g - idle.g);
            assert!(0. < tint && tint < 1.);
            assert_eq!(dock.tones(night, mid)[2], accent);
        }
    }

    #[test]
    fn pull_resists_at_both_ends_and_never_extends_the_hit_region() {
        let now = Instant::now();
        let style = GlassTabLens::default();
        for (index, sign) in [(0, -1.), (1, 1.)] {
            let mut s = two_tabs();
            s.current = index;
            let home = s.sample(now, style);
            let start = home.rect.center();
            s.begin(index, start, true, now);
            let position = start + point(px(sign * 300.), px(0.));
            let held = now + Duration::from_millis(150);
            s.track(position, held);
            let shown = s.sample(held, style);
            let pull = (shown.rect.left() - home.rect.left()) * sign;
            assert!(pull > px(10.) && pull <= px(16.));
            assert_eq!(s.target(position), None);
            s.cancel(held);
            assert_eq!(s.sample(held, style), shown);
            assert_eq!(s.sample(held + Duration::from_secs(1), style), home);
        }
    }

    #[test]
    fn a_sweep_stretches_the_optics_after_lift_and_relaxes_without_new_input() {
        let now = Instant::now();
        let style = GlassTabLens::default();
        let mut s = two_tabs();
        let start = s.sample(now, style).rect.center();
        s.begin(0, start, true, now);
        let held = now + Duration::from_secs(1);
        s.sample(held, style);
        assert!(s.leg.is_none());
        s.track(start + point(px(12.), px(0.)), held);
        let drag = held + Duration::from_millis(32);
        let at = start + point(px(52.), px(0.));
        s.track(at, drag);
        let moving = s.sample(drag, style);
        let rested = s.sample(drag + Duration::from_millis(340), style);
        assert_eq!(moving.rect, rested.rect);
        assert_eq!(rested.stretch, 0.);
        let a = moving.optical_bounds(style);
        let b = rested.optical_bounds(style);
        assert_eq!(a.center(), b.center());
        assert!(a.size.width > b.size.width && a.size.height < b.size.height);
        assert_eq!(s.target(at), None);
        let still = s.sample(
            drag + Duration::from_millis(341),
            GlassTabLens {
                duration: Duration::ZERO,
                ..style
            },
        );
        assert_eq!(still.optical_bounds(style), still.rect);
    }

    #[test]
    fn a_flick_carries_speed_but_a_paused_finger_releases_from_rest() {
        let now = Instant::now();
        let style = GlassTabLens::default();
        let release = |pause| {
            let mut s = two_tabs();
            let start = s.sample(now, style).rect.center();
            s.begin(0, start, true, now);
            let moved = now + Duration::from_millis(50);
            s.track(start + point(px(75.), px(0.)), moved);
            let up = moved + Duration::from_millis(pause);
            let at = s.sample(up, style);
            s.release(up);
            s.sync(s.keys.clone(), 1, up);
            assert_eq!(s.sample(up, style).rect, at.rect);
            let x = s.sample(up + Duration::from_millis(40), style).rect.left();
            assert!(at.rect.left() < x && x < s.boxes[1].left());
            x
        };
        assert!(release(0) > release(400) + px(6.));
    }

    #[test]
    fn tab_pressure_tracks_the_hold_and_regrip_even_if_the_display_skips_both() {
        let now = Instant::now();
        let at = |ms| now + Duration::from_millis(ms);
        for touch in [false, true] {
            for period in [180, 350, 520] {
                let style = GlassTabLens {
                    duration: Duration::from_millis(period),
                    ..GlassTabLens::default()
                };
                let mut dense = two_tabs();
                let mut sparse = two_tabs();
                let pos = dense.sample(now, style).rect.center();
                sparse.sample(now, style);
                for s in [&mut dense, &mut sparse] {
                    s.begin(0, pos, touch, now);
                }
                for ms in (0..180).step_by(8) {
                    dense.sample(at(ms), style);
                }
                let peak = dense.sample(at(180), style).lift;
                assert!(peak > 0.9);
                dense.release(at(180));
                sparse.release(at(180));
                let up = dense.sample(at(180), style);
                assert_eq!(up.lift, peak);
                assert_eq!(sparse.sample(at(180), style), up);
                let falling = dense.sample(at(211), style);
                assert!(falling.lift < peak);
                for s in [&mut dense, &mut sparse] {
                    s.begin(0, pos, touch, at(211));
                    assert_eq!(s.sample(at(211), style), falling);
                    // Catching the lens should preserve its downward speed.
                    assert!(s.sample(at(212), style).lift < falling.lift);
                    s.release(at(214));
                }
                for ms in (215..288).step_by(8) {
                    dense.sample(at(ms), style);
                }
                for ms in [289, 320, 410, 1200] {
                    assert_eq!(dense.sample(at(ms), style), sparse.sample(at(ms), style));
                }
            }
        }
    }

    #[test]
    fn a_long_hold_can_sleep_and_still_release_between_paints() {
        let now = Instant::now();
        let style = GlassTabLens::default();
        for pause in [45, 180] {
            let mut s = two_tabs();
            let pos = s.sample(now, style).rect.center();
            s.begin(0, pos, true, now);
            let held = now + Duration::from_secs(2);
            assert_eq!(s.sample(held, style).lift, 1.);
            assert!(s.leg.is_none());
            s.release(held);
            let caught = held + Duration::from_millis(pause);
            s.begin(0, pos, true, caught);
            let lift = s.sample(caught, style).lift;
            if pause == 45 {
                assert!(lift > 0. && lift < 1.);
            } else {
                assert_eq!(lift, 0.);
                assert!(s.sample(caught + Duration::from_millis(8), style).lift > 0.);
            }
        }
    }

    #[test]
    fn a_tap_between_paints_lifts_but_a_vertical_cancellation_does_not() {
        let mut s = two_tabs();
        let style = GlassTabLens::default();
        let now = Instant::now();
        let home = s.sample(now, style);
        let start = home.rect.center();
        s.begin(0, start, true, now);
        s.release(now + Duration::from_millis(6));
        assert!(s.sample(now + Duration::from_millis(75), style).lift > 0.65);
        let end = now + Duration::from_secs(1);
        assert_eq!(s.sample(end, style), home);
        s.begin(0, start, true, end);
        s.track(start + point(px(1.), px(12.)), end);
        assert!(s.grip.is_none());
        assert_eq!(s.sample(end + Duration::from_millis(75), style), home);
    }

    #[test]
    fn a_second_contact_catches_the_returning_lens_without_a_jump() {
        let mut s = two_tabs();
        let style = GlassTabLens::default();
        let now = Instant::now();
        s.sample(now, style);
        s.sync(s.keys.clone(), 1, now);
        let at = now + Duration::from_millis(75);
        let caught = s.sample(at, style).rect;
        let start = caught.center();
        s.begin(0, start, true, at);
        assert_eq!(s.sample(at + Duration::from_millis(50), style).rect, caught);
        s.track(
            start + point(px(12.), px(0.)),
            at + Duration::from_millis(60),
        );
        let moved = s.sample(at + Duration::from_millis(60), style);
        assert_eq!(moved.rect.left(), caught.left() + px(12.));
        assert_eq!(moved.rect.size.width, caught.size.width);
    }

    #[test]
    fn interrupted_selection_keeps_the_displayed_edges_and_reduced_motion_snaps() {
        let mut s = two_tabs();
        let now = Instant::now();
        let style = GlassTabLens::default();
        s.sample(now, style);
        s.sync(s.keys.clone(), 1, now);
        let turn = now + Duration::from_millis(90);
        let moving = s.sample(turn, style);
        assert!(
            moving.lift > 0.5
                && moving.rect.size.width > px(100.)
                && moving.rect.size.width < px(120.)
        );
        s.sync(s.keys.clone(), 0, turn);
        assert_eq!(s.sample(turn, style), moving);
        let snapped = s.sample(
            turn,
            GlassTabLens {
                duration: Duration::ZERO,
                ..style
            },
        );
        assert_eq!(
            snapped,
            Frame {
                rect: s.boxes[0],
                lift: 0.,
                stretch: 0.,
                pointer: false,
            }
        );
        assert!(s.leg.is_none());
    }
}

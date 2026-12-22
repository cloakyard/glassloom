//! One moving optical selection for the whole bar, including section gaps.
//! Only the preview moves. A destination still belongs to the host.
use super::*;
use crate::{GlassCalibration, GlassSpring, GlassSurface, Lens, pair_motion::reduced_motion};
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

#[derive(Default)]
struct Motion {
    keys: Vec<ElementId>,
    boxes: Vec<Rect>,
    current: usize,
    grip: Option<Grip>,
    press: Option<(Instant, f32)>,
    velocity: f64,
    last: Option<Frame>,
    leg: Option<(Instant, Frame)>,
}

impl Motion {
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
        self.grip = Some(Grip {
            start: at,
            index,
            origin,
            at,
            touch,
            time: now,
        });
        self.velocity = 0.;
        self.press = Some((now, self.last.map_or(0., |f| f.lift)));
        self.start(now);
    }

    fn release(&mut self, now: Instant) {
        if let Some(grip) = self.grip.take() {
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
        let mut next = Frame { rect: to, lift };
        if let Some((start, from)) = self.leg {
            let t = now.saturating_duration_since(start);
            let period = style.duration;
            let progress = |factor: f64, bounce| {
                let spring = GlassSpring::new(period.mul_f64(factor), bounce).unwrap();
                spring.sample(0., 1., 0., t).value as f32
            };
            let distance = f64::from(f32::from(to.left() - from.rect.left()));
            let travel = if drag {
                1.
            } else if self.grip.is_none() && distance != 0. {
                let spring = GlassSpring::smooth(period);
                let launch = spring.launch(distance, self.velocity, 0.16);
                spring.sample(0., 1., launch / distance, t).value as f32
            } else {
                progress(1., 0.)
            };
            let pressure = progress(0.65, 0.25);
            let mix = |a: Pixels, b: Pixels| a + (b - a) * travel;
            next.rect.origin.x = mix(from.rect.left(), to.left());
            next.rect.size.width = mix(from.rect.size.width, to.size.width);
            next.lift = (from.lift + (lift - from.lift) * pressure).clamp(0., 1.05);
            if self.grip.is_none() && to.size.width > px(0.) {
                // Down and up can arrive between paints. Preserve the same
                // minimum pressure pulse as the Web dock without delaying
                // activation. Carry its speed through the release.
                if let Some((at, initial)) = self.press {
                    let held = now.saturating_duration_since(at);
                    let minimum = (period / 4).min(Duration::from_millis(72));
                    let spring = GlassSpring::new(period.mul_f64(0.65), 0.25).unwrap();
                    let peak = spring.sample(initial.into(), 1., 0., held.min(minimum));
                    let pulse = if held <= minimum {
                        peak.value
                    } else {
                        spring
                            .sample(peak.value, 0., peak.velocity, held - minimum)
                            .value
                    };
                    next.lift = next.lift.max(pulse.min(1.05) as f32);
                }
                // Travel carries lift across the gap after a quick tap.
                let distance = f32::from((next.rect.center().x - to.center().x).abs())
                    / f32::from(to.size.width * 0.16);
                let u = distance.min(1.);
                next.lift = next.lift.max(u * u * (3. - 2. * u) * pressure);
            }
            if period.is_zero() || t.as_secs_f64() >= period.as_secs_f64() * 1.9 {
                self.leg = None;
                self.press = None;
                if self.grip.is_none() {
                    self.velocity = 0.;
                }
                next = Frame { rect: to, lift };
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
        mut style: GlassTabLens,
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
        if reduced_motion(cx) {
            style.duration = Duration::ZERO;
        }
        let moving = state.update(cx, |s, _| {
            s.sync(
                keys.iter().cloned().map(Into::into).collect(),
                current,
                Instant::now(),
            );
            s.grip.is_some() || s.leg.is_some()
        });
        Self {
            held: state.read(cx).grip.is_some(),
            state,
            hits: Rc::new(RefCell::new(Vec::with_capacity(keys.len()))),
            moving,
            style: style.resolved(),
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
                        s.press = None;
                        s.velocity = 0.;
                        s.leg = None;
                    }
                    s.sample(Instant::now(), style)
                });
                if state.read(cx).leg.is_some() || (moving && state.read(cx).grip.is_none()) {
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
    let rect = frame.rect;
    let amount = frame.lift;
    let pad = point(
        rect.size.width * style.expansion.width * amount * 0.5,
        rect.size.height * style.expansion.height * amount * 0.5,
    );
    let mut lens = Bounds::new(
        rect.origin - pad,
        size(rect.size.width + pad.x * 2., rect.size.height + pad.y * 2.),
    );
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
        GlassSurface::at_strength(0., radius).paint_lens(
            lens,
            Lens::Switch { lift: lift * 0.25 },
            w,
            GlassCalibration::for_window(w, cx),
        );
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
    // Shape sharp text at the optical size. Clip each side separately so
    // the moving boundary can split two labels without a second hit target.
    for (hit, (_, label)) in boxes.iter().zip(tabs) {
        let b = hit.bounds;
        if b.size.width <= px(0.) || b.size.height <= px(0.) {
            continue;
        }
        let label = match label.split_once('\n') {
            Some((first, _)) => SharedString::from(first.to_owned()),
            None => label.clone(),
        };
        let mut text = w.text_style();
        let line =
            w.text_system()
                .shape_line(label.clone(), px(13.), &[text.to_run(label.len())], None);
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
        if b.right() > lens.left() && b.left() < lens.right() {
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
                lift: 0.
            }
        );
        assert!(s.leg.is_none());
    }
}

//! One moving optical selection for the whole bar, including section gaps.
//! Only the preview moves. A destination still belongs to the host.
mod drag;
pub use drag::{GlassTabDrag, GlassTabDragFrame};

use super::elasticity::{Axis, Carry, Response, Sweep};
use super::*;
use crate::{
    GlassCalibration, GlassSpring, GlassSpringSample, GlassSurface, Lens,
    pair_motion::reduced_motion, spring::SpringRelease,
};
use gpui::{
    Bounds, ContentMask, Entity, Hitbox, HitboxBehavior, MouseButton, MouseDownEvent,
    MouseMoveEvent, MouseUpEvent, Point, TouchDragEvent, TouchPhase, canvas, point, size,
};
use std::{
    cell::RefCell,
    time::{Duration, Instant},
};

/// Interaction feedback for the moving selection on a [`GlassTabView`].
/// Override the optical size with [`GlassTabView::tab_lens`] and tune the
/// touch response with [`GlassTabView::tab_elasticity`].
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum GlassTabMotion {
    /// Follow each press's input device. The same window can switch between
    /// mouse or trackpad input and direct touch.
    #[default]
    Automatic,
    /// Use the raised touch lens, elastic follower, plate pull and release
    /// response for mouse and trackpad drags as well as direct touch.
    Touch,
    /// Use compact pointer feedback with direct tracking and a steady
    /// backing plate for all presses.
    Pointer,
}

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
    fn pointer(bounds: Rect) -> Self {
        Self {
            magnification: 1.14,
            expansion: size(
                6. / f32::from(bounds.size.width).max(1.),
                6. / f32::from(bounds.size.height).max(1.),
            ),
            ..Self::default()
        }
    }

    // SwiftUI's compact title bar keeps neutral type while the plate
    // crosses the labels. Never change a configured lens or a touch drag.
    fn for_landing(mut self, landing: Landing, compact: bool) -> Self {
        if compact && matches!(landing, Landing::Flat) {
            self.duration = self.duration.mul_f64(0.7);
            self.magnification = 1.;
        }
        self
    }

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

fn contains(b: Rect, at: Position) -> bool {
    b.contains(&at) && at.x < b.right() && at.y < b.bottom()
}

// Both devices own the whole tab, including its border. Leaving the
// border to GPUI's tap fallback can turn a second device's lift into a
// click while the first is dragging. Still require a visible hit.
fn visible_target(at: Position, hits: &[Hitbox], window: &Window) -> Option<usize> {
    hits.iter()
        .position(|hit| contains(hit.bounds, at) && hit.is_hovered_at(at, window))
}

// The floating lens is shared, but each layout has its own resting
// selection. Use the same palette on both sides of the handoff.
#[derive(Clone, Copy)]
pub(super) enum Landing {
    Flat,
    Dock { radius: Pixels, opaque: bool },
}

impl Landing {
    pub fn border(self) -> Pixels {
        match self {
            Self::Flat => px(1.),
            Self::Dock { .. } => px(2.),
        }
    }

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
        let (mut face, accent) = crate::control_style::inset_selection(night);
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
    custom_lens: bool,
    lean: f32,
    coast: Pixels,
    spread: Pixels,
    width_lift: f32,
    lift: f32,
    stretch: f32,
    strain: f32,
    flatten: f32,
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

// Resting layout and the release pulse share the same optical budget.
const TOUCH_SIDE: f32 = 11.;

impl Frame {
    fn optical_bounds(self, style: GlassTabLens) -> Rect {
        // On the 36 and 54 pt SwiftUI slots the raised rim reaches
        // about the same distance beyond each edge. Limit its reach on
        // smaller labels and keep explicit profiles fractional.
        let (mut x, mut y) = if self.pointer || self.custom_lens {
            (
                self.rect.size.width * style.expansion.width * self.lift * 0.5,
                self.rect.size.height * style.expansion.height * self.lift * 0.5,
            )
        } else {
            (
                px(TOUCH_SIDE).min(self.rect.size.width / 6.) * self.width_lift,
                px(10.).min(self.rect.size.height / 3.) * self.lift,
            )
        };
        // Both 27.3 sweep directions widen the shoulders. Keep the pull
        // inside the configured expansion when either axis is nearly off.
        let pull = px(self.stretch.abs()).min(x).min(y);
        x += pull;
        y -= pull * 0.35;
        // Match the touch dock's horizontal stretch and vertical squeeze
        // about the optical center. Neither the slot nor the hitbox moves.
        x += (self.rect.size.width * 0.5 + x) * self.strain;
        y -= (self.rect.size.height * 0.5 + y) * self.flatten;
        // The quick lean uses only the raised padding. A moving
        // release can coast a little farther as that padding recedes.
        // Neither component moves the slot or its hit target.
        let shift = (px(TOUCH_SIDE) * self.lean).max(-x).min(x);
        // Only the exposed shoulder can spread. Keep the lean and the
        // grip center independent of this extra width.
        x += (self.spread * 0.5).min(x);
        Bounds::new(
            self.rect.origin - point(x - shift - self.coast, y),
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
    // Input ownership is independent of the optical response. Resolve
    // the response at press time so a host edit cannot split a gesture.
    touch_input: bool,
    touch_motion: bool,
    time: Instant,
    first_move: Instant,
    width: Response,
    center: Response,
    dragging: bool,
    targets_dirty: bool,
}

impl Grip {
    // The endpoints are physical, independent of semantic tab order.
    fn ends(boxes: &[Rect]) -> (Rect, Rect) {
        let (a, b) = (boxes[0], boxes[boxes.len() - 1]);
        if a.left() <= b.left() { (a, b) } else { (b, a) }
    }

    fn position(self, boxes: &[Rect], elasticity: GlassTabElasticity) -> (Pixels, f64) {
        let raw = self.origin.center().x + (self.at.x - self.start.x);
        let (first, last) = Self::ends(boxes);
        let edge = raw.max(first.center().x).min(last.center().x);
        if raw == edge {
            return (raw, 0.);
        }
        let end = if raw < edge { first } else { last };
        let extra = f32::from(raw - edge);
        if self.touch_motion {
            // Use the larger touch layout's gradual response. Tab width
            // must not change the force needed to pull the same end.
            let height = f32::from(end.size.height).max(44.) + 8.;
            let load = extra / height;
            let offset = elasticity.edge_travel * (load / 1.3).powi(3).tanh();
            (
                edge + offset,
                if elasticity.edge_travel > px(0.) {
                    f64::from(load.tanh())
                } else {
                    0.
                },
            )
        } else {
            let limit = f32::from(end.size.width * 0.14).min(16.);
            let offset = if limit > 0. {
                limit * (extra / limit).tanh()
            } else {
                0.
            };
            (edge + px(offset), 0.)
        }
    }

    fn target_width(self, boxes: &[Rect], center: Pixels) -> f64 {
        let (first, last) = Self::ends(boxes);
        let width = |b: Rect| f64::from(f32::from(b.size.width));
        if center <= first.center().x {
            return width(first);
        }
        if center >= last.center().x {
            return width(last);
        }
        for pair in boxes.windows(2) {
            let (a, b) = Self::ends(pair);
            if center < a.center().x || center >= b.center().x {
                continue;
            }
            let span = f64::from(f32::from(b.center().x - a.center().x));
            let change = width(b) - width(a);
            let range = (1.5 * change.abs() / span).clamp(0.2, 1.);
            if self.touch_motion && range <= 0.5 {
                // A gap has no destination. Preserve the current fit.
                return boxes
                    .iter()
                    .find(|r| self.at.x >= r.left() && self.at.x < r.right())
                    .map_or(self.width.target(), |r| width(*r));
            }
            let t = f64::from(f32::from(center - a.center().x)) / span;
            let u = (0.5 + (t - 0.5) / range).clamp(0., 1.);
            return width(a) + change * u * u * (3. - 2. * u);
        }
        self.width.target()
    }

    fn bounds(self, boxes: &[Rect], now: Instant) -> Rect {
        let (first, last) = Self::ends(boxes);
        let center = self.center.pixels(now);
        let width = self.width.pixels(now);
        // A shrinking lens can still be wider than the end tab. Bring
        // the inside edge across while the outside edge holds the rail.
        let left = first.left() + (center - first.center().x).min(px(0.));
        let right = last.right() + (center - last.center().x).max(px(0.));
        let mut rect = self.origin;
        rect.origin.x = (center - width * 0.5).min(right - width).max(left);
        rect.size.width = width;
        rect
    }
}

// Pressure has its own clock. Selection changes can restart lateral travel
// without restarting the lift or shortening a hold to its last paint.
#[derive(Clone, Copy)]
struct Pressure {
    down: Instant,
    from: GlassSpringSample,
    up: Option<SpringRelease>,
}

impl Pressure {
    fn visible(mut point: GlassSpringSample) -> GlassSpringSample {
        // An invisible undershoot cannot pull the next press down.
        if !(0.0..=1.05).contains(&point.value) {
            point.value = point.value.clamp(0., 1.05);
            point.velocity = 0.;
        }
        point
    }

    fn turn(self, now: Instant, timing: LensTiming) -> (Instant, GlassSpringSample) {
        let minimum = (timing.period / 4).min(Duration::from_millis(72));
        let up = now.max(self.down + minimum);
        (up, self.sample(up, timing.lift))
    }

    fn released(
        mut self,
        (up, point): (Instant, GlassSpringSample),
        timing: LensTiming,
        scale: f64,
        bounce: f64,
    ) -> Self {
        self.up = Some(SpringRelease::new(
            up,
            point,
            timing.response(scale, bounce),
            false,
        ));
        self
    }

    fn landed(self, now: Instant) -> bool {
        self.up.is_some_and(|release| release.landed(now))
    }

    fn sample(self, now: Instant, lift: GlassSpring) -> GlassSpringSample {
        if let Some(sample) = self.up.as_ref().and_then(|r| r.sample(now)) {
            return sample;
        }
        lift.sample(
            self.from.value,
            1.,
            self.from.velocity,
            now.saturating_duration_since(self.down),
        )
    }
}

// One half-cycle at the physical rail. The pulse is continuous at
// both ends. Its signed edge rate relaxes the vertical compression
// before the width has settled, just as in ports/web/editor-dock.mjs.
#[derive(Clone, Copy)]
struct Recoil {
    start: Instant,
    period: Duration,
    load: f32,
    energy: f32,
    edge: f32,
}

impl Recoil {
    fn sample(self, now: Instant) -> Option<(f32, f32)> {
        let phase = now.saturating_duration_since(self.start).as_secs_f32() * std::f32::consts::TAU
            / (0.95 * self.period.as_secs_f32());
        if phase >= std::f32::consts::PI {
            return None;
        }
        let front = 1. + phase.cos();
        let pulse =
            self.energy * (self.load + (1. - self.load) * self.edge * front * front) * phase.sin();
        let rate =
            self.energy.min(1.) * (1. - self.load) * self.edge * front * (2. * front - 3.) / 2.;
        Some((pulse, rate))
    }
}

// The remaining outward travel peaks after the initial edge pulse.
// Use the same release clock for both directions. The squared sine
// starts and ends at rest and never exceeds the available edge travel.
#[derive(Clone, Copy)]
struct RimShift {
    lean: Sweep,
    start: Instant,
    period: Duration,
    from: Pixels,
    reach: Pixels,
}

impl RimShift {
    fn coast(self, now: Instant) -> Pixels {
        let elapsed = now.saturating_duration_since(self.start);
        if elapsed >= self.period {
            return px(0.);
        }
        let t = elapsed.as_secs_f32() / self.period.as_secs_f32();
        let weight = (t * std::f32::consts::PI).sin().powi(2);
        // Releasing a second contact can interrupt the first excursion.
        let from = if t < 0.5 { self.from } else { px(0.) };
        from + (self.reach - from) * weight
    }

    fn settled(self, now: Instant) -> bool {
        self.lean.settled(now) && now.saturating_duration_since(self.start) >= self.period
    }
}

// A bar's face, shoulder and backing have separate contact histories,
// but the same loading response. Rebuild it only when the style changes.
// Releases own their original curves even through a timing change.
#[derive(Clone, Copy)]
struct LensTiming {
    period: Duration,
    lift: GlassSpring,
}

impl LensTiming {
    const SCALE: f64 = 0.65;
    const BOUNCE: f64 = 0.25;

    fn new(period: Duration) -> Self {
        Self {
            period,
            lift: GlassSpring::new(period.mul_f64(Self::SCALE), Self::BOUNCE).unwrap(),
        }
    }

    fn response(self, scale: f64, bounce: f64) -> GlassSpring {
        if scale == Self::SCALE && bounce == Self::BOUNCE {
            self.lift
        } else {
            GlassSpring::new(self.period.mul_f64(scale), bounce).unwrap()
        }
    }
}

impl Default for LensTiming {
    fn default() -> Self {
        Self::new(Duration::ZERO)
    }
}

#[derive(Default)]
struct Motion {
    keys: Vec<ElementId>,
    boxes: Vec<Rect>,
    // The optical faces stay inset. Reduced motion steps between the
    // full targets. Custom rows already supply their full rectangles.
    hit_border: Pixels,
    current: usize,
    grip: Option<Grip>,
    press_focus: crate::focus::PressFocus,
    motion: GlassTabMotion,
    elasticity: GlassTabElasticity,
    pull: Option<Response>,
    sweep: Option<Sweep>,
    // Optical translation has no effect on hit testing or follower lag.
    lean: Option<RimShift>,
    recoil: Option<Recoil>,
    // Keep the pointer's optical profile until the landing finishes,
    // including a cancellation or a release over a different-width tab.
    pointer_lens: Option<GlassTabLens>,
    press: Option<Pressure>,
    custom_lens: bool,
    // Present only while the two axes have different pressure histories.
    shoulder: Option<Pressure>,
    // Only a caught glide can have extra magnification without the
    // corresponding pressure on the backing.
    backing: Option<Pressure>,
    drag_landing: bool,
    carry: Option<Carry>,
    pending_selection: Option<usize>,
    timing: LensTiming,
    velocity: f64,
    last: Option<Frame>,
    leg: Option<(Instant, Frame)>,
}

impl Motion {
    fn needs_frame(&self, frame: Frame, moving: bool, animated: bool, now: Instant) -> bool {
        frame.stretch != 0.
            || self.sweep.is_some()
            || (moving && self.leg.is_some())
            || self.pull.is_some_and(|p| p.moving(now))
            || (animated
                && self
                    .grip
                    .is_some_and(|g| g.width.moving(now) || g.center.moving(now)))
            || (moving && self.grip.is_none())
    }

    fn style(&self, configured: Option<GlassTabLens>) -> GlassTabLens {
        configured
            .or(self.pointer_lens)
            .unwrap_or_default()
            .resolved()
    }

    fn target(&self, p: Position) -> Option<usize> {
        self.boxes
            .iter()
            .position(|b| contains(b.dilate(self.hit_border), p))
    }

    fn reduced_slot(&self, at: Position) -> usize {
        self.target(at).unwrap_or(self.current)
    }

    fn start(&mut self, now: Instant) {
        self.leg = self.last.map(|frame| (now, frame));
    }

    // A stationary release can sleep after the pressure's last crossing.
    // Keep the original flight clock for a re-grip at a shared boundary
    // or a host correction. A transient zero during a tap is not a landing.
    fn resting_release(&self, now: Instant) -> bool {
        self.grip.is_none()
            && self
                .leg
                .is_some_and(|(_, from)| self.boxes.get(self.current) == Some(&from.rect))
            && self.last.is_some_and(|f| f.lift == 0.)
            && self.carry.is_none()
            && self.pull.is_none()
            && self.recoil.is_none()
            && self.sweep.is_none()
            && self.lean.is_none()
            && self.velocity == 0.
            && self.press.is_some_and(|p| p.landed(now))
            && self.shoulder.is_none_or(|p| p.landed(now))
            && self.backing.is_none_or(|p| p.landed(now))
    }

    fn wake_release(&mut self, now: Instant) {
        if self.resting_release(now) {
            self.last = Some(self.frame(now, None));
        }
    }

    fn begin(&mut self, index: usize, at: Position, touch_input: bool, now: Instant) {
        let touch_motion = match self.motion {
            GlassTabMotion::Automatic => touch_input,
            GlassTabMotion::Touch => true,
            GlassTabMotion::Pointer => false,
        };
        self.wake_release(now);
        // Sample before replacing the grip. Even a cancelled contact can
        // still be descending from its last displayed depth.
        let pressure = Pressure::visible(self.pressure(now));
        self.drag_landing = false;
        self.carry = None;
        if !touch_motion {
            self.pull = None;
            self.sweep = None;
            self.recoil = None;
            self.lean = None;
        }
        // A moving lens can be caught on its rim even when the adjacent tab
        // owns the press. GPUI versions disagree on the far edges of Bounds.
        let origin = self
            .last
            .filter(|f| {
                self.leg.is_some()
                    && (f.rect.left()..=f.rect.right()).contains(&at.x)
                    && (f.rect.top()..=f.rect.bottom()).contains(&at.y)
            })
            .map_or(self.boxes[index], |f| f.rect);
        // The Mac reference adds three points per edge. An expansion
        // proportional to the full tab would overinflate wide labels.
        self.pointer_lens = (!touch_motion).then(|| GlassTabLens::pointer(origin));
        self.grip = Some(Grip {
            start: at,
            index,
            origin,
            at,
            touch_input,
            touch_motion,
            time: now,
            first_move: now,
            width: Response::new(Axis::Width, f64::from(f32::from(origin.size.width)), now),
            center: Response::new(Axis::Center, f64::from(f32::from(origin.center().x)), now),
            dragging: false,
            targets_dirty: false,
        });
        self.velocity = 0.;
        let mut from = pressure;
        if let Some(frame) = self.last
            && frame.rect != self.boxes[self.current]
            && f64::from(frame.lift) > pressure.value
        {
            from = GlassSpringSample {
                value: frame.lift.into(),
                velocity: 0.,
            };
        }
        let press = Pressure {
            down: now,
            from,
            up: None,
        };
        // The lens may be high above a bar that has already settled.
        // Continue the bar's own motion, including on repeated catches.
        self.backing = if touch_motion {
            let plate = self
                .backing
                .map(|p| Pressure::visible(p.sample(now, self.timing.lift)))
                .unwrap_or(pressure);
            (plate != from).then_some(Pressure {
                from: plate,
                ..press
            })
        } else {
            None
        };
        // Catch each axis at its own visible depth, even between paints.
        self.shoulder = self
            .shoulder
            .take()
            .filter(|_| touch_motion && !self.custom_lens)
            .map(|p| Pressure {
                from: Pressure::visible(p.sample(now, self.timing.lift)),
                ..press
            });
        self.press = Some(press);
        self.start(now);
    }

    #[cfg(test)]
    fn finish_action(&mut self, at: Option<Position>, now: Instant) -> Option<(usize, bool)> {
        let next = at.and_then(|p| self.target(p));
        self.finish_input(at, next, now)
    }

    fn finish_input(
        &mut self,
        at: Option<Position>,
        next: Option<usize>,
        now: Instant,
    ) -> Option<(usize, bool)> {
        // A device can coalesce the final move into lift. Apply the same
        // axis decision and release velocity as a standalone move, even
        // when a vertical departure still lands inside an enabled tab.
        if let Some(at) = at
            && at != self.grip.as_ref()?.at
        {
            self.track(at, now);
        }
        // A vertical departure can have cancelled the grip in track().
        self.grip.as_ref()?;
        let Some(index) = next else {
            self.cancel(now);
            return None;
        };
        // A second press can start and finish before the host paints the
        // first change. Focus follows every hit, selection only a new one.
        let previous = self.pending_selection.unwrap_or(self.current);
        self.release(now);
        // Only sync can tell us whether the host accepted this selection.
        // A new press, even from another device, must keep that ordering.
        self.pending_selection = Some(index);
        Some((index, index != previous))
    }

    fn release(&mut self, now: Instant) {
        self.land(now, false);
    }

    fn cancel(&mut self, now: Instant) {
        self.land(now, true);
    }

    // A drag may start without keyboard focus. Only interrupt it when
    // focus that belonged to this bar moves elsewhere during the grip.
    fn observe_focus(&mut self, focused: bool, now: Instant) -> bool {
        if self.press_focus.update(focused) && self.grip.is_some() {
            self.cancel(now);
            return true;
        }
        false
    }

    fn land(&mut self, now: Instant, cancelled: bool) {
        let Some(grip) = self.grip else { return };
        let timing = self.timing;
        let period = timing.period;
        let turn = self
            .press
            .filter(|_| !cancelled)
            .map(|p| p.turn(now, timing));
        if grip.touch_motion {
            // Sample the held center, width and pressure before dropping
            // the grip. Several moves can arrive after the last paint.
            // A short tap turns in the future. Until then, sample the
            // visible frame at the actual release time.
            let held = turn.and_then(|(up, point)| (up == now).then_some(point));
            self.last = Some(self.frame(now, held));
            self.drag_landing = grip.dragging;
            if grip.dragging && !cancelled && !period.is_zero() {
                self.carry = grip.center.carry(now);
            }
        }
        self.grip = None;
        if let Some(pull) = &mut self.pull {
            pull.retarget(0., now, period.min(self.elasticity.duration));
        }
        if cancelled {
            // Cancel from the displayed depth with no launch impulse or
            // minimum tap pulse. All three axes stop at their first zero.
            // A free spring would briefly lift the lens again after rest.
            let returning = |value| {
                let from = GlassSpringSample {
                    value,
                    velocity: 0.,
                };
                Pressure {
                    down: now,
                    from,
                    up: Some(SpringRelease::new(now, from, timing.lift, false)),
                }
            };
            self.press = self.last.map(|f| returning(f64::from(f.lift)));
            self.velocity = 0.;
            for axis in [&mut self.backing, &mut self.shoulder]
                .into_iter()
                .flatten()
            {
                *axis = returning(Pressure::visible(axis.sample(now, timing.lift)).value);
            }
        } else {
            let (scale, width_scale, bounce) = self.release_response(grip, now);
            // New axes share the full incoming sample, before any visible
            // clamping. A caught shoulder or backing has its own history.
            let common = self.press.zip(turn);
            let release = |axis: Option<Pressure>, split: bool, scale, bounce| {
                axis.map(|p| (p, p.turn(now, timing)))
                    .or_else(|| common.filter(|_| split))
                    .map(|(p, turn)| p.released(turn, timing, scale, bounce))
            };
            self.shoulder = release(
                self.shoulder,
                scale != width_scale || bounce != 0.25,
                width_scale,
                bounce,
            );
            self.backing = release(self.backing, scale != 0.65, 0.65, 0.25);
            if let Some((press, turn)) = common {
                self.press = Some(press.released(turn, timing, scale, 0.25));
            }
            let paused = now.saturating_duration_since(grip.time).as_secs_f64();
            self.velocity *= (-paused / 0.04).exp();
        }
        self.start(now);
    }

    // At the outside of the bar the raised glass keeps moving after
    // the slot stops. Fade the response across one end radius so that
    // an interior release cannot pull the rim toward a distant stop.
    fn release_lean(&mut self, grip: Grip, now: Instant, drive: f32, pace: f32) {
        if self.custom_lens || self.elasticity.edge_travel <= px(0.) {
            return;
        }
        let radius = grip.origin.size.width.min(grip.origin.size.height) / 2.;
        if radius <= px(0.) {
            return;
        }
        let (left, right) = Grip::ends(&self.boxes);
        let (at, load) = grip.position(&self.boxes, self.elasticity);
        let near =
            |end: Rect| (1. - f32::from((end.center().x - at).abs()) / f32::from(radius)).max(0.);
        let side = near(right) - near(left);
        if side != 0. {
            // A resisted pull already stores part of the load in the plate.
            let direction = side * (1. - load * load) as f32;
            self.lean = Some(RimShift {
                lean: Sweep::impulse(
                    self.lean
                        .map(|p| p.lean)
                        .filter(|p| !p.settled(now))
                        .map_or(0., |p| p.sample(now)),
                    now,
                    direction * drive,
                ),
                start: now,
                period: self.timing.period,
                from: self.lean.map_or(px(0.), |p| p.coast(now)),
                reach: self.elasticity.edge_travel.min(px(1.75)) * direction * pace,
            });
        }
    }

    // Vertical period, horizontal period and horizontal bounce.
    fn release_response(&mut self, grip: Grip, now: Instant) -> (f64, f64, f64) {
        // Use the slot's height, independent of its label or device.
        // Blend from a full 44 pt slot to the inset 36 pt selection.
        let load = if self.custom_lens {
            0.
        } else {
            ((44. - f64::from(f32::from(grip.origin.size.height))) / 8.).clamp(0., 1.)
        };
        if !grip.touch_motion || self.timing.period.is_zero() {
            return (0.65, 0.65, 0.25);
        }
        // Match the Web dock's pickup clock. A one-millisecond change in
        // contact time must not switch abruptly between a tap and a hold.
        // Keep each slot's measured return and the backing's short release.
        let held = if self.custom_lens {
            0.
        } else {
            self.press.map_or(0., |p| {
                let age = now.saturating_duration_since(p.down).as_secs_f64()
                    / (0.65 * self.timing.period.as_secs_f64());
                let t = (2. * age - 1.5).clamp(0., 1.);
                t * t * (3. - 2. * t)
            })
        };
        let hold = 0.65 + held * (0.875 * (1. + load) - 0.65);
        if !grip.dragging {
            if held > 0. && grip.index != self.current {
                self.release_lean(grip, now, 0.5 * held as f32, 0.);
                return (hold, hold, 0.25);
            }
            return (0.65, 0.65, 0.25);
        }
        let speed = self.sweep.map_or(0., |s| f64::from(s.sample(now).abs()));
        if speed <= 0.01 {
            self.release_lean(grip, now, 1., 0.);
            return (hold, hold, 0.25);
        }
        let (first, last) = Grip::ends(&self.boxes);
        let (x, pull) = grip.position(&self.boxes, self.elasticity);
        let room = if self.velocity > 0. {
            last.center().x - x
        } else {
            x - first.center().x
        };
        // Project one follower time constant. Only the fraction that
        // cannot travel before hitting the stop becomes an edge pulse.
        let follow = self.timing.period.min(self.elasticity.follow_duration);
        let coast = self.velocity.abs() * follow.as_secs_f64() / std::f64::consts::TAU;
        let edge = if coast > 0. {
            (1. - f64::from(f32::from(room.max(px(0.)))) / coast).max(0.)
        } else {
            0.
        };
        let free = 1. - pull * pull;
        let energy = speed * speed * free * (1. + edge);
        if energy * (load + (1. - load) * edge) > 0.001
            && self.recoil.is_none_or(|r| r.sample(now).is_none())
        {
            self.recoil = Some(Recoil {
                start: now,
                period: self.timing.period,
                load: load as f32,
                energy: energy as f32,
                edge: edge as f32,
            });
        }
        // Match the Web dock's energy sharing. The shoulder unloads
        // along the rail while the transverse spring carries the lift.
        let fraction = (2. * energy).min(1.);
        let coupling = (4. * fraction * (1. - fraction)).powi(2);
        let extra = (1. - load) * edge * energy / 2.;
        let transverse = extra + load;
        let period = transverse + coupling * (0.5 - transverse);
        let pace = (6. * speed * free).min(1.);
        // The trailing shoulder initially resists the lean in taller
        // slots. The rest of the travel arrives as the glass narrows.
        let drive = (1. + pace * (1. - fraction)) * (1. - 0.25 * pace * (1. - load));
        self.release_lean(grip, now, drive as f32, pace as f32);
        let scale = |excess| hold + pace * (0.95 * (1. + excess) - hold);
        let height = scale(period);
        if self.custom_lens {
            return (height, height, 0.25);
        }
        // Give the shoulders more time to widen at full compression,
        // then let them close faster. Pressure stops at the first
        // crossing, so the backing and label never bounce inward.
        let width = scale(extra - 0.125 * (1. - fraction)) + 0.1 * pace * (0.5 + fraction);
        (height, width, 0.25 + 0.2 * pace)
    }

    // The animation clock drives the lift, follower and stretch through
    // settling. Wake it for a new target, the start of a drag or a cancel.
    fn move_needs_paint(&mut self, at: Position, now: Instant) -> bool {
        let Some(grip) = self
            .grip
            .as_mut()
            .filter(|g| g.dragging && !g.targets_dirty)
        else {
            self.track(at, now);
            return self.grip.as_ref().is_none_or(|g| g.dragging);
        };
        let previous = grip.at;
        // A touch lens follows x. Only a pointer ages velocity on
        // stationary packets. Keep y for hit testing on the lift.
        let repeated = grip.touch_motion && previous.x == at.x;
        if repeated {
            grip.at = at;
        } else {
            self.track(at, now);
        }
        if self.timing.period.is_zero() {
            previous != at && self.reduced_slot(previous) != self.reduced_slot(at)
        } else {
            !repeated
        }
    }

    fn track(&mut self, at: Position, now: Instant) {
        if let Some(grip) = &mut self.grip {
            let dx = (at.x - grip.start.x).abs();
            let dy = (at.y - grip.start.y).abs();
            if dy > px(6.) && dy > dx && !grip.dragging {
                self.cancel(now);
            } else {
                // Measure travel of the resisted face, not travel of the
                // finger outside the track. Same 40 ms filter as Web.
                let previous = grip.center.target();
                let dt = now.saturating_duration_since(grip.time).as_secs_f64();
                grip.at = at;
                grip.dragging |= dx >= px(3.);
                if !grip.dragging {
                    return;
                }
                grip.targets_dirty = false;
                let (center, load) = grip.position(&self.boxes, self.elasticity);
                let period = self.timing.period.min(self.elasticity.duration);
                let target = grip.target_width(&self.boxes, center);
                // A change of width and a change of direction share the
                // incoming stretch, even in a coalesced packet.
                let prior = self.sweep;
                let mut sampled = None;
                let mut stretch =
                    || *sampled.get_or_insert_with(|| prior.map_or(0., |s| s.sample(now)));
                if grip.touch_motion && !self.custom_lens && !period.is_zero() {
                    // A fast crossing of unequal labels carries width
                    // through the turn. Squaring the sweep energy keeps
                    // slow drags close to the normal resize period.
                    // Sample once per new target so a repeated packet
                    // cannot restart a resize as the sweep decays.
                    if target != grip.width.target() {
                        let stretch = f64::from(stretch());
                        let resize = period.mul_f64(1. + stretch.powi(4)).min(self.timing.period);
                        grip.width.retarget(target, now, resize);
                    }
                } else {
                    grip.width.retarget(target, now, period);
                }
                let follow = if grip.touch_motion {
                    self.timing.period.min(self.elasticity.follow_duration)
                } else {
                    Duration::ZERO
                };
                let (a, b) = Grip::ends(&self.boxes);
                let edge = self.elasticity.edge_travel;
                let limits = (a.center().x - edge, b.center().x + edge);
                // The finger can move faster than the lens during a turn.
                // Admit its speed over one time constant. Same-time packets
                // from rest still count as one step, even after a long hold.
                let speed = |moving: bool, omega: f64| {
                    if !moving {
                        grip.first_move = now;
                        self.velocity = 0.;
                    }
                    let elapsed = now.saturating_duration_since(grip.first_move).as_secs_f64();
                    self.velocity.abs() * (elapsed * omega).min(1.)
                };
                grip.center
                    .follow(center, grip.origin.size.width, limits, speed, now, follow);
                if !period.is_zero()
                    && self.elasticity.plate_travel > px(0.)
                    && (load != 0. || self.pull.is_some())
                {
                    self.pull
                        .get_or_insert_with(|| Response::new(Axis::Pull, 0., now))
                        .retarget(load, now, period);
                }
                let delta = grip.center.target() - previous;
                if grip.touch_motion && delta != 0. {
                    // Identical timestamps are common in a coalesced packet.
                    // Keep their displacement. A long hold ages the previous
                    // speed, but should not dilute the first new movement.
                    let age = dt / 0.04;
                    let lost = -(-age).exp_m1();
                    let weight = if age > 1. {
                        -(-1_f64).exp_m1()
                    } else if age > 0. {
                        lost / age
                    } else {
                        1.
                    };
                    self.velocity = (1. - lost) * self.velocity + delta * weight / 0.04;
                    if !self.timing.period.is_zero() {
                        self.sweep = Some(Sweep::retarget(stretch(), now, self.velocity));
                    }
                    grip.time = now;
                } else if !grip.touch_motion && dt > 0. {
                    self.velocity += (delta / dt - self.velocity) * -(-dt / 0.04).exp_m1();
                    grip.time = now;
                }
            }
        }
    }

    fn sync(&mut self, keys: impl IntoIterator<Item = ElementId>, current: usize, now: Instant) {
        // Reuse the key buffer. Compare and convert each ID once and
        // invalidate the gesture even if a reorder keeps the same length.
        let mut keys = keys.into_iter();
        let mut changed = false;
        for index in 0..self.keys.len() {
            let Some(key) = keys.next() else {
                self.keys.truncate(index);
                changed = true;
                break;
            };
            if self.keys[index] != key {
                self.keys[index] = key;
                changed = true;
            }
        }
        let previous = self.keys.len();
        self.keys.extend(keys);
        if changed || self.keys.len() != previous {
            *self = Self {
                keys: std::mem::take(&mut self.keys),
                current,
                motion: self.motion,
                elasticity: self.elasticity,
                ..Self::default()
            };
        } else {
            self.sync_selection(current, now);
        }
    }

    fn sync_selection(&mut self, current: usize, now: Instant) {
        let pending = self.pending_selection.take();
        if current != self.current {
            self.wake_release(now);
            self.current = current;
            // Accept the previous release without restarting its flight
            // or discarding a newer grip. A correction is a new turn.
            if pending == Some(current) {
                return;
            }
            self.recoil = None;
            self.lean = None;
            if self.drag_landing {
                self.drag_landing = false;
                self.carry = None;
                self.velocity = 0.;
            }
            if self.grip.take().is_some() {
                self.velocity = 0.;
                self.press = None;
                self.shoulder = None;
                self.backing = None;
                self.pull = None;
            }
            self.start(now);
        }
    }

    fn layout(&mut self, boxes: impl Iterator<Item = Rect> + Clone) {
        if !self.boxes.iter().copied().eq(boxes.clone()) {
            self.replace_layout(boxes);
        }
    }

    fn replace_layout(&mut self, boxes: impl Iterator<Item = Rect>) {
        // The host still owns the selection. All motion, including
        // a pulse that could be caught on the next press, belongs to
        // the old geometry.
        self.boxes.clear();
        self.boxes.extend(boxes);
        *self = Self {
            keys: std::mem::take(&mut self.keys),
            boxes: std::mem::take(&mut self.boxes),
            current: self.current,
            pending_selection: self.pending_selection,
            timing: self.timing,
            custom_lens: self.custom_lens,
            motion: self.motion,
            elasticity: self.elasticity,
            ..Self::default()
        };
    }

    fn pressure(&self, now: Instant) -> GlassSpringSample {
        let target = if self.grip.is_some() { 1. } else { 0. };
        let Some((start, from)) = self.leg else {
            return GlassSpringSample {
                value: target,
                velocity: 0.,
            };
        };
        if let Some(press) = self.press {
            return press.sample(now, self.timing.lift);
        }
        // A host-driven selection change can interrupt a press before the
        // release has been painted. Return from the last displayed depth.
        self.timing.lift.sample(
            f64::from(from.lift),
            target,
            0.,
            now.saturating_duration_since(start),
        )
    }

    fn plate(&self, mut rect: Rect, now: Instant) -> Rect {
        let travel = self.elasticity.plate_travel;
        if self.timing.period.is_zero() || self.pointer_lens.is_some() || travel == px(0.) {
            return rect;
        }
        let pressure = self
            .backing
            .map_or_else(|| self.pressure(now), |p| p.sample(now, self.timing.lift))
            .value as f32;
        let rise = travel.min(rect.size.height * 0.1) * pressure.clamp(0., 1.);
        rect.origin.y -= rise * 0.5;
        rect.size.height += rise;
        self.pull.map_or(rect, |pull| pull.plate(now, rect, travel))
    }

    fn sample(&mut self, now: Instant, style: GlassTabLens) -> Frame {
        if self.timing.period != style.duration {
            self.timing = LensTiming::new(style.duration);
            if let Some(grip) = &mut self.grip {
                grip.targets_dirty = true;
            }
        }
        let mut next = self.frame(now, None);
        if !next.pointer
            && next.lift > 0.
            && style.expansion.width > 0.
            && style.expansion.height > 0.
        {
            let amount = next.stretch.abs();
            let drag = amount * amount.sqrt() * next.lift.min(1.);
            // Only the visible part of the pulse can compress the lens.
            // Width remains bounded by the configured sweep limit.
            let (pulse, rate) = self.recoil.and_then(|r| r.sample(now)).unwrap_or_default();
            let pulse = pulse.min((1. - drag).max(0.));
            next.strain = self.elasticity.sweep * (drag + pulse);
            // The sweep and the edge pulse take priority. The widening
            // shoulder can only use the remaining horizontal allowance.
            if next.spread > px(0.) {
                next.spread = next
                    .spread
                    .min(next.rect.size.width * (self.elasticity.sweep - next.strain).max(0.));
            }
            // At partial compression a taller slot has room to widen
            // without spending the whole pulse on vertical squeeze.
            let squeeze = self.recoil.map_or(1., |r| {
                if self.custom_lens {
                    1.
                } else {
                    r.load + (1. - r.load) * (2. * r.energy).min(1.)
                }
            });
            next.flatten = self.elasticity.sweep * (1.6 * drag + (1. + rate) * pulse * squeeze);
        } else {
            // A new grip at rest must not revive an invisible shoulder.
            next.spread = px(0.);
        }
        self.last = Some(next);
        next
    }

    fn frame(&mut self, now: Instant, held: Option<GlassSpringSample>) -> Frame {
        let period = self.timing.period;
        if period.is_zero() {
            self.shoulder = None;
            self.recoil = None;
            self.lean = None;
        }
        if period.is_zero()
            || self
                .pull
                .is_some_and(|p| p.target() == 0. && !p.moving(now))
        {
            self.pull = None;
        }
        let mut to = self.boxes[self.current];
        let mut lift = 0.;
        let mut drag = false;
        if let Some(grip) = self.grip {
            to = grip.origin;
            if grip.dragging {
                drag = true;
                to = if period.is_zero() {
                    self.boxes[self.reduced_slot(grip.at)]
                } else {
                    grip.bounds(&self.boxes, now)
                };
            }
            if !period.is_zero() {
                lift = 1.;
            }
        }
        // The deformation relaxes while the finger is stationary, even
        // after the press spring has settled. Keep it out of hit testing.
        let relax = |at| (-now.saturating_duration_since(at).as_secs_f32() / 0.065).exp();
        if self.lean.is_some_and(|p| p.settled(now)) {
            self.lean = None;
        }
        if period.is_zero() || self.sweep.is_some_and(|s| s.settled(now)) {
            self.sweep = None;
        }
        let pointer = self.pointer_lens.is_some();
        let mut stretch = self.sweep.map_or(0., |s| s.sample(now));
        if pointer {
            stretch = self.grip.map_or(0., |grip| {
                (self.velocity.abs() as f32 / 650.).min(1.) * relax(grip.time)
            });
            if let Some((start, from)) = self.leg {
                stretch = stretch.max(from.stretch * relax(start));
            }
        }
        if stretch.abs() < 0.01 || period.is_zero() {
            stretch = 0.;
        }
        let mut next = Frame {
            rect: to,
            custom_lens: self.custom_lens,
            lean: 0.,
            coast: px(0.),
            spread: px(0.),
            width_lift: lift,
            lift,
            stretch,
            strain: 0.,
            flatten: 0.,
            pointer,
        };
        if let Some((start, from)) = self.leg {
            let t = now.saturating_duration_since(start);
            let progress = |spring: GlassSpring| spring.sample(0., 1., 0., t).value as f32;
            let ease = |factor| progress(GlassSpring::smooth(period.mul_f64(factor)));
            let distance = f64::from(f32::from(to.center().x - from.rect.center().x));
            // A touch on another destination can start dragging before
            // the lens arrives. Continue the approach from its visible edges.
            let tracking = drag && self.grip.is_some_and(|g| g.origin == from.rect);
            let approach = self.grip.as_ref().filter(|g| {
                g.touch_motion && !self.custom_lens && !period.is_zero() && g.origin != from.rect
            });
            let travel = if tracking || to == from.rect {
                1.
            } else if let Some(grip) = approach {
                // On the 27.3 turns the 36 and 54 pt slots meet the grip
                // in about 120 and 180 ms at the default 350 ms period.
                // End with zero relative speed so only the grip spring
                // trails a reversal. Keep the clock fixed to the down slot.
                let height = f64::from(f32::from(grip.origin.size.height));
                let arrival = period.as_secs_f64() * height.clamp(36., 54.) / 105.;
                let u = (t.as_secs_f64() / arrival).min(1.) as f32;
                u * u * (3. - 2. * u)
            } else if self.grip.is_none() && distance != 0. {
                let spring = GlassSpring::smooth(period);
                let launch = spring.launch(distance, self.velocity, 0.16);
                spring.sample(0., 1., launch / distance, t).value as f32
            } else {
                ease(1.)
            };
            // A drag can leave a wider label while its shoulders are
            // still opening. Carry that part of the sweep through lift
            // or a second press without retargeting the width spring.
            if !self.elasticity.duration.is_zero() && self.elasticity.sweep > 0. {
                if from.spread > px(0.) && !pointer && !self.custom_lens && !period.is_zero() {
                    next.spread = from.spread * (1. - ease(1.));
                }
                if let Some(grip) = approach
                    && drag
                    && stretch != 0.
                    && t < period
                    && grip.origin.size.width > from.rect.size.width
                {
                    let growth = grip.origin.size.width - from.rect.size.width;
                    let remaining = 1. - t.as_secs_f32() / period.as_secs_f32();
                    let gain = growth * (stretch * stretch) * remaining * travel;
                    next.spread = next
                        .spread
                        .max(gain.min(grip.origin.size.width * self.elasticity.sweep));
                }
            }
            let mix = |a: Pixels, b: Pixels| a + (b - a) * travel;
            if let Some(grip) = approach
                && from.rect.size.width != to.size.width
            {
                // A wider shoulder opens late. A narrowing shoulder can
                // keep closing after the center catches up. Pin the outside
                // rim to the swept bounds, including on reversed layouts.
                let resize = if grip.origin.size.width < from.rect.size.width {
                    ease(0.8)
                } else {
                    travel * travel
                };
                let width = from.rect.size.width + (to.size.width - from.rect.size.width) * resize;
                let center = mix(from.rect.center().x, to.center().x);
                let low = from.rect.left().min(to.left());
                let high = from.rect.right().max(to.right()) - width;
                next.rect.origin.x = (center - width * 0.5).max(low).min(high);
                next.rect.size.width = width;
            } else {
                next.rect.origin.x = mix(from.rect.left(), to.left());
                next.rect.size.width = mix(from.rect.size.width, to.size.width);
            }
            // A cancelled hold must start at the displayed rim, including
            // when the two targets have different vertical insets.
            next.rect.origin.y = mix(from.rect.top(), to.top());
            next.rect.size.height = mix(from.rect.size.height, to.size.height);
            if let Some(carry) = self.carry {
                let shift = carry.shift(distance, travel, t);
                // When shrinking to a short outer label, the center can
                // catch up before the trailing shoulder has room to follow.
                let (first, last) = Grip::ends(&self.boxes);
                let low = first.left().min(from.rect.left());
                let high = last.right().max(from.rect.right()) - next.rect.size.width;
                next.rect.origin.x = (next.rect.origin.x + shift).max(low).min(high);
            }
            let pressure = held.unwrap_or_else(|| self.pressure(now));
            next.lift = (pressure.value as f32).clamp(0., 1.05);
            if self.grip.is_none()
                && !self.drag_landing
                && next.rect != to
                && to.size.width > px(0.)
            {
                // Travel carries a quick tap across the gap. A released
                // touch drag can land while the outline is still sliding.
                let distance = f32::from((next.rect.center().x - to.center().x).abs())
                    / f32::from(to.size.width * 0.16);
                let u = distance.min(1.);
                next.lift = next
                    .lift
                    .max(u * u * (3. - 2. * u) * progress(self.timing.lift));
            }
            if period.is_zero() || t.as_secs_f64() >= period.as_secs_f64() * 1.9 {
                self.leg = None;
                // A long stationary hold needs no paints. Keep its contact
                // clock for release and a possible catch between paints.
                if self.grip.is_none() || period.is_zero() {
                    self.press = None;
                    self.shoulder = None;
                    self.backing = None;
                    self.drag_landing = false;
                    self.carry = None;
                    self.recoil = None;
                    self.lean = None;
                }
                if self.grip.is_none() {
                    self.velocity = 0.;
                    self.pointer_lens = None;
                }
                next = Frame {
                    rect: to,
                    custom_lens: self.custom_lens,
                    lean: 0.,
                    coast: px(0.),
                    spread: px(0.),
                    width_lift: lift,
                    lift,
                    stretch: if drag { stretch } else { 0. },
                    strain: 0.,
                    flatten: 0.,
                    pointer: self.pointer_lens.is_some(),
                };
            }
        }
        if !self.custom_lens
            && !next.pointer
            && let Some(shift) = self.lean
        {
            if next.lift > 0. && !shift.lean.settled(now) {
                next.lean = shift.lean.sample(now);
            }
            next.coast = shift.coast(now);
        }
        next.width_lift = self.shoulder.map_or(next.lift, |p| {
            Pressure::visible(p.sample(now, self.timing.lift)).value as f32
        });
        next
    }
}

pub(super) struct BarLens {
    state: Entity<Motion>,
    focus: Option<FocusHandle>,
    hits: Rc<RefCell<Vec<Hitbox>>>,
    pub moving: bool,
    pub held: bool,
    style: GlassTabLens,
    automatic: bool,
}

impl BarLens {
    pub fn new<K: Eq + Clone + Into<ElementId> + 'static>(
        view: &GlassTabView<K>,
        keys: &[K],
        current: usize,
        focus: Option<FocusHandle>,
        w: &mut Window,
        cx: &mut App,
    ) -> Self {
        let configured = view.lens;
        let elasticity = view.elasticity;
        let motion = crate::GlassControlPresentation::current(cx).resolve_motion(view.motion);
        let state = w.with_id(view.id.clone(), |w| {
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
            s.motion = motion;
            if let Some(grip) = &mut s.grip
                && (s.elasticity != elasticity || s.custom_lens != configured.is_some())
            {
                grip.targets_dirty = true;
            }
            if s.elasticity != elasticity {
                if s.elasticity.edge_travel != elasticity.edge_travel {
                    s.lean = None;
                }
                s.elasticity = elasticity;
                s.pull = None;
            }
            let now = Instant::now();
            s.sync(keys.iter().cloned().map(Into::into), current, now);
            s.observe_focus(focus.as_ref().is_some_and(|h| h.is_focused(w)), now);
            s.custom_lens = configured.is_some();
            s.grip.is_some() || (s.leg.is_some() && !s.resting_release(now))
        });
        let mut style = state.read(cx).style(configured);
        if reduced_motion(cx) {
            style.duration = Duration::ZERO;
        }
        Self {
            held: state.read(cx).grip.is_some(),
            state,
            focus,
            hits: Rc::new(RefCell::new(Vec::with_capacity(keys.len()))),
            moving,
            style,
            automatic: configured.is_none(),
        }
    }

    pub fn cancel_grip(&self) -> impl Fn(&mut App) -> bool + use<> {
        let state = self.state.clone();
        move |cx| {
            if state.read(cx).grip.is_none() {
                return false;
            }
            state.update(cx, |s, cx| {
                s.cancel(Instant::now());
                cx.notify();
            });
            true
        }
    }

    // Paint the plate below the accessory and labels. GPUI retains the
    // original layout box for focus, clipping and hit testing.
    pub fn backdrop(
        &self,
        paint: impl FnOnce(Rect, &mut Window, &mut App) + 'static,
    ) -> gpui::Canvas<()> {
        let state = self.state.clone();
        let animated = !self.style.duration.is_zero();
        canvas(
            |_, _, _| (),
            move |bounds, _, w, cx| {
                let bounds = if animated {
                    state.read(cx).plate(bounds, Instant::now())
                } else {
                    bounds
                };
                paint(bounds, w, cx);
            },
        )
        .absolute()
        .inset_0()
        .size_full()
    }

    pub fn target(&self, landing: Landing) -> impl IntoElement + use<> {
        let hits = self.hits.clone();
        canvas(
            move |bounds, w, _| {
                // Absolute children are inset by the parent's border.
                hits.borrow_mut()
                    .push(w.insert_hitbox(bounds.dilate(landing.border()), HitboxBehavior::Normal))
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
        landing: Landing,
    ) -> impl IntoElement + use<K> {
        canvas(
            |_, _, _| (),
            move |_, _, w, cx| {
                let Self {
                    state,
                    focus,
                    hits,
                    moving,
                    mut style,
                    automatic,
                    ..
                } = self;
                if hits.borrow().len() != tabs.len() || tabs.is_empty() {
                    return;
                }
                let now = Instant::now();
                style =
                    style.for_landing(landing, automatic && state.read(cx).pointer_lens.is_some());
                let frame = state.update(cx, |s, _| {
                    let hits = hits.borrow();
                    s.layout(hits.iter().map(|h| h.bounds.inset(landing.border())));
                    s.hit_border = landing.border();
                    s.sample(now, style)
                });
                let s = state.read(cx);
                if s.needs_frame(frame, moving, !style.duration.is_zero(), now) {
                    w.request_animation_frame();
                }
                if moving {
                    if automatic && frame.pointer {
                        style.expansion = GlassTabLens::pointer(frame.rect).expansion;
                    }
                    draw(frame, style, &hits.borrow(), &tabs, landing, w, cx);
                }
                // Blur notifications follow paint. Check both pointer paths
                // immediately, including a move or lift in the same turn as
                // keyboard traversal. Share one focus handle across hooks.
                enum Input {
                    Begin(usize, Position, bool),
                    Move(Position),
                    End(Option<Position>),
                }
                let targets = hits.clone();
                let input = Rc::new(
                    move |state: &Entity<Motion>, input: Input, w: &mut Window, cx: &mut App| {
                        let next = state.update(cx, |s, cx| {
                            let now = Instant::now();
                            if s.observe_focus(focus.as_ref().is_some_and(|h| h.is_focused(w)), now)
                            {
                                cx.notify();
                                return None;
                            }
                            let mut next = None;
                            match input {
                                Input::Begin(index, at, touch) => s.begin(index, at, touch, now),
                                Input::Move(at) => {
                                    if !s.move_needs_paint(at, now) {
                                        return None;
                                    }
                                }
                                Input::End(at) => {
                                    let at = at.filter(|_| w.is_window_active());
                                    let hit =
                                        at.and_then(|p| visible_target(p, &targets.borrow(), w));
                                    next = s.finish_input(at, hit, now);
                                }
                            }
                            cx.notify();
                            next
                        });
                        if let Some((i, changed)) = next {
                            if let Some(handle) = &focus {
                                crate::focus::focus(handle, w, cx);
                            }
                            if changed {
                                select(tabs[i].0.clone(), w, cx);
                            }
                            cx.stop_propagation();
                        }
                    },
                );
                let down = state.clone();
                let begin = input.clone();
                let targets = hits.clone();
                w.on_mouse_event(move |e: &MouseDownEvent, phase, w, cx| {
                    if e.button != MouseButton::Left || w.is_touch_tap() {
                        return;
                    }
                    // Another left down proves a mouse up was lost, even
                    // if the new target absorbs the press outside the bar.
                    // A direct contact keeps ownership until its own lift.
                    if let Some(grip) = down.read(cx).grip {
                        if phase.capture() && !grip.touch_input {
                            down.update(cx, |s, cx| {
                                s.cancel(Instant::now());
                                cx.notify();
                            });
                        }
                        return;
                    }
                    if phase.bubble()
                        && let Some(index) = visible_target(e.position, &targets.borrow(), w)
                    {
                        begin(&down, Input::Begin(index, e.position, false), w, cx);
                        crate::request_glass_frame(w);
                    }
                });
                let mouse = state.clone();
                let track = input.clone();
                w.on_mouse_event(move |e: &MouseMoveEvent, phase, w, cx| {
                    if !phase.capture() || !mouse.read(cx).grip.is_some_and(|g| !g.touch_input) {
                        return;
                    }
                    let event = if e.pressed_button == Some(MouseButton::Left) {
                        Input::Move(e.position)
                    } else {
                        Input::End(None)
                    };
                    track(&mouse, event, w, cx);
                });
                let mouse = state.clone();
                let done = input.clone();
                w.on_mouse_event(move |e: &MouseUpEvent, phase, w, cx| {
                    if phase.capture()
                        && e.button == MouseButton::Left
                        && !w.is_touch_tap()
                        && mouse.read(cx).grip.is_some_and(|g| !g.touch_input)
                    {
                        done(&mouse, Input::End(Some(e.position)), w, cx);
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
                        let Some(index) = visible_target(e.position, &hits.borrow(), w) else {
                            return;
                        };
                        w.prevent_default();
                        // Claim the duplicate so the recognizer cannot
                        // promote its lift into a separate tab click.
                        if state.read(cx).grip.is_some() {
                            cx.stop_propagation();
                            return;
                        }
                        input(&state, Input::Begin(index, e.position, true), w, cx);
                        crate::request_glass_frame(w);
                    } else {
                        if !state
                            .read(cx)
                            .grip
                            .is_some_and(|g| g.touch_input && g.start == e.start_position)
                        {
                            return;
                        }
                        if matches!(e.phase, TouchPhase::Moved) {
                            input(&state, Input::Move(e.position), w, cx);
                        } else {
                            let at = matches!(e.phase, TouchPhase::Ended).then_some(e.position);
                            input(&state, Input::End(at), w, cx);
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
    // The compact pointer plate stays softly rectangular through lift.
    // The same hit targets still support a fully rounded direct touch.
    let compact = matches!(landing, Landing::Flat) && frame.pointer && !frame.custom_lens;
    let radius = landing.radius(lens.size.height, if compact { 0. } else { lift });
    let night = dark(w);
    let opaque = matches!(landing, Landing::Dock { opaque: true, .. });
    let transparent = lift > 0. && !opaque && !crate::reduced_transparency(w);
    if transparent {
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
    let [mut top, mut bottom, accent] = landing.tones(night, if compact { 0. } else { lift });
    if compact && transparent {
        top.a -= 0.28 * lift;
        bottom.a -= 0.28 * lift;
    }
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
    let face = if compact {
        let shadow = gpui::BoxShadow {
            color: gpui::Hsla::from(rgb(0)).opacity(0.14),
            offset: point(px(0.), px(1.)),
            blur_radius: px(3.),
            spread_radius: px(0.),
            #[cfg(gpui_accesskit)]
            inset: false,
        };
        #[cfg(gpui_accesskit)]
        w.paint_drop_shadows(lens, radius.into(), &[shadow]);
        #[cfg(not(gpui_accesskit))]
        w.paint_shadows(lens, radius.into(), &[shadow]);
        face.border_widths(px(1.))
            .border_color(rgba(if night { 0xffffff26 } else { 0x00000024 }))
    } else {
        face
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
        let b = hit.bounds.inset(landing.border());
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

    impl Motion {
        // Shared by the unit tests and the archived GPUI contact replays.
        pub(super) fn finish(&mut self, at: Option<Position>, now: Instant) -> Option<usize> {
            self.finish_action(at, now).map(|(i, _)| i)
        }
    }

    #[test]
    fn the_border_belongs_to_both_devices_without_widening_the_lens_or_crossing_the_gap() {
        for landing in [
            Landing::Flat,
            Landing::Dock {
                radius: px(10.),
                opaque: false,
            },
        ] {
            let mut s = two_tabs();
            let face = s.boxes[1];
            let full = face.dilate(landing.border());
            let edge = point(full.left(), face.center().y);
            assert!(contains(full, edge));
            assert!(!contains(full, point(full.right(), edge.y)));
            assert!(!contains(full, edge - point(px(0.5), px(0.))));
            assert_eq!(full.inset(landing.border()), face);
            assert_eq!(s.target(edge), None);
            s.hit_border = landing.border();
            let now = Instant::now();
            let reduced = GlassTabLens {
                duration: Duration::ZERO,
                ..Default::default()
            };
            for touch in [true, false] {
                assert_eq!(s.target(edge), Some(1));
                assert_eq!(s.target(edge - point(px(0.5), px(0.))), None);
                assert_eq!(s.target(point(full.right(), edge.y)), None);
                s.sample(now, reduced);
                s.begin(1, edge, touch, now);
                assert_eq!(s.grip.unwrap().origin, face);
                s.cancel(now);
                s.begin(0, s.boxes[0].center(), touch, now);
                s.track(edge, now);
                assert_eq!(s.sample(now, reduced).rect, face);
                assert_eq!(s.finish_action(Some(edge), now), Some((1, true)));
                s.sync(s.keys.clone(), 0, now);
            }
        }
    }

    // Rounded iOS 27.3 turn study, light iPhone stroke 36. Use only the
    // delivered times and offsets to isolate tracking from the initial tap.
    const STROKE: [(u64, f32); 11] = [
        (86, 7.),
        (103, 16.),
        (120, 25.),
        (136, 35.),
        (153, 44.),
        (170, 54.),
        (186, 64.),
        (203, 73.),
        (220, 82.),
        (236, 89.),
        (253, 94.),
    ];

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
    fn a_focus_transfer_lands_without_a_lift_and_allows_an_unfocused_regrip() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        for touch in [false, true] {
            let mut s = two_tabs();
            let style = s.style(None);
            let origin = s.sample(start, style).rect.center();
            let destination = s.boxes[1].center();
            assert!(!s.observe_focus(true, start));
            s.begin(0, origin, touch, start);
            s.track(destination, at(60));
            s.sample(at(240), style);
            assert!(s.observe_focus(false, at(240)));
            assert!(!s.observe_focus(false, at(241)));
            assert!(s.grip.is_none() && s.pending_selection.is_none());
            assert_eq!(s.sample(at(960), style).rect, s.boxes[0]);
            assert_eq!(s.finish_action(Some(destination), at(961)), None);

            s.begin(1, destination, touch, at(980));
            assert!(!s.observe_focus(false, at(990)));
            assert_eq!(s.finish_action(Some(destination), at(999)), Some((1, true)));
        }
    }

    #[test]
    fn a_motion_override_shares_the_stroke_without_changing_its_owner() {
        use GlassTabMotion::*;
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        let bar = Bounds::new(point(px(0.), px(0.)), size(px(244.), px(52.)));
        let drag = |motion, touch_input| {
            let mut s = Motion {
                motion,
                ..two_tabs()
            };
            let contact = s.sample(start, s.style(None)).rect.center();
            s.begin(0, contact, touch_input, start);
            let mut samples = Vec::new();
            // Hold, cross the gap, pull beyond the edge and reverse.
            for (ms, dx) in [(260, 0.), (280, 45.), (300, 122.), (330, 182.), (360, 90.)] {
                let at = at(ms);
                s.track(contact + point(px(dx), px(0.)), at);
                assert_eq!(s.grip.unwrap().touch_input, touch_input);
                let style = s.style(None);
                let frame = s.sample(at, style);
                samples.push((frame.optical_bounds(style), s.plate(bar, at)));
                assert_eq!(s.current, 0);
            }
            let hit = s.boxes[1].center();
            assert_eq!(s.finish_input(Some(hit), Some(1), at(370)), Some((1, true)));
            s.sync(s.keys.clone(), 1, at(370));
            for ms in [385, 420, 460, 520, 1200] {
                let style = s.style(None);
                let frame = s.sample(at(ms), style);
                samples.push((frame.optical_bounds(style), s.plate(bar, at(ms))));
            }
            assert_eq!(samples.last(), Some(&(s.boxes[1], bar)));
            samples
        };
        let finger = drag(Automatic, true);
        let mouse = drag(Automatic, false);
        assert_ne!(mouse, finger);
        assert!(finger[0].0.size.height > mouse[0].0.size.height);
        assert!(finger[0].1.size.height > bar.size.height);
        assert!(mouse.iter().all(|(_, plate)| *plate == bar));
        for physical in [false, true] {
            assert_eq!(drag(Touch, physical), finger);
            assert_eq!(drag(Pointer, physical), mouse);
        }
    }

    #[test]
    fn changing_the_mode_applies_to_the_next_press_and_keeps_mouse_clipping() {
        let mut s = Motion {
            motion: GlassTabMotion::Touch,
            ..two_tabs()
        };
        let now = Instant::now();
        let at = |ms| now + Duration::from_millis(ms);
        let start = s.sample(now, s.style(None)).rect.center();
        s.begin(0, start, false, now);
        s.motion = GlassTabMotion::Pointer;
        let end = s.boxes[1].center();
        s.track(end, at(60));
        assert!(!s.sample(at(110), s.style(None)).pointer);
        // The mouse released on an occluded label. It cannot commit or
        // return a second time even while the contact lens is descending.
        assert_eq!(s.finish_input(Some(end), None, at(120)), None);
        assert_eq!(s.finish_input(Some(end), Some(1), at(121)), None);
        assert!(!s.sample(at(125), s.style(None)).pointer);
        s.begin(1, end, true, at(126));
        assert!(s.grip.unwrap().touch_input);
        assert!(s.sample(at(170), s.style(None)).pointer);
        s.cancel(at(175));
        assert_eq!(s.finish_action(Some(end), at(180)), None);
        assert_eq!(s.sample(at(950), s.style(None)).rect, s.boxes[0]);
    }

    #[test]
    fn touch_feedback_keeps_a_second_mouse_grip_before_the_first_change_paints() {
        let mut s = Motion {
            motion: GlassTabMotion::Touch,
            ..two_tabs()
        };
        let now = Instant::now();
        let at = |ms| now + Duration::from_millis(ms);
        let home = s.sample(now, s.style(None)).rect.center();
        let away = s.boxes[1].center();
        s.begin(1, away, false, now);
        assert_eq!(s.finish_input(Some(away), Some(1), at(60)), Some((1, true)));
        s.begin(1, away, false, at(64));
        s.sync(s.keys.clone(), 1, at(68));
        assert!(s.grip.is_some_and(|g| !g.touch_input && g.touch_motion));
        // A single up packet crosses the whole bar without a move event.
        assert_eq!(
            s.finish_input(Some(home), Some(0), at(132)),
            Some((0, true))
        );
        assert!(s.drag_landing);
        s.sync(s.keys.clone(), 0, at(140));
        assert_eq!(s.sample(at(950), s.style(None)).rect, s.boxes[0]);
    }

    #[test]
    fn reduced_motion_during_a_drag_removes_all_feedback_in_both_profiles() {
        for motion in [GlassTabMotion::Touch, GlassTabMotion::Pointer] {
            let mut s = Motion {
                motion,
                ..two_tabs()
            };
            let now = Instant::now();
            let at = |ms| now + Duration::from_millis(ms);
            let start = s.sample(now, s.style(None)).rect.center();
            s.begin(0, start, motion == GlassTabMotion::Pointer, now);
            let end = s.boxes[1].center();
            s.track(end, at(144));
            assert!(s.sample(at(160), s.style(None)).lift > 0.);
            let reduced = GlassTabLens {
                duration: Duration::ZERO,
                ..s.style(None)
            };
            let frame = s.sample(at(161), reduced);
            assert_eq!(frame.optical_bounds(reduced), s.boxes[1]);
            assert_eq!(frame.lift, 0.);
            assert!(s.sweep.is_none() && s.pull.is_none() && s.recoil.is_none());
            assert_eq!(s.finish_action(Some(end), at(162)), Some((1, true)));
            s.sync(s.keys.clone(), 1, at(162));
            assert_eq!(s.sample(at(163), reduced).rect, s.boxes[1]);
            assert!(s.leg.is_none());
        }
    }

    #[test]
    fn canceled_mouse_grip_ignores_late_release_until_a_fresh_press() {
        let mut s = two_tabs();
        let map = s.boxes[1].center();
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        s.sample(start, GlassTabLens::default());
        s.begin(1, map, false, start);
        // MouseMove without the left button, or window deactivation.
        s.cancel(at(20));
        assert_eq!(s.finish_action(Some(map), at(30)), None);
        s.begin(1, map, false, at(40));
        assert_eq!(s.finish_action(Some(map), at(50)), Some((1, true)));
        assert_eq!(s.finish_action(Some(map), at(60)), None);
    }

    #[test]
    fn mouse_release_focuses_live_tabs_and_only_selects_a_changed_destination() {
        let mut s = two_tabs();
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        let current = s.boxes[0].center();
        let other = s.boxes[1].center();
        let gap = point(s.boxes[0].right(), current.y);
        s.sample(start, GlassTabLens::default());
        s.begin(0, current, false, start);
        assert_eq!(s.finish_action(Some(current), at(10)), Some((0, false)));
        s.begin(1, other, false, at(20));
        assert_eq!(s.finish_action(Some(gap), at(30)), None);
        s.begin(0, current, false, at(40));
        s.track(other, at(50));
        assert_eq!(s.finish_action(Some(other), at(60)), Some((1, true)));
    }

    #[test]
    fn stationary_cancellation_stops_after_the_first_pressure_crossing() {
        let now = Instant::now();
        let mut results = Vec::new();
        for mode in [GlassTabMotion::Pointer, GlassTabMotion::Touch] {
            for held_ms in [0, 1000] {
                for hz in [60, 120] {
                    let mut s = Motion {
                        motion: mode,
                        ..two_tabs()
                    };
                    let pos = s.sample(now, s.style(None)).rect.center();
                    s.begin(0, pos, mode == GlassTabMotion::Touch, now);
                    let up = now + Duration::from_millis(held_ms);
                    let style = s.style(None);
                    s.sample(up, style);
                    s.cancel(up);
                    // Count animation requests on a fixed display clock.
                    // The standard bar decides to paint the lens at layout,
                    // the custom row can check for sleep after sampling.
                    let mut bar = 0;
                    let mut row = 0;
                    let mut landed = false;
                    let mut rebound = 0f32;
                    for i in 0..=hz {
                        let t = up + Duration::from_secs_f64(i as f64 / hz as f64);
                        let before = s.leg.is_some() && !s.resting_release(t);
                        let f = s.sample(t, style);
                        let after = s.leg.is_some() && !s.resting_release(t);
                        bar += usize::from(s.needs_frame(f, before, true, t));
                        row += usize::from(s.needs_frame(f, after, true, t));
                        if landed {
                            rebound = rebound.max(f.lift);
                        }
                        landed |= f.lift == 0.;
                    }
                    println!(
                        "{mode:?} held={held_ms}ms {hz}Hz bar={bar} row={row} rebound={rebound}"
                    );
                    results.push((held_ms, hz, bar, row, rebound));
                }
            }
        }
        for (held_ms, hz, bar, row, rebound) in results {
            assert_eq!(rebound, 0.);
            if held_ms == 0 {
                assert_eq!((bar, row), (0, 0));
            } else {
                let response =
                    GlassSpring::new(GlassTabLens::default().duration.mul_f64(0.65), 0.25).unwrap();
                let crossing = response.landing_seconds(
                    GlassSpringSample {
                        value: 1.,
                        velocity: 0.,
                    },
                    false,
                );
                let stop = (crossing * hz as f64).ceil() as usize;
                assert_eq!((bar, row), (stop + 1, stop));
            }
        }
    }

    #[test]
    fn regripping_a_cancel_keeps_the_first_return_even_if_paints_were_skipped() {
        let down = Instant::now();
        let up = down + Duration::from_millis(90);
        let at = |ms| up + Duration::from_millis(ms);
        let spring =
            GlassSpring::new(GlassTabLens::default().duration.mul_f64(0.65), 0.25).unwrap();
        for touch in [false, true] {
            for gap in [0, 34, 126, 134, 344, 800] {
                let run = |paint| {
                    let mut s = two_tabs();
                    let pos = s.sample(down, s.style(None)).rect.center();
                    s.begin(0, pos, touch, down);
                    let style = s.style(None);
                    let height = s.sample(up, style).lift;
                    assert!(s.pressure(up).velocity > 0.);
                    s.cancel(up);
                    let from = GlassSpringSample {
                        value: f64::from(height),
                        velocity: 0.,
                    };
                    assert_eq!(s.pressure(up), from);
                    if paint {
                        for ms in (0..gap).step_by(8) {
                            s.sample(at(ms), style);
                        }
                    }
                    let elapsed = Duration::from_millis(gap);
                    let expected = if elapsed.as_secs_f64() >= spring.landing_seconds(from, false) {
                        GlassSpringSample {
                            value: 0.,
                            velocity: 0.,
                        }
                    } else {
                        spring.sample(from.value, 0., 0., elapsed)
                    };
                    assert_eq!(s.pressure(at(gap)), expected);
                    s.begin(0, pos, touch, at(gap));
                    assert_eq!(s.pressure(at(gap)), expected);
                    [0, 8, 30, 90].map(|ms| s.sample(at(gap + ms), style))
                };
                assert_eq!(run(false), run(true));
            }
        }
    }

    #[test]
    fn only_a_landed_stationary_release_can_sleep_before_the_flight_ends() {
        let origin = Instant::now();
        let at = |ms| origin + Duration::from_millis(ms);
        for touch in [false, true] {
            let mut s = two_tabs();
            let style = GlassTabLens::default();
            let pos = s.sample(origin, style).rect.center();
            s.begin(0, pos, touch, origin);
            s.release(at(1));
            assert!(!s.resting_release(at(2)));
            assert!(s.sample(at(70), style).lift > 0.);
            assert!(!s.resting_release(at(70)));
            assert_eq!(s.sample(at(260), style).lift, 0.);
            assert!(s.resting_release(at(260)));
            let mut later = s.press.unwrap();
            later.up = None;
            let turn = later.turn(at(260), s.timing);
            later = later.released(turn, s.timing, 0.65, 0.25);
            s.backing = Some(later);
            assert!(!s.resting_release(at(260)));
            s.backing = None;
            s.shoulder = Some(later);
            assert!(!s.resting_release(at(260)));
            s.shoulder = None;
            // A correction resumes lateral motion even with no pressure.
            s.sync(s.keys.clone(), 1, at(300));
            assert!(!s.resting_release(at(300)));
            let center = s.sample(at(360), style).rect.center().x;
            assert!(center > pos.x && center < s.boxes[1].center().x);
        }
    }

    #[test]
    fn moving_rim_includes_its_corner_without_expanding_the_tab_target() {
        let now = Instant::now();
        let turn = now + Duration::from_millis(90);
        let style = GlassTabLens::default();
        for touch in [false, true] {
            for (dx, dy) in [(0., 0.), (0.25, 0.), (0., 0.25)] {
                let mut s = two_tabs();
                let first = s.boxes[0];
                s.boxes[1].origin.x = first.right();
                s.boxes[1].size.height = px(64.);
                assert_eq!(s.target(point(first.right(), first.center().y)), Some(1));
                assert_eq!(s.target(point(first.center().x, first.bottom())), None);

                s.sample(now, style);
                s.sync(s.keys.clone(), 1, now);
                let rim = s.sample(turn, style).rect;
                let at = point(rim.right() + px(dx), rim.bottom() + px(dy));
                assert_eq!(s.target(at), Some(1));
                s.begin(1, at, touch, turn);
                let grip = s.grip.unwrap();
                assert_eq!(grip.index, 1);
                let caught = dx == 0. && dy == 0.;
                assert_eq!(grip.origin, if caught { rim } else { s.boxes[1] });
            }
        }
    }

    #[test]
    fn sleeping_preserves_regrips_before_and_after_the_flight_deadline() {
        let now = Instant::now();
        let t = |ms| now + Duration::from_millis(ms);
        for resume in [340, 820] {
            let mut sparse = two_tabs();
            let mut dense = two_tabs();
            let style = GlassTabLens::default();
            for s in [&mut sparse, &mut dense] {
                s.boxes[1].origin.x = s.boxes[0].right();
                let pos = s.sample(now, style).rect.center();
                s.begin(0, pos, true, now);
                s.release(t(40));
                s.sample(t(250), style);
                assert!(s.resting_release(t(250)));
            }
            for ms in (260..resume).step_by(10) {
                dense.sample(t(ms), style);
            }
            // The adjacent tab shares the exact edge of the old lens.
            for s in [&mut sparse, &mut dense] {
                let at = point(s.boxes[1].left(), s.boxes[1].center().y);
                s.begin(1, at, true, t(resume));
                assert_eq!(s.grip.unwrap().origin, s.boxes[usize::from(resume == 820)]);
            }
            for elapsed in [0, 7, 19, 70, 300] {
                assert_eq!(
                    sparse.sample(t(resume + elapsed), style),
                    dense.sample(t(resume + elapsed), style)
                );
            }
        }
    }

    #[test]
    fn key_storage_survives_repaints_but_a_new_order_cancels_the_contact() {
        let now = Instant::now();
        let mut s = two_tabs();
        let allocation = s.keys.as_ptr();
        let pos = s.sample(now, GlassTabLens::default()).rect.center();
        s.begin(0, pos, true, now);
        s.sync(["a", "b"].map(Into::into), 0, now);
        assert_eq!(s.keys.as_ptr(), allocation);
        assert!(s.grip.is_some());
        s.sync(["b", "a"].map(Into::into), 1, now);
        assert_eq!(s.keys.as_ptr(), allocation);
        assert_eq!(s.current, 1);
        assert!(s.grip.is_none() && s.boxes.is_empty());
        s.sync(["b", "a", "c"].map(Into::into), 2, now);
        assert_eq!(s.keys, ["b", "a", "c"].map(ElementId::from));
        s.sync(["b"].map(Into::into), 0, now);
        assert_eq!(s.keys, ["b"].map(ElementId::from));
        s.sync([], 0, now);
        assert!(s.keys.is_empty());
    }

    #[test]
    fn touch_clearance_tracks_the_rim_independently_of_label_width() {
        let now = Instant::now();
        let held = now + Duration::from_secs(1);
        let style = GlassTabLens::default();
        for (w, h, extra_w, extra_h) in [
            (66., 36., 22., 20.),
            (130., 36., 22., 20.),
            (102., 54., 22., 20.),
            (48., 21., 16., 14.),
        ] {
            let mut s = two_tabs();
            s.boxes[0].size = size(px(w), px(h));
            let slot = s.sample(now, style).rect;
            s.begin(0, slot.center(), true, now);
            let lens = s.sample(held, style).optical_bounds(style);
            assert_eq!(lens.size, size(px(w + extra_w), px(h + extra_h)));
            assert_eq!(lens.center(), slot.center());
            assert_eq!(s.target(slot.origin - point(px(1.), px(1.))), None);
            // Passing a profile explicitly keeps fractional expansion,
            // including through layout invalidation.
            s.custom_lens = true;
            s.layout([slot].into_iter());
            s.sample(now, style);
            s.begin(0, slot.center(), true, now);
            let bounds = s.sample(held, style).optical_bounds(style);
            assert!((bounds.size.width - px(w * 1.21)).abs() < px(0.001));
            assert!((bounds.size.height - px(h * 1.37)).abs() < px(0.001));
        }
    }

    #[test]
    fn a_touch_switch_reaches_the_moving_grip_without_a_second_trail() {
        let now = Instant::now();
        let ms = |n| now + Duration::from_millis(n);
        let style = GlassTabLens::default();
        for height in [36., 45., 54.] {
            for reverse in [false, true] {
                let mut s = two_tabs();
                for slot in &mut s.boxes {
                    slot.size = size(px(100.), px(height));
                }
                if reverse {
                    s.boxes.reverse();
                }
                let first = s.sample(now, style).rect.center();
                let last = s.boxes[1].center();
                s.begin(1, last, true, now);
                let arrival = (height as u64) * 10 / 3;
                let half = s.sample(ms(arrival / 2), style).rect.center();
                assert_eq!(half.x, (first.x + last.x) * 0.5);
                let turn = point(last.x + (first.x - last.x) * 0.0625, last.y);
                s.track(turn, ms(arrival / 2));
                assert_eq!(s.sample(ms(arrival / 2), style).rect.center(), half);
                let at = ms(arrival);
                let grip = s.grip.unwrap().bounds(&s.boxes, at);
                assert_ne!(grip.center(), last);
                assert!((s.sample(at, style).rect.left() - grip.left()).abs() < px(0.001));
                assert_eq!(s.current, 0);
                assert_eq!(s.finish_action(Some(first), at), Some((0, false)));
            }
        }
    }

    #[test]
    fn fast_touch_switches_keep_unequal_shoulders_inside_the_swept_rail() {
        let now = Instant::now();
        let style = GlassTabLens::default();
        for current in [0, 1] {
            for reverse in [false, true] {
                let mut s = two_tabs();
                s.boxes[0].size = size(px(44.), px(36.));
                s.boxes[1].size = size(px(160.), px(36.));
                let low = s.boxes[0].left();
                let high = s.boxes[1].right();
                if reverse {
                    s.boxes.reverse();
                }
                s.current = current;
                let from = s.sample(now, style).rect;
                let to = s.boxes[1 - current];
                s.begin(1 - current, to.center(), true, now);
                assert_eq!(s.sample(now, style).rect, from);
                for t in (1..400).step_by(4) {
                    let rect = s.sample(now + Duration::from_millis(t), style).rect;
                    assert!(rect.left() >= low && rect.right() <= high);
                }
                assert_eq!(s.sample(now + Duration::from_secs(1), style).rect, to);
            }
        }
    }

    #[test]
    fn a_widening_switch_shares_the_sweep_and_can_be_caught_at_lift() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        let style = GlassTabLens::default();
        for first in [0, 2] {
            let mut state = Motion {
                current: first,
                keys: vec!["a".into(), "b".into(), "c".into()],
                boxes: [(0., 66.), (66., 130.), (196., 66.)]
                    .map(|(x, width)| Bounds::new(point(px(x), px(0.)), size(px(width), px(36.))))
                    .to_vec(),
                ..Motion::default()
            };
            let middle = state.boxes[1].center();
            let last = state.boxes[2 - first].center();
            state.sample(start, style);
            state.begin(1, middle, true, start);
            assert_eq!(state.sample(at(72), style).spread, px(0.));
            for (index, (ms, dx)) in STROKE.into_iter().enumerate() {
                let sign = if first == 0 { 1. } else { -1. };
                let p = middle + point(px(sign * dx), px(0.));
                state.track(p, at(ms));
                if index == 5 {
                    let moving = state.sample(at(ms), style);
                    assert!(moving.spread > px(0.));
                    let budget = state.elasticity.sweep * f32::from(moving.rect.size.width);
                    let used = moving.rect.size.width * moving.strain + moving.spread;
                    assert!(f32::from(used) <= budget + 0.001);
                    let plain = Frame {
                        spread: px(0.),
                        ..moving
                    }
                    .optical_bounds(style);
                    let wide = moving.optical_bounds(style);
                    assert!(wide.size.width > plain.size.width);
                    assert!((wide.center().x - plain.center().x).abs() < px(0.001));
                    assert_eq!(wide.center().y, plain.center().y);
                    assert_eq!(state.target(last), Some(2 - first));
                }
            }
            let up = at(260);
            state.track(last, up);
            let before = state.sample(up, style);
            assert!(before.spread > px(0.));
            assert_eq!(state.finish_action(Some(last), up), Some((2 - first, true)));
            state.sync(state.keys.clone(), 2 - first, up);
            let released = state.sample(up, style);
            assert_eq!(released.optical_bounds(style), before.optical_bounds(style));
            let caught = state.sample(at(268), style);
            assert!(caught.spread > px(0.));
            state.begin(2 - first, caught.rect.center(), true, at(268));
            let again = state.sample(at(268), style);
            assert_eq!(again.optical_bounds(style), caught.optical_bounds(style));
            assert_eq!(state.sample(at(1100), style).spread, px(0.));
        }
    }

    #[test]
    fn shoulder_spread_requires_a_live_touch_and_available_sweep() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        let spread = |touch: bool, custom: bool, moving: bool, resizing: bool, sweep: f32| {
            let mut s = two_tabs();
            s.custom_lens = custom;
            s.elasticity.sweep = sweep;
            if !resizing {
                s.elasticity.duration = Duration::ZERO;
            }
            let mut style = GlassTabLens::default();
            if !moving {
                style.duration = Duration::ZERO;
            }
            s.sample(start, style);
            let p = s.boxes[1].center();
            s.begin(1, p, touch, start);
            for (ms, dx) in STROKE.into_iter().take(5) {
                s.track(p - point(px(dx), px(0.)), at(ms));
            }
            s.sample(at(160), style).spread
        };
        assert!(spread(true, false, true, true, 0.10) > px(0.));
        assert_eq!(spread(false, false, true, true, 0.10), px(0.));
        assert_eq!(spread(true, true, true, true, 0.10), px(0.));
        assert_eq!(spread(true, false, false, true, 0.10), px(0.));
        assert_eq!(spread(true, false, true, false, 0.10), px(0.));
        assert_eq!(spread(true, false, true, true, 0.), px(0.));
    }

    #[test]
    fn shorter_selections_unload_more_slowly_after_holding_another_tab() {
        let start = Instant::now();
        let up = start + Duration::from_secs(1);
        let style = GlassTabLens::default();
        let after = |height, custom, cancel| {
            let mut s = two_tabs();
            s.custom_lens = custom;
            s.boxes[1].size.height = px(height);
            s.sample(start, style);
            let at = s.boxes[1].center();
            s.begin(1, at, true, start);
            let held = s.sample(up, style);
            assert_eq!(held.lift, 1.);
            if cancel {
                s.cancel(up);
            } else {
                assert_eq!(s.finish_action(Some(at), up), Some((1, true)));
                s.sync(s.keys.clone(), 1, up);
            }
            assert_eq!(s.sample(up, style), held);
            let frame = s.sample(up + Duration::from_millis(75), style);
            assert_eq!(frame.lift, frame.width_lift);
            frame.lift
        };
        let heights = [36., 40., 44., 54.].map(|h| after(h, false, false));
        assert!(heights[0] > heights[1] && heights[1] > heights[2]);
        assert_eq!(heights[2], heights[3]);
        assert_eq!(after(36., true, false), after(54., true, false));
        assert_eq!(after(36., false, true), after(54., false, true));
        assert!(after(36., true, false) < heights[3]);
    }

    #[test]
    fn timing_changes_rebuild_the_held_lift_without_retiming_a_release() {
        let down = Instant::now();
        let at = |ms| down + Duration::from_millis(ms);
        let bits = |s: GlassSpringSample| [s.value.to_bits(), s.velocity.to_bits()];
        for touch in [false, true] {
            let mut s = two_tabs();
            let mut style = GlassTabLens::default();
            let pos = s.sample(down, style).rect.center();
            s.begin(0, pos, touch, down);
            // Include sub-microsecond offsets at which rounding the scaled
            // duration differently would change both value and derivative.
            for (ms, ns) in [
                (8, 350_000_000),
                (25, 245_000_013),
                (36, 245_000_013),
                (45, 290_501_991),
                (65, 350_000_000),
            ] {
                style.duration = Duration::from_nanos(ns);
                let now = at(ms);
                s.sample(now, style);
                let wave = GlassSpring::new(style.duration.mul_f64(0.65), 0.25).unwrap();
                let expected = wave.sample(0., 1., 0., now - down);
                assert_eq!(bits(s.pressure(now)), bits(expected));
            }
            s.release(at(80));
            let release = s.press.unwrap().up.unwrap();
            style.duration = Duration::from_millis(220);
            for ms in [80, 91, 105, 140] {
                let now = at(ms);
                s.sample(now, style);
                assert_eq!(bits(s.pressure(now)), bits(release.sample(now).unwrap()));
            }
            style.duration = Duration::ZERO;
            assert_eq!(s.sample(at(141), style).lift, 0.);
            assert!(s.leg.is_none());
            s.begin(0, pos, touch, at(142));
            style.duration = Duration::from_millis(350);
            s.sample(at(163), style);
            let wave = GlassSpring::new(style.duration.mul_f64(0.65), 0.25).unwrap();
            let expected = wave.sample(0., 1., 0., at(163) - at(142));
            assert_eq!(bits(s.pressure(at(163))), bits(expected));
        }
    }

    #[test]
    fn a_moving_lift_branches_from_one_full_precision_turn_even_between_paints() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        let style = GlassTabLens::default();
        for ms in [45, 71, 72, 73, 109, 180, 254, 840] {
            let mut s = two_tabs();
            let origin = s.sample(start, style).rect.center();
            s.begin(0, origin, true, start);
            if ms == 840 {
                // The visible hold has slept, but its f64 clock still runs.
                s.sample(at(720), style);
                assert!(s.leg.is_none());
            }
            let up = at(ms);
            s.track(
                origin + point(px(28.), px(0.)),
                up - Duration::from_millis(18),
            );
            let incoming = s.press.unwrap();
            let turn = at(ms.max(72));
            let expected = incoming.sample(turn, s.timing.lift);
            let before = crate::spring::before_turn(turn);
            // Windows can report zero elapsed time for adjacent ticks in
            // reverse order. Require a sample on the actual incoming branch.
            assert!(before.checked_duration_since(turn).is_none());
            s.release(up);
            for axis in [s.press, s.shoulder, s.backing] {
                let axis = axis.unwrap();
                assert_eq!(axis.sample(turn, s.timing.lift), expected);
                assert_eq!(
                    axis.sample(before, s.timing.lift),
                    incoming.sample(before, s.timing.lift)
                );
            }
        }
    }

    #[test]
    fn a_second_contact_catches_both_axes_on_the_inset_rail() {
        let now = Instant::now();
        let at = |ms| now + Duration::from_millis(ms);
        let style = GlassTabLens::default();
        for from in [0, 1] {
            for cancel in [false, true] {
                let mut s = two_tabs();
                for (i, rect) in s.boxes.iter_mut().enumerate() {
                    rect.origin.x = px(94. * i as f32);
                    rect.size = size(px(94.), px(36.));
                }
                s.current = from;
                let start = s.sample(now, style).rect.center();
                let end = s.boxes[1 - from].center();
                s.begin(from, start, true, now);
                for (ms, dx) in STROKE {
                    s.track(
                        start + point(px(if from == 0 { dx } else { -dx }), px(0.)),
                        at(ms),
                    );
                }
                s.finish_action(Some(end), at(254));
                s.sync(s.keys.clone(), 1 - from, at(254));
                let caught = s.sample(at(344), style);
                assert!(caught.lift > caught.width_lift && caught.width_lift > 0.);
                s.begin(1 - from, end, true, at(344));
                assert_eq!(s.sample(at(344), style), caught);
                let up = s.sample(at(376), style);
                if cancel {
                    s.cancel(at(376))
                } else {
                    // The second tap ends before minimum lift. Even at one
                    // turn timestamp the layers now have distinct velocities.
                    let turn = at(416);
                    let points = |s: &Motion| {
                        [s.press, s.shoulder, s.backing]
                            .map(|p| p.unwrap().sample(turn, s.timing.lift))
                    };
                    let incoming = points(&s);
                    assert_ne!(incoming[0], incoming[1]);
                    assert_ne!(incoming[0], incoming[2]);
                    s.release(at(376));
                    assert_eq!(points(&s), incoming);
                }
                assert_eq!(s.sample(at(376), style), up);
                let still = s.sample(at(1200), style);
                assert_eq!(still.optical_bounds(style), s.boxes[1 - from]);
                assert!(s.shoulder.is_none());
            }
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
        let held = now + Duration::from_millis(420);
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
    fn compact_pointer_keeps_flat_labels_still_without_retiming_the_dock() {
        let lens = GlassTabLens::default();
        let flat = lens.for_landing(Landing::Flat, true);
        assert_eq!(flat.magnification, 1.);
        assert_eq!(flat.duration, Duration::from_millis(245));
        let dock = Landing::Dock {
            radius: px(8.),
            opaque: false,
        };
        for unchanged in [
            lens.for_landing(dock, true),
            lens.for_landing(Landing::Flat, false),
        ] {
            assert_eq!(unchanged.duration, lens.duration);
            assert_eq!(unchanged.magnification, lens.magnification);
        }
        let disabled = GlassTabLens {
            duration: Duration::ZERO,
            ..lens
        };
        assert!(disabled.for_landing(Landing::Flat, true).duration.is_zero());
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
            s.begin(index, start, false, now);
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
    fn plate_and_lens_release_together_after_a_long_hold_or_cancellation() {
        let now = Instant::now();
        let up = now + Duration::from_secs(1);
        let style = GlassTabLens::default();
        let bar = Bounds::new(point(px(4.), px(0.)), size(px(236.), px(44.)));
        for cancel in [false, true] {
            let mut s = two_tabs();
            let start = s.sample(now, style).rect.center();
            s.begin(0, start, true, now);
            assert_eq!(s.plate(bar, now), bar);
            s.sample(up, style);
            let held = s.plate(bar, up);
            assert_eq!(held.size.height, px(47.));
            assert_eq!(held.center(), bar.center());
            if cancel {
                s.cancel(up);
            } else {
                s.release(up);
            }
            assert_eq!(s.plate(bar, up), held);
            let mid = up + Duration::from_millis(60);
            let lens = s.sample(mid, style);
            assert!(lens.lift > 0. && lens.lift < 1.);
            assert_eq!(
                s.plate(bar, mid).size.height,
                bar.size.height + px(3.) * lens.lift
            );
            assert_eq!(s.plate(bar, up + Duration::from_millis(150)), bar);
            // Re-gripping during either return must also catch the bar.
            let height = s.plate(bar, mid).size.height;
            s.begin(0, start, true, mid);
            assert_eq!(s.plate(bar, mid).size.height, height);
        }
    }

    #[test]
    fn touch_loads_the_plate_in_both_directions_without_changing_the_hits() {
        let now = Instant::now();
        let ms = |n| now + Duration::from_millis(n);
        let style = GlassTabLens::default();
        let bar = Bounds::new(point(px(4.), px(0.)), size(px(236.), px(52.)));
        for (i, sign) in [(0, -1.), (1, 1.)] {
            let mut s = two_tabs();
            s.current = i;
            let home = s.sample(now, style);
            let start = home.rect.center();
            s.begin(i, start, true, now);
            s.sample(ms(700), style);
            let pull = |x| start + point(px(sign * x), px(0.));
            s.track(pull(20.), ms(710));
            let early = (s.sample(ms(730), style).rect.center().x - start.x) * sign;
            assert!(early > px(0.) && early < px(0.4));
            s.track(pull(80.), ms(740));
            let stretch = s.pull.unwrap().plate(ms(820), bar, px(3.));
            assert!(
                stretch.size.width > bar.size.width + px(1.)
                    && stretch.size.height < bar.size.height
            );
            assert!((stretch.center().x - bar.center().x) * sign > px(0.));
            assert_eq!(s.target(pull(80.)), None);
            assert_eq!(s.target(start), Some(i));
            let shown = s.sample(ms(1400), style);
            let late = (shown.rect.center().x - start.x) * sign;
            assert!(late > px(2.4) && late <= px(2.75));
            assert_eq!(shown.rect.size, home.rect.size);
            assert!(!s.pull.unwrap().moving(ms(1400)));
            let before = s.pull.unwrap().plate(ms(1400), bar, px(3.));
            s.cancel(ms(1400));
            assert_eq!(s.pull.unwrap().plate(ms(1400), bar, px(3.)), before);
            let rebound = s.pull.unwrap().plate(ms(1460), bar, px(3.));
            assert!(rebound.size.width < bar.size.width && rebound.size.height > bar.size.height);
            assert_eq!(s.sample(ms(2200), style), home);
            assert!(s.pull.is_none());
        }
    }

    #[test]
    fn unequal_tabs_resize_from_the_visible_width_and_pin_the_outer_edge() {
        let now = Instant::now();
        let ms = |n| now + Duration::from_millis(n);
        let style = GlassTabLens::default();
        for reverse in [false, true] {
            let mut s = two_tabs();
            let short = Bounds::new(point(px(8.), px(4.)), size(px(52.), px(44.)));
            let long = Bounds::new(point(px(60.), px(4.)), size(px(158.), px(44.)));
            s.boxes = if reverse {
                vec![long, short]
            } else {
                vec![short, long]
            };
            s.current = usize::from(!reverse);
            s.sample(now, style);
            s.begin(s.current, long.center(), true, now);
            s.sample(ms(700), style);
            let middle = point(px(86.5), short.center().y);
            s.track(middle, ms(710));
            assert_eq!(s.sample(ms(710), style).rect.size.width, px(158.));
            let turning = s.sample(ms(770), style);
            assert!(turning.rect.size.width > px(105.) && turning.rect.size.width < px(158.));
            s.track(long.center(), ms(770));
            assert_eq!(
                s.sample(ms(770), style).rect.size.width,
                turning.rect.size.width
            );
            // The fast reversal leaves a fraction of a point of travel
            // after the label already fits. The follower can take 1.9 periods.
            let late = s.sample(ms(1110), style).rect;
            assert_eq!(late.size, long.size);
            assert!((late.left() - long.left()).abs() < px(0.025));
            assert_eq!(s.sample(ms(1180), style).rect, long);
            s.track(middle, ms(1190));
            assert_eq!(s.sample(ms(1490), style).rect.size.width, px(105.));
            s.track(short.center(), ms(1570));
            for n in (1570..1980).step_by(5) {
                let frame = s.sample(ms(n), style);
                assert!(
                    frame.rect.left() >= short.left() && frame.rect.left() < short.left() + px(0.5)
                );
                if n < 1870 {
                    assert!(frame.rect.size.width >= short.size.width);
                } else {
                    // Width lands within 300 ms. The critical follower
                    // can still be closing the final fraction of a point.
                    assert_eq!(frame.rect.size, short.size);
                }
            }
            assert_eq!(s.sample(ms(1980), style).rect, short);
            assert_eq!(s.current, usize::from(!reverse));
            assert_eq!(
                s.finish(Some(short.center()), ms(1990)),
                Some(usize::from(reverse))
            );
            s.sync(s.keys.clone(), usize::from(reverse), ms(1990));
            assert_eq!(s.sample(ms(1990), style).rect, short);
        }
    }

    #[test]
    fn fast_reversals_cannot_coast_past_a_locked_edge() {
        let now = Instant::now();
        let style = GlassTabLens::default();
        let mut s = two_tabs();
        s.elasticity.edge_travel = px(0.);
        let start = s.sample(now, style).rect.center();
        s.begin(0, start, true, now);
        let mut at = now + Duration::from_secs(1);
        s.sample(at, style);
        for dx in [30., 70., 105., 145., 85., 35., -20.] {
            s.track(start + point(px(dx), px(0.)), at);
            let stop = if dx < 0. || dx > 118. { 180 } else { 24 };
            for n in (0..stop).step_by(4) {
                let rect = s.sample(at + Duration::from_millis(n), style).rect;
                assert!(rect.left() >= s.boxes[0].left() && rect.right() <= s.boxes[1].right());
                assert!(s.pull.is_none());
            }
            at += Duration::from_millis(stop);
        }
    }

    #[test]
    fn width_and_pull_do_not_depend_on_paints_between_inputs() {
        let now = Instant::now();
        let ms = |n| now + Duration::from_millis(n);
        let style = GlassTabLens::default();
        let run = |step: usize| {
            let mut s = two_tabs();
            let start = s.sample(now, style).rect.center();
            s.begin(0, start, true, now);
            for (t, dx) in [(700, 65.), (780, 190.), (860, 50.)] {
                s.track(start + point(px(dx), px(0.)), ms(t));
                for n in (t..t + 80).step_by(step) {
                    s.sample(ms(n), style);
                }
            }
            let frame = s.sample(ms(940), style);
            let plate = s.pull.unwrap().plate(ms(940), s.boxes[1], px(3.));
            let reduced = s.sample(
                ms(945),
                GlassTabLens {
                    duration: Duration::ZERO,
                    ..style
                },
            );
            assert_eq!(reduced.rect, s.boxes[0]);
            assert!(s.pull.is_none());
            (frame, plate)
        };
        assert_eq!(run(8), run(80));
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
        assert_eq!(rested.rect.center(), at);
        let lag = at.x - moving.rect.center().x;
        // The finger is moving faster than the lens after 32 ms. Both
        // ports admit 3 * 0.032 * (12 / 0.04) * (1 - exp(-1)) points.
        assert!((lag - px(18.205)).abs() < px(0.001));
        assert_eq!(rested.stretch, 0.);
        let a = moving.optical_bounds(style);
        let b = rested.optical_bounds(style);
        assert!((a.center().x - moving.rect.center().x).abs() < px(0.001));
        assert_eq!(b.center(), at);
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
    fn an_edge_release_moves_only_the_raised_rim() {
        let now = Instant::now();
        let at = |ms| now + Duration::from_millis(ms);
        let style = GlassTabLens::default();
        for height in [36., 54.] {
            for reversed in [false, true] {
                for index in [0, 1] {
                    let mut s = two_tabs();
                    for (i, b) in s.boxes.iter_mut().enumerate() {
                        b.origin.x = px(i as f32 * 94.);
                        b.size = size(px(94.), px(height));
                    }
                    if reversed {
                        s.boxes.reverse();
                    }
                    let from = s.boxes[index].center();
                    let end = s.boxes[1 - index].center();
                    let sign = if end.x > from.x { 1. } else { -1. };
                    s.current = index;
                    s.sample(now, style);
                    s.begin(index, from, true, now);
                    for (ms, dx) in STROKE {
                        s.track(from + point(px(sign * dx), px(0.)), at(ms));
                    }
                    let before = s.sample(at(254), style);
                    assert_eq!(s.finish_action(Some(end), at(254)), Some((1 - index, true)));
                    s.sync(s.keys.clone(), 1 - index, at(254));
                    assert_eq!(s.sample(at(254), style), before);
                    let peak = s.sample(at(284), style);
                    let glass = peak.optical_bounds(style);
                    let centered = Frame {
                        lean: 0.,
                        coast: px(0.),
                        ..peak
                    }
                    .optical_bounds(style);
                    assert_eq!(glass.size, centered.size);
                    assert_eq!(glass.top(), centered.top());
                    let distance = (glass.center().x - centered.center().x) * sign;
                    assert!(distance > px(2.));
                    assert!(glass.left() <= peak.rect.left() + px(0.001));
                    assert!(glass.right() >= peak.rect.right() - px(0.001));
                    assert_eq!(s.target(end), Some(1 - index));
                    let outside = end + point(px(48. * sign), px(0.));
                    assert_eq!(s.target(outside), None);
                    // The second contact samples the existing pulse once.
                    s.begin(1 - index, end, true, at(284));
                    assert_eq!(s.sample(at(284), style), peak);
                    let faded = s.sample(at(394), style);
                    assert!(faded.lean.abs() < peak.lean.abs());
                    assert_eq!(s.sample(at(600), style).lean, 0.);
                }
            }
        }
    }

    #[test]
    fn the_optical_stop_outlasts_the_rolling_shoulders_and_keeps_its_own_clock() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        let style = GlassTabLens::default();
        let run = |sign: f32, paint: bool, edge: f32, explicit: bool| {
            let mut s = two_tabs();
            for (i, slot) in s.boxes.iter_mut().enumerate() {
                slot.origin.x = px(94. * i as f32);
                slot.size = size(px(94.), px(54.));
            }
            s.elasticity.edge_travel = px(edge);
            s.custom_lens = explicit;
            let from = usize::from(sign < 0.);
            let to = 1 - from;
            s.current = from;
            let origin = s.sample(start, style).rect.center();
            let target = s.boxes[to].center();
            s.begin(from, origin, true, start);
            for (ms, dx) in STROKE {
                s.track(origin + point(px(sign * dx), px(0.)), at(ms));
                if paint {
                    s.sample(at(ms), style);
                }
            }
            assert_eq!(s.finish_action(Some(target), at(254)), Some((to, true)));
            s.sync(s.keys.clone(), to, at(254));
            if paint {
                for ms in (254..429).step_by(5) {
                    let frame = s.sample(at(ms), style);
                    assert!(frame.coast.abs() <= px(edge.min(1.75)));
                    assert_eq!(s.target(target), Some(to));
                }
            }
            let peak = s.sample(at(429), style);
            if explicit || edge == 0. {
                assert_eq!(peak.coast, px(0.));
            } else {
                assert_eq!(peak.coast, px(sign * edge.min(1.75)));
                let shift = s.lean.unwrap();
                assert_eq!(shift.coast(at(254)), px(0.));
                assert_eq!(shift.coast(at(604)), px(0.));
                assert!((shift.coast(at(304)) - shift.coast(at(554))).abs() < px(0.001));
                assert!(s.shoulder.is_some());
                let held = peak.optical_bounds(style);
                s.begin(to, target, true, at(429));
                assert_eq!(s.sample(at(429), style).optical_bounds(style), held);
                // A second release cannot restart the visible offset at zero.
                s.track(target - point(px(4. * sign), px(0.)), at(439));
                let before = s.sample(at(439), style);
                s.release(at(439));
                assert_eq!(s.sample(at(439), style).coast, before.coast);
            }
            let settled = s.sample(at(1200), style);
            assert_eq!(settled.optical_bounds(style), s.boxes[to]);
            peak
        };
        for sign in [1., -1.] {
            for edge in [0., 0.5, 2.75] {
                for custom in [true, false] {
                    assert_eq!(
                        run(sign, false, edge, custom),
                        run(sign, true, edge, custom)
                    );
                }
            }
        }
    }

    #[test]
    fn release_lean_depends_on_the_physical_end_and_the_active_contact() {
        let start = Instant::now();
        let up = start + Duration::from_secs(1);
        let style = GlassTabLens::default();
        let hold = |index: usize, touch, cancel, custom, edge| {
            let mut s = two_tabs();
            let last = Bounds::new(point(px(240.), px(4.)), size(px(120.), px(44.)));
            s.boxes.push(last);
            s.keys.push("c".into());
            s.custom_lens = custom;
            s.elasticity.edge_travel = px(edge);
            s.sample(start, style);
            let end = s.boxes[index].center();
            s.begin(index, end, touch, start);
            s.sample(up, style);
            if cancel {
                s.cancel(up);
            } else {
                s.release(up);
            }
            s.sample(up + Duration::from_millis(30), style).lean
        };
        assert!(hold(2, true, false, false, 2.75) > 0.);
        assert_eq!(hold(1, true, false, false, 2.75), 0.);
        assert_eq!(hold(2, false, false, false, 2.75), 0.);
        assert_eq!(hold(2, true, true, false, 2.75), 0.);
        assert_eq!(hold(2, true, false, true, 2.75), 0.);
        assert_eq!(hold(2, true, false, false, 0.), 0.);
    }

    #[test]
    fn changing_layout_or_disabling_motion_discards_the_lean() {
        let now = Instant::now();
        let up = now + Duration::from_secs(1);
        let style = GlassTabLens::default();
        for reset in [false, true] {
            let mut s = two_tabs();
            s.sample(now, style);
            let end = s.boxes[1].center();
            s.begin(1, end, true, now);
            s.sample(up, style);
            s.release(up);
            assert!(s.lean.is_some());
            if reset {
                let mut boxes = s.boxes.clone();
                boxes[1].size.width += px(1.);
                s.layout(boxes.into_iter());
            } else {
                s.sample(
                    up,
                    GlassTabLens {
                        duration: Duration::ZERO,
                        ..style
                    },
                );
            }
            assert!(s.lean.is_none());
            assert_eq!(s.sample(up + Duration::from_millis(25), style).lean, 0.);
        }
    }

    #[test]
    fn a_flick_at_either_stop_compresses_then_releases_the_rim() {
        let now = Instant::now();
        let at = |ms| now + Duration::from_millis(ms);
        let style = GlassTabLens::default();
        for from in [0, 1] {
            for paint in [false, true] {
                let mut s = two_tabs();
                for (i, tab) in s.boxes.iter_mut().enumerate() {
                    tab.origin.x = px(94. * i as f32);
                    tab.size = size(px(94.), px(54.));
                }
                s.current = from;
                let start = s.sample(now, style).rect.center();
                let end = s.boxes[1 - from].center();
                let sign = if from == 0 { 1. } else { -1. };
                s.begin(from, start, true, now);
                for (ms, dx) in STROKE {
                    s.track(start + point(px(sign * dx), px(0.)), at(ms));
                    if paint {
                        s.sample(at(ms), style);
                    }
                }
                let up = at(254);
                let held = s.sample(up, style);
                assert_eq!(s.finish_action(Some(end), up), Some((1 - from, true)));
                s.sync(s.keys.clone(), 1 - from, up);
                assert_eq!(s.sample(up, style), held);
                let recoil = s.recoil.expect("a moving release at a stop");
                assert!(recoil.sample(at(294)).unwrap().1 > 0.);
                assert!(recoil.sample(at(344)).unwrap().1 < 0.);
                assert!(recoil.sample(at(421)).is_none());
                let arrival = s.sample(at(294), style);
                let return_frame = s.sample(at(344), style);
                assert!(arrival.flatten > arrival.strain);
                assert!(return_frame.flatten < return_frame.strain);
                for f in [arrival, return_frame] {
                    assert!(f.strain > 0.08 && f.strain <= s.elasticity.sweep);
                    assert_eq!(f.rect.size, held.rect.size);
                    assert_eq!(s.target(end), Some(1 - from));
                }
                // The backing is already closer to rest than the rim.
                let bar = s.boxes[0];
                let rise = s.plate(bar, at(344)).size.height - bar.size.height;
                assert!(rise < s.elasticity.plate_travel * return_frame.lift);
                s.begin(1 - from, end, true, at(344));
                assert_eq!(s.sample(at(344), style), return_frame);
                // A new style must not restart the old pulse, even
                // with no intervening paint after the re-grip.
                let slower = GlassTabLens {
                    duration: style.duration * 2,
                    ..style
                };
                let later = s.sample(at(435), slower);
                assert!(later.strain < 0.01);
                s.cancel(at(436));
                let settled = s.sample(at(1200), style);
                assert!(s.recoil.is_none());
                assert_eq!(settled.optical_bounds(style), s.boxes[1 - from]);
            }
        }
    }

    #[test]
    fn partial_edge_compression_preserves_height_without_changing_the_sweep() {
        let now = Instant::now();
        let style = GlassTabLens::default();
        let stroke = |load, energy, custom| {
            let mut s = two_tabs();
            s.custom_lens = custom;
            let origin = s.sample(now, style).rect.center();
            s.begin(0, origin, true, now);
            let held = now + Duration::from_secs(1);
            s.sample(held, style);
            s.recoil = Some(Recoil {
                start: held,
                period: style.duration,
                load,
                energy,
                edge: 1.,
            });
            s.sample(held + Duration::from_millis(60), style)
        };
        let automatic = stroke(0., 0.25, false);
        let explicit = stroke(0., 0.25, true);
        assert!(automatic.strain > 0.);
        assert_eq!(automatic.strain, explicit.strain);
        assert_eq!(automatic.flatten, explicit.flatten * 0.5);
        for (load, energy) in [(0., 0.5), (1., 0.25), (1., 0.9)] {
            let automatic = stroke(load, energy, false);
            let explicit = stroke(load, energy, true);
            assert_eq!(automatic.strain, explicit.strain);
            assert_eq!(automatic.flatten, explicit.flatten);
        }
    }

    #[test]
    fn a_new_layout_drops_the_old_edge_pulse_before_the_next_touch() {
        let mut s = two_tabs();
        let now = Instant::now();
        let style = GlassTabLens::default();
        let start = s.sample(now, style).rect.center();
        let up = now + Duration::from_millis(140);
        s.begin(0, start, true, now);
        s.track(s.boxes[1].center(), up - Duration::from_millis(15));
        s.finish(Some(s.boxes[1].center()), up);
        let mut boxes = s.boxes.clone();
        s.layout(boxes.iter().copied());
        assert!(s.recoil.is_some());
        boxes[1].size.width += px(12.);
        s.layout(boxes.into_iter());
        assert_eq!(s.pending_selection, Some(1));
        assert!(s.recoil.is_none());
        s.sync(s.keys.clone(), 1, up);
        s.sample(up, style);
        s.begin(1, s.boxes[1].center(), true, up);
        let frame = s.sample(up + Duration::from_millis(45), style);
        assert_eq!((frame.strain, frame.flatten), (0., 0.));
    }

    #[test]
    fn paused_cancelled_and_pointer_releases_do_not_launch_edge_pulses() {
        let now = Instant::now();
        let style = GlassTabLens::default();
        for (touch, cancel, pause) in [
            (false, false, 0),
            (true, true, 0),
            (true, false, 400),
            (true, false, 0),
        ] {
            let mut s = two_tabs();
            let start = s.sample(now, style).rect.center();
            let end = s.boxes[1].center();
            s.begin(0, start, touch, now);
            s.track(
                start + point(px(12.), px(0.)),
                now + Duration::from_millis(90),
            );
            s.track(end, now + Duration::from_millis(130));
            let up = now + Duration::from_millis(140 + pause);
            s.finish((!cancel).then_some(end), up);
            assert_eq!(s.recoil.is_some(), touch && !cancel && pause == 0);
            let still = s.sample(
                up,
                GlassTabLens {
                    duration: Duration::ZERO,
                    ..style
                },
            );
            assert_eq!(still.optical_bounds(style), still.rect);
            assert!(s.recoil.is_none());
        }
    }

    #[test]
    fn touch_turns_keep_signed_motion_but_widen_in_both_directions() {
        let now = Instant::now();
        let ms = |n| now + Duration::from_millis(n);
        let style = GlassTabLens::default();
        for reverse in [false, true] {
            let mut s = two_tabs();
            if reverse {
                s.boxes.reverse();
                s.current = 1;
            }
            let start = s.sample(now, style).rect.center();
            s.begin(s.current, start, true, now);
            let rest = s.sample(ms(700), style).optical_bounds(style);
            let at = |x| start + point(px(x), px(0.));
            s.track(at(40.), ms(710));
            let forward = s.sample(ms(742), style);
            assert!(forward.stretch > 0. && s.velocity > 0.);
            let wide = forward.optical_bounds(style);
            assert!(
                wide.size.width > rest.size.width + px(4.) && wide.size.height < rest.size.height
            );
            // Two packets may share a timestamp. Both positions matter,
            // but neither should teleport the optical shape.
            s.track(at(25.), ms(742));
            s.track(at(0.), ms(742));
            let turn = s.sample(ms(742), style);
            assert!(s.velocity < 0.);
            assert_eq!(turn.stretch, forward.stretch);
            assert_eq!(turn.strain, forward.strain);
            let back = s.sample(ms(774), style);
            assert!(back.stretch < 0. && back.strain > 0.);
            let returning = back.optical_bounds(style);
            assert!(
                returning.size.width > rest.size.width && returning.size.height < rest.size.height
            );
            assert!((returning.center().x - back.rect.center().x).abs() < px(0.001));
            assert_eq!(s.target(start), Some(s.current));
            assert_eq!(s.sample(ms(1100), style).optical_bounds(style), rest);
            assert!(s.sweep.is_none());
        }
    }

    #[test]
    fn matched_touch_sweeps_share_their_trail_and_outline() {
        let now = Instant::now();
        let style = GlassTabLens::default();
        let sweep = |index: usize, step: f32, elasticity: f32| {
            let mut s = two_tabs();
            s.boxes[1].size.width = s.boxes[0].size.width;
            s.elasticity.sweep = elasticity;
            s.current = index;
            let sign = if index == 0 { 1. } else { -1. };
            let start = s.sample(now, style).rect.center();
            s.begin(index, start, true, now);
            let held = now + Duration::from_secs(1);
            let rest = s.sample(held, style).optical_bounds(style);
            let at = |i| start + point(px(sign * step * i as f32), px(0.));
            // The Web replay uses twelve 60 Hz packets at each speed.
            for i in 1..=12 {
                s.track(at(i), held + Duration::from_secs_f64(f64::from(i) / 60.));
            }
            let frame = s.sample(held + Duration::from_millis(200), style);
            let visual = frame.optical_bounds(style);
            let lag = (at(12).x - frame.rect.center().x) * sign;
            assert!(lag > px(4. * step) && lag < px(5. * step), "{lag:?}");
            assert!(frame.stretch * sign > 0.);
            assert!(visual.size.width > rest.size.width && visual.size.height < rest.size.height);
            assert_eq!(s.target(at(12)), Some(1 - index));
            assert_eq!(s.current, index);
            (visual.size, lag)
        };
        for amount in [0., GlassTabElasticity::default().sweep] {
            let mut width = px(0.);
            for step in [6., 9.] {
                let (right, lag) = sweep(0, step, amount);
                let (left, return_lag) = sweep(1, step, amount);
                assert_eq!(right, left);
                assert!((lag - return_lag).abs() < px(0.001));
                assert!(right.width > width);
                width = right.width;
            }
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
            assert_eq!(s.finish(Some(start + point(px(75.), px(0.))), up), Some(1));
            s.sync(s.keys.clone(), 1, up);
            assert_eq!(s.sample(up, style).rect, at.rect);
            let x = s.sample(up + Duration::from_millis(40), style).rect.left();
            assert!(at.rect.left() < x && x < s.boxes[1].left());
            x
        };
        assert!(release(0) > release(400) + px(6.));
    }

    #[test]
    fn a_touch_lands_from_the_stroke_even_if_its_paints_and_binding_are_late() {
        let now = Instant::now();
        let at = |ms| now + Duration::from_millis(ms);
        let style = GlassTabLens::default();
        for (from, sign) in [(0, 1.), (1, -1.)] {
            for cancel in [false, true] {
                let mut painted = two_tabs();
                let mut queued = two_tabs();
                for s in [&mut painted, &mut queued] {
                    s.current = from;
                    let start = s.sample(now, style).rect.center();
                    s.begin(from, start, true, now);
                }
                let start = painted.boxes[from].center();
                for (ms, dx) in STROKE {
                    let pos = start + point(px(dx * sign), px(0.));
                    painted.track(pos, at(ms));
                    queued.track(pos, at(ms));
                    painted.sample(at(ms), style);
                }
                let up = at(254);
                let held = painted.sample(up, style);
                assert!((held.rect.center().x - start.x) * sign > px(50.));
                for (s, delay) in [(&mut painted, 0), (&mut queued, 16)] {
                    if cancel {
                        assert_eq!(s.finish(None, up), None);
                        assert_eq!(s.velocity, 0.);
                    } else {
                        let end = start + point(px(94. * sign), px(0.));
                        assert_eq!(s.finish(Some(end), up), Some(1 - from));
                        assert!(s.velocity * f64::from(sign) > 0.);
                        s.sync(s.keys.clone(), 1 - from, at(254 + delay));
                    }
                    assert_eq!(s.leg.unwrap().1.rect, held.rect);
                }
                for ms in [270, 304, 394, 514, 1000] {
                    assert_eq!(queued.sample(at(ms), style), painted.sample(at(ms), style));
                }
                let destination = if cancel { from } else { 1 - from };
                assert_eq!(queued.last.unwrap().rect, queued.boxes[destination]);
            }
        }
    }

    #[test]
    fn a_moving_lens_finishes_tracking_on_its_own_clock() {
        let now = Instant::now();
        let at = |ms| now + Duration::from_millis(ms);
        let style = GlassTabLens::default();
        for (from, sign) in [(0, 1.), (1, -1.)] {
            let mut s = two_tabs();
            s.boxes = [0., 94.]
                .map(|x| Bounds::new(point(px(x), px(0.)), size(px(94.), px(44.))))
                .into();
            s.current = from;
            let start = s.sample(now, style).rect.center();
            s.begin(from, start, true, now);
            for (ms, dx) in STROKE {
                s.track(start + point(px(dx * sign), px(0.)), at(ms));
            }
            let end = s.boxes[1 - from].center();
            assert_eq!(s.finish(Some(end), at(254)), Some(1 - from));
            s.sync(s.keys.clone(), 1 - from, at(254));
            // Web dock's analytical center for the same 94 pt displacement.
            // The 215 ms follower covers 34.447 pt of the final 34.893 pt.
            for (ms, dx) in [
                (0, 59.10735),
                (16, 67.00707),
                (32, 73.85855),
                (64, 83.53512),
                (160, 92.87975),
            ] {
                let center = s.sample(at(254 + ms), style).rect.center().x;
                assert!(
                    ((center - start.x) * sign - px(dx)).abs() < px(0.001),
                    "{ms}: {center:?}"
                );
            }
            assert_eq!(s.sample(at(1100), style).rect.center(), end);
            assert!(s.carry.is_none());
        }
    }

    #[test]
    fn packets_at_one_time_share_the_step_limit_even_after_a_pause() {
        let now = Instant::now();
        let at = |ms| now + Duration::from_millis(ms);
        let style = GlassTabLens::default();
        for paint in [false, true] {
            let mut s = two_tabs();
            let start = s.sample(now, style).rect.center();
            s.begin(0, start, true, now);
            for (ms, dx, sign) in [
                (100, 60., 1.),
                (100, 90., 1.),
                (710, 40., -1.),
                (710, 0., -1.),
            ] {
                let p = start + point(px(dx), px(0.));
                s.track(p, at(ms));
                let x = s.grip.unwrap().center.pixels(at(ms));
                assert_eq!((p.x - x) * sign, px(12.));
                if paint {
                    s.sample(at(ms), style);
                    if dx == 90. {
                        s.sample(at(600), style);
                    }
                }
            }
            s.cancel(at(732));
            assert!(s.carry.is_none());
        }
    }

    #[test]
    fn release_speed_cannot_push_a_shrinking_face_through_the_rail() {
        let now = Instant::now();
        let at = |ms| now + Duration::from_millis(ms);
        let style = GlassTabLens::default();
        for widths in [[158., 52.], [52., 158.]] {
            let mut s = two_tabs();
            let mut left = px(0.);
            for (rect, width) in s.boxes.iter_mut().zip(widths) {
                rect.origin.x = left;
                rect.size.width = px(width);
                left = rect.right();
            }
            s.current = usize::from(widths[0] < widths[1]);
            let next = 1 - s.current;
            let start = s.sample(now, style).rect.center();
            let end = s.boxes[next].center();
            s.begin(s.current, start, true, now);
            s.track(end, at(700));
            assert_eq!(s.finish(Some(end), at(730)), Some(next));
            s.sync(s.keys.clone(), next, at(730));
            let carry = s.carry.take().unwrap();
            for ms in (730..1100).step_by(4) {
                let width = s.sample(at(ms), style).rect.size.width;
                s.carry = Some(carry);
                let rect = s.sample(at(ms), style).rect;
                s.carry = None;
                assert_eq!(rect.size.width, width);
                assert!(rect.left() >= px(0.) && rect.right() <= px(210.));
            }
        }
    }

    #[test]
    fn the_last_touch_packet_can_start_or_reverse_a_drag() {
        let now = Instant::now();
        let at = |ms| now + Duration::from_millis(ms);
        for duration in [Duration::from_millis(350), Duration::ZERO] {
            let style = GlassTabLens {
                duration,
                ..GlassTabLens::default()
            };
            for reverse in [false, true] {
                let next = usize::from(!reverse);
                let run = |explicit_move| {
                    let mut s = two_tabs();
                    let start = s.sample(now, style).rect.center();
                    s.begin(0, start, true, now);
                    if reverse {
                        s.track(s.boxes[1].center(), at(90));
                    }
                    let end = s.boxes[next].center();
                    if explicit_move {
                        s.track(end, at(140));
                    }
                    assert_eq!(s.finish(Some(end), at(140)), Some(next));
                    assert!(s.drag_landing);
                    assert_eq!(s.pending_selection, Some(next));
                    assert_eq!(s.finish(Some(start), at(141)), None);
                    s.sync(s.keys.clone(), next, at(160));
                    let speed = s.velocity;
                    assert_eq!(speed < 0., reverse);
                    let frames = [160, 194, 255, 940].map(|ms| s.sample(at(ms), style));
                    assert_eq!(frames.last().unwrap().rect, s.boxes[next]);
                    if duration.is_zero() {
                        assert!(frames.iter().all(|f| f == &frames[0]));
                        assert_eq!(frames[0].lift, 0.);
                        assert!(s.leg.is_none());
                    }
                    (frames, speed)
                };
                assert_eq!(run(false), run(true));
            }
        }
    }

    #[test]
    fn lifting_after_a_pause_ages_the_last_move_and_a_declined_change_expires() {
        let now = Instant::now();
        let at = |ms| now + Duration::from_millis(ms);
        let style = GlassTabLens::default();
        let mut s = two_tabs();
        let start = s.sample(now, style).rect.center();
        s.begin(0, start, true, now);
        let end = start + point(px(94.), px(0.));
        s.track(end, at(100));
        let speed = s.velocity;
        assert!(speed > 0.);
        assert_eq!(s.finish(Some(end), at(500)), Some(1));
        assert_eq!(s.velocity, speed * (-10_f64).exp());
        assert_eq!(s.leg.unwrap().1.rect.center(), end);
        s.sync(s.keys.clone(), 0, at(520));
        let returning = s.sample(at(580), style);
        assert!(returning.rect.center().x < end.x);
        // A later selection by the host must not inherit the old launch clock.
        s.sync(s.keys.clone(), 1, at(600));
        assert_eq!(s.leg.unwrap().0, at(600));
        assert!(!s.drag_landing && s.velocity == 0.);
        assert_eq!(s.sample(at(600), style).rect, returning.rect);
    }

    // Two contacts can belong to different input devices in the same window.
    // The response profile must not affect delivery of a pending selection.
    fn paired_inputs() -> impl Iterator<Item = (Motion, bool, bool)> {
        use GlassTabMotion::*;
        [Automatic, Touch, Pointer].into_iter().flat_map(|motion| {
            [(false, false), (true, true), (true, false), (false, true)].map(|(first, next)| {
                let mut state = two_tabs();
                state.motion = motion;
                (state, first, next)
            })
        })
    }

    #[test]
    fn accepting_a_selection_does_not_cancel_the_next_grip() {
        let now = Instant::now();
        let at = |ms| now + Duration::from_millis(ms);
        for (mut s, first, next) in paired_inputs() {
            let [home, away] = [s.boxes[0].center(), s.boxes[1].center()];
            s.sample(now, s.style(None));
            s.begin(1, away, first, now);
            assert_eq!(s.finish_action(Some(away), at(66)), Some((1, true)));
            s.begin(1, away, next, at(68));
            s.track(away - point(px(12.), px(0.)), at(76));
            let before = s.sample(at(82), s.style(None));
            s.sync(s.keys.clone(), 1, at(82));
            assert!(s.grip.is_some_and(|g| g.dragging && g.touch_input == next));
            assert_eq!(s.sample(at(82), s.style(None)), before);
            assert_eq!(s.finish_action(Some(home), at(168)), Some((0, true)));
        }
    }

    #[test]
    fn changes_before_paint_follow_input_order_and_skip_reselections() {
        let now = Instant::now();
        let at = |ms| now + Duration::from_millis(ms);
        for (mut s, first, next) in paired_inputs() {
            s.sample(now, s.style(None));
            for (ms, i, touch, changed) in [
                (0, 1, first, true),
                (68, 1, next, false),
                (136, 0, next, true),
            ] {
                let p = s.boxes[i].center();
                s.begin(i, p, touch, at(ms));
                assert_eq!(s.finish_action(Some(p), at(ms + 66)), Some((i, changed)));
                assert_eq!(s.current, 0);
            }
        }
    }

    #[test]
    fn a_cancel_does_not_erase_a_pending_selection_and_host_corrections_win() {
        let now = Instant::now();
        let at = |ms| now + Duration::from_millis(ms);
        for (mut s, first, next) in paired_inputs() {
            let p = s.boxes[1].center();
            s.sample(now, s.style(None));
            s.begin(1, p, first, now);
            assert_eq!(s.finish_action(Some(p), at(66)), Some((1, true)));
            s.begin(1, p, next, at(68));
            assert_eq!(s.finish_action(None, at(78)), None);
            assert_eq!(s.pending_selection, Some(1));
            // The host declines the first request. A retry is a new change.
            s.sync(s.keys.clone(), 0, at(82));
            assert!(s.pending_selection.is_none());
            s.begin(1, p, next, at(90));
            assert_eq!(s.finish_action(Some(p), at(156)), Some((1, true)));
            s.sync(s.keys.clone(), 1, at(160));
            assert!(s.pending_selection.is_none());
            s.begin(1, p, next, at(170));
            s.sync(s.keys.clone(), 0, at(180));
            assert!(s.grip.is_none());
            assert_eq!(s.finish_action(Some(p), at(200)), None);
            assert_eq!(s.sample(at(1000), s.style(None)).rect, s.boxes[0]);
        }
    }

    #[test]
    fn catching_a_tap_in_flight_does_not_raise_the_backing_to_the_lens() {
        let now = Instant::now();
        let at = |ms| now + Duration::from_millis(ms);
        let style = GlassTabLens::default();
        let bar = Bounds::new(point(px(4.), px(0.)), size(px(236.), px(44.)));
        for cancel in [false, true] {
            let mut s = two_tabs();
            s.sample(now, style);
            s.begin(1, s.boxes[1].center(), true, now);
            s.sample(at(67), style);
            assert_eq!(s.finish(Some(s.boxes[1].center()), at(67)), Some(1));
            s.sync(s.keys.clone(), 1, at(67));
            let moving = s.sample(at(157), style);
            let height = s.plate(bar, at(157)).size.height;
            assert!(moving.lift > 0.75 && height < px(45.5));
            let grab = moving.rect.center();
            s.begin(s.target(grab).unwrap(), grab, true, at(157));
            assert_eq!(s.sample(at(157), style), moving);
            assert_eq!(s.plate(bar, at(157)).size.height, height);
            s.track(grab - point(px(10.), px(0.)), at(165));
            let before = s.sample(at(182), style);
            let backing = s.plate(bar, at(182));
            if cancel {
                s.cancel(at(182));
            } else {
                s.release(at(182));
            }
            assert_eq!(s.sample(at(182), style), before);
            assert_eq!(s.plate(bar, at(182)), backing);
            assert_eq!(s.sample(at(1100), style).lift, 0.);
            assert_eq!(s.plate(bar, at(1100)), bar);
        }
    }

    #[test]
    fn a_paused_sweep_unloads_like_a_hold_and_leaves_the_backing_independent() {
        let now = Instant::now();
        let at = |ms| now + Duration::from_millis(ms);
        let style = GlassTabLens::default();
        let run = |height, drag: bool, paint: bool, custom, cancel: bool| {
            let mut s = two_tabs();
            for (i, tab) in s.boxes.iter_mut().enumerate() {
                tab.origin.x = px(i as f32 * 94.);
                tab.size = size(px(94.), px(height));
            }
            s.custom_lens = custom;
            let start = s.sample(now, style).rect.center();
            let end = s.boxes[1].center();
            s.begin(
                usize::from(!drag),
                if drag { start } else { end },
                true,
                now,
            );
            if drag {
                for (ms, dx) in STROKE {
                    s.track(start + point(px(dx), px(0.)), at(ms));
                    if paint {
                        s.sample(at(ms), style);
                    }
                }
            }
            let up = at(1200);
            if paint {
                s.sample(up, style);
                assert!(s.leg.is_none());
            }
            if cancel {
                s.cancel(up);
            } else {
                assert_eq!(s.finish_action(Some(end), up), Some((1, true)));
                s.sync(s.keys.clone(), 1, up);
            }
            assert!(s.recoil.is_none());
            let frame = s.sample(at(1300), style);
            assert_eq!(frame.width_lift, frame.lift);
            let bar = s.boxes[1];
            let rise = s.plate(bar, at(1300)).size.height - bar.size.height;
            let depth = frame.lift;
            // A new touch can catch the rim above an almost flat plate.
            s.begin(1, end, true, at(1300));
            assert_eq!(s.sample(at(1300), style), frame);
            (depth, rise)
        };
        for height in [36., 40., 44., 54.] {
            let held = run(height, false, true, false, false);
            assert_eq!(held, run(height, true, true, false, false));
            assert_eq!(held, run(height, true, false, false, false));
            let explicit = run(height, true, true, true, false);
            let cancelled = run(height, true, true, false, true);
            assert!(held.0 > explicit.0 && held.0 > cancelled.0);
            assert_eq!(held.1, explicit.1);
            assert_eq!(held.1, cancelled.1);
        }
    }

    #[test]
    fn a_fast_width_change_carries_the_previous_fit_once_per_target() {
        let now = Instant::now();
        let at = |ms| now + Duration::from_millis(ms);
        let style = GlassTabLens::default();
        let run = |reverse: bool, custom, repeat: bool, instant: bool| {
            let mut s = two_tabs();
            let long = Bounds::new(point(px(0.), px(4.)), size(px(130.), px(36.)));
            let short = Bounds::new(point(px(130.), px(4.)), size(px(66.), px(36.)));
            s.boxes = if reverse {
                vec![short, long]
            } else {
                vec![long, short]
            };
            s.current = usize::from(reverse);
            s.custom_lens = custom;
            if instant {
                s.elasticity.duration = Duration::ZERO;
            }
            let start = s.sample(now, style).rect.center();
            s.begin(s.current, start, true, now);
            for (ms, dx) in STROKE {
                s.track(start + point(px(dx), px(0.)), at(ms));
            }
            let end = short.center();
            s.track(end, at(260));
            if repeat {
                for ms in (261..300).step_by(4) {
                    s.track(end, at(ms));
                    s.sample(at(ms), style);
                }
            }
            let width = s.sample(at(300), style).rect.size.width;
            assert_eq!(s.sample(at(720), style).rect, short);
            assert_eq!(s.target(end), Some(1 - s.current));
            width
        };
        let carried = run(false, false, false, false);
        assert!(carried > run(false, true, false, false));
        assert_eq!(carried, run(true, false, true, false));
        assert_eq!(run(true, false, true, true), px(66.));
    }

    #[test]
    fn a_paused_touch_drag_lands_while_the_tab_is_still_sliding() {
        let mut s = two_tabs();
        let now = Instant::now();
        let style = GlassTabLens::default();
        let start = s.sample(now, style).rect.center();
        s.begin(0, start, true, now);
        s.track(point(px(120.), start.y), now + Duration::from_millis(450));
        let up = now + Duration::from_secs(1);
        let held = s.sample(up, style);
        assert_eq!(s.finish(Some(point(px(120.), start.y)), up), Some(1));
        s.sync(s.keys.clone(), 1, up);
        assert_eq!(s.sample(up, style), held);
        let slide = s.sample(up + Duration::from_millis(100), style);
        assert!(slide.rect.center().x < s.boxes[1].center().x - px(15.));
        assert!(slide.lift > 0. && slide.lift < 0.4);
        assert_eq!(s.sample(up + Duration::from_millis(205), style).lift, 0.);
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
    fn a_held_tab_keeps_small_movements_without_requesting_repaints() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        for mode in [GlassTabMotion::Pointer, GlassTabMotion::Touch] {
            for direct in [false, true] {
                for reduced in [false, true] {
                    let mut s = Motion {
                        motion: mode,
                        ..two_tabs()
                    };
                    let style = GlassTabLens {
                        duration: if reduced {
                            Duration::ZERO
                        } else {
                            Duration::from_millis(350)
                        },
                        ..GlassTabLens::default()
                    };
                    s.sample(start, style);
                    let pos = s.boxes[1].center();
                    s.begin(1, pos, direct, start);
                    let held = s.sample(at(800), style);
                    assert!(!s.needs_frame(held, true, !reduced, at(800)));
                    for i in 1..=120 {
                        let tiny = pos + point(px(i as f32 % 5. - 2.), px(i as f32 % 13. - 6.));
                        let now = at(800 + 8 * i);
                        assert!(!s.move_needs_paint(tiny, now));
                        assert_eq!(s.grip.as_ref().unwrap().at, tiny);
                        assert_eq!(s.sample(now, style), held);
                    }
                    // Crossing either threshold must wake the idle bar.
                    let vertical = pos + point(px(1.), px(7.));
                    assert!(s.move_needs_paint(vertical, at(1780)));
                    assert!(s.grip.is_none());
                    assert_eq!(s.finish(Some(pos), at(1781)), None);
                    s.begin(1, pos, direct, at(1800));
                    let horizontal = pos + point(px(3.), px(1.));
                    assert!(s.move_needs_paint(horizontal, at(1808)));
                    assert_eq!(s.move_needs_paint(pos, at(1816)), !reduced);
                    assert_eq!(s.finish(Some(pos), at(1824)), Some(1));
                }
            }
        }
    }

    #[test]
    fn stationary_drag_packets_keep_the_same_flight_and_landing_as_full_tracking() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        let style = GlassTabLens::default();
        for mode in [
            GlassTabMotion::Automatic,
            GlassTabMotion::Pointer,
            GlassTabMotion::Touch,
        ] {
            for direct in [false, true] {
                let mut bar = two_tabs();
                let mut reference = two_tabs();
                let origin = bar.boxes[0].center();
                for s in [&mut bar, &mut reference] {
                    s.motion = mode;
                    s.sample(start, style);
                    s.begin(0, origin, direct, start);
                }
                let touch = bar.grip.unwrap().touch_motion;
                let mut compare = |p, now, repaint| {
                    reference.track(p, now);
                    assert_eq!(bar.move_needs_paint(p, now), repaint);
                    assert_eq!(bar.grip.unwrap().at, p);
                    assert_eq!(bar.velocity, reference.velocity);
                    assert_eq!(bar.sample(now, style), reference.sample(now, style));
                };
                for (ms, dx) in STROKE {
                    compare(origin + point(px(dx), px(0.)), at(ms), true);
                }
                // Load the rim, pause there, then reverse and lift over the
                // second tab. Include repeats within a coalesced packet.
                let edge = point(px(280.), origin.y);
                compare(edge, at(280), true);
                for i in 0..120 {
                    compare(
                        edge + point(px(0.), px((i % 30) as f32)),
                        at(280 + i * 8),
                        !touch,
                    );
                }
                let end = point(px(172.), origin.y);
                compare(end, at(1250), true);
                compare(end, at(1250), !touch);
                for s in [&mut bar, &mut reference] {
                    assert_eq!(s.finish_action(Some(end), at(1256)), Some((1, true)));
                    s.sync_selection(1, at(1256));
                }
                for ms in [1256, 1264, 1320, 1540, 2300] {
                    assert_eq!(bar.sample(at(ms), style), reference.sample(at(ms), style));
                }
            }
        }
    }

    #[test]
    fn reduced_drag_wakes_at_slot_boundaries_and_refreshes_after_a_timing_change() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        let reduced = GlassTabLens {
            duration: Duration::ZERO,
            ..Default::default()
        };
        for touch in [false, true] {
            let mut s = two_tabs();
            s.sample(start, reduced);
            s.begin(0, s.boxes[0].center(), touch, start);
            for (ms, x, y, index, paint) in [
                (10, 120., 12., 1, true),
                (20, 120., 12., 1, false),
                (30, 210., 19., 1, false),
                (40, 210., 50., 0, true),  // vertical departure
                (50, 112., 12., 0, false), // gap
                (60, 120., 12., 1, true),
            ] {
                let p = point(px(x), px(y));
                assert_eq!(s.move_needs_paint(p, at(ms)), paint);
                assert_eq!(s.grip.unwrap().at, p);
                assert_eq!(s.sample(at(ms), reduced).rect, s.boxes[index]);
            }
            let last = s.grip.unwrap().at;
            s.sample(at(70), GlassTabLens::default());
            assert!(s.move_needs_paint(last, at(80)));
            assert_eq!(s.move_needs_paint(last, at(90)), !touch);
            let outside = point(last.x, px(52.));
            assert_eq!(s.move_needs_paint(outside, at(100)), !touch);
            assert_eq!(s.grip.unwrap().at, outside);
            assert_eq!(s.finish_action(Some(outside), at(110)), None);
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
        assert_eq!(moved.rect.left(), caught.left());
        assert_eq!(moved.rect.size.width, caught.size.width);
        let settled = s.sample(at + Duration::from_millis(500), style);
        assert!((settled.rect.center().x - start.x - px(12.)).abs() < px(0.001));
    }

    #[test]
    fn width_changes_preserve_the_incoming_sweep_across_cancel_and_regrip() {
        let mut s = two_tabs();
        let style = GlassTabLens::default();
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        let left = s.sample(start, style).rect.center();
        let right = s.boxes[1].center();
        s.begin(0, left, true, start);
        s.track(left + point(px(16.), px(0.)), at(20));
        let before = s.sweep.unwrap().sample(at(52));
        assert!(before > 0.);
        s.track(right, at(52));
        assert_eq!(s.grip.unwrap().width.target(), 120.);
        assert_eq!(s.sweep.unwrap().sample(at(52)), before);
        s.cancel(at(60));
        let caught = s.sample(at(67), style).rect.center();
        s.begin(0, caught, true, at(67));
        let incoming = s.sweep.unwrap().sample(at(70));
        assert!(incoming > 0.);
        s.track(left, at(70));
        assert_eq!(s.grip.unwrap().width.target(), 100.);
        assert_eq!(s.sweep.unwrap().sample(at(70)), incoming);
        assert!(s.velocity < 0.);
    }

    #[test]
    fn only_direct_contact_trails_the_stroke_and_the_hold_sleeps() {
        let now = Instant::now();
        let style = GlassTabLens::default();
        for (touch, instant) in [(true, false), (true, true), (false, false)] {
            let mut s = two_tabs();
            if instant {
                s.elasticity.follow_duration = Duration::ZERO;
                s.elasticity.plate_travel = px(0.);
            }
            let start = s.sample(now, style).rect.center();
            s.begin(0, start, touch, now);
            let held = now + Duration::from_secs(1);
            s.sample(held, style);
            // 2 points every 24 ms reproduces the SwiftUI slow sweep.
            for i in 1..=20 {
                s.track(
                    start + point(px(2. * i as f32), px(0.)),
                    held + Duration::from_millis(24 * i),
                );
            }
            let stop = held + Duration::from_millis(480);
            let end = start.x + px(40.);
            let lag = end - s.sample(stop, style).rect.center().x;
            if touch && !instant {
                assert!(lag > px(5.) && lag < px(7.));
            } else {
                assert_eq!(lag, px(0.));
            }
            let rest = stop + Duration::from_millis(600);
            assert_eq!(s.sample(rest, style).rect.center().x, end);
            assert!(!s.grip.unwrap().center.moving(rest));
            s.track(start - point(px(70.), px(0.)), rest);
            assert_eq!(s.pull.is_some(), touch && !instant);
        }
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
                custom_lens: false,
                lean: 0.,
                coast: px(0.),
                spread: px(0.),
                width_lift: 0.,
                lift: 0.,
                stretch: 0.,
                strain: 0.,
                flatten: 0.,
                pointer: false,
            }
        );
        assert!(s.leg.is_none());
    }
}

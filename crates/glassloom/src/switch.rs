//! A controlled desktop switch. The host owns the value, the thumb owns only its preview.
use crate::{GlassCalibration, GlassSurface, pair_motion::reduced_motion};
use gpui::{
    App, Bounds, Context, ElementId, FocusHandle, Hsla, KeyDownEvent, MouseButton, MouseDownEvent,
    MouseMoveEvent, MouseUpEvent, Pixels, Point, SharedString, Size, Window, WindowAppearance,
    canvas, div, fill, point, prelude::*, px, rgb, rgba, size,
};
use std::{rc::Rc, time::Instant};

#[derive(Clone, Copy)]
struct Transition {
    from: f32,
    to: f32,
    start: Instant,
    velocity: f32,
    strain: f32,
    strain_rate: f32,
    spring_end: f32,
}

impl Transition {
    const LIFT: f32 = 0.205;
    const HELD_END: f32 = 0.70;
    const FINISH: f32 = 0.14;
    const RELEASE: f32 = 0.48;

    fn at(value: f32, now: Instant) -> Self {
        Self {
            from: value,
            to: value,
            start: now,
            velocity: 0.,
            strain: 0.,
            strain_rate: 0.,
            spring_end: Self::HELD_END,
        }
    }

    // A fresh drag starts with an impulse. On reversal, dissipate more
    // of the incoming speed for a short excursion. A return from the far
    // edge can take up the full impulse of a fresh drag.
    fn preview(&mut self, to: f32, at: Instant, dragging: bool, instant: bool) {
        let drag = dragging && self.to != to && !instant;
        let moving = self.target(to, at, true, instant);
        if drag {
            let distance = to - self.from;
            if moving {
                let remaining = (1. - distance.abs()).max(0.);
                self.velocity *= 1. - remaining * remaining;
                // As the thumb approaches the midpoint, start the return
                // progressively. Short excursions can still coast outward.
                let across = ((distance.abs() - 0.45) / 0.4).clamp(0., 1.);
                self.velocity +=
                    1.6 * distance.clamp(-1., 1.) * across * across * (3. - 2. * across);
            } else {
                self.velocity = 1.6 * distance;
            }
        }
    }

    // The lifted glass keeps its long recoil. Once released, settle the
    // white thumb before the spring can start a second visible oscillation.
    // Count from release, preserving any earlier natural stop on a long drag.
    fn release(&mut self, now: Instant) {
        // The host follows its committed value on every idle repaint.
        // Neither a stationary position nor a minimum-length return can
        // acquire an earlier landing from this notification.
        if self.stationary() || self.spring_end <= Self::RELEASE {
            return;
        }
        let t = now.saturating_duration_since(self.start).as_secs_f32();
        self.spring_end = self.spring_end.min(t + Self::RELEASE);
    }

    fn stationary(self) -> bool {
        self.from == self.to && self.velocity == 0.
    }

    // Position and deformation run on the same clock. Sample it once per
    // frame or turn. A position at rest may still carry a strain impulse.
    fn elapsed(self, now: Instant) -> f32 {
        if self.stationary() && self.strain == 0. && self.strain_rate == 0. {
            return 0.;
        }
        now.saturating_duration_since(self.start).as_secs_f32()
    }

    #[cfg(test)]
    fn stretch(self, now: Instant) -> f32 {
        self.deformation(now).0
    }

    #[cfg(test)]
    fn deformation(self, now: Instant) -> (f32, f32) {
        self.deformation_at(self.elapsed(now))
    }

    // Finish the incoming stretch through a turn. A lens still under
    // tension briefly narrows before it can extend in the other direction.
    fn deformation_at(self, t: f32) -> (f32, f32) {
        const DURATION: f32 = 0.33;
        const RELAX: f32 = 0.15;
        if t >= DURATION || (self.from == self.to && self.strain == 0. && self.strain_rate == 0.) {
            return (0., 0.);
        }
        // Cubic Hermite decay to zero strain and zero strain rate.
        let u = (t / RELAX).min(1.);
        let v = 1. - u;
        let carry = self.strain * v * v * (1. + 2. * u) + self.strain_rate * t * v * v;
        let rate = -6. * self.strain * u * v / RELAX + self.strain_rate * v * (1. - 3. * u);
        let tension = self.strain.clamp(0., 1.);
        let amplitude = (self.from - self.to).abs() * (1. - tension) - 0.55 * tension;
        let frequency = std::f32::consts::PI / DURATION;
        let (sin, cos) = (frequency * t).sin_cos();
        (
            carry + amplitude * sin * sin,
            rate + 2. * amplitude * frequency * sin * cos,
        )
    }

    // Damped displacement and its derivative, in track lengths and lengths/second.
    fn spring(self, t: f32) -> (f32, f32) {
        let sample = crate::GlassSpring::SWITCH.at_seconds(
            f64::from(self.from - self.to),
            0.,
            f64::from(self.velocity),
            f64::from(t),
        );
        let mut offset = sample.value as f32;
        let mut speed = sample.velocity as f32;
        // At 2× the held rim lingered a quarter point beyond SwiftUI
        // after the first rebound. Dampen that residual over 450–490 ms.
        // Blend by the remaining hold so nearby release times don't switch
        // curves abruptly. An ordinary click keeps its 480 ms response.
        if t > 0.450 && self.spring_end > Self::RELEASE {
            let u = ((t - 0.450) / 0.040).min(1.);
            let amount = 0.5 * ((self.spring_end - Self::RELEASE) / Self::FINISH).min(1.);
            let weight = 1. - amount * u * u * (3. - 2. * u);
            let slope = -amount * 6. * u * (1. - u) / 0.040;
            speed = weight * speed + slope * offset;
            offset *= weight;
        }
        let left = self.spring_end - t;
        if left < Self::FINISH {
            // Also land a held drag at zero velocity. A new drag interrupting
            // the finish inherits the derivative of both envelopes.
            let u = (left / Self::FINISH).max(0.);
            let weight = u * u * (3. - 2. * u);
            let slope = -6. * u * (1. - u) / Self::FINISH;
            return (self.to + weight * offset, weight * speed + slope * offset);
        }
        (self.to + offset, speed)
    }

    fn sample(self, now: Instant, spring: bool) -> (f32, bool) {
        let (value, _, moving) = self.state(now, spring);
        (value, moving)
    }

    // A turn needs position, velocity and the running flag at the same time.
    // Evaluate the exponential and sin/cos only once for all three.
    fn state(self, now: Instant, spring: bool) -> (f32, f32, bool) {
        self.state_at(self.elapsed(now), spring)
    }

    fn state_at(self, t: f32, spring: bool) -> (f32, f32, bool) {
        let end = if spring { self.spring_end } else { Self::LIFT };
        if self.stationary() || t >= end {
            return (self.to, 0., false);
        }
        let (value, speed) = if spring {
            self.spring(t)
        } else {
            crate::spring::lift(self.from, self.to, self.velocity, t, end)
        };
        (value, speed, true)
    }

    // If software Vulkan held the queue across a paint, preserve the middle
    // of the 205 ms fade. Only the rising lens can borrow time. Horizontal
    // travel, release and subsequent warm frames keep their input timestamps.
    #[cfg(any(test, all(target_os = "linux", gpui_accesskit)))]
    fn resume_lift(&mut self, last: Instant, now: Instant) {
        if self.to == 1. && last >= self.start {
            let gap = now.saturating_duration_since(last);
            self.start += gap.saturating_sub(std::time::Duration::from_millis(50));
        }
    }

    fn target(&mut self, to: f32, now: Instant, spring: bool, reduced: bool) -> bool {
        if reduced {
            *self = Self::at(to, now);
        } else if to != self.to {
            let elapsed = self.elapsed(now);
            let (from, speed, moving) = self.state_at(elapsed, spring);
            // Early reversals keep more momentum than turns near the far end.
            // Weight the incoming velocity by the remaining fraction of the track.
            let velocity = if spring {
                speed * (self.to - from).abs().min(1.)
            } else {
                speed
            };
            let (strain, strain_rate) = if spring && moving {
                self.deformation_at(elapsed)
            } else {
                (0., 0.)
            };
            *self = Self {
                from,
                to,
                start: now,
                velocity,
                spring_end: Self::HELD_END,
                strain,
                strain_rate,
            };
            return moving;
        }
        false
    }
}

#[derive(Default, Clone, Copy, PartialEq)]
enum Gesture {
    #[default]
    Idle,
    Press(Point<Pixels>),
    Drag(bool),
    TouchHold,
    TouchDrag(bool),
}

impl Gesture {
    // Only crossings retarget the thumb. Still promote the first real
    // pointer move on the original side so a drag cannot become a click.
    fn drag_to(self, right: bool) -> Option<Self> {
        match self {
            Self::Press(_) => Some(Self::Drag(right)),
            Self::Drag(old) if old != right => Some(Self::Drag(right)),
            Self::TouchDrag(old) if old != right => Some(Self::TouchDrag(right)),
            _ => None,
        }
    }

    fn mouse_move(
        self,
        position: Point<Pixels>,
        center: Pixels,
        held: impl FnOnce() -> bool,
    ) -> Option<Self> {
        if !self.mouse_tracking() {
            return None;
        }
        if !held() {
            return Some(Self::Idle);
        }
        if self == Self::Press(position) {
            return None;
        }
        self.drag_to(position.x >= center)
    }

    fn mouse_tracking(self) -> bool {
        matches!(self, Self::Press(_) | Self::Drag(_))
    }

    fn touch_tracking(self) -> bool {
        matches!(self, Self::TouchHold | Self::TouchDrag(_))
    }

    fn survives_disable(self, finish_drag: bool) -> bool {
        finish_drag && matches!(self, Self::Drag(_) | Self::TouchDrag(_))
    }

    fn release(self, checked: bool, right: bool) -> Option<bool> {
        match self {
            Self::Idle => None,
            Self::Press(_) | Self::TouchHold => Some(!checked),
            // A final move may be coalesced with mouse-up. Only a real drag
            // uses the release coordinate. An ordinary click always toggles.
            _ => (right != checked).then_some(right),
        }
    }

    fn request_release(
        self,
        checked: &mut crate::touch::Selection<bool>,
        right: bool,
    ) -> Option<bool> {
        let value = self.release(checked.latest(), right)?;
        checked.request(value).then_some(value)
    }
}

// Keyboard, assistive activation and expanded taps can arrive between a
// release and its acknowledgement. Turn the latest request exactly once.
fn request_toggle(checked: &mut crate::touch::Selection<bool>) -> bool {
    let value = !checked.latest();
    checked.request(value);
    value
}

/// The response used when sampling a switch on an explicit clock.
/// Interactive switches resolve this from their host and accessibility settings.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum GlassSwitchMotion {
    /// Lift the glass lens and spring across the track.
    Glass,
    /// Travel with a white thumb, as on a Mac with Reduce Motion enabled.
    Slide,
    /// Jump directly to the requested position and omit the lens.
    Instant,
}

impl GlassSwitchMotion {
    fn resolve(disabled: bool, local: bool, system: bool) -> Self {
        if disabled || local {
            Self::Instant
        } else if system {
            // NSSwitch keeps horizontal travel but suppresses the lifted lens.
            if cfg!(target_os = "macos") {
                Self::Slide
            } else {
                Self::Instant
            }
        } else {
            Self::Glass
        }
    }
}

/// The visual state of a switch. The host owns the committed value and
/// decides which side a drag previews. Supply events in timestamp order.
#[derive(Clone, Copy)]
pub struct GlassSwitchThumb {
    lift: Transition,
    position: Transition,
    flat_press: bool,
}

impl GlassSwitchThumb {
    /// Start at rest, with no pending travel.
    pub fn new(checked: bool, now: Instant) -> Self {
        Self {
            lift: Transition::at(0., now),
            position: Transition::at(checked as u8 as f32, now),
            flat_press: false,
        }
    }

    /// Press the thumb on its currently committed side.
    pub fn press_at(&mut self, checked: bool, now: Instant, motion: GlassSwitchMotion) {
        self.preview(checked, now, motion, false);
    }

    /// Preview a side without changing the host value. New turns preserve momentum.
    pub fn drag_at(&mut self, right: bool, now: Instant, motion: GlassSwitchMotion) {
        self.preview(right, now, motion, true);
    }

    fn preview(&mut self, right: bool, now: Instant, motion: GlassSwitchMotion, drag: bool) {
        let glass = motion == GlassSwitchMotion::Glass;
        self.flat_press = !glass;
        self.lift.target(glass as u8 as f32, now, false, !glass);
        self.position.preview(
            right as u8 as f32,
            now,
            drag && glass,
            motion == GlassSwitchMotion::Instant,
        );
    }

    /// Release, cancel or follow a host update using the resulting committed value.
    pub fn release_at(&mut self, checked: bool, now: Instant, motion: GlassSwitchMotion) {
        self.flat_press = false;
        self.lift
            .target(0., now, false, motion != GlassSwitchMotion::Glass);
        self.position.preview(
            checked as u8 as f32,
            now,
            false,
            motion == GlassSwitchMotion::Instant,
        );
        if motion == GlassSwitchMotion::Glass {
            self.position.release(now);
        }
    }

    /// Freeze the presentation at or after the most recent event. For backward
    /// seeks across input, restore a copy of the preceding thumb state first.
    pub fn sample_at(&self, now: Instant) -> GlassSwitchFrame {
        self.sample(now).0
    }

    fn sample(&self, now: Instant) -> (GlassSwitchFrame, bool) {
        let (lift, rising) = self.lift.sample(now, false);
        let elapsed = self.position.elapsed(now);
        let (position, _, moving) = self.position.state_at(elapsed, true);
        let stretch = if lift == 0. {
            0.
        } else {
            self.position.deformation_at(elapsed).0 * lift
        };
        (
            GlassSwitchFrame {
                lift,
                position,
                stretch,
                track_press: if self.flat_press { 1. } else { lift },
            },
            rising || moving,
        )
    }
}

/// A frozen switch, including the track and the lifted or resting thumb.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct GlassSwitchFrame {
    lift: f32,
    position: f32,
    stretch: f32,
    track_press: f32,
}

#[derive(Clone, Copy)]
struct SwitchStyle {
    dark: bool,
    accent: Hsla,
    opaque: bool,
    disabled: bool,
    strength: f32,
}

impl SwitchStyle {
    fn new(
        window: &Window,
        accent: Option<Hsla>,
        opaque: bool,
        disabled: bool,
        strength: f32,
    ) -> Self {
        let dark = matches!(
            window.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );

        let accent = accent.unwrap_or_else(|| {
            if crate::control_style::macos_26() {
                return crate::control_style::selection(dark);
            }
            #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
            {
                let color = crate::picker_access::system_color(dark, false);
                if color != 0x007affff {
                    return rgba(color).into();
                }
            }
            rgb(if dark { 0x0a7aff } else { 0x0075f9 }).into()
        });
        Self {
            dark,
            accent,
            opaque: crate::control_style::solid_track(window, opaque, false),
            disabled,
            strength,
        }
    }
}

impl GlassSwitchFrame {
    /// Logical thumb bounds before clipping and pixel rounding.
    pub fn size(self, profile: &GlassCalibration) -> Size<Pixels> {
        let (width, height) =
            profile.switch_size(self.lift, self.stretch, crate::control_style::macos_26());
        size(px(width), px(height))
    }

    /// Horizontal offset from the track center, including spring overshoot.
    pub fn offset(self) -> Pixels {
        px(18. * self.position - 9.)
    }

    /// Paint the default 54 × 24 pt track and thumb without scheduling animation
    /// or installing input handlers. Allow space around the track for the lens.
    pub fn paint(self, center: Point<Pixels>, window: &mut Window, profile: &GlassCalibration) {
        let bounds = Bounds::new(center - point(px(27.), px(12.)), size(px(54.), px(24.)));
        let style = SwitchStyle::new(window, None, false, false, 0.);
        self.paint_face(bounds, style, false, window, profile);
    }

    fn paint_face(
        self,
        bounds: Bounds<Pixels>,
        style: SwitchStyle,
        preparing: bool,
        w: &mut Window,
        profile: &GlassCalibration,
    ) {
        let Self {
            lift,
            position,
            stretch,
            track_press,
        } = self;
        let SwitchStyle {
            dark,
            accent,
            disabled,
            opaque,
            strength,
        } = style;
        let center = bounds.center();
        let mac26 =
            !opaque && crate::control_style::macos_26() && crate::button::standard_contrast(w);
        let base: Hsla = if opaque {
            rgb(if dark { 0x515157 } else { 0xd6d6db }).into()
        } else if mac26 && disabled {
            // Across the teal and plum fields about 55% of the host survives
            // both layers of a disabled, selected switch on macOS 26.
            rgba(if dark { 0xffffff06 } else { 0x0000000a }).into()
        } else if dark {
            rgba(if disabled { 0xffffff0d } else { 0xffffff18 }).into()
        } else {
            rgba(if disabled { 0x0000000e } else { 0x0000001c }).into()
        };
        w.paint_quad(fill(bounds, base).corner_radii(px(12.)));
        // The track becomes blue slightly ahead of the moving thumb.
        let opacity = match (disabled, mac26) {
            (false, _) => 1.,
            (true, true) => 0.43,
            (true, false) => 0.5,
        };
        let amount = (position + 0.16 * stretch).clamp(0., 1.) * opacity;
        if amount > 0. {
            w.paint_quad(fill(bounds, accent.opacity(amount)).corner_radii(px(12.)));
        }
        // The track follows the lens through lift and release. With reduced
        // motion the shade appears immediately, without starting a spring.
        // Keep it below the thumb so the glass samples the pressed track.
        if track_press > 0. && !disabled {
            let shade = Hsla::from(rgb(if dark { 0xffffff } else { 0 }));
            w.paint_quad(fill(bounds, shade.opacity(0.1 * track_press)).corner_radii(px(12.)));
        }
        let Size { width, height } = self.size(profile);
        let thumb = Bounds::new(
            center + point(self.offset() - width * 0.5, height * -0.5),
            size(width, height),
        );
        let radius = height * 0.5;
        let white = if dark && !opaque && crate::control_style::macos_26() {
            0.85
        } else {
            1.
        };
        if lift > 0. {
            // A press can arrive before Linux finishes preparing the
            // shader. Keep the same lift, stretch and pointer trajectory
            // using a tinted quad until the real backdrop can take over.
            // The lens resolves Reduce Transparency independently of the
            // flat track, even when Reduce Motion is off.
            let glass = GlassSurface::at_strength(strength, radius).opaque(opaque);
            let clear = lift * (1. - glass.strength * 2.).max(0.);
            let painted = w.with_glass_opacity(crate::thumb_lens_opacity(lift, white), |w| {
                if preparing {
                    let tint = if dark { 0xffffff18 } else { 0x0000001a };
                    w.paint_quad(fill(thumb, rgba(tint)).corner_radii(radius));
                    return false;
                }
                glass.paint_lens(thumb, crate::Lens::Switch { lift }, w, profile)
            });
            if !painted {
                w.paint_quad(
                    gpui::outline(
                        thumb,
                        Hsla::from(rgba(0x04121ac0)).opacity(lift),
                        Default::default(),
                    )
                    .corner_radii(radius)
                    .border_widths(px(0.85)),
                );
            } else if dark && clear > 0. && w.is_window_active() && !mac26 {
                // The reflected band of a dark Clear lens has a fine
                // outer stroke above and below it. Leave the two dark
                // flanks to the lens shader, including during stretch.
                w.paint_quad(
                    gpui::outline(
                        thumb.dilate(px(0.5)),
                        Hsla::from(rgba(0x00182745)).opacity(clear),
                        Default::default(),
                    )
                    .corner_radii(radius + px(0.5))
                    .border_widths(gpui::Edges {
                        top: px(1.),
                        bottom: px(1.),
                        ..Default::default()
                    }),
                );
            }
        }
        if lift < 1. {
            crate::paint_thumb_cap(
                w,
                thumb,
                Hsla::from(rgb(0xffffff)).opacity(white * (1. - lift)),
            );
        }
    }
}

// Input can cross the midpoint more than once between paints. Advance the
// spring on each edge, without retaining a queue or notifying the host for a
// preview. Only the release needs the value accepted by the host at render.
struct SwitchInput {
    gesture: Gesture,
    motion: GlassSwitchMotion,
    released_at: Option<Instant>,
    thumb: GlassSwitchThumb,
}

impl SwitchInput {
    fn new(checked: bool, now: Instant, motion: GlassSwitchMotion) -> Self {
        Self {
            gesture: Gesture::Idle,
            motion,
            released_at: None,
            thumb: GlassSwitchThumb::new(checked, now),
        }
    }

    fn track(&mut self, gesture: Gesture, checked: bool, now: Instant) -> bool {
        if gesture == self.gesture {
            return false;
        }
        // A second press may arrive before the release was painted.
        if let Some(at) = self.released_at.take() {
            self.thumb.release_at(checked, at, self.motion);
        }
        self.gesture = gesture;
        if gesture == Gesture::Idle {
            self.released_at = Some(now);
        } else {
            self.preview(checked, now);
        }
        true
    }

    fn finish(
        &mut self,
        checked: &mut crate::touch::Selection<bool>,
        right: bool,
        now: Instant,
    ) -> Option<bool> {
        let gesture = self.gesture;
        let current = checked.latest();
        // SwiftUI on Mac discards an uncommitted preview when the pointer
        // returns home only on mouse-up. The raised lens still lowers in
        // place. Even a separate move at the same timestamp keeps its spring.
        if matches!(gesture, Gesture::Drag(side) if side != right)
            && right == current
            && self.motion == GlassSwitchMotion::Glass
        {
            self.thumb.position = Transition::at(current as u8 as f32, now);
        } else if matches!(gesture, Gesture::Drag(side) | Gesture::TouchDrag(side) if side != right)
        {
            self.thumb.drag_at(right, now, self.motion);
        }
        self.track(Gesture::Idle, current, now);
        gesture.request_release(checked, right)
    }

    // A changed track cannot inherit pressure or velocity from the old
    // coordinates. Leave ordinary host-driven transitions alone.
    fn relocate(&mut self, checked: bool, pending: bool, now: Instant) -> Option<GlassSwitchFrame> {
        if !pending && self.gesture == Gesture::Idle {
            return None;
        }
        *self = Self::new(checked, now, self.motion);
        Some(self.thumb.sample_at(now))
    }

    fn sample_pending(
        &mut self,
        checked: bool,
        motion: GlassSwitchMotion,
        down: Instant,
        now: Instant,
    ) -> (GlassSwitchFrame, bool) {
        self.begin_pending(checked, motion, down);
        self.thumb.sample(now)
    }

    fn begin_pending(&mut self, checked: bool, motion: GlassSwitchMotion, down: Instant) {
        // A new contact can interrupt a release between two paints.
        if let Some(at) = self.released_at.take() {
            self.thumb.release_at(checked, at, self.motion);
        }
        self.motion = motion;
        self.thumb.press_at(checked, down, motion);
    }

    fn preview(&mut self, checked: bool, now: Instant) {
        match self.gesture {
            Gesture::Press(_) | Gesture::TouchHold => {
                self.thumb.press_at(checked, now, self.motion)
            }
            Gesture::Drag(side) | Gesture::TouchDrag(side) => {
                self.thumb.drag_at(side, now, self.motion)
            }
            Gesture::Idle => {}
        }
    }

    fn sample(
        &mut self,
        checked: bool,
        motion: GlassSwitchMotion,
        now: Instant,
    ) -> (GlassSwitchFrame, bool) {
        let changed = self.motion != motion;
        self.motion = motion;
        if self.gesture == Gesture::Idle {
            self.thumb
                .release_at(checked, self.released_at.take().unwrap_or(now), motion);
        } else if changed {
            self.preview(checked, now);
        }
        self.thumb.sample(now)
    }
}

struct State {
    press_focus: crate::focus::PressFocus,
    focus: FocusHandle,
    checked: crate::touch::Selection<bool>,
    pending: crate::touch::PendingPress,
    grip_offset: std::cell::Cell<Option<Pixels>>,
    bounds: Bounds<Pixels>,
    input: SwitchInput,
    finishing_disabled_drag: bool,
    #[cfg(all(target_os = "linux", gpui_accesskit))]
    preparing_at: Option<Instant>,
}

// Compare the gripped thumb center, including the last sample on lift.
// Keep the original offset through lens expansion and direction changes.
fn touch_right(x: Pixels, center: Pixels, grip_offset: Option<Pixels>, checked: bool) -> bool {
    // Half the travel was sufficient from either side in the 9 pt study.
    // A rail drag still uses absolute coordinates, with a tie going right.
    match grip_offset {
        Some(offset) if checked => x - offset > center,
        Some(offset) => x - offset >= center,
        None => x >= center,
    }
}

impl State {
    fn transferred(&self, w: &Window) -> bool {
        !self.finishing_disabled_drag && self.press_focus.transferred(&self.focus, w)
    }

    fn touch_side(&self, x: Pixels, center: Pixels) -> bool {
        touch_right(x, center, self.grip_offset.get(), self.checked.latest())
    }

    fn track(&mut self, gesture: Gesture, cx: &mut Context<Self>) {
        self.pending.cancel();
        let checked = self.checked.latest();
        if self.input.track(gesture, checked, Instant::now()) {
            cx.notify();
        }
    }

    fn toggle(&mut self, cx: &mut Context<Self>) -> bool {
        // Even if the host declines the request, the next render must
        // retire it before a later key or click reads this switch.
        cx.notify();
        request_toggle(&mut self.checked)
    }

    fn finish(&mut self, right: bool, w: &Window, cx: &mut Context<Self>) -> Option<bool> {
        if !w.is_window_active() || self.transferred(w) {
            self.track(Gesture::Idle, cx);
            return None;
        }
        self.pending.cancel();
        cx.notify();
        self.input.finish(&mut self.checked, right, Instant::now())
    }
}

/// A desktop switch with a stable 54 × 24 pt hit area. Supply an accessible
/// name and publish the requested value from the host's change callback.
#[derive(IntoElement)]
pub struct GlassSwitch {
    id: ElementId,
    label: SharedString,
    checked: bool,
    change: Rc<dyn Fn(bool, &mut Window, &mut App)>,
    focus: Option<FocusHandle>,
    disabled: bool,
    finish_drag_when_disabled: bool,
    touch_size: Option<Size<Pixels>>,
    opaque: bool,
    strength: f32,
    accent: Option<Hsla>,
    reduce_motion: bool,
}

impl GlassSwitch {
    /// Use this control's accessible name as the visible form label too.
    pub fn labeled(self) -> crate::GlassLabeledContent {
        crate::GlassLabeledContent::new(self.label.clone(), self).centered()
    }

    pub fn new(
        id: impl Into<ElementId>,
        label: impl Into<SharedString>,
        checked: bool,
        on_change: impl Fn(bool, &mut Window, &mut App) + 'static,
    ) -> Self {
        Self {
            id: id.into(),
            label: label.into(),
            checked,
            change: Rc::new(on_change),
            focus: None,
            disabled: false,
            finish_drag_when_disabled: false,
            touch_size: None,
            opaque: false,
            strength: 0.,
            accent: None,
            reduce_motion: false,
        }
    }
    /// Reserve a larger area for direct taps and horizontal drags. The
    /// 54 × 24 face stays centered. A vertical swipe can scroll the parent.
    pub fn in_touch_target(mut self, target: Size<Pixels>) -> impl IntoElement {
        let area = size(target.width.max(px(54.)), target.height.max(px(24.)));
        self.touch_size = Some(area);
        self
    }

    pub fn track_focus(mut self, focus: &FocusHandle) -> Self {
        self.focus = Some(focus.clone());
        self
    }
    pub fn disabled(mut self, disabled: bool) -> Self {
        self.disabled = disabled;
        self
    }
    /// Opt in to SwiftUI's handling of a drag that began while enabled.
    /// Disabling normally cancels it. With this option the existing drag can
    /// still invoke the callback on release, even while disabled. New presses,
    /// keyboard input and accessibility actions stay blocked.
    pub fn finish_drag_when_disabled(mut self, finish: bool) -> Self {
        self.finish_drag_when_disabled = finish;
        self
    }
    pub fn opaque(mut self, opaque: bool) -> Self {
        self.opaque = opaque;
        self
    }
    /// Set the lifted thumb's material. Clear is the closest fit to the desktop switch.
    pub fn strength(mut self, value: f32) -> Self {
        self.strength = value;
        self
    }
    pub fn accent(mut self, color: impl Into<Hsla>) -> Self {
        self.accent = Some(color.into());
        self
    }
    /// Skip all animation locally. macOS Reduce Motion alone retains horizontal travel
    /// with a white thumb and no lift or stretch.
    pub fn reduce_motion(mut self, reduce: bool) -> Self {
        self.reduce_motion = reduce;
        self
    }
}

impl RenderOnce for GlassSwitch {
    fn render(self, window: &mut Window, cx: &mut App) -> impl IntoElement {
        let checked = self.checked;
        let disabled = self.disabled;
        let motion = GlassSwitchMotion::resolve(disabled, self.reduce_motion, reduced_motion(cx));
        let now = Instant::now();
        let state = window.use_keyed_state(self.id.clone(), cx, |w, cx| {
            let focus = self
                .focus
                .unwrap_or_else(|| cx.focus_handle())
                .tab_stop(true);
            cx.on_blur(&focus, w, |s: &mut State, _, cx| {
                // Disabling removes keyboard focus even during pointer capture.
                if !s.finishing_disabled_drag {
                    s.track(Gesture::Idle, cx);
                }
            })
            .detach();
            cx.observe_window_activation(w, |s: &mut State, w, cx| {
                if !w.is_window_active() {
                    s.track(Gesture::Idle, cx);
                }
            })
            .detach();
            State {
                press_focus: Default::default(),
                focus,
                checked: crate::touch::Selection::new(checked),
                pending: Default::default(),
                grip_offset: Default::default(),
                bounds: Default::default(),
                input: SwitchInput::new(checked, now, motion),
                finishing_disabled_drag: false,
                #[cfg(all(target_os = "linux", gpui_accesskit))]
                preparing_at: None,
            }
        });
        let focus = state.read(cx).focus.clone();
        state.update(cx, |s, cx| {
            s.finishing_disabled_drag = disabled
                && s.input
                    .gesture
                    .survives_disable(self.finish_drag_when_disabled);
            if s.press_focus.update(focus.is_focused(window)) && !s.finishing_disabled_drag {
                s.track(Gesture::Idle, cx);
            }
        });
        if disabled {
            crate::focus::leave_disabled(&focus, window, cx);
        }
        #[cfg(all(target_os = "linux", gpui_accesskit))]
        let preparing = !self.opaque && window.preparing_interactive_glass();
        #[cfg(not(all(target_os = "linux", gpui_accesskit)))]
        let preparing = false;
        let preview = window
            .touch_preview_started_at(state.entity_id())
            .filter(|_| !disabled && state.read(cx).pending.part().is_some());
        let (frame, animating) = state.update(cx, |s, _| {
            let previous = s.checked.committed;
            // An acknowledgement can arrive after the next mouse down,
            // just as it can during the next touch preview.
            let tracking = preview.is_some() || s.input.gesture != Gesture::Idle;
            let takeover = s.checked.sync(checked, tracking);
            if takeover || (disabled && !s.finishing_disabled_drag) {
                s.pending.cancel();
                s.input.track(Gesture::Idle, previous, now);
            }
            #[cfg(all(target_os = "linux", gpui_accesskit))]
            if let Some(last) = s.preparing_at.take()
                && !self.opaque
                && motion == GlassSwitchMotion::Glass
                && (preview.is_some() || s.input.gesture != Gesture::Idle)
                && !takeover
            {
                s.input.thumb.lift.resume_lift(last, now);
            }
            // Keep the gesture idle so a tap, a drag or the parent scroll
            // view can still win. Reuse the same transition through handoff.
            let sample = if let Some(at) = preview
                && s.input.gesture == Gesture::Idle
                && !takeover
            {
                s.input.sample_pending(checked, motion, at, now)
            } else {
                s.input.sample(checked, motion, now)
            };
            #[cfg(all(target_os = "linux", gpui_accesskit))]
            if preparing && s.input.thumb.lift.to == 1. && sample.0.lift < 1. {
                s.preparing_at = Some(now);
            }
            sample
        });
        if animating {
            window.request_animation_frame();
        }
        let focused = !disabled && focus.is_focused(window) && window.is_window_active();
        let style = SwitchStyle::new(window, self.accent, self.opaque, disabled, self.strength);
        let release = self.change;
        let tracking = state.clone();
        let tap = self.touch_size.map(|area| {
            let action = (!disabled).then(|| {
                let target = state.clone();
                let change = release.clone();
                Rc::new(move |w: &mut Window, cx: &mut App| {
                    let s = target.read(cx);
                    if !s.pending.accepts(w.is_touch_tap(), None) || s.transferred(w) {
                        return;
                    }
                    let value = target.update(cx, |s, cx| s.toggle(cx));
                    change(value, w, cx);
                }) as crate::button::PressAction
            });
            (area, action)
        });
        // Keyboard and assistive activation retire the pointer preview
        // synchronously so its late release cannot undo their request.
        let toggle = {
            let change = release.clone();
            let target = state.downgrade();
            move |w: &mut Window, cx: &mut App| {
                let Some(target) = target.upgrade() else {
                    return;
                };
                let value = target.update(cx, |s, cx| {
                    s.track(Gesture::Idle, cx);
                    s.toggle(cx)
                });
                change(value, w, cx);
            }
        };
        #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
        let peer_spec = (self.label, focus.clone(), toggle.clone());
        let touch_focus = focus.clone();
        let face = canvas(
            move |bounds, w, _| {
                let hit = self.touch_size.map_or(bounds, |area| {
                    Bounds::new(
                        bounds.center() - point(area.width / 2., area.height / 2.),
                        area,
                    )
                });
                w.insert_hitbox(hit, gpui::HitboxBehavior::Normal)
            },
            move |bounds: Bounds<Pixels>, _hitbox, w, _cx| {
                let mut sample = (frame, animating);
                if tracking.read(_cx).bounds != bounds {
                    tracking.update(_cx, |s, _| {
                        s.bounds = bounds;
                        let pending = s.pending.part().is_some();
                        s.pending.cancel();
                        s.grip_offset.set(None);
                        if let Some(rest) = s.input.relocate(checked, pending, now) {
                            s.finishing_disabled_drag = false;
                            sample = (rest, false);
                        }
                    });
                }
                let (frame, animating) = sample;
                #[cfg(any(
                    all(target_os = "linux", gpui_accesskit),
                    all(target_os = "macos", not(gpui_accesskit))
                ))]
                if motion == GlassSwitchMotion::Glass && !self.opaque && frame.lift == 0. {
                    w.prepare_interactive_glass(bounds);
                }
                let center = bounds.center();
                if focused && !w.last_input_was_touch() {
                    w.paint_quad(
                        gpui::outline(bounds.dilate(px(3.)), rgba(0x2484ff88), Default::default())
                            .corner_radii(px(15.))
                            .border_widths(px(3.)),
                    );
                }
                let profile = GlassCalibration::for_window(w, _cx);
                let cap = Bounds::centered_at(
                    center + point(frame.offset(), px(0.)),
                    frame.size(profile),
                );
                frame.paint_face(bounds, style, preparing, w, profile);
                if preparing && frame.lift > 0. && !animating {
                    w.request_animation_frame();
                }
                {
                    use crate::touch::{self, Capture, Drag};
                    let change = release.clone();
                    let grip = touch::ScrollGrip::Held(usize::from(checked));
                    let begin = move |target: &gpui::Entity<State>,
                                      gesture,
                                      w: &mut Window,
                                      cx: &mut App| {
                        // A directional claim can arrive in the same turn as
                        // keyboard traversal, before GPUI delivers the blur.
                        if target.read(cx).transferred(w) {
                            target.update(cx, |s, cx| s.track(Gesture::Idle, cx));
                            return;
                        }
                        let down = w.touch_preview_started_at(target.entity_id());
                        crate::focus::focus(&touch_focus, w, cx);
                        target.update(cx, |s, cx| {
                            s.press_focus.update(s.focus.is_focused(w));
                            if let Some(at) = down {
                                s.input.begin_pending(s.checked.latest(), motion, at);
                            }
                            s.track(gesture, cx);
                        });
                    };
                    if !disabled {
                        let target = tracking.clone();
                        let hold = begin.clone();
                        grip.on_thumb(
                            w,
                            target.clone(),
                            |s| (&s.pending, s.input.gesture.mouse_tracking()),
                            (_hitbox.clone(), cap),
                            |s, offset| s.grip_offset.set(offset),
                            move |w, cx| {
                                if target.read(cx).input.gesture == Gesture::Idle {
                                    hold(&target, Gesture::TouchHold, w, cx);
                                }
                            },
                        );
                    }
                    touch::on_drag(
                        w,
                        gpui::Axis::Horizontal,
                        [_hitbox],
                        tracking.clone(),
                        move |s| match s.input.gesture {
                            Gesture::Idle if !disabled && s.pending.part().is_some() => {
                                Capture::Available
                            }
                            gesture if gesture.touch_tracking() => Capture::Tracking,
                            _ => Capture::Blocked,
                        },
                        move |target, drag, w, cx| match drag {
                            Drag::Start { at, .. } => {
                                let gesture = if grip.started_on_track(target.entity_id(), w) {
                                    Gesture::TouchHold
                                } else {
                                    Gesture::TouchDrag(target.read(cx).touch_side(at, center.x))
                                };
                                begin(target, gesture, w, cx);
                            }
                            Drag::Move(x) => {
                                // A vertical exit or a press on the unselected
                                // rail retains its original intent through lift.
                                let s = target.read(cx);
                                let next = if !w.is_window_active() || s.transferred(w) {
                                    Some(Gesture::Idle)
                                } else {
                                    s.input.gesture.drag_to(s.touch_side(x, center.x))
                                };
                                if let Some(next) = next {
                                    target.update(cx, |s, cx| s.track(next, cx));
                                }
                            }
                            Drag::End(x) => {
                                let value = target
                                    .update(cx, |s, cx| s.finish(s.touch_side(x, center.x), w, cx));
                                if let Some(value) = value {
                                    change(value, w, cx);
                                }
                            }
                            Drag::Cancel => target.update(cx, |s, cx| s.track(Gesture::Idle, cx)),
                        },
                    );
                }
                let up = tracking.clone();
                w.on_mouse_event(move |e: &MouseUpEvent, phase, w, cx| {
                    if !phase.capture()
                        || e.button != MouseButton::Left
                        || !up.read(cx).input.gesture.mouse_tracking()
                        || !up.read(cx).pending.owns_up(w.is_touch_tap())
                    {
                        return;
                    }
                    if let Some(value) =
                        up.update(cx, |s, cx| s.finish(e.position.x >= center.x, w, cx))
                    {
                        release(value, w, cx);
                    }
                });
                let previous = tracking.clone();
                w.on_mouse_event(move |e: &MouseDownEvent, phase, w, cx| {
                    if phase.capture()
                        && !w.is_touch_tap()
                        && e.button == MouseButton::Left
                        && previous.read(cx).input.gesture.mouse_tracking()
                    {
                        previous.update(cx, |s, cx| s.track(Gesture::Idle, cx));
                    }
                });
                w.on_mouse_event(move |e: &MouseMoveEvent, phase, w, cx| {
                    if !phase.capture() {
                        return;
                    }
                    let s = tracking.read(cx);
                    let held = || {
                        e.pressed_button == Some(MouseButton::Left)
                            && w.is_window_active()
                            && !s.transferred(w)
                    };
                    if let Some(next) = s.input.gesture.mouse_move(e.position, center.x, held) {
                        tracking.update(cx, |s, cx| s.track(next, cx));
                    }
                });
                #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
                {
                    let (label, focus, toggle) = peer_spec;
                    let press: crate::button::PressAction = Rc::new(toggle);
                    let peer = w.use_keyed_state("glass-switch-ax", _cx, |w, cx| {
                        crate::button_access::Peer::new(w, cx, focus.clone(), press.clone())
                    });
                    peer.update(_cx, |peer, _| {
                        if let Some(peer) = peer {
                            peer.update(
                                &label,
                                bounds.intersect(&w.content_mask().bounds),
                                !disabled,
                                focused,
                                Some(crate::button_access::Checked::Switch(checked)),
                                press,
                            );
                        }
                    });
                }
            },
        )
        .absolute()
        .inset_0()
        .size_full();
        let control = div()
            .id(self.id)
            .relative()
            .flex_none()
            .w(px(54.))
            .h(px(24.))
            .child(face)
            .when(disabled, |el| {
                el.on_mouse_down(MouseButton::Left, |_, w, _| w.prevent_default())
            });
        #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
        let control = control.child(crate::windows_access::toggle_control(
            crate::windows_access::Role::Switch,
            self.label,
            checked.into(),
            disabled,
            focus.clone(),
            toggle.clone(),
        ));
        #[cfg(gpui_accesskit)]
        let control = control
            .role(gpui::Role::Switch)
            .aria_label(self.label)
            .aria_toggled(checked.into())
            .aria_disabled(disabled)
            .when(!disabled, |el| {
                let toggle = toggle.clone();
                el.on_a11y_action(gpui::AccessibleAction::Click, move |_, w, cx| toggle(w, cx))
            });
        let key_state = state.clone();
        let control = control.when(!disabled, |el| {
            el.track_focus(&focus)
                .tab_stop(true)
                .on_mouse_down(MouseButton::Left, move |event, _w, cx| {
                    let input = state.read(cx);
                    if !input.pending.accepts(_w.is_touch_tap(), None)
                        || (_w.is_touch_tap() && input.transferred(_w))
                    {
                        _w.prevent_default();
                        return;
                    }
                    #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
                    if !crate::focus::pointer_takes_focus() {
                        _w.prevent_default();
                    }
                    if state.read(cx).input.gesture != Gesture::Idle {
                        return;
                    }
                    state.update(cx, |s, cx| {
                        s.track(Gesture::Press(event.position), cx);
                        s.pending.arm_mouse(_w.is_touch_tap());
                    });
                    // Present the first lift even if the pointer never moves.
                    crate::request_glass_frame(_w);
                    cx.stop_propagation();
                })
                .on_key_down(move |event: &KeyDownEvent, w, cx| {
                    key_state.read(cx).pending.cancel();
                    // SwiftUI keeps tracking a held mouse through Escape.
                    // Only direct touch owns a cancellable preview here.
                    if event.keystroke.key == "escape"
                        && key_state.read(cx).input.gesture.touch_tracking()
                    {
                        key_state.update(cx, |s, cx| s.track(Gesture::Idle, cx));
                        w.prevent_default();
                        cx.stop_propagation();
                    } else if event.keystroke.key.as_str() == "space"
                        && event.keystroke.modifiers == Default::default()
                    {
                        if !event.is_held {
                            toggle(w, cx);
                        }
                        cx.stop_propagation();
                    }
                })
        });
        if let Some((area, action)) = tap {
            crate::touch::single_target(control, area, action).into_any_element()
        } else {
            control.into_any_element()
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::Duration;

    #[test]
    fn queued_switch_releases_use_the_last_request_until_paint() {
        for initial in [false, true] {
            let mut state = crate::touch::Selection::new(initial);
            let tap = Gesture::Press(point(px(12.), px(12.)));
            assert_eq!(tap.request_release(&mut state, false), Some(!initial));
            assert_eq!(tap.request_release(&mut state, false), Some(initial));
            assert_eq!(state.committed, initial);
            assert_eq!(
                Gesture::TouchHold.request_release(&mut state, true),
                Some(!initial)
            );
            let drag = Gesture::TouchDrag(!initial);
            assert_eq!(drag.request_release(&mut state, !initial), None);
            assert_eq!(Gesture::Idle.request_release(&mut state, initial), None);
            assert!(!state.sync(!initial, true));
            assert_eq!(drag.request_release(&mut state, initial), Some(initial));
            // An ordinary click immediately after a touch uses its request.
            assert_eq!(tap.request_release(&mut state, true), Some(!initial));
        }
    }

    #[test]
    fn queued_clicks_keys_and_drags_share_one_unpainted_setting() {
        let click = Gesture::Press(point(px(12.), px(12.)));
        for initial in [false, true] {
            let mut checked = crate::touch::Selection::new(initial);
            assert_eq!(request_toggle(&mut checked), !initial);
            assert_eq!(request_toggle(&mut checked), initial);
            assert_eq!(click.request_release(&mut checked, initial), Some(!initial));
            // The next drag can stop on the last request or reverse it.
            let drag = Gesture::Drag(!initial);
            assert_eq!(drag.request_release(&mut checked, !initial), None);
            assert_eq!(drag.request_release(&mut checked, initial), Some(initial));
            assert_eq!(request_toggle(&mut checked), !initial);
            assert_eq!(checked.committed, initial);
            assert_eq!(click.request_release(&mut checked, initial), Some(initial));
            assert_eq!(Gesture::Idle.request_release(&mut checked, !initial), None);
            assert!(!checked.sync(initial, false));
        }
    }

    #[test]
    fn a_switch_acknowledgement_preserves_the_next_press_and_a_rejection_allows_retry() {
        let click = Gesture::Press(point(px(12.), px(12.)));
        for initial in [false, true] {
            let mut checked = crate::touch::Selection::new(initial);
            assert_eq!(click.request_release(&mut checked, initial), Some(!initial));
            assert!(!checked.sync(!initial, click != Gesture::Idle));
            assert_eq!(click.request_release(&mut checked, initial), Some(initial));
            // Reject the second click. The next activation must retry it.
            assert!(!checked.sync(!initial, false));
            assert_eq!(request_toggle(&mut checked), initial);
            // An unrelated host change still wins over an active press.
            assert!(!checked.sync(initial, true));
            assert!(checked.sync(!initial, true));
        }
    }

    #[test]
    fn short_thumb_drags_move_from_the_original_grip_in_both_directions() {
        let center = px(180.);
        for (start, thumb, end, on) in [(168., 171., 178., false), (192., 189., 182., true)] {
            let offset = px(start - thumb);
            let side = |x| touch_right(px(x), center, Some(offset), on);
            let direction = if on { -1. } else { 1. };
            assert_eq!(side(start + 8.5 * direction), on);
            assert_eq!(side(start + 9. * direction), !on);
            assert_eq!(touch_right(center, center, Some(px(0.)), on), !on);
            assert!(touch_right(center, center, None, on));
            assert_eq!(side(start), on);
            assert_eq!(side(end), !on);
            let preview = Gesture::TouchDrag(side(end));
            assert_eq!(preview.release(on, side(end)), Some(!on));
            assert_eq!(preview.release(on, side(start)), None);
        }
        assert!(!touch_right(px(178.), center, None, false));
    }

    #[test]
    fn touch_hold_toggles_from_either_side_and_does_not_own_the_next_drag() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        for checked in [false, true] {
            let motion = GlassSwitchMotion::Glass;
            let mut input = SwitchInput::new(checked, start, motion);
            input.begin_pending(checked, motion, start);
            input.track(Gesture::TouchHold, checked, at(167));
            let hold = input.gesture;
            assert!(hold.touch_tracking() && !hold.mouse_tracking());
            assert!(!hold.survives_disable(true));
            assert_eq!(hold.release(checked, checked), Some(!checked));
            assert_eq!(hold.release(checked, !checked), Some(!checked));
            // Ending or interrupting the hold revokes a later lift.
            input.track(Gesture::Idle, checked, at(180));
            assert_eq!(input.gesture.release(checked, !checked), None);
            input.begin_pending(checked, motion, at(185));
            input.track(Gesture::TouchDrag(!checked), checked, at(220));
            assert_eq!(input.gesture.release(checked, !checked), Some(!checked));
            input.track(Gesture::TouchDrag(checked), checked, at(260));
            assert_eq!(input.gesture.release(checked, checked), None);
        }
    }

    #[test]
    fn relocation_drops_direct_and_mouse_previews_but_keeps_a_host_transition() {
        let start = Instant::now();
        let at = start + Duration::from_millis(185);
        for checked in [false, true] {
            for motion in [
                GlassSwitchMotion::Glass,
                GlassSwitchMotion::Slide,
                GlassSwitchMotion::Instant,
            ] {
                for gesture in [
                    Gesture::Idle,
                    Gesture::Press(point(px(11.), px(12.))),
                    Gesture::Drag(!checked),
                    Gesture::TouchHold,
                    Gesture::TouchDrag(!checked),
                ] {
                    let mut input = SwitchInput::new(checked, start, motion);
                    let pending = gesture == Gesture::Idle;
                    if pending {
                        input.begin_pending(checked, motion, start);
                    } else {
                        input.track(gesture, checked, start);
                    }
                    let rest = input.relocate(checked, pending, at).unwrap();
                    assert_eq!(rest, GlassSwitchThumb::new(checked, at).sample_at(at));
                    assert_eq!(input.gesture.release(checked, !checked), None);
                    assert!(input.track(Gesture::TouchDrag(!checked), checked, at));
                    assert_eq!(input.gesture.release(checked, !checked), Some(!checked));
                }
            }
            let mut idle = SwitchInput::new(checked, start, GlassSwitchMotion::Glass);
            idle.sample(!checked, GlassSwitchMotion::Glass, start);
            let before = idle.thumb.sample_at(at);
            assert!(idle.relocate(!checked, false, at).is_none());
            assert_eq!(idle.thumb.sample_at(at), before);
        }
    }

    #[test]
    fn pending_touch_uses_down_time_across_late_paint_drag_and_regrip() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        let motion = GlassSwitchMotion::Glass;
        let mut input = SwitchInput::new(false, start, motion);
        let mut unpainted = SwitchInput::new(false, start, motion);
        let mut direct = GlassSwitchThumb::new(false, start);
        direct.press_at(false, at(5), motion);
        for ms in [75, 100] {
            let frame = input.sample_pending(false, motion, at(5), at(ms));
            assert_eq!(frame, direct.sample(at(ms)));
            assert!(frame.0.lift > 0.);
            assert!(matches!(input.gesture, Gesture::Idle));
        }
        assert!(input.track(Gesture::TouchDrag(true), false, at(125)));
        unpainted.begin_pending(false, motion, at(5));
        assert!(unpainted.track(Gesture::TouchDrag(true), false, at(125)));
        direct.drag_at(true, at(125), motion);
        assert_eq!(
            unpainted.sample(false, motion, at(150)),
            direct.sample(at(150))
        );
        assert_eq!(input.sample(false, motion, at(150)), direct.sample(at(150)));
        assert!(input.track(Gesture::Idle, false, at(180)));
        direct.release_at(false, at(180), motion);
        direct.press_at(false, at(235), motion);
        assert_eq!(
            input.sample_pending(false, motion, at(235), at(265)),
            direct.sample(at(265))
        );
    }

    #[test]
    fn coalesced_turns_match_individually_painted_drag_and_release() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        let motion = GlassSwitchMotion::Glass;
        for initial in [false, true] {
            for drag in [Gesture::Drag, Gesture::TouchDrag] {
                for delay in [8, 16, 90, 150, 230] {
                    let mut batched = SwitchInput::new(initial, start, motion);
                    let mut direct = GlassSwitchThumb::new(initial, start);
                    batched.track(Gesture::Press(Default::default()), initial, start);
                    direct.press_at(initial, start, motion);
                    batched.track(drag(!initial), initial, at(12));
                    direct.drag_at(!initial, at(12), motion);
                    batched.track(drag(initial), initial, at(12 + delay));
                    direct.drag_at(initial, at(12 + delay), motion);
                    let release = at(19 + delay);
                    batched.track(Gesture::Idle, initial, release);
                    direct.release_at(initial, release, motion);
                    for dt in [1, 8, 16, 32, 64, 120, 240, 480, 720] {
                        let now = release + Duration::from_millis(dt);
                        assert_eq!(batched.sample(initial, motion, now), direct.sample(now));
                    }
                }
            }
        }
    }

    #[test]
    fn a_crossing_on_lift_uses_the_drag_spring_except_for_a_mouse_preview_return() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        let motion = GlassSwitchMotion::Glass;
        for initial in [false, true] {
            for drag in [Gesture::Drag, Gesture::TouchDrag] {
                for last in [initial, !initial] {
                    for delay in [0, 8, 90, 150, 230] {
                        let up = at(220 + delay);
                        let mut input = SwitchInput::new(initial, start, motion);
                        let mut checked = crate::touch::Selection::new(initial);
                        input.track(Gesture::Press(Default::default()), initial, start);
                        input.track(drag(last), initial, at(220));
                        let final_side = !last;
                        let mut direct = if final_side == initial && input.gesture.mouse_tracking()
                        {
                            // The same lowering lens as a hold without any travel.
                            let mut held = GlassSwitchThumb::new(initial, start);
                            held.press_at(initial, start, motion);
                            held
                        } else {
                            let mut moved = input.thumb;
                            moved.drag_at(final_side, up, motion);
                            moved
                        };
                        direct.release_at(final_side, up, motion);
                        assert_eq!(
                            input.finish(&mut checked, final_side, up),
                            (final_side != initial).then_some(final_side),
                        );
                        for dt in [0, 8, 16, 32, 64, 120, 240, 480, 720] {
                            let now = up + Duration::from_millis(dt);
                            assert_eq!(input.sample(final_side, motion, now), direct.sample(now));
                        }
                    }
                }
            }
        }
    }

    #[test]
    fn a_separate_mouse_return_keeps_the_spring_even_without_a_frame_before_lift() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        let motion = GlassSwitchMotion::Glass;
        for initial in [false, true] {
            for gap in [0, 8, 16, 40, 100] {
                let mut input = SwitchInput::new(initial, start, motion);
                let mut checked = crate::touch::Selection::new(initial);
                input.track(Gesture::Press(Default::default()), initial, start);
                input.track(Gesture::Drag(!initial), initial, at(330));
                input.track(Gesture::Drag(initial), initial, at(700));
                let mut direct = input.thumb;
                let up = at(700 + gap);
                direct.release_at(initial, up, motion);
                assert_eq!(input.finish(&mut checked, initial, up), None);
                assert_eq!(checked.latest(), initial);
                for dt in [0, 16, 40, 90, 205, 480, 720] {
                    let now = up + Duration::from_millis(dt);
                    assert_eq!(input.sample(initial, motion, now), direct.sample(now));
                }
            }
        }
    }

    #[test]
    fn catching_an_unpainted_final_crossing_follows_the_host() {
        let start = Instant::now();
        let up = start + Duration::from_millis(220);
        let catch = up + Duration::from_millis(8);
        for motion in [
            GlassSwitchMotion::Glass,
            GlassSwitchMotion::Slide,
            GlassSwitchMotion::Instant,
        ] {
            for accepted in [false, true] {
                let mut checked = crate::touch::Selection::new(false);
                let mut input = SwitchInput::new(false, start, motion);
                input.track(Gesture::TouchDrag(false), false, start);
                let mut direct = input.thumb;
                assert_eq!(input.finish(&mut checked, true, up), Some(true));
                direct.drag_at(true, up, motion);
                direct.release_at(accepted, up, motion);
                direct.press_at(accepted, catch, motion);
                input.track(Gesture::TouchHold, accepted, catch);
                for dt in [0, 16, 90, 205, 700] {
                    let now = catch + Duration::from_millis(dt);
                    assert_eq!(input.sample(accepted, motion, now), direct.sample(now));
                }
            }
        }
    }

    #[test]
    fn coalesced_release_obeys_the_host_and_motion_preference() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        for accepted in [true, false] {
            for motion in [
                GlassSwitchMotion::Glass,
                GlassSwitchMotion::Instant,
                GlassSwitchMotion::Slide,
            ] {
                let mut input = SwitchInput::new(false, start, motion);
                input.track(Gesture::TouchDrag(true), false, start);
                assert!(!input.track(Gesture::TouchDrag(true), false, at(20)));
                input.track(Gesture::Idle, false, at(100));
                let (frame, moving) = input.sample(accepted, motion, at(110));
                assert_eq!(moving, motion != GlassSwitchMotion::Instant);
                if motion != GlassSwitchMotion::Glass {
                    assert_eq!((frame.lift, frame.stretch), (0., 0.));
                }
                let resting = GlassSwitchThumb::new(accepted, start);
                assert_eq!(
                    input.sample(accepted, motion, at(900)),
                    resting.sample(at(900))
                );
            }
        }
    }

    #[test]
    fn queue_delay_preserves_lift_without_retiming_release() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        let mut lift = Transition::at(0., start);
        lift.target(1., start, false, false);
        lift.resume_lift(start, at(16));
        assert_eq!(lift.start, start);
        let expected = lift.sample(at(66), false);
        lift.resume_lift(at(16), at(136));
        assert_eq!(lift.sample(at(136), false), expected);
        assert_eq!(lift.sample(at(275), false), (1., false));
        lift.target(0., at(275), false, false);
        lift.resume_lift(at(280), at(400));
        assert_eq!(lift.sample(at(480), false), (0., false));
    }

    #[test]
    fn click_toggles_and_drag_commits_only_a_changed_preview() {
        for initial in [false, true] {
            assert_eq!(Gesture::Idle.release(initial, !initial), None);
            assert_eq!(
                Gesture::Press(Default::default()).release(initial, initial),
                Some(!initial)
            );
            assert_eq!(Gesture::Drag(initial).release(initial, initial), None);
            assert_eq!(
                Gesture::Drag(!initial).release(initial, !initial),
                Some(!initial)
            );
        }
    }

    #[test]
    fn a_move_at_the_press_position_keeps_a_click() {
        let right = point(px(31.), px(12.));
        let left = point(px(10.), px(12.));
        let center = px(27.);
        let press = Gesture::Press(right);
        assert!(press.mouse_move(right, center, || true).is_none());
        assert_eq!(press.release(true, true), Some(false));
        let drag = press.mouse_move(left, center, || true).unwrap();
        assert_eq!(drag.release(true, false), Some(false));
        assert_eq!(
            drag.mouse_move(right, center, || true)
                .unwrap()
                .release(true, true),
            None
        );
    }

    #[test]
    fn repeated_moves_keep_drag_intent_and_still_detect_lost_capture() {
        let center = px(27.);
        let start = point(px(10.), px(12.));
        let press = Gesture::Press(start);
        assert!(press.mouse_move(start, center, || false) == Some(Gesture::Idle));
        let drag = press
            .mouse_move(point(px(12.), px(12.)), center, || true)
            .unwrap();
        assert_eq!(drag.release(false, false), None);
        assert!(drag.mouse_move(start, center, || true).is_none());
        assert!(drag.mouse_move(start, center, || false) == Some(Gesture::Idle));
        for side in [false, true] {
            for kind in [Gesture::Drag, Gesture::TouchDrag] {
                assert!(kind(side).drag_to(side).is_none());
                assert!(kind(side).drag_to(!side) == Some(kind(!side)));
            }
            // A rail hold keeps its tap intent and unrelated pointer events
            // cannot end or retarget a touch.
            assert!(Gesture::TouchHold.drag_to(side).is_none());
            for touch in [Gesture::TouchHold, Gesture::TouchDrag(side)] {
                assert!(touch.mouse_move(start, center, || true).is_none());
                assert!(touch.mouse_move(start, center, || false).is_none());
            }
        }
    }

    #[test]
    fn last_pointer_position_wins_even_without_a_final_move() {
        for checked in [false, true] {
            assert_eq!(Gesture::Drag(!checked).release(checked, checked), None);
            assert_eq!(
                Gesture::Drag(checked).release(checked, !checked),
                Some(!checked)
            );
            assert!(!Gesture::Drag(checked).survives_disable(false));
            assert!(Gesture::Drag(checked).survives_disable(true));
        }
        assert!(!Gesture::Idle.survives_disable(true));
        assert!(!Gesture::Press(Default::default()).survives_disable(true));
    }

    #[test]
    fn spring_overshoots_then_settles_and_reversals_are_continuous() {
        let start = Instant::now();
        let mut position = Transition::at(0., start);
        position.target(1., start, true, false);
        let at = |ms| start + Duration::from_millis(ms);
        let peak = position.sample(at(320), true).0;
        assert!((1.04..1.08).contains(&peak));
        assert_eq!(position.sample(at(700), true), (1., false));
        let middle = position.sample(at(120), true).0;
        assert!((0.4..0.65).contains(&middle));
        position.target(0., at(120), true, false);
        assert_eq!(position.sample(at(120), true).0, middle);
        assert_eq!(position.sample(at(820), true), (0., false));
    }

    #[test]
    fn held_drags_start_faster_without_restarting_the_same_leg() {
        for initial in [0., 1.] {
            let start = Instant::now();
            let target = 1. - initial;
            let mut drag = Transition::at(initial, start);
            let mut click = drag;
            drag.preview(target, start, true, false);
            click.preview(target, start, false, false);
            let sample = start + Duration::from_millis(105);
            let distance = |x: Transition| (x.sample(sample, true).0 - initial).abs();
            assert!(distance(drag) > distance(click));
            assert_eq!(click.velocity, 0.);
            let before = drag.sample(sample, true);
            drag.preview(target, sample, true, false);
            assert_eq!(drag.sample(sample, true), before);
            assert_eq!(drag.start, start);
            drag.preview(initial, sample, true, true);
            assert_eq!(drag.sample(sample, true), (initial, false));
            assert_eq!(drag.stretch(sample), 0.);
        }
    }

    #[test]
    fn turns_preserve_stretch_and_settle_with_the_thumb() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        for initial in [0., 1.] {
            for delay in [90, 150, 230] {
                let mut x = Transition::at(initial, start);
                x.preview(1. - initial, start, true, false);
                assert_eq!(x.stretch(start), 0.);
                assert!((x.stretch(at(165)) - 1.).abs() < 0.001);
                let turn = at(delay);
                let center = x.sample(turn, true).0;
                let stretch = x.stretch(turn);
                assert!(stretch > 0.25);
                x.preview(initial, turn, true, false);
                assert!((x.sample(turn, true).0 - center).abs() < f32::EPSILON);
                assert_eq!(x.stretch(turn), stretch);
                assert_eq!(x.stretch(at(delay + 330)), 0.);
                assert_eq!(x.sample(at(delay + 700), true), (initial, false));
            }
        }
    }

    #[test]
    fn short_turns_coast_while_late_turns_start_the_return() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        for initial in [0., 1.] {
            for delay in [90, 150, 230] {
                let mut drag = Transition::at(initial, start);
                drag.preview(1. - initial, start, true, false);
                let turn = at(delay);
                let mut passive = drag;
                passive.preview(initial, turn, false, false);
                drag.preview(initial, turn, true, false);
                let signed_speed = drag.velocity * (1. - 2. * initial);
                let fraction = signed_speed / passive.velocity.abs();
                match delay {
                    90 => assert!((0.6..0.75).contains(&fraction)),
                    150 => assert!(signed_speed.abs() < 0.15),
                    _ => assert!((-1.65..-1.45).contains(&signed_speed)),
                }
                let later = at(delay + 100);
                assert!(
                    (drag.sample(later, true).0 - initial).abs()
                        < (passive.sample(later, true).0 - initial).abs()
                );
            }
        }
    }

    #[test]
    fn reversing_a_stretched_lens_preserves_its_rate_then_narrows_it() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        for initial in [0., 1.] {
            for delay in [90, 120, 150, 190, 230, 280] {
                let mut x = Transition::at(initial, start);
                x.preview(1. - initial, start, true, false);
                let incoming = x.deformation(at(delay));
                x.preview(initial, at(delay), true, false);
                assert_eq!(x.deformation(at(delay)), incoming);
                if delay == 150 {
                    assert!(x.stretch(at(delay + 165)) < -0.4);
                }
                for t in [15, 65, 135, 155, 220, 300] {
                    let now = at(delay + t);
                    let dt = Duration::from_micros(250);
                    let measured = (x.stretch(now + dt) - x.stretch(now - dt)) / 0.0005;
                    assert!((measured - x.deformation(now).1).abs() < 0.002);
                }
                assert_eq!(x.deformation(at(delay + 330)), (0., 0.));
            }
        }
    }

    #[test]
    fn repeated_turns_keep_lens_deformation_bounded() {
        for period in [8, 16, 45, 90, 130, 180, 260] {
            let start = Instant::now();
            let mut x = Transition::at(0., start);
            for i in 0..64 {
                let turn = start + Duration::from_millis(i * period);
                x.preview((1 - i % 2) as f32, turn, true, false);
                for t in (0..period).step_by(4) {
                    let (strain, rate) = x.deformation(turn + Duration::from_millis(t));
                    assert!((-0.6..=1.2).contains(&strain), "{period} {strain}");
                    assert!(rate.abs() < 20.);
                }
            }
        }
    }

    #[test]
    fn a_stationary_center_does_not_freeze_strain_or_an_incoming_velocity() {
        let now = Instant::now();
        let later = now + Duration::from_millis(40);
        let mut thumb = GlassSwitchThumb::new(true, now);
        thumb.press_at(true, now, GlassSwitchMotion::Glass);
        let (first, _) = thumb.sample(later);
        assert_eq!((first.position, first.stretch), (1., 0.));

        // The spring and its visible strain share a time, not a rest test.
        thumb.position.strain_rate = 2.;
        let (held, _) = thumb.sample(later);
        assert_eq!(held.position, 1.);
        assert_eq!(held.stretch, held.lift * thumb.position.stretch(later));
        assert!(held.stretch > 0.);
        thumb.position.velocity = -1.;
        thumb.release_at(true, now, GlassSwitchMotion::Glass);
        assert_eq!(thumb.position.spring_end, Transition::RELEASE);
        assert!(thumb.sample(later).0.position < 1.);
    }

    #[test]
    fn white_thumb_finishes_from_release_without_extending_a_held_spring() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        for delay in [0, 65, 95, 230, 650] {
            let mut x = Transition::at(0., start);
            x.preview(1., start, delay > 0, false);
            let held = x;
            x.release(at(delay));
            let end = (delay + 480).min(700);
            assert_eq!(x.sample(at(delay), true), held.sample(at(delay), true));
            assert!(x.sample(at(end - 1), true).1);
            x.release(at(end - 1));
            assert_eq!(x.sample(at(end + 1), true), (1., false));
            assert_eq!(x.sample(at(1200), true), (1., false));
            assert!(held.sample(at(699), true).1);
        }
    }

    #[test]
    fn held_recoil_keeps_its_first_peak_and_lands_without_a_step() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        for initial in [0., 1.] {
            let mut held = Transition::at(initial, start);
            let target = 1. - initial;
            held.preview(target, start, true, false);
            for ms in [75, 155, 340, 420, 450, 500, 530] {
                let t = ms as f64 / 1000.;
                let raw = crate::GlassSpring::SWITCH.at_seconds(
                    f64::from(initial - target),
                    0.,
                    held.velocity.into(),
                    t,
                );
                let (value, speed, _) = held.state(at(ms), true);
                let weight = if ms <= 450 { 1. } else { 0.5 };
                assert!((value - target - raw.value as f32 * weight).abs() < 1e-6);
                assert!((speed - raw.velocity as f32 * weight).abs() < 1e-5);
            }
            for delay in [50, 140, 219, 220, 280] {
                let mut x = held;
                x.release(at(delay));
                for t in [0.449, 0.451, 0.468, 0.489, 0.491, 0.560, 0.610, 0.697] {
                    let numerical = (x.spring(t + 0.00025).0 - x.spring(t - 0.00025).0) / 0.0005;
                    assert!((x.spring(t).1 - numerical).abs() < 0.001, "{delay}, {t}");
                }
                let (p, v) = x.spring(x.spring_end - 0.0001);
                assert!((p - target).abs() < 1e-6 && v.abs() < 0.001);
            }
        }
    }

    #[test]
    fn interrupted_finish_inherits_the_visible_position_and_derivative() {
        let start = Instant::now();
        let mut x = Transition::at(0., start);
        x.preview(1., start, false, false);
        x.release(start);
        // Keep each difference on a single side of the envelope boundary.
        for t in [0.339, 0.341, 0.39, 0.43, 0.475] {
            let numerical = (x.spring(t + 0.0005).0 - x.spring(t - 0.0005).0) / 0.001;
            assert!((x.spring(t).1 - numerical).abs() < 0.001, "{t}");
        }
        let now = start + Duration::from_millis(405);
        let position = x.sample(now, true).0;
        x.preview(0., now, true, false);
        assert!((x.sample(now, true).0 - position).abs() < 1e-6);
        assert!(x.sample(now + Duration::from_millis(600), true).1);
        assert_eq!(
            x.sample(now + Duration::from_millis(700), true),
            (0., false)
        );
    }

    #[test]
    fn successive_drag_turns_are_continuous_and_do_not_accumulate_speed() {
        let start = Instant::now();
        let mut drag = Transition::at(0., start);
        for n in 0..24 {
            let now = start + Duration::from_millis(45 * n);
            let center = drag.sample(now, true).0;
            let span = drag.stretch(now);
            drag.preview((1 - n % 2) as f32, now, true, false);
            assert!((drag.sample(now, true).0 - center).abs() < 1e-6);
            assert_eq!(drag.stretch(now), span);
            assert!((0. ..=1.).contains(&center));
            assert!(drag.velocity.abs() < 4.);
        }
        assert_eq!(
            drag.sample(start + Duration::from_secs(2), true),
            (0., false)
        );
    }

    #[test]
    fn early_reversal_carries_momentum_in_both_directions() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        for initial in [0., 1.] {
            let mut x = Transition::at(initial, start);
            x.target(1. - initial, start, true, false);
            let turn = (x.sample(at(90), true).0 - initial).abs();
            x.target(initial, at(90), true, false);
            let distance = |ms| (x.sample(at(ms), true).0 - initial).abs();
            assert!(distance(120) > turn + 0.03);
            assert!(distance(240) < turn);
            assert_eq!(distance(790), 0.);
        }
    }

    #[test]
    fn system_motion_policy_and_explicit_override_are_distinct() {
        assert_eq!(
            GlassSwitchMotion::resolve(false, false, false),
            GlassSwitchMotion::Glass
        );
        let system = if cfg!(target_os = "macos") {
            GlassSwitchMotion::Slide
        } else {
            GlassSwitchMotion::Instant
        };
        assert_eq!(GlassSwitchMotion::resolve(false, false, true), system);
        for reduced in [false, true] {
            assert_eq!(
                GlassSwitchMotion::resolve(false, true, reduced),
                GlassSwitchMotion::Instant
            );
            assert_eq!(
                GlassSwitchMotion::resolve(true, false, reduced),
                GlassSwitchMotion::Instant
            );
        }
    }

    #[test]
    fn press_feedback_follows_lift_and_survives_a_change_to_reduced_motion() {
        use GlassSwitchMotion::{Glass, Instant as Jump, Slide};
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        for motion in [Slide, Jump] {
            let mut input = SwitchInput::new(false, start, Glass);
            input.track(Gesture::Press(Default::default()), false, start);
            let (rising, _) = input.sample(false, Glass, at(95));
            assert!(rising.track_press > 0. && rising.track_press < 1.);
            assert_eq!(rising.track_press, rising.lift);
            let (held, animating) = input.sample(false, motion, at(100));
            assert_eq!((held.lift, held.track_press, animating), (0., 1., false));
            input.track(Gesture::Drag(true), false, at(120));
            assert_eq!(input.sample(false, motion, at(140)).0.track_press, 1.);
            input.track(Gesture::Idle, false, at(150));
            assert_eq!(input.sample(false, motion, at(150)).0.track_press, 0.);
        }
    }

    #[test]
    fn reduced_motion_finishes_an_in_flight_lift_and_travel() {
        let now = Instant::now();
        for spring in [false, true] {
            let mut animation = Transition::at(0., now);
            animation.target(1., now, spring, false);
            let later = now + Duration::from_millis(50);
            assert!(animation.sample(later, spring).1);
            animation.target(1., later, spring, true);
            assert_eq!(animation.sample(later, spring), (1., false));
        }
    }
}

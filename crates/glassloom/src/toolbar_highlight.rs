//! Pointer feedback for circular actions in a window toolbar.
use crate::pair_motion::reduced_motion;
use gpui::{App, Bounds, Pixels, Window, fill, px, rgb};
use std::{cell::Cell, rc::Rc, time::Instant};

#[derive(Clone, Copy, PartialEq)]
enum Pose {
    Rest,
    Hover,
    Held,
    Outside,
}

impl Pose {
    // Signed overlay opacity. White lifts the face; black shades it.
    fn tint(self, dark: bool) -> f32 {
        match (self, dark) {
            (Self::Rest, _) => 0.,
            (Self::Hover, false) => -0.04,
            (Self::Hover, true) => 0.05,
            (Self::Held, false) => 0.66,
            (Self::Held, true) => 0.30,
            (Self::Outside, false) => 0.50,
            (Self::Outside, true) => 0.14,
        }
    }
}

#[derive(Clone, Copy)]
struct Transition {
    pose: Pose,
    dark: bool,
    start: Instant,
    from: f32,
    duration: f32,
}

impl Transition {
    fn opacity(self, now: Instant) -> f32 {
        let to = self.pose.tint(self.dark);
        if self.duration == 0. {
            return to;
        }
        let t = (now.saturating_duration_since(self.start).as_secs_f32() / self.duration).min(1.);
        to + (self.from - to) * (1. - t).powi(3)
    }

    fn retarget(self, pose: Pose, dark: bool, now: Instant, reduced: bool) -> Self {
        let duration = if reduced || self.dark != dark {
            0.
        } else {
            match (self.pose, pose) {
                (Pose::Outside, Pose::Held) => 0.16,
                (_, Pose::Held) => 0.09,
                (_, Pose::Outside) => 0.15,
                (Pose::Held | Pose::Outside, _) if dark => 0.32,
                (Pose::Held | Pose::Outside, _) => 0.265,
                _ => 0.,
            }
        };
        Self {
            pose,
            dark,
            start: now,
            from: self.opacity(now),
            duration,
        }
    }
}

pub(crate) fn paint(
    bounds: Bounds<Pixels>,
    held: bool,
    inside: bool,
    hovered: bool,
    dark: bool,
    window: &mut Window,
    cx: &mut App,
) {
    let pose = match (held, inside, hovered) {
        (true, true, _) => Pose::Held,
        (true, false, _) => Pose::Outside,
        (false, _, true) => Pose::Hover,
        _ => Pose::Rest,
    };
    let now = Instant::now();
    let state = window.use_keyed_state("toolbar-highlight", cx, |_, _| {
        Cell::new(Transition {
            pose,
            dark,
            start: now,
            from: 0.,
            duration: 0.,
        })
    });
    let state = state.read(cx);
    let mut transition = state.get();
    let reduced = reduced_motion(cx);
    if transition.pose != pose || transition.dark != dark || (reduced && transition.duration > 0.) {
        transition = transition.retarget(pose, dark, now, reduced);
        state.set(transition);
    }
    let opacity = transition.opacity(now);
    if now
        .saturating_duration_since(transition.start)
        .as_secs_f32()
        < transition.duration
    {
        window.request_animation_frame();
    }
    if opacity != 0. {
        let mut color = rgb(if opacity > 0. { 0xffffff } else { 0 });
        color.a = opacity.abs();
        let inset = px(2.).min(bounds.size.width * 0.1);
        let face = bounds.inset(inset);
        window.paint_quad(fill(face, color).corner_radii(face.size.height * 0.5));
    }
}

/// Members publish their lift during layout, before the single shared material is painted.
#[derive(Clone, Default)]
pub(crate) struct PairLift(Rc<[Cell<f32>; 2]>);

impl PairLift {
    pub(crate) fn set(&self, member: usize, value: f32) {
        self.0[member].set(value);
    }

    pub(crate) fn bounds(&self, mut bounds: Bounds<Pixels>, axis: gpui::Axis) -> Bounds<Pixels> {
        let [first, last] = self.0.each_ref().map(Cell::get);
        let cross = px(first.max(last));
        let (leading, trailing) = (px(1.5 * first), px(1.5 * last));
        let (left, right, top, bottom) = match axis {
            gpui::Axis::Horizontal => (leading, trailing, cross, cross),
            gpui::Axis::Vertical => (cross, cross, leading, trailing),
        };
        bounds.origin -= gpui::point(left, top);
        bounds.size.width += left + right;
        bounds.size.height += top + bottom;
        bounds
    }
}

#[derive(Clone, Copy)]
pub(crate) struct Lift {
    held: bool,
    start: Instant,
    from: f32,
    speed: f32,
}

impl Lift {
    pub(crate) fn new() -> Self {
        Self {
            held: false,
            start: Instant::now(),
            from: 0.,
            speed: 0.,
        }
    }

    fn duration(&self) -> f32 {
        if self.held { 0.09 } else { 0.125 }
    }

    fn sample(&self, now: Instant) -> (f32, f32, bool) {
        let target = if self.held { 1. } else { 0. };
        let elapsed = now.saturating_duration_since(self.start).as_secs_f32();
        let (value, speed) =
            crate::spring::lift(self.from, target, self.speed, elapsed, self.duration());
        (
            value,
            speed,
            elapsed < self.duration() && self.from != target,
        )
    }

    pub(crate) fn update(&mut self, held: bool, reduced: bool, window: &mut Window) -> f32 {
        let now = Instant::now();
        if reduced || !window.is_window_active() {
            self.held = false;
            self.from = 0.;
            self.speed = 0.;
            return 0.;
        }
        if held != self.held {
            let (from, speed, moving) = self.sample(now);
            self.from = from;
            self.held = held;
            self.start = now;
            // From rest preserve the measured cubic ease-out.
            self.speed = if moving {
                speed
            } else if held {
                3. / self.duration()
            } else {
                -3. / self.duration()
            };
        }
        let (value, _, moving) = self.sample(now);
        if moving {
            window.request_animation_frame();
        }
        value
    }
}

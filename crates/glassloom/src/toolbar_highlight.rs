//! Pointer feedback for circular actions in a window toolbar.
use crate::button::Tracking;
use gpui::{Bounds, Pixels, Subscription, Window, fill, px, rgb};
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
    fn remaining(self, now: Instant) -> f32 {
        if self.duration == 0. {
            return 0.;
        }
        let t = (now.saturating_duration_since(self.start).as_secs_f32() / self.duration).min(1.);
        (1. - t).powi(3)
    }

    fn blend(self, remaining: f32) -> f32 {
        let to = self.pose.tint(self.dark);
        if remaining == 0. {
            to
        } else {
            to + (self.from - to) * remaining
        }
    }

    fn opacity(self, now: Instant) -> f32 {
        self.blend(self.remaining(now))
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

/// The two effects share one input clock. Only toolbar members allocate
/// this state. Pointer edges can arrive between two layout passes.
pub(crate) struct Feedback {
    lift: Lift,
    tint: Cell<Transition>,
    // Layout publishes the lift and the fade weight together. Only the
    // destination tint needs to wait for the paint-time hit test.
    remaining: f32,
    preview: Option<(Instant, Subscription)>,
    reduced: bool,
    // Both lift and tint have settled at rest or hover. Keep the original
    // transitions for delayed touch edges with an earlier timestamp.
    idle: bool,
}

pub(crate) struct Frame {
    pub(crate) lift: f32,
    pub(crate) moving: bool,
}

impl Feedback {
    pub(crate) fn new(dark: bool, now: Instant) -> Self {
        Self {
            lift: Lift::new(now),
            remaining: 0.,
            tint: Cell::new(Transition {
                pose: Pose::Rest,
                dark,
                start: now,
                from: 0.,
                duration: 0.,
            }),
            preview: None,
            reduced: false,
            idle: true,
        }
    }

    // A touch can be resolved before the first layout. Start the same
    // response as a pointer, without arming the button or claiming the pan.
    pub(crate) fn preview(&mut self, down: Instant, subscription: Subscription) {
        self.retarget(Tracking::down(None), down);
        self.preview = Some((down, subscription));
    }

    pub(crate) fn end_preview(&mut self, down: Instant, now: Instant) {
        if matches!(&self.preview, Some((start, _)) if *start == down) {
            self.track(Tracking::Idle, now);
        }
    }

    pub(crate) fn track(&mut self, tracking: Tracking, at: Instant) {
        // The resolved mouse pair or a new pointer owns the next edge.
        // A deferred cancellation must not interrupt either one.
        self.preview = None;
        self.retarget(tracking, at);
    }

    fn retarget(&mut self, tracking: Tracking, at: Instant) {
        let old = self.tint.get();
        let pose = match tracking {
            Tracking::Pointer { inside: true, .. } => Pose::Held,
            Tracking::Pointer { inside: false, .. } => Pose::Outside,
            Tracking::Idle if matches!(old.pose, Pose::Rest | Pose::Hover) => return,
            Tracking::Idle => Pose::Rest,
        };
        if pose != old.pose {
            self.idle = false;
            let next = old.retarget(pose, old.dark, at, self.reduced);
            self.remaining = if next.duration == 0. { 0. } else { 1. };
            self.tint.set(next);
            self.lift.target(pose != Pose::Rest, at, self.reduced);
        }
    }

    pub(crate) fn layout(
        &mut self,
        tracking: Tracking,
        touch: Option<Instant>,
        dark: bool,
        reduced: bool,
        clock: impl FnOnce() -> Instant,
    ) -> Frame {
        if self.idle
            && tracking == Tracking::Idle
            && touch.is_none()
            && self.tint.get().dark == dark
            && self.reduced == reduced
        {
            return Frame {
                lift: 0.,
                moving: false,
            };
        }
        self.frame(tracking, touch, dark, reduced, clock())
    }

    fn frame(
        &mut self,
        tracking: Tracking,
        touch: Option<Instant>,
        dark: bool,
        reduced: bool,
        now: Instant,
    ) -> Frame {
        let tint = self.tint.get();
        if tint.dark != dark || reduced != self.reduced {
            self.tint.set(tint.retarget(tint.pose, dark, now, true));
        }
        if reduced != self.reduced {
            self.reduced = reduced;
            self.lift = Lift::new(now);
            if !reduced && matches!(tint.pose, Pose::Held | Pose::Outside) {
                self.lift.held = true;
                self.lift.from = 1.;
            }
        }
        if let Some(down) = touch {
            self.retarget(Tracking::down(None), down);
        } else {
            self.track(tracking, now);
        }
        let (lift, _, moving) = self.lift.sample(now);
        let tint = self.tint.get();
        self.remaining = tint.remaining(now);
        let moving = moving || self.remaining > 0.;
        self.idle = !moving && matches!(tint.pose, Pose::Rest | Pose::Hover);
        Frame { lift, moving }
    }

    fn opacity(&self, hovered: bool) -> f32 {
        let mut tint = self.tint.get();
        // Hover is known only after hit testing. Resolve the release target
        // without restarting its fade or dropping a short tap's feedback.
        if matches!(tint.pose, Pose::Rest | Pose::Hover) {
            tint.pose = if hovered { Pose::Hover } else { Pose::Rest };
            self.tint.set(tint);
        }
        tint.blend(self.remaining)
    }

    pub(crate) fn paint(&self, bounds: Bounds<Pixels>, hovered: bool, window: &mut Window) {
        let opacity = self.opacity(hovered);
        if opacity != 0. {
            let mut color = rgb(if opacity > 0. { 0xffffff } else { 0 });
            color.a = opacity.abs();
            let inset = px(2.).min(bounds.size.width * 0.1);
            let face = bounds.inset(inset);
            window.paint_quad(fill(face, color).corner_radii(face.size.height * 0.5));
        }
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
struct Lift {
    held: bool,
    start: Instant,
    from: f32,
    speed: f32,
}

impl Lift {
    fn new(now: Instant) -> Self {
        Self {
            held: false,
            start: now,
            from: 0.,
            speed: 0.,
        }
    }

    fn duration(&self) -> f32 {
        if self.held { 0.09 } else { 0.125 }
    }

    fn sample(&self, now: Instant) -> (f32, f32, bool) {
        let target = if self.held { 1. } else { 0. };
        if self.from == target {
            return (target, 0., false);
        }
        let elapsed = now.saturating_duration_since(self.start).as_secs_f32();
        let (value, speed) =
            crate::spring::lift(self.from, target, self.speed, elapsed, self.duration());
        (value, speed, elapsed < self.duration())
    }

    fn target(&mut self, held: bool, now: Instant, reduced: bool) {
        if reduced {
            return;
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
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::Duration;

    #[test]
    fn idle_paints_skip_time_but_acknowledge_appearance_and_late_input() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        let idle = Tracking::Idle;
        let asleep = || panic!("an idle toolbar action read the clock");
        let mut f = Feedback::new(false, start);
        assert!(!f.layout(idle, None, false, false, asleep).moving);
        assert_eq!(f.opacity(true), Pose::Hover.tint(false));
        assert_eq!(f.opacity(false), 0.);
        f.track(Tracking::down(None), start);
        f.track(idle, at(40));
        assert!(f.layout(idle, None, false, false, || at(220)).moving);
        assert!(f.opacity(false) > 0.);
        let incoming = f.lift.sample(at(60));
        let tint = f.tint.get().opacity(at(60));
        assert!(!f.layout(idle, None, false, false, || at(420)).moving);
        assert!(!f.layout(idle, None, false, false, asleep).moving);
        assert_eq!(f.opacity(false), 0.);
        f.preview(at(60), Subscription::new(|| {}));
        assert_eq!(f.lift.sample(at(60)), incoming);
        assert_eq!(f.tint.get().from, tint);
        f.end_preview(at(60), at(430));
        assert!(f.layout(idle, None, false, false, || at(440)).moving);
        f.layout(idle, None, false, false, || at(800));
        f.layout(idle, None, true, true, || at(810));
        assert_eq!(f.opacity(true), Pose::Hover.tint(true));
        f.preview(at(820), Subscription::new(|| {}));
        assert_eq!(f.opacity(true), Pose::Held.tint(true));
        assert!(!f.layout(idle, Some(at(820)), true, true, || at(825)).moving);
    }

    #[test]
    fn paint_resolves_hover_at_the_layout_phase_and_regrip_uses_event_time() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        let down = Tracking::down(None);
        for dark in [false, true] {
            let mut f = Feedback::new(dark, start);
            f.track(down, start);
            for ms in [0, 8, 17, 60, 90] {
                let frame = f.layout(down, None, dark, false, || at(ms));
                assert!((f.opacity(true) - Pose::Held.tint(dark) * frame.lift).abs() < 1e-5);
                assert_eq!(f.opacity(false), f.tint.get().opacity(at(ms)));
            }
            f.track(Tracking::Idle, at(100));
            let frame = f.layout(Tracking::Idle, None, dark, false, || at(240));
            assert_eq!((frame.lift, frame.moving), (0., true));
            let rest = f.opacity(false);
            let hover = f.opacity(true);
            assert_ne!(rest, hover);
            assert_eq!(hover, f.tint.get().opacity(at(240)));
            assert_eq!(f.opacity(false), rest);
            // A second press between two frames samples the actual edge.
            let incoming = f.tint.get().opacity(at(253));
            assert_ne!(rest, incoming);
            f.track(down, at(253));
            assert_eq!(f.tint.get().from, incoming);
            f.layout(down, None, dark, true, || at(260));
            assert_eq!(f.opacity(false), Pose::Held.tint(dark));
        }
    }

    #[test]
    fn delayed_paint_samples_the_same_edge_and_face_as_live_input() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        let down = Tracking::down(None);
        let mut pointer = Feedback::new(false, start);
        let mut touch = Feedback::new(false, start);
        pointer.track(down, start);
        for ms in [16, 32, 60, 90, 150] {
            let now = at(ms);
            let a = pointer.frame(down, None, false, false, now);
            let b = touch.frame(Tracking::Idle, Some(start), false, false, now);
            let expected = 1. - (1. - ms.min(90) as f32 / 90.).powi(3);
            assert_eq!(a.lift, b.lift);
            assert!((a.lift - expected).abs() < 1e-5);
            assert_eq!(a.moving, ms < 90);
            for feedback in [&pointer, &touch] {
                assert!((feedback.tint.get().opacity(now) - 0.66 * expected).abs() < 1e-5);
            }
        }
        let outside = down.moved(true, false);
        pointer.track(outside, at(155));
        assert_eq!(pointer.frame(outside, None, false, false, at(180)).lift, 1.);
        assert!(pointer.tint.get().opacity(at(180)) < 0.66);
        pointer.track(down, at(185));
        assert_eq!(pointer.frame(down, None, true, false, at(200)).lift, 1.);
        let reduced = pointer.frame(down, None, true, true, at(205));
        assert_eq!((reduced.lift, reduced.moving), (0., false));
        assert_eq!(pointer.tint.get().opacity(at(205)), 0.30);
        assert!(
            !pointer
                .frame(Tracking::Idle, None, true, true, at(210))
                .moving
        );
        assert_eq!(pointer.tint.get().opacity(at(210)), 0.);
    }

    #[test]
    fn an_unraised_tap_can_still_have_a_pending_tint() {
        let start = Instant::now();
        let mut feedback = Feedback::new(false, start);
        let idle = |f: &mut Feedback, t| f.frame(Tracking::Idle, None, false, false, t);
        assert!(!idle(&mut feedback, start).moving);
        feedback.track(Tracking::down(None), start);
        feedback.track(Tracking::Idle, start);
        let frame = idle(&mut feedback, start + Duration::from_millis(50));
        assert_eq!(frame.lift, 0.);
        assert!(frame.moving);
        assert!(!idle(&mut feedback, start + Duration::from_millis(300)).moving);
    }

    #[test]
    fn skipping_a_whole_touch_preserves_the_paired_outline_and_tint() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        let bounds = Bounds::new(gpui::point(px(3.), px(5.)), gpui::size(px(72.), px(36.)));
        for dark in [false, true] {
            for cancelled in [false, true] {
                for ms in [8, 24, 75, 180] {
                    let mut live = Feedback::new(dark, start);
                    let mut sparse = Feedback::new(dark, start);
                    live.frame(Tracking::Idle, Some(start), dark, false, at(1));
                    sparse.preview(start, Subscription::new(|| {}));
                    if cancelled {
                        live.frame(Tracking::Idle, None, dark, false, at(ms));
                        sparse.end_preview(start, at(ms));
                    } else {
                        // GPUI delivers both synthetic mouse edges at lift.
                        for feedback in [&mut live, &mut sparse] {
                            feedback.track(Tracking::down(None), at(ms));
                            feedback.track(Tracking::Idle, at(ms));
                        }
                    }
                    for delay in [0, 5, 25, 130, 400] {
                        let now = at(ms + delay);
                        let a = live.frame(Tracking::Idle, None, dark, false, now);
                        let b = sparse.frame(Tracking::Idle, None, dark, false, now);
                        assert_eq!((a.lift, a.moving), (b.lift, b.moving));
                        assert_eq!(live.tint.get().opacity(now), sparse.tint.get().opacity(now));
                        if delay == 5 {
                            assert!(b.lift > 0. && sparse.tint.get().opacity(now) > 0.);
                            let pair = PairLift::default();
                            pair.set(1, b.lift);
                            assert!(
                                pair.bounds(bounds, gpui::Axis::Horizontal).right()
                                    > bounds.right()
                            );
                            assert!(
                                pair.bounds(bounds, gpui::Axis::Vertical).bottom()
                                    > bounds.bottom()
                            );
                        }
                    }
                }
            }
        }
    }

    #[test]
    fn preview_notifications_cannot_cancel_a_new_contact_or_pointer() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        let mut feedback = Feedback::new(false, start);
        let dropped = Rc::new(Cell::new(0));
        let observe = || {
            let count = dropped.clone();
            Subscription::new(move || count.set(count.get() + 1))
        };
        feedback.preview(start, observe());
        feedback.frame(Tracking::Idle, Some(start), false, false, at(16));
        assert_eq!(dropped.get(), 0);
        feedback.end_preview(start, at(30));
        assert_eq!(dropped.get(), 1);
        let incoming = feedback.lift.sample(at(32));
        feedback.preview(at(32), observe());
        assert_eq!(incoming, feedback.lift.sample(at(32)));
        feedback.end_preview(start, at(33));
        assert!(feedback.lift.held);
        assert_eq!(dropped.get(), 1);
        feedback.track(Tracking::down(None), at(34));
        assert_eq!(dropped.get(), 2);
        feedback.end_preview(at(32), at(35));
        assert!(feedback.lift.held);
        feedback.track(Tracking::Idle, at(50));
        assert!(!feedback.lift.held);
    }

    #[test]
    fn a_reduced_motion_preview_changes_only_the_immediate_tint() {
        let start = Instant::now();
        let mut feedback = Feedback::new(true, start);
        feedback.frame(Tracking::Idle, None, true, true, start);
        feedback.preview(start, Subscription::new(|| {}));
        let held = feedback.frame(Tracking::Idle, Some(start), true, true, start);
        assert_eq!((held.lift, held.moving), (0., false));
        assert_eq!(feedback.tint.get().opacity(start), Pose::Held.tint(true));
        feedback.end_preview(start, start);
        let rest = feedback.frame(Tracking::Idle, None, true, true, start);
        assert_eq!((rest.lift, rest.moving), (0., false));
        assert_eq!(feedback.tint.get().opacity(start), 0.);
    }

    #[test]
    fn a_tap_between_frames_carries_velocity_through_release_and_regrip() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        let down = Tracking::down(None);
        let mut feedback = Feedback::new(true, start);
        feedback.track(down, start);
        let incoming = feedback.lift.sample(at(12));
        feedback.track(Tracking::Idle, at(12));
        let outgoing = feedback.lift.sample(at(12));
        assert_eq!(incoming, outgoing);
        let first = feedback.frame(Tracking::Idle, None, true, false, at(17));
        assert!(first.moving && first.lift > incoming.0);
        assert!(feedback.tint.get().opacity(at(17)) > 0.);
        let turning = feedback.lift.sample(at(72));
        feedback.track(down, at(72));
        assert_eq!(turning, feedback.lift.sample(at(72)));
        feedback.track(Tracking::Idle, at(83));
        let end = feedback.frame(Tracking::Idle, None, true, false, at(410));
        assert_eq!((end.lift, end.moving), (0., false));
        assert_eq!(feedback.tint.get().opacity(at(410)), 0.);
    }
}

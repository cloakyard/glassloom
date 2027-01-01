//! The reader and accessibility tree retain a clamped scroll position.
//! Only the content (including hit targets) moves relative to the viewport.
use super::GlassScrollReader;
use crate::GlassSpring;
use gpui::{
    AnyElement, App, Axis, Bounds, Element, ElementId, GlobalElementId, InspectorElementId,
    LayoutId, Pixels, TouchPhase, Window, point, px,
};
use std::{
    cell::Cell,
    rc::Rc,
    time::{Duration, Instant},
};

#[derive(Clone, Copy)]
enum Motion {
    Pull {
        raw: f32,
        last: Instant,
        speed: f32,
    },
    Coast(Instant),
    Return {
        start: Instant,
        from: f32,
        velocity: f32,
        accept_coast: bool,
    },
}

#[derive(Default)]
pub(super) struct Edge {
    enabled: Cell<bool>,
    motion: Cell<Option<Motion>>,
}

// Measured with a 352 pt SwiftUI ScrollView on macOS 27.3.1. Keep raw
// travel during contact so reversing the same distance unwinds exactly.
const RESISTANCE: f32 = 0.075;
#[cfg(target_os = "macos")]
pub(super) const COAST_SCALE: f32 = 0.43;
const RESPONSE: Duration = Duration::from_millis(490);

fn stretch(raw: f32, length: f32) -> f32 {
    let pull = raw * RESISTANCE;
    pull / (1. + pull.abs() / length.max(1.))
}

fn rate(step: f32, last: Instant, now: Instant) -> f32 {
    // Do not amplify packets delivered together after a stall.
    step / now.duration_since(last).as_secs_f32().max(1. / 120.)
}

impl Edge {
    pub(super) fn clear(&self) {
        self.motion.set(None);
    }

    pub(super) fn begin(&self, length: f32, now: Instant) {
        if !self.enabled.get() {
            return;
        }
        let offset = self.sample(length, now);
        let raw = offset / (RESISTANCE * (1. - offset.abs() / length.max(1.)).max(0.01));
        self.motion.set(Some(Motion::Pull {
            raw,
            last: now,
            speed: 0.,
        }));
    }

    pub(super) fn finish(&self, phase: TouchPhase, length: f32, now: Instant) -> bool {
        let Some(Motion::Pull { raw, last, speed }) = self.motion.get() else {
            return false;
        };
        let released = matches!(phase, TouchPhase::Ended);
        if raw == 0. {
            self.motion.set(released.then_some(Motion::Coast(now)));
            return false;
        }
        let from = stretch(raw, length);
        let recent = released && now.duration_since(last) < Duration::from_millis(50);
        // A stationary lift follows an exponential return. SwiftUI carries
        // outward travel through a fast lift, fading it out on short pulls.
        let carry = if recent {
            (speed / raw).clamp(0., 6.) * 5. * ((from.abs() - 11.) / 10.).clamp(0., 1.)
        } else {
            0.
        };
        let decay = std::f32::consts::TAU / RESPONSE.as_secs_f32();
        self.motion.set(Some(Motion::Return {
            start: now,
            from,
            velocity: from * (carry - decay),
            accept_coast: recent,
        }));
        true
    }

    // Consume tension before moving the logical offset. A momentum hit
    // launches just one spring even if AppKit continues to deliver deltas.
    pub(super) fn step(
        &self,
        old: f32,
        step: f32,
        limit: f32,
        length: f32,
        now: Instant,
    ) -> (f32, bool) {
        let motion = self.motion.get();
        let held = match motion {
            Some(Motion::Pull { raw, .. }) => raw,
            _ => 0.,
        };
        let desired = old + (step + held);
        let next = desired.clamp(-limit, 0.);
        let excess = desired - next;
        match motion {
            Some(Motion::Pull { last, .. }) => {
                self.motion.set(Some(Motion::Pull {
                    raw: excess,
                    last: now,
                    speed: rate(excess - held, last, now),
                }));
                (next, held != excess)
            }
            Some(Motion::Coast(last)) if now.duration_since(last) < Duration::from_millis(100) => {
                if excess == 0. {
                    self.motion.set(Some(Motion::Coast(now)));
                } else {
                    self.impact(now, last, 0., step, length);
                }
                (next, excess != 0.)
            }
            Some(Motion::Return {
                start,
                from,
                accept_coast: true,
                ..
            }) if step * from > 0. && now.duration_since(start) < Duration::from_millis(32) => {
                self.impact(now, start, self.sample(length, now), step, length);
                (next, true)
            }
            _ => {
                if next != old {
                    self.clear();
                }
                (next, false)
            }
        }
    }

    fn impact(&self, now: Instant, last: Instant, from: f32, step: f32, length: f32) {
        let velocity = stretch(rate(step, last, now) * 0.25, length) * 13.;
        self.motion.set(Some(Motion::Return {
            start: now,
            from,
            velocity,
            accept_coast: false,
        }));
    }

    fn sample(&self, length: f32, now: Instant) -> f32 {
        match self.motion.get() {
            Some(Motion::Pull { raw, .. }) => stretch(raw, length),
            Some(Motion::Return {
                start,
                from,
                velocity,
                ..
            }) => {
                let spring = GlassSpring::smooth(RESPONSE);
                let sample =
                    spring.sample(from.into(), 0., velocity.into(), now.duration_since(start));
                if sample.value.abs() < 0.1 && sample.velocity.abs() < 2. {
                    self.clear();
                    return 0.;
                }
                sample.value as f32
            }
            _ => 0.,
        }
    }
}

#[derive(Clone, Default)]
struct ScrollAxes(Rc<Cell<u8>>);

pub(super) struct Content {
    pub child: AnyElement,
    pub axis: Axis,
    pub reader: GlassScrollReader,
    pub bounce: bool,
}

#[cfg(not(gpui_accesskit))]
impl gpui::IntoElement for Content {
    type Element = Self;
    fn into_element(self) -> Self {
        self
    }
}

impl Element for Content {
    type RequestLayoutState = ();
    type PrepaintState = ();
    fn id(&self) -> Option<ElementId> {
        None
    }
    fn source_location(&self) -> Option<&'static std::panic::Location<'static>> {
        None
    }
    fn request_layout(
        &mut self,
        _: Option<&GlobalElementId>,
        _: Option<&InspectorElementId>,
        w: &mut Window,
        cx: &mut App,
    ) -> (LayoutId, ()) {
        (self.child.request_layout(w, cx), ())
    }
    fn prepaint(
        &mut self,
        _: Option<&GlobalElementId>,
        _: Option<&InspectorElementId>,
        _: Bounds<Pixels>,
        _: &mut (),
        w: &mut Window,
        cx: &mut App,
    ) {
        use gpui::Along;
        // An inner view must hand the next delta to a same-axis parent.
        // Track ancestry only during descent, independently for each axis.
        let axes = w.with_element_state(
            &GlobalElementId::default(),
            |state: Option<ScrollAxes>, _| {
                let axes = state.unwrap_or_default();
                (axes.clone(), axes)
            },
        );
        let bit = if self.axis == Axis::Vertical { 1 } else { 2 };
        let parent = axes.0.get();
        let edge = &self.reader.state.edge;
        let limit = self.reader.handle.max_offset().along(self.axis);
        edge.enabled
            .set(self.bounce && parent & bit == 0 && limit > px(0.));
        if limit > px(0.) {
            axes.0.set(parent | bit);
        }
        let shift = if matches!(
            edge.motion.get(),
            Some(Motion::Return { .. } | Motion::Pull { .. })
        ) {
            if !edge.enabled.get()
                || !w.is_window_active()
                || crate::pair_motion::reduced_motion(cx)
            {
                edge.clear();
                0.
            } else {
                edge.sample(
                    self.reader.handle.bounds().size.along(self.axis).into(),
                    Instant::now(),
                )
            }
        } else {
            0.
        };
        if matches!(edge.motion.get(), Some(Motion::Return { .. })) {
            w.request_animation_frame();
        }
        let offset = point(px(0.), px(0.)).apply_along(self.axis, |_| px(shift));
        w.with_element_offset(offset, |w| {
            self.child.prepaint(w, cx);
        });
        axes.0.set(parent);
    }
    fn paint(
        &mut self,
        _: Option<&GlobalElementId>,
        _: Option<&InspectorElementId>,
        _: Bounds<Pixels>,
        _: &mut (),
        _: &mut (),
        w: &mut Window,
        cx: &mut App,
    ) {
        self.child.paint(w, cx);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn match_swiftui_pulls_and_release_speed() {
        // macOS 27.3.1, 352 pt tall SwiftUI ScrollView, 20 precise deltas.
        for (distance, held, fast_peak) in [
            (90., 6., 6.),
            (325., 22., 28.),
            (500., 33., 42.5),
            (720., 46., 60.),
        ] {
            for sign in [-1., 1.] {
                let edge = Edge::default();
                edge.enabled.set(true);
                let old = if sign > 0. { 0. } else { -600. };
                let t = Instant::now();
                edge.begin(352., t);
                for i in 0..20 {
                    let now = t + Duration::from_micros(i * 8500);
                    let (next, moved) = edge.step(old, sign * distance / 20., 600., 352., now);
                    assert!(moved);
                    assert_eq!(next, old);
                }
                let up = t + Duration::from_millis(170);
                let pull = sign * edge.sample(352., up);
                assert!((pull - held).abs() < 1.);
                let at_lift = edge.motion.get();
                assert!(edge.finish(TouchPhase::Ended, 352., up));
                let peak = sign * edge.sample(352., up + Duration::from_millis(45));
                assert!((peak - fast_peak).abs() < 2.5);
                edge.motion.set(at_lift);
                let rested = up + Duration::from_millis(300);
                assert!(edge.finish(TouchPhase::Ended, 352., rested));
                assert!(sign * edge.sample(352., rested + Duration::from_millis(45)) < pull);
                assert_eq!(edge.sample(352., rested + Duration::from_secs(1)), 0.);
                assert!(edge.motion.get().is_none());
            }
        }
    }

    #[test]
    fn nested_edges_pass_through_and_reversals_repay_only_excess() {
        let edge = Edge::default();
        let now = Instant::now();
        edge.begin(352., now);
        assert_eq!(edge.step(0., 100., 90., 352., now), (0., false));
        edge.enabled.set(true);
        edge.begin(352., now);
        assert_eq!(edge.step(-30., 70., 90., 352., now), (0., true));
        assert_eq!(edge.step(0., -50., 90., 352., now), (-10., true));
        assert_eq!(edge.sample(352., now), 0.);
        assert!(!edge.finish(TouchPhase::Cancelled, 352., now));
        assert_eq!(edge.step(0., 10., 90., 352., now), (0., false));
    }

    #[test]
    fn coast_impacts_once_then_a_new_finger_catches_the_visible_position() {
        let edge = Edge::default();
        let t = Instant::now();
        edge.enabled.set(true);
        edge.begin(352., t);
        assert!(!edge.finish(TouchPhase::Ended, 352., t));
        let hit = t + Duration::from_millis(10);
        assert_eq!(edge.step(-5., 35., 500., 352., hit), (0., true));
        let next = hit + Duration::from_millis(10);
        assert_eq!(edge.step(0., 35., 500., 352., next), (0., false));
        let visible = edge.sample(352., next);
        assert!(visible > 0.);
        edge.begin(352., next);
        assert!((edge.sample(352., next) - visible).abs() < 0.001);
        assert!(edge.finish(TouchPhase::Cancelled, 352., next));
        assert_eq!(edge.sample(352., next + Duration::from_secs(1)), 0.);
    }
}

//! Presentation geometry only. The actual list, scroll bounds, accessibility
//! tree and key targets occupy their final positions from the first frame.
use crate::GlassSpring;
use gpui::{
    AnyElement, App, Bounds, ContentMask, Element, ElementId, GlobalElementId, InspectorElementId,
    LayoutId, Pixels, Window, point, px, size,
};
use std::time::Duration;

#[derive(Clone, Copy)]
pub(super) struct Reveal {
    pub source: Bounds<Pixels>,
    pub horizontal: bool,
    pub reverse: bool,
    lead: f32,
    across: f32,
    near: f32,
    carry: f32,
    round: f32,
    pub ink: f32,
}

impl Reveal {
    pub fn sample(
        source: Bounds<Pixels>,
        horizontal: bool,
        reverse: bool,
        elapsed: Duration,
        duration: Duration,
    ) -> Option<Self> {
        if elapsed >= duration {
            return None;
        }
        // Match the separate edges of the Web reveal, independent of FPS.
        let time = 400. * elapsed.as_secs_f64() / duration.as_secs_f64();
        let spring = GlassSpring::new(Duration::from_millis(320), 0.16).unwrap();
        let progress = |delay: f64, span: f64| {
            let t = (time - delay) / span;
            if t >= 1. {
                1.
            } else {
                spring.at_seconds(0., 1., 0., 0.4 * t.max(0.)).value as f32
            }
        };
        // Carry both ends away from the trigger together for the
        // first few frames. The trailing edge then returns separately.
        let u = (time / 78.).min(1.) as f32;
        Some(Self {
            source,
            horizontal,
            reverse,
            carry: u * u * (3. - 2. * u),
            lead: progress(12., 310.),
            across: progress(43., 285.),
            near: progress(83., 230.),
            round: progress(112., 234.),
            ink: progress(98., 204.).clamp(0., 1.),
        })
    }

    pub fn bounds(self, panel: Bounds<Pixels>) -> Bounds<Pixels> {
        // Project the real trigger into the snapped panel. A point anchor
        // (a context menu) starts as a small round lens.
        let axis = |start: Pixels, length: Pixels, at: Pixels, extent: Pixels, along: bool| {
            let seed = extent.max(px(16.)).min(length);
            let from = (at - start + (extent - seed) * 0.5).clamp(px(0.), length - seed);
            let to = length - from - seed;
            let (a, b) = if along {
                let travel = ((if self.reverse { from } else { to }) * 0.2).min(px(48.));
                let near = |v: Pixels| v * (1. - self.near) + travel * (self.carry - self.near);
                let far = |v: Pixels| v * (1. - self.lead) - travel * (self.carry - self.lead);
                if self.reverse {
                    (far(from), near(to))
                } else {
                    (near(from), far(to))
                }
            } else {
                (from * (1. - self.across), to * (1. - self.across))
            };
            (start + a, (length - a - b).max(px(1.)))
        };
        let (x, w) = axis(
            panel.left(),
            panel.size.width,
            self.source.left(),
            self.source.size.width,
            self.horizontal,
        );
        let (y, h) = axis(
            panel.top(),
            panel.size.height,
            self.source.top(),
            self.source.size.height,
            !self.horizontal,
        );
        // Carry the capsule from the actual button across the placement
        // gap. A contact point or a child row stays on the panel edge.
        let offset = if !self.horizontal && self.source.size.height > px(0.) {
            let initial = self.source.top().clamp(
                panel.top(),
                panel.bottom() - self.source.size.height.min(panel.size.height),
            );
            (self.source.top() - initial) * (1. - self.lead)
        } else {
            px(0.)
        };
        Bounds {
            origin: point(x, y + offset),
            size: size(w, h),
        }
    }

    pub fn radius(self, bounds: Bounds<Pixels>, target: Pixels) -> Pixels {
        let limit = bounds.size.width.min(bounds.size.height) * 0.5;
        (target + (px(80.) - target) * (1. - self.round)).clamp(px(0.), limit)
    }
}

// Mask only paint, after GPUI has performed layout and registered all hits.
// Never retain a closed command or duplicate the list during a transition.
pub(super) struct RevealingList(pub AnyElement, pub Reveal);

#[cfg(not(gpui_accesskit))]
impl gpui::IntoElement for RevealingList {
    type Element = Self;
    fn into_element(self) -> Self {
        self
    }
}

impl Element for RevealingList {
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
        (self.0.request_layout(w, cx), ())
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
        self.0.prepaint(w, cx);
    }
    fn paint(
        &mut self,
        _: Option<&GlobalElementId>,
        _: Option<&InspectorElementId>,
        bounds: Bounds<Pixels>,
        _: &mut (),
        _: &mut (),
        w: &mut Window,
        cx: &mut App,
    ) {
        // A square paint mask would flash the first highlighted row
        // outside the moving glass. Inscribe it while the rim is round.
        let mut visible = self.1.bounds(bounds);
        let inset = self.1.radius(visible, px(0.)) * (1. - std::f32::consts::FRAC_1_SQRT_2);
        visible.origin += point(inset, inset);
        visible.size.width -= inset * 2.;
        visible.size.height -= inset * 2.;
        let mask = ContentMask { bounds: visible };
        w.with_content_mask(Some(mask), |w| self.0.paint(w, cx));
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn desktop_trigger_exposes_commands_immediately_unless_customized() {
        let surface = crate::GlassMenuSurface::default();
        let source = Bounds::new(point(px(32.), px(10.)), size(px(90.), px(28.)));
        let start = |period| Reveal::sample(source, false, false, Duration::ZERO, period);
        assert!(start(surface.opening_time(false, false, 0)).is_none());
        assert!(start(surface.opening_time(true, false, 0)).is_some());
        assert!(start(surface.opening_time(false, true, 0)).is_some());
        assert!(start(surface.opening_time(false, false, 1)).is_some());
        let custom = surface.reveal_duration(Duration::from_millis(180));
        assert!(start(custom.opening_time(false, false, 0)).is_some());
        let instant = surface.reveal_duration(Duration::ZERO);
        assert!(start(instant.opening_time(true, false, 0)).is_none());
    }

    #[test]
    fn the_near_edge_returns_before_the_corners_and_commands_finish() {
        let panel = Bounds::new(point(px(12.), px(32.)), size(px(224.), px(300.)));
        let source = Bounds::new(point(px(192.), px(32.)), size(px(44.), px(44.)));
        let at = |t| {
            Reveal::sample(
                source,
                false,
                false,
                Duration::from_millis(t),
                Duration::from_millis(400),
            )
            .unwrap()
        };
        let drop = at(80);
        let mid = at(140);
        assert_eq!(drop.ink, 0.);
        let seed = drop.bounds(panel);
        assert!(seed.size.height > seed.size.width);
        assert!(drop.bounds(panel).top() > mid.bounds(panel).top());
        assert!(mid.bounds(panel).bottom() > drop.bounds(panel).bottom());
        assert!(mid.radius(mid.bounds(panel), px(20.)) > px(44.));
        assert!(mid.ink > 0. && mid.ink < 1.);
        assert_eq!(at(390).bounds(panel), panel);
    }

    #[test]
    fn flipped_and_nested_reveals_keep_their_anchor_then_clear_the_far_edge() {
        let panel = Bounds::new(point(px(40.), px(80.)), size(px(200.), px(240.)));
        let duration = Duration::from_millis(400);
        for (side, reverse, x, y) in [
            (false, false, 180., 0.),
            (false, true, 180., 400.),
            (true, false, 0., 120.),
            (true, true, 320., 120.),
        ] {
            let source = Bounds::new(point(px(x), px(y)), size(px(36.), px(36.)));
            let at =
                |ms| Reveal::sample(source, side, reverse, Duration::from_millis(ms), duration);
            let first = at(0).unwrap().bounds(panel);
            let early = at(70).unwrap();
            let late = at(290).unwrap();
            assert_eq!(first.size, source.size);
            assert_eq!(early.ink, 0.);
            assert!(late.ink > 0.99);
            if side {
                assert_eq!(
                    first.left(),
                    if reverse {
                        panel.right() - px(36.)
                    } else {
                        panel.left()
                    }
                );
                assert!(early.bounds(panel).size.width > first.size.width);
            } else {
                assert_eq!(first, source);
                assert!(
                    (early.bounds(panel).top() - panel.top()).abs()
                        < (first.top() - panel.top()).abs()
                );
                assert!(early.bounds(panel).size.height > first.size.height);
            }
            assert_eq!(at(399).unwrap().bounds(panel), panel);
            assert!(at(400).is_none());
            assert!(
                Reveal::sample(source, side, reverse, Duration::ZERO, Duration::ZERO).is_none()
            );
        }
    }
}

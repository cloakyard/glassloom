//! Custom tab rows use the same motion and release rules as GlassTabView.
use super::{GlassTabMotion, Motion, Position, Rect, reduced_motion};
use gpui::{App, Window, px};
use std::time::{Duration, Instant};

/// Visual state only. Keep the original tab rectangles for input and the
/// host's selection for page content until [GlassTabDrag::release].
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct GlassTabDragFrame {
    /// Raised outline, including resistance, expansion and landing. Apply
    /// the same inset here as to the resting selection.
    pub lens: Rect,
    /// Index under the optical center. Can be absent over a gap.
    pub highlight: Option<usize>,
    /// Continuous lift for fading between the resting and raised materials.
    pub lift: f32,
    /// A press still owns this row, including a stationary hold.
    pub held: bool,
    /// Request another sample even if no new input arrives.
    pub active: bool,
}

/// The [crate::GlassTabView] drag response for a host-drawn row. Each
/// position in the supplied slice identifies one tab. Keep the order stable
/// during contact, and cancel before hiding or reordering destinations.
///
/// The host owns input routing and selection. Claim the pointer only after
/// [Self::press] succeeds. Consume that press and release instead of also
/// forwarding a click. Keyboard and accessibility actions can update the
/// host selection directly. Feed the accepted index back on the next frame.
///
/// ```
/// use glassloom::{GlassTabDrag, gpui::{Bounds, point, px, size}};
/// use std::time::Instant;
///
/// let slots = [0., 96.].map(|x| Bounds::new(point(px(x), px(0.)), size(px(96.), px(62.))));
/// let mut drag = GlassTabDrag::default();
/// let now = Instant::now();
/// drag.sample(0, &slots, now, false).unwrap();
/// assert!(drag.press(slots[0].center(), false, now));
/// drag.track(slots[1].center(), now);
/// assert_eq!(drag.release(slots[1].center(), now), Some(1));
/// assert_eq!(drag.release(slots[1].center(), now), None);
/// ```
#[derive(Default)]
pub struct GlassTabDrag {
    state: Motion,
}

impl GlassTabDrag {
    /// Choose a response for future presses. The default follows the input device.
    pub fn new(motion: GlassTabMotion) -> Self {
        Self {
            state: Motion {
                motion,
                ..Motion::default()
            },
        }
    }

    /// Sample once per GPUI render. Respects system Reduce Motion and
    /// schedules only the frames needed for the current motion.
    pub fn frame(
        &mut self,
        selected: usize,
        slots: &[Rect],
        w: &Window,
        cx: &App,
    ) -> Option<GlassTabDragFrame> {
        let frame = self.sample(selected, slots, Instant::now(), reduced_motion(cx))?;
        if frame.active {
            w.request_animation_frame();
        }
        Some(frame)
    }

    /// Supply the full, unscaled hit rectangles before the first press and
    /// on each layout. A resize cancels contact. Empty, nonfinite or invalid
    /// slots and an absent selection clear the gesture and return None.
    /// Use a monotonic clock for this method and all pointer events.
    pub fn sample(
        &mut self,
        selected: usize,
        slots: &[Rect],
        now: Instant,
        reduce_motion: bool,
    ) -> Option<GlassTabDragFrame> {
        // Indices are the identities in a custom row. Compare the actual
        // bounds, even if the host updated its slice in place. An unchanged
        // layout already passed validation and needs no synthetic key list.
        let changed = self.state.boxes != slots;
        if selected >= slots.len()
            || changed
                && slots.iter().any(|r| {
                    r.size.width <= px(0.)
                        || r.size.height <= px(0.)
                        || ![r.left(), r.right(), r.top(), r.bottom()]
                            .into_iter()
                            .all(|v| f32::from(v).is_finite())
                })
        {
            *self = Self::new(self.state.motion);
            return None;
        }
        let s = &mut self.state;
        if changed {
            s.replace_layout(slots.iter().copied());
        }
        s.sync_selection(selected, now);
        let mut style = s.style(None);
        if reduce_motion {
            style.duration = Duration::ZERO;
        }
        let frame = s.sample(now, style);
        let moving = s.leg.is_some() && !s.resting_release(now);
        Some(GlassTabDragFrame {
            lens: frame.optical_bounds(style),
            highlight: s.target(frame.rect.center()),
            lift: frame.lift.clamp(0., 1.),
            held: s.grip.is_some(),
            active: !reduce_motion && s.needs_frame(frame, moving, true, now),
        })
    }

    /// Return true when this row claims the press. Set `touch` for direct
    /// contact, independently of the chosen motion profile.
    pub fn press(&mut self, at: Position, touch: bool, now: Instant) -> bool {
        if self.held() {
            return false;
        }
        let Some(index) = self.state.target(at) else {
            return false;
        };
        self.state.begin(index, at, touch, now);
        true
    }

    /// Update the preview. A predominantly vertical departure before the
    /// horizontal drag begins cancels the gesture.
    pub fn track(&mut self, at: Position, now: Instant) {
        if f32::from(at.x).is_finite() && f32::from(at.y).is_finite() {
            self.state.track(at, now);
        } else {
            self.cancel(now);
        }
    }

    /// Return the hit index once, including a hit on the selected tab.
    /// A release in a gap, outside the strip or after cancellation returns
    /// None. Reject obscured targets in the host with [Self::cancel].
    pub fn release(&mut self, at: Position, now: Instant) -> Option<usize> {
        let Some(index) = self.state.target(at) else {
            self.cancel(now);
            return None;
        };
        self.state
            .finish_input(Some(at), Some(index), now)
            .map(|(index, _)| index)
    }

    /// Return the lens to the current selection on Escape, a lost button
    /// or window deactivation. Late releases have no effect.
    pub fn cancel(&mut self, now: Instant) {
        self.state.cancel(now);
    }

    /// A press, including an initial press before the first movement.
    pub fn held(&self) -> bool {
        self.state.grip.is_some()
    }

    /// Identify the owning direct contact without confusing it with a mouse.
    pub fn touch_origin(&self) -> Option<Position> {
        self.state.grip.filter(|g| g.touch_input).map(|g| g.start)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use gpui::{point, size};

    fn row() -> [Rect; 3] {
        [0., 100., 200.].map(|x| Rect::new(point(px(x), px(20.)), size(px(92.), px(54.))))
    }

    #[test]
    fn a_turn_moves_the_preview_but_only_the_last_hit_is_committed() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        let slots = row();
        let [a, b, c] = slots.map(|slot| slot.center());
        for mode in [GlassTabMotion::Pointer, GlassTabMotion::Touch] {
            let mut drag = GlassTabDrag::new(mode);
            let initial = drag.sample(0, &slots, start, false).unwrap();
            assert!(!initial.active);
            assert!(drag.press(a, false, start));
            drag.track(c, at(50));
            let outward = drag.sample(0, &slots, at(320), false).unwrap();
            assert!(outward.held && outward.lift > 0.);
            assert_eq!(outward.highlight, Some(2));
            drag.track(b, at(320));
            let inward = drag.sample(0, &slots, at(600), false).unwrap();
            assert!(inward.lens.center().x < outward.lens.center().x);
            assert_eq!(inward.highlight, Some(1));
            assert_eq!(drag.release(b, at(620)), Some(1));
            assert_eq!(drag.release(b, at(621)), None);
            let landed = drag.sample(1, &slots, at(1500), false).unwrap();
            assert_eq!(landed.lens, slots[1]);
            assert!(!landed.held && !landed.active);
        }
    }

    #[test]
    fn cancellation_gaps_invalid_input_and_geometry_changes_discard_the_press() {
        let t = Instant::now();
        let slots = row();
        let [a, b, c] = slots.map(|slot| slot.center());
        let mut drag = GlassTabDrag::default();
        assert!(!drag.press(a, false, t));
        drag.sample(1, &slots, t, false).unwrap();
        let gap = point(px(96.), a.y);
        assert!(!drag.press(gap, false, t));
        assert!(drag.press(a, true, t));
        assert_eq!(drag.touch_origin(), Some(a));
        assert!(!drag.press(c, false, t));
        assert_eq!(drag.release(gap, t), None);
        for bad in [point(a.x, a.y + px(14.)), point(px(f32::NAN), a.y)] {
            assert!(drag.press(a, false, t));
            drag.track(bad, t);
            assert_eq!(drag.release(b, t), None);
        }
        assert!(drag.press(a, false, t));
        drag.sample(1, &slots[..2], t, false).unwrap();
        assert_eq!(drag.release(b, t), None);
        assert!(drag.press(a, false, t));
        assert!(drag.sample(3, &slots, t, false).is_none());
        assert_eq!(drag.release(b, t), None);
    }

    #[test]
    fn a_coalesced_lift_matches_a_final_move_for_both_devices_and_motion_overrides() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        let slots = row();
        let [a, b, c] = slots.map(|slot| slot.center());
        // Both vertical departures end *inside* an unselected tab. Neither
        // may select it. Slop, a diagonal tie and an established horizontal
        // drag keep ownership even with vertical travel on the final packet.
        let cases = [
            (b, None, b + point(px(1.), px(14.)), None),
            (b, None, b - point(px(1.), px(14.)), None),
            (b, None, b + point(px(1.), px(6.)), Some(1)),
            (b, None, b + point(px(8.), px(8.)), Some(1)),
            (b, Some(c), b + point(px(1.), px(14.)), Some(1)),
            (a, None, c, Some(2)),
            (a, Some(c), a, Some(0)),
        ];
        for mode in [
            GlassTabMotion::Automatic,
            GlassTabMotion::Pointer,
            GlassTabMotion::Touch,
        ] {
            for touch in [false, true] {
                for reduced in [false, true] {
                    for (down, via, up, expected) in cases {
                        let run = |separate| {
                            let mut drag = GlassTabDrag::new(mode);
                            drag.sample(0, &slots, start, reduced).unwrap();
                            assert!(drag.press(down, touch, start));
                            if let Some(via) = via {
                                drag.track(via, at(50));
                            }
                            drag.sample(0, &slots, at(80), reduced).unwrap();
                            if separate {
                                drag.track(up, at(100));
                            }
                            let result = drag.release(up, at(100));
                            assert!(!drag.held());
                            assert_eq!(drag.release(up, at(101)), None);
                            let selected = result.unwrap_or(0);
                            let frames = [100, 108, 116, 180, 1140]
                                .map(|ms| drag.sample(selected, &slots, at(ms), reduced).unwrap());
                            assert_eq!(frames[4].lens, slots[selected]);
                            assert!(!frames[4].active);
                            (result, frames)
                        };
                        let separate = run(true);
                        assert_eq!(separate.0, expected);
                        assert_eq!(run(false), separate, "{mode:?} {touch} {reduced} {up:?}");
                    }
                }
            }
        }
    }

    #[test]
    fn positional_rows_reuse_valid_layouts_but_detect_in_place_changes() {
        let t = Instant::now();
        let mut slots = row();
        let [a, b, c] = slots.map(|slot| slot.center());
        let mut drag = GlassTabDrag::default();
        drag.sample(0, &slots, t, false).unwrap();
        assert_eq!(drag.state.keys.capacity(), 0);
        let allocation = drag.state.boxes.as_ptr();
        assert!(drag.press(c, true, t));
        assert_eq!(drag.release(c, t), Some(2));
        assert!(drag.press(b, false, t));
        // Accept the previous change without cancelling the next grip.
        assert!(drag.sample(2, &slots, t, false).unwrap().held);
        assert_eq!(drag.state.pending_selection, None);
        slots[1].size.width -= px(1.);
        let after_resize = drag.sample(2, &slots, t, false).unwrap();
        assert_eq!(after_resize.lens, slots[2]);
        assert!(!after_resize.held && !after_resize.active);
        assert_eq!(drag.state.boxes.as_ptr(), allocation);
        assert_eq!(drag.release(b, t), None);
        // The selected index may disappear at the same time as a resize.
        assert_eq!(
            drag.sample(0, &slots[..1], t, false).unwrap().lens,
            slots[0]
        );
        assert!(drag.press(a, true, t));
        slots[0].origin.x = px(f32::NAN);
        assert!(drag.sample(0, &slots[..1], t, false).is_none());
        assert!(!drag.held() && !drag.press(a, true, t));
        slots[0].origin.x = px(f32::MAX);
        slots[0].size.width = px(f32::MAX);
        assert!(drag.sample(0, &slots, t, false).is_none());
    }

    #[test]
    fn reduced_motion_steps_to_whole_tabs_and_the_release_can_be_rejected() {
        let t = Instant::now();
        let slots = row();
        let [a, b, c] = slots.map(|slot| slot.center());
        let mut drag = GlassTabDrag::default();
        drag.sample(0, &slots, t, false);
        drag.press(a, true, t);
        drag.track(c, t);
        for i in [2, 1, 2] {
            drag.track(slots[i].center(), t);
            let f = drag.sample(0, &slots, t, true).unwrap();
            assert_eq!(f.lens, slots[i]);
            assert_eq!(f.lift, 0.);
            assert!(!f.active && f.held);
        }
        assert_eq!(drag.release(b, t), Some(1));
        assert_eq!(drag.sample(0, &slots, t, true).unwrap().lens, slots[0]);
    }
}

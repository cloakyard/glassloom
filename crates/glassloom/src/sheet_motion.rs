//! SwiftUI's sheet travels at a fixed size. The panel fades in before the backdrop settles.
use crate::SheetAction;
use std::time::{Duration, Instant};

#[derive(Debug, Clone, Copy, PartialEq)]
pub(super) struct Frame {
    pub rise: f32,
    pub face: f32,
    pub backdrop: f32,
}

impl Frame {
    const HIDDEN: Self = Self {
        rise: 1.,
        face: 0.,
        backdrop: 0.,
    };
    const SHOWN: Self = Self {
        rise: 0.,
        face: 1.,
        backdrop: 1.,
    };

    fn at(progress: f32, entering: bool) -> Self {
        let p = progress.clamp(0., 1.);
        Self {
            rise: 1. - p * p * (3. - 2. * p),
            face: if entering { (p * 2.).min(1.) } else { p },
            backdrop: p,
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub(super) enum Motion {
    Opening(Instant),
    Ready,
    Closing(Instant, Frame, SheetAction),
    Done,
}

impl Motion {
    // In both native replays the backdrop stayed fully dimmed for about 45 ms
    // before a queued Escape took effect. Reserve the result during that hold.
    pub fn dismiss_after_entry(&mut self, now: Instant) {
        *self = Self::Closing(
            now + Duration::from_millis(45),
            Frame::SHOWN,
            SheetAction::Cancel,
        );
    }

    pub fn dismiss(&mut self, action: SheetAction, now: Instant) -> bool {
        if matches!(self, Self::Closing(..) | Self::Done) {
            return false;
        }
        let from = self.sample(now, false).0;
        *self = Self::Closing(now, from, action);
        true
    }

    // The parent owns the backdrop throughout the child's travel.
    pub fn sample_nested(
        &mut self,
        now: Instant,
        reduced: bool,
        queued: bool,
    ) -> (Frame, Option<SheetAction>) {
        // In the native interrupted replay, the fully arrived panel keeps its
        // default action briefly before the next sheet takes keyboard focus.
        let handoff_ms = if queued { 20. } else { 0. };
        let (mut frame, result) = self.sample_with_handoff(now, reduced, handoff_ms);
        frame.backdrop = 1.;
        (frame, result)
    }

    // Sample by elapsed time so a missed frame never extends the presentation.
    pub fn sample(&mut self, now: Instant, reduced: bool) -> (Frame, Option<SheetAction>) {
        self.sample_with_handoff(now, reduced, 0.)
    }

    fn sample_with_handoff(
        &mut self,
        now: Instant,
        reduced: bool,
        handoff_ms: f32,
    ) -> (Frame, Option<SheetAction>) {
        let ms = |start| (now.saturating_duration_since(start).as_secs_f64() * 1000.) as f32;
        match *self {
            Self::Opening(start) => {
                let elapsed = ms(start) - 20.;
                if reduced || elapsed >= 262. + handoff_ms {
                    *self = Self::Ready;
                    (Frame::SHOWN, None)
                } else {
                    (Frame::at(elapsed / 262., true), None)
                }
            }
            Self::Closing(start, from, action) => {
                let elapsed = ms(start);
                if reduced || elapsed >= 253. + handoff_ms {
                    *self = Self::Done;
                    (Frame::HIDDEN, Some(action))
                } else {
                    // Reverse from the current presentation even if dismissed during entry.
                    let out = Frame::at(1. - elapsed / 253., false);
                    (
                        Frame {
                            rise: from.rise + (1. - from.rise) * out.rise,
                            face: from.face * out.face,
                            backdrop: from.backdrop * out.backdrop,
                        },
                        None,
                    )
                }
            }
            Self::Ready => (Frame::SHOWN, None),
            Self::Done => (Frame::HIDDEN, None),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn nested_sheet_moves_over_a_steady_backdrop_and_returns_one_result() {
        for choice in [SheetAction::Cancel, SheetAction::Confirm] {
            let now = Instant::now();
            let at = |ms| now + Duration::from_millis(ms);
            let mut child = Motion::Opening(now);
            let entry = child.sample_nested(at(105), false, false).0;
            assert_eq!(entry.backdrop, 1.);
            assert!(entry.face > 0. && entry.face < 1. && entry.rise > 0.5);
            assert_eq!(
                child.sample_nested(at(320), false, false),
                (Frame::SHOWN, None)
            );
            assert!(child.dismiss(choice, at(325)));
            assert!(!child.dismiss(choice, at(326)));
            let exit = child.sample_nested(at(450), false, false).0;
            assert_eq!(exit.backdrop, 1.);
            assert!((0.4..0.6).contains(&exit.face) && (0.4..0.6).contains(&exit.rise));
            let (end, result) = child.sample_nested(at(610), false, false);
            assert_eq!((end.face, end.backdrop, result), (0., 1., Some(choice)));
            assert_eq!(child.sample_nested(at(630), false, false).1, None);
        }
    }

    #[test]
    fn reducing_motion_in_flight_preserves_parent_and_finishes_child() {
        let now = Instant::now();
        let mut child = Motion::Opening(now);
        assert_eq!(child.sample_nested(now, true, false), (Frame::SHOWN, None));
        assert!(child.dismiss(SheetAction::Cancel, now));
        let (end, result) = child.sample_nested(now, true, false);
        assert_eq!(
            (end.face, end.backdrop, result),
            (0., 1., Some(SheetAction::Cancel))
        );
    }

    #[test]
    fn queued_child_keys_hold_only_the_settled_frame_before_handoff() {
        let now = Instant::now();
        let at = |ms| now + Duration::from_millis(ms);
        let mut child = Motion::Opening(now);
        assert_eq!(
            child.sample_nested(at(290), false, true),
            (Frame::SHOWN, None)
        );
        assert!(matches!(child, Motion::Opening(_)));
        child.sample_nested(at(302), false, true);
        assert_eq!(child, Motion::Ready);
        assert!(child.dismiss(SheetAction::Cancel, at(302)));
        let (frame, result) = child.sample_nested(at(555), false, true);
        assert_eq!((frame.face, frame.backdrop, result), (0., 1., None));
        assert_eq!(
            child.sample_nested(at(575), false, true).1,
            Some(SheetAction::Cancel)
        );
        assert_eq!(child.sample_nested(at(580), false, true).1, None);

        let mut reduced = Motion::Opening(now);
        reduced.sample_nested(now, true, true);
        assert_eq!(reduced, Motion::Ready);
        assert!(reduced.dismiss(SheetAction::Cancel, now));
        assert_eq!(
            reduced.sample_nested(now, true, true).1,
            Some(SheetAction::Cancel)
        );
    }

    #[test]
    fn queued_escape_holds_full_entry_and_reserves_the_result() {
        let now = Instant::now();
        let mut state = Motion::Ready;
        state.dismiss_after_entry(now);
        assert!(!state.dismiss(SheetAction::Confirm, now));
        assert_eq!(
            state.sample(now + Duration::from_millis(44), false),
            (Frame::SHOWN, None)
        );
        let mut reduced = state;
        assert_eq!(reduced.sample(now, true).1, Some(SheetAction::Cancel));
        assert_eq!(
            state.sample(now + Duration::from_millis(298), false).1,
            Some(SheetAction::Cancel)
        );
        assert_eq!(
            state.sample(now + Duration::from_millis(310), false).1,
            None
        );
    }

    #[test]
    fn face_precedes_backdrop_and_motion_clamps() {
        let start = Instant::now();
        let mut state = Motion::Opening(start);
        assert_eq!(state.sample(start, false).0, Frame::HIDDEN);
        let mid = state.sample(start + Duration::from_millis(151), false).0;
        assert_eq!(mid.face, 1.);
        assert!((0.45..0.55).contains(&mid.rise));
        assert!((0.45..0.55).contains(&mid.backdrop));
        assert_eq!(
            state.sample(start + Duration::from_secs(1), false).0,
            Frame::SHOWN
        );
        assert_eq!(state, Motion::Ready);
    }

    #[test]
    fn interrupt_preserves_position_and_only_delivers_first_result() {
        let start = Instant::now();
        let mut state = Motion::Opening(start);
        let now = start + Duration::from_millis(90);
        let frame = state.sample(now, false).0;
        assert!(state.dismiss(SheetAction::Cancel, now));
        assert!(!state.dismiss(SheetAction::Confirm, now));
        assert_eq!(state.sample(now, false).0, frame);
        let end = now + Duration::from_millis(300);
        assert_eq!(
            state.sample(end, false),
            (Frame::HIDDEN, Some(SheetAction::Cancel))
        );
        assert_eq!(state.sample(end, false), (Frame::HIDDEN, None));
        assert!(!state.dismiss(SheetAction::Confirm, end));
    }

    #[test]
    fn reduce_motion_settles_both_directions_immediately() {
        let now = Instant::now();
        let mut state = Motion::Opening(now);
        assert_eq!(state.sample(now, true).0, Frame::SHOWN);
        assert!(state.dismiss(SheetAction::Confirm, now));
        assert_eq!(
            state.sample(now, true),
            (Frame::HIDDEN, Some(SheetAction::Confirm))
        );
    }
}

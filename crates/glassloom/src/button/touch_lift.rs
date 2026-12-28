//! Direct contact and lift for a standalone glass label.
use super::{
    ButtonState, GlassButton, GlassButtonStyle, HitTarget, PressAction, Tracking, pressure::Lift,
};
use crate::{pair_motion::reduced_motion, touch};
use gpui::{
    App, Axis, Bounds, Entity, Hitbox, MouseDownEvent, Pixels, Point, Subscription, TouchDragEvent,
    TouchPhase, Window, px, size,
};
use std::time::{Duration, Instant};

struct Contact {
    lift: Lift,
    preview: Option<(Instant, Subscription)>,
}

impl Contact {
    fn press(previous: Option<&Self>, start: Instant, subscription: Subscription) -> Self {
        Self {
            lift: Lift::press(previous.map(|p| &p.lift), start),
            preview: Some((start, subscription)),
        }
    }

    fn release(&mut self, now: Instant, tapped: bool) {
        if self.preview.take().is_some() {
            self.lift.release(now, tapped);
        }
    }

    fn cancel_preview(&mut self, start: Instant, now: Instant) {
        // A notification from the previous contact must not cancel a re-grip.
        if matches!(&self.preview, Some((down, _)) if *down == start) {
            self.release(now, false);
        }
    }
}

impl GlassButton {
    fn standalone_label(&self) -> bool {
        self.style == GlassButtonStyle::Glass
            && !self.disabled
            && !self.sheet_opener
            && !self.toolbar_highlight
            && self.shared_size.is_none()
            && self.content.is_none()
            && self.toggle.is_none()
            && self.link.is_none()
    }

    pub(super) fn lifts_on_touch(&self) -> bool {
        self.standalone_label() && !self.opaque
    }

    pub(super) fn tracks_touch(&self) -> bool {
        self.standalone_label() && self.touch_size.is_none()
    }
}

// A contact can keep the same plate when GPUI hands a stationary preview
// to a drag. Ownership must also work without a spring (e.g. Reduce Motion).
#[derive(Default)]
pub(super) struct Hold {
    pub(super) dragging: bool,
    lift: Option<Box<Contact>>,
}

impl Hold {
    pub(super) fn interrupt(&mut self) {
        self.dragging = false;
        if let Some(contact) = &mut self.lift {
            contact.preview = None;
            contact.lift.release(Instant::now(), false);
        }
    }

    fn begin_drag(&mut self, can_scroll: bool, follows: bool) -> bool {
        if can_scroll || !follows || self.dragging {
            return false;
        }
        if let Some(contact) = &mut self.lift {
            // GPUI clears the preview immediately after a successful claim.
            // Keep its original down clock, including any inherited recoil.
            contact.preview = None;
        }
        self.dragging = true;
        true
    }

    // None means interruption. The iPadOS 27.3 outside lifts still showed
    // compression below rest even when the button declined the action.
    fn finish_drag(&mut self, now: Instant, released_inside: Option<bool>) -> bool {
        if !std::mem::take(&mut self.dragging) {
            return false;
        }
        if let Some(contact) = &mut self.lift {
            contact.lift.release(now, released_inside.is_some());
        }
        released_inside == Some(true)
    }
}

// The first delivered move can skip the entire distance to the edge.
// Both SwiftUI simulators retained a side exit of 64 pt after a 200 ms
// hold. Keep the longer dwell for vertical departures to protect pans.
// Neither path enlarges the action target.
fn follows_exit(target: HitTarget, at: Point<Pixels>, held: Duration) -> bool {
    let HitTarget::Face(face, _) = target else {
        return false;
    };
    // GPUI's right and bottom edges are inclusive on macOS and exclusive
    // on Linux. Measure from each edge so both builds use the same limits.
    let dx = (face.left() - at.x).max(at.x - face.right());
    let dy = (face.top() - at.y).max(at.y - face.bottom());
    if dy <= px(0.) {
        // A covered in-bounds point still has to pass the ordinary hit test.
        dx > px(0.) && dx <= px(64.) && held >= Duration::from_millis(200)
    } else {
        dx.max(dy) <= px(60.) && held >= Duration::from_millis(500)
    }
}

// Register before the preview listener so bubble dispatch sees the winner.
// Scroll routes keep priority even after a prolonged hold.
pub(super) fn observe_drag(
    window: &mut Window,
    state: Entity<ButtonState>,
    hit: Hitbox,
    action: PressAction,
) {
    let owner = state.entity_id();
    window.on_mouse_event(move |event: &TouchDragEvent, phase, w, cx| {
        if !phase.bubble() {
            return;
        }
        let s = state.read(cx);
        let visible = |at| s.target.tracks(at) && hit.is_hovered_at(at, w);
        match event.phase {
            TouchPhase::Started => {
                if s.direct.pending.part().is_none()
                    || s.tracking != Tracking::Idle
                    || w.default_prevented()
                {
                    return;
                }
                let Some(start) = w.touch_preview_started_at(owner) else {
                    return;
                };
                if event.position == event.start_position {
                    // Linux only offers movement to interested controls.
                    w.claim_touch_drag_along(event, Axis::Horizontal);
                    return;
                }
                let follows = visible(event.start_position)
                    && (visible(event.position)
                        || follows_exit(s.target, event.position, start.elapsed()));
                let can_scroll = w.touch_preview_can_scroll(owner);
                if !state.update(cx, |s, _| {
                    if !s.hold.begin_drag(can_scroll, follows) {
                        return false;
                    }
                    s.direct.pending.cancel();
                    true
                }) {
                    return;
                }
                w.prevent_default();
            }
            _ if !s.hold.dragging => return,
            TouchPhase::Moved => {}
            TouchPhase::Ended | TouchPhase::Cancelled => {
                let lifted = matches!(event.phase, TouchPhase::Ended)
                    && w.is_window_active()
                    && !s.direct.press_focus.transferred(&s.focus, w)
                    && w.last_input_was_touch()
                    && s.tracking == Tracking::Idle;
                let inside =
                    lifted.then(|| visible(event.start_position) && visible(event.position));
                if state.update(cx, |s, cx| {
                    cx.notify();
                    s.hold.finish_drag(Instant::now(), inside)
                }) {
                    action(w, cx);
                }
            }
        }
        cx.stop_propagation();
    });
}

pub(super) fn geometry(
    face: Bounds<Pixels>,
    radius: Pixels,
    lift: f32,
) -> (Bounds<Pixels>, Pixels) {
    if lift == 0. {
        return (face, radius);
    }
    // Across three SwiftUI .glass widths on iOS and iPadOS 27.3 the
    // longer dimension gains about 16 pt. Bound scaling on tiny labels.
    let length = f32::from(face.size.width.max(face.size.height)).max(44.);
    let scale = 1. + 16. * lift / length;
    let scaled = size(face.size.width * scale, face.size.height * scale);
    (Bounds::centered_at(face.center(), scaled), radius * scale)
}

pub(super) fn observe(
    window: &mut Window,
    state: &Entity<ButtonState>,
    hitbox: Hitbox,
    standalone: bool,
    admits: impl Fn(Point<Pixels>) -> bool + 'static,
) {
    let owner = state.entity_id();
    let down = state.clone();
    let target = hitbox.bounds;
    touch::PendingPress::observe(
        window,
        hitbox,
        state,
        |s| &s.direct.pending,
        move |at, w, cx| {
            if admits(at) {
                if down.read(cx).tracking != Tracking::Idle {
                    touch::PendingPress::protect_mouse(w, cx);
                    return;
                }
                touch::preview_press(w, owner, 0, cx);
                if let Some(start) = w.touch_preview_started_at(owner)
                    && ((standalone && !reduced_motion(cx)) || down.read(cx).feedback.is_some())
                {
                    // A pan or second finger clears the preview without sending
                    // this button a mouse event. GPUI notifies the owner after
                    // dispatch. Start the return then, before another contact
                    // can catch a plate still growing toward the next paint.
                    let subscription = w.observe(&down, cx, move |button, w, cx| {
                        if w.touch_preview(owner).is_none() {
                            button.update(cx, |s, _| {
                                if let Some(feedback) = &mut s.feedback {
                                    feedback.end_preview(start, Instant::now());
                                } else if let Some(contact) = &mut s.hold.lift {
                                    contact.cancel_preview(start, Instant::now());
                                }
                            });
                        }
                    });
                    down.update(cx, |s, _| {
                        if let Some(feedback) = &mut s.feedback {
                            feedback.preview(start, subscription);
                        } else {
                            s.hold.lift = Some(Box::new(Contact::press(
                                s.hold.lift.as_deref(),
                                start,
                                subscription,
                            )));
                        }
                    });
                }
            }
        },
    );
    // Toolbar feedback follows the ordinary click edges. Only a
    // standalone plate distinguishes a tapped return from cancellation.
    if !standalone {
        return;
    }
    // Observe the resolved tap before a padded target can consume it.
    // Drop its subscription before the queued preview notification fires.
    let tap = state.clone();
    window.on_mouse_event(move |event: &MouseDownEvent, phase, w, cx| {
        if phase.capture()
            && w.is_touch_tap()
            && target.contains(&event.position)
            && tap.read(cx).hold.lift.is_some()
        {
            tap.update(cx, |s, _| {
                if let Some(lift) = &mut s.hold.lift {
                    lift.release(Instant::now(), true);
                }
            });
        }
    });
}

pub(super) fn frame(
    state: &Entity<ButtonState>,
    enabled: bool,
    held: bool,
    window: &mut Window,
    cx: &mut App,
) -> f32 {
    if state.read(cx).hold.lift.is_none() {
        return 0.;
    }
    let (value, moving) = state.update(cx, |s, cx| {
        let direct = window.is_window_active()
            && window.last_input_was_touch()
            && s.tracking == Tracking::Idle;
        advance(
            &mut s.hold.lift,
            Instant::now(),
            held,
            enabled && direct,
            reduced_motion(cx),
        )
    });
    if moving {
        window.request_animation_frame();
    }
    value
}

fn advance(
    slot: &mut Option<Box<Contact>>,
    now: Instant,
    held: bool,
    enabled: bool,
    reduced: bool,
) -> (f32, bool) {
    if enabled
        && !reduced
        && let Some(contact) = slot
    {
        if !held {
            // A forced paint may see the cleared preview before its observer.
            // Lift::frame also starts a return in that case.
            contact.preview = None;
        }
        let frame = contact.lift.frame(now, held);
        if held || frame.1 {
            return frame;
        }
    }
    *slot = None;
    (0., false)
}

#[cfg(test)]
mod tests {
    use super::*;
    use gpui::point;

    #[test]
    fn scale_uses_the_unraised_face_and_preserves_the_hit_area() {
        for width in [28., 63.333, 122., 221.] {
            let face = Bounds::new(point(px(10.), px(40.)), size(px(width), px(28.)));
            let hit = HitTarget::Face(face, px(14.));
            let (paint, radius) = geometry(face, px(14.), 1.);
            let gain = 16. * width / width.max(44.);
            assert!((f32::from(paint.size.width) - width - gain).abs() < 0.0001);
            assert_eq!(paint.center(), face.center());
            assert_eq!(radius * 2., paint.size.height);
            let outside = point(face.right() + px(2.), face.center().y);
            assert!(paint.contains(&outside));
            assert!(!hit.admits(outside) && !hit.tracks(outside));
            assert_eq!(geometry(face, px(14.), 0.), (face, px(14.)));
        }
    }

    #[test]
    fn a_held_first_exit_keeps_feedback_without_expanding_the_action_target() {
        let face = Bounds::centered_at(point(px(180.), px(82.)), size(px(92.), px(28.)));
        let target = HitTarget::Face(face, px(14.));
        let held = Duration::from_millis(500);
        for exit in [
            point(px(282.), px(82.)),
            point(px(78.), px(82.)),
            point(px(180.), px(32.)),
            point(px(266.), px(48.)),
        ] {
            assert!(!target.admits(exit) && !target.tracks(exit));
            assert!(!follows_exit(target, exit, Duration::from_millis(199)));
            let follows = follows_exit(target, exit, held);
            assert!(follows);
            let now = Instant::now();
            let mut hold = Hold::default();
            assert!(!hold.begin_drag(true, follows));
            assert!(hold.begin_drag(false, follows));
            assert!(!hold.finish_drag(now, Some(target.tracks(exit))));
            assert!(hold.begin_drag(false, follows));
            assert!(hold.finish_drag(now, Some(target.tracks(face.center()))));
            assert!(!hold.finish_drag(now, Some(true)));
        }
        // A hit hidden by an overlay must still fail the ordinary hit test.
        assert!(!follows_exit(target, face.center(), held));
        assert!(!follows_exit(target, point(px(291.), px(82.)), held));
        assert!(!follows_exit(
            HitTarget::Shared,
            point(px(262.), px(82.)),
            held
        ));
        assert!(!follows_exit(
            HitTarget::Circle(face),
            point(px(262.), px(82.)),
            held
        ));
    }

    #[test]
    fn first_side_sample_tracks_both_edges_after_a_short_hold() {
        let face = Bounds::centered_at(point(px(180.), px(82.)), size(px(92.), px(28.)));
        let target = HitTarget::Face(face, px(14.));
        let short = Duration::from_millis(200);
        for x in [70., 290.] {
            let side = point(px(x), px(82.));
            assert!(!follows_exit(target, side, Duration::from_millis(199)));
            assert!(follows_exit(target, side, short));
            assert!(!target.tracks(side));
        }
        for x in [69., 291.] {
            assert!(!follows_exit(target, point(px(x), px(82.)), short));
        }
        for y in [8., 156.] {
            let vertical = point(px(180.), px(y));
            assert!(!follows_exit(target, vertical, short));
            assert!(follows_exit(target, vertical, Duration::from_millis(500)));
        }
        for y in [7., 157.] {
            let vertical = point(px(180.), px(y));
            assert!(!follows_exit(target, vertical, Duration::from_millis(500)));
        }
    }

    #[test]
    fn drag_inherits_preview_velocity_and_survives_its_queued_cancellation() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        for landing in [Some(true), Some(false), None] {
            let mut hold = Hold {
                dragging: false,
                lift: Some(Box::new(Contact::press(
                    None,
                    start,
                    Subscription::new(|| {}),
                ))),
            };
            let incoming = hold.lift.as_ref().unwrap().lift.sample(at(137));
            assert!(incoming.velocity > 0.);
            assert!(hold.begin_drag(false, true));
            let contact = hold.lift.as_mut().unwrap();
            assert!(contact.preview.is_none());
            contact.cancel_preview(start, at(138));
            assert_eq!(contact.lift.sample(at(137)), incoming);
            assert_eq!(contact.lift.frame(at(600), hold.dragging), (1., false));
            assert_eq!(hold.finish_drag(at(600), landing), landing == Some(true));
            assert!(!hold.finish_drag(at(601), Some(true)));
            let plate = &mut hold.lift.as_mut().unwrap().lift;
            assert_eq!(plate.frame(at(810), false).0 < 0., landing.is_some());
            assert_eq!(plate.frame(at(1100), false), (0., false));
        }
    }

    #[test]
    fn a_stationary_plate_can_track_inside_but_never_take_a_pan_or_another_grip() {
        let now = Instant::now();
        let mut hold = Hold::default();
        for scroll in [false, true] {
            for inside in [false, true] {
                let accepted = !scroll && inside;
                assert_eq!(hold.begin_drag(scroll, inside), accepted);
                if accepted {
                    assert!(!hold.begin_drag(false, true));
                }
                assert_eq!(hold.finish_drag(now, Some(true)), accepted);
                assert!(!hold.dragging);
            }
        }
        assert!(hold.begin_drag(false, true));
        assert!(!hold.finish_drag(now, None));
        assert!(!hold.finish_drag(now, Some(true)));
        assert!(hold.begin_drag(false, true));
        hold.interrupt();
        assert!(!hold.finish_drag(now, Some(true)));
        assert!(hold.begin_drag(false, true));
        assert!(hold.finish_drag(now, Some(true)));
    }

    #[test]
    fn timing_matches_the_web_spring_even_across_skipped_frames() {
        let t = Instant::now();
        let at = |us| t + Duration::from_micros(us);
        for skip in [false, true] {
            let mut lift = Lift::press(None, t);
            if !skip {
                for ms in 1..78 {
                    lift.frame(at(ms * 1_000), true);
                }
            }
            assert!((lift.frame(at(78_310), true).0 - 0.020043).abs() < 1e-6);
            assert!((lift.frame(at(137_000), true).0 - 0.440362).abs() < 1e-6);
            lift.release(at(600_000), true);
            if !skip {
                for ms in 601..812 {
                    lift.frame(at(ms * 1_000), false);
                }
            }
            assert!((lift.frame(at(812_350), false).0 + 0.145530).abs() < 1e-6);
            assert_eq!(lift.frame(at(980_000), false), (0., false));
        }
    }

    fn assert_continuous_turn(lift: &Lift, turn: Instant, incoming: crate::GlassSpringSample) {
        assert_eq!(lift.sample(turn), incoming);
        // Remove first-order acceleration from the one-sided slope. A
        // quick catch can accelerate appreciably in the first microsecond.
        let travel = |us| lift.sample(turn + Duration::from_micros(us)).value - incoming.value;
        let slope = (4. * travel(1) - travel(2)) * 0.5e6;
        assert!((slope - incoming.velocity).abs() < 1e-5);
    }

    #[test]
    fn a_regrip_inherits_motion_even_during_compression() {
        let t = Instant::now();
        let mut lift = Lift::press(None, t);
        let up = t + Duration::from_millis(600);
        let before = lift.sample(up);
        lift.release(up, true);
        assert_eq!(lift.sample(up), before);
        for ms in [55, 212, 310] {
            let turn = up + Duration::from_millis(ms);
            let incoming = lift.sample(turn);
            assert_eq!(incoming.value < 0., ms > 55);
            assert!(incoming.velocity.abs() > 0.1);
            let caught = Lift::press(Some(&lift), turn);
            assert_continuous_turn(&caught, turn, incoming);
        }
    }

    #[test]
    fn a_third_rapid_contact_loads_the_plate_without_a_jump() {
        // iOS 27.3, retaps/phone-light.json, third sequence. Growth on
        // the third touch reached 6⅓ pt at the last frame before lift.
        let start = Instant::now();
        let at = |us| start + Duration::from_micros(us);
        let mut first = Lift::press(None, start);
        first.release(at(75_427), true);
        let mut second = Lift::press(Some(&first), at(76_636));
        second.release(at(125_360), true);
        let turn = at(126_729);
        let incoming = second.sample(turn);
        assert!(incoming.velocity > 0. && 16. * incoming.value < 1.);
        for tapped in [false, true] {
            let mut third = Lift::press(Some(&second), turn);
            assert_continuous_turn(&third, turn, incoming);
            let before = third.sample(at(179_489));
            assert!((16. * before.value - 6.333).abs() < 1.5);
            let up = at(191_983);
            let raised = third.sample(up);
            third.release(up, tapped);
            assert_continuous_turn(&third, up, raised);
            assert_eq!(third.frame(at(700_000), false), (0., false));
        }
    }

    #[test]
    fn cancellation_and_regrip_can_both_arrive_before_the_next_frame() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        let mut first = Contact::press(None, start, Subscription::new(|| {}));
        first.cancel_preview(start, at(150));
        assert!(first.preview.is_none());

        // There was no frame between the cancellation and the next down.
        let mut next = Contact::press(Some(&first), at(166), Subscription::new(|| {}));
        let mut expected = Lift::press(None, start);
        expected.release(at(150), false);
        assert_continuous_turn(&next.lift, at(166), expected.sample(at(166)));
        next.cancel_preview(start, at(167));
        assert!(next.preview.is_some());
        assert!((next.lift.sample(at(600)).value - 1.).abs() < 1e-5);
    }

    #[test]
    fn captured_tap_keeps_its_rebound_after_the_preview_notification() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        let mut contact = Contact::press(None, start, Subscription::new(|| {}));
        contact.release(at(600), true);
        assert!(contact.preview.is_none());
        contact.cancel_preview(start, at(601));
        assert!(contact.lift.sample(at(810)).value < 0.);
    }

    #[test]
    fn releasing_a_rising_plate_preserves_speed_without_a_minimum_pulse() {
        let t = Instant::now();
        let mut lift = Lift::press(None, t);
        let up = t + Duration::from_millis(137);
        let caught = lift.sample(up);
        lift.release(up, true);
        assert_eq!(lift.sample(up), caught);
        let returning = lift.sample(up + Duration::from_millis(55));
        assert!(returning.velocity < 0.);
        assert!((returning.value - 0.252126).abs() < 1e-6);
        let mut tap = Lift::press(None, t);
        tap.release(t + Duration::from_millis(50), true);
        for ms in 50..=500 {
            let width_gain = 16. * tap.frame(t + Duration::from_millis(ms), false).0;
            assert!(width_gain.abs() < 1.);
        }
    }

    #[test]
    fn regrip_after_cancellation_keeps_the_signed_arc_through_release() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        let mut lift = Lift::press(None, start);
        lift.release(at(150), false);
        let incoming = lift.sample(at(215));
        assert!(incoming.value > 0. && incoming.velocity < 0.);
        for tapped in [true, false] {
            let mut caught = Lift::press(Some(&lift), at(215));
            assert_eq!(caught.sample(at(215)), incoming);
            let compressed = caught.sample(at(235));
            assert!(compressed.value < 0.);
            caught.release(at(235), tapped);
            assert_eq!(caught.sample(at(235)), compressed);
            assert_eq!(caught.frame(at(650), false), (0., false));
        }
    }

    #[test]
    fn instantaneous_taps_and_cancelled_contacts_stop_at_rest() {
        let t = Instant::now();
        let mut tap = Lift::press(None, t);
        tap.release(t, true);
        assert_eq!(tap.frame(t, false), (0., false));
        let mut cancelled = Lift::press(None, t);
        assert_eq!(cancelled.frame(t, false), (0., false));
        let mut held = Lift::press(None, t);
        let end = t + Duration::from_secs(2);
        assert_eq!(held.frame(end, true), (1., false));
        assert!(held.frame(end, false).1);
        assert!(held.frame(end + Duration::from_millis(80), false).0 > 0.);
        assert_eq!(
            held.frame(end + Duration::from_millis(200), false),
            (0., false)
        );
    }

    #[test]
    fn reduced_motion_and_disabling_retire_an_active_lift() {
        let t = Instant::now();
        for (enabled, reduced) in [(false, false), (true, true)] {
            let mut lift = Some(Box::new(Contact::press(None, t, Subscription::new(|| {}))));
            let now = t + Duration::from_millis(100);
            assert!(advance(&mut lift, now, true, true, false).0 > 0.);
            assert_eq!(advance(&mut lift, now, true, enabled, reduced), (0., false));
            assert!(lift.is_none());
            assert_eq!(advance(&mut lift, now, true, true, false), (0., false));
        }
    }

    #[test]
    fn only_standalone_glass_labels_use_direct_lift() {
        let button = || GlassButton::new("action", "Reset", |_, _| {});
        assert!(button().tracks_touch());
        assert!(button().opaque(true).tracks_touch());
        assert!(!button().disabled(true).tracks_touch());
        assert!(!button().presenting_sheet(None).tracks_touch());
        assert!(!button().on_shared_circle(px(44.)).tracks_touch());
        let mut padded = button();
        padded.touch_size = Some(size(px(100.), px(44.)));
        assert!(padded.lifts_on_touch() && !padded.tracks_touch());
        assert!(button().lifts_on_touch());
        assert!(!button().disabled(true).lifts_on_touch());
        assert!(!button().opaque(true).lifts_on_touch());
        assert!(!button().presenting_sheet(None).lifts_on_touch());
        assert!(!button().content("custom").lifts_on_touch());
        assert!(!button().on_shared_circle(px(44.)).lifts_on_touch());
        assert!(!GlassButton::toggle("toggle", "On", true, |_, _, _| {}).lifts_on_touch());
        for style in [
            GlassButtonStyle::GlassProminent,
            GlassButtonStyle::Bordered,
            GlassButtonStyle::Plain,
        ] {
            assert!(!button().style(style).lifts_on_touch());
        }
    }
}

//! Search geometry follows the two SwiftUI tab presentations. The host owns
//! focus, the original destination and one persistent editor across changes.
use crate::{GlassLayoutDirection, GlassSpring, GlassSpringSample};
use gpui::{Bounds, Pixels, Point, point, px, size};
use std::time::{Duration, Instant};

/// Search selection is independent of text focus. Close and unhandled Escape
/// return to Tabs in one step. On a wide toolbar an outside tap dismisses
/// the keyboard and leaves Search selected.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum GlassTabSearchStage {
    #[default]
    Tabs,
    Selected,
    Editing,
}

/// Interactive region under a pointer in the current presentation.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum GlassTabSearchTarget {
    /// Forward to the host's tab strip. Change stage only on accepted selection.
    Tabs,
    /// First tap on the magnifier.
    Search,
    /// Focus the editor or forward a caret gesture.
    Field,
    /// Return to the previous destination from Selected.
    Back,
    /// Return to the previous destination from Editing.
    Close,
}

impl GlassTabSearchTarget {
    /// Default result of activation. To show the keyboard on the first tap,
    /// handle Search as Editing instead.
    pub fn stage(self) -> GlassTabSearchStage {
        match self {
            Self::Tabs | Self::Back | Self::Close => GlassTabSearchStage::Tabs,
            Self::Search => GlassTabSearchStage::Selected,
            Self::Field => GlassTabSearchStage::Editing,
        }
    }
}

/// One display sample in viewport coordinates. Clip the unscaled `tabs` to
/// `rail` and keep the same editor inside `field`. Opacities are absolute.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct GlassTabSearchFrame {
    /// Requested destination, effective immediately for input.
    pub stage: GlassTabSearchStage,
    /// A centered top toolbar with a trailing field.
    pub wide: bool,
    /// Request another display frame while true.
    pub active: bool,
    /// Tab collapse progress, including up to 2% of elastic travel.
    pub fold: f32,
    /// Keyboard presentation progress, bounded to 0..=1.
    pub editing: f32,
    pub rail: Bounds<Pixels>,
    pub rail_opacity: f32,
    /// Area for the ordinary destinations, excluding the Search slot.
    pub tabs: Bounds<Pixels>,
    pub tabs_opacity: f32,
    /// Full hit region including the inset around the wide Search button.
    pub field: Bounds<Pixels>,
    /// Optical outline, including compact Back recoil and wide editor lift.
    pub field_plate: Bounds<Pixels>,
    pub input_opacity: f32,
    pub back: Bounds<Pixels>,
    pub back_opacity: f32,
    /// Absent on a wide toolbar unless explicitly requested.
    pub close: Option<Bounds<Pixels>>,
    pub close_opacity: f32,
}

impl GlassTabSearchFrame {
    /// Carry the live compact button scale into the expanding field. Pass
    /// 1 at rest or with reduced motion, and 78 / 62 for a fully lifted
    /// 62-point button. The optical gain fades as the text appears.
    /// Hit testing always uses the unraised field. Wide slots ignore lift.
    pub fn pressed_field_plate(&self, button_scale: f32) -> Bounds<Pixels> {
        if self.wide || self.fold >= 0.5 || !button_scale.is_finite() {
            return self.field_plate;
        }
        let carry = (button_scale.clamp(0.5, 2.) - 1.) * (1. - 2. * self.fold).powi(2);
        self.field_plate.dilate(px(31. * carry))
    }

    /// Transfer the compact Back face to the opening rail. Pass the
    /// live Back button scale, or 1 at rest. Never expand hit targets.
    pub fn pressed_rail_plate(&self, back_scale: f32) -> Bounds<Pixels> {
        if self.wide
            || self.stage != GlassTabSearchStage::Tabs
            || self.fold <= 0.5
            || !back_scale.is_finite()
        {
            return self.rail;
        }
        self.rail.dilate(px(24.
            * (back_scale.clamp(1., 2.) - 1.)
            * (2. * self.fold - 1.)))
    }

    /// Route an activation using the displayed frames. Hidden controls and
    /// the clipped part of a retreating row never receive pointer events.
    pub fn hit_test(&self, at: Point<Pixels>) -> Option<GlassTabSearchTarget> {
        use GlassTabSearchStage as Stage;
        use GlassTabSearchTarget as Target;
        // During the first frames of expansion the two boxes can overlap.
        // A second press on the magnifier must reach the editor.
        if self.field.contains(&at) {
            return Some(if self.stage == Stage::Tabs {
                Target::Search
            } else {
                Target::Field
            });
        }
        if self.stage == Stage::Editing
            && self.close_opacity > 0.
            && self.close.is_some_and(|b| b.contains(&at))
        {
            return Some(Target::Close);
        }
        if self.stage == Stage::Selected && self.back_opacity > 0. && self.back.contains(&at) {
            return Some(Target::Back);
        }
        (self.tabs_opacity > 0.
            && (self.stage == Stage::Tabs || (self.wide && self.stage == Stage::Selected))
            && self.rail.contains(&at)
            && self.tabs.contains(&at))
        .then_some(Target::Tabs)
    }
}

/// Interruptible geometry for a host-rendered Search tab. Keep one controller
/// per dock. Retain the selected key of [`crate::GlassTabView`] and the query
/// of [`crate::GlassSearch`] in the host. On entry to Editing, focus that
/// editor once. Let the editor consume Escape during IME composition.
///
/// ```
/// use glassloom::{GlassTabSearch, GlassTabSearchStage as Stage};
/// use glassloom::gpui::{Bounds, point, px, size};
/// use std::time::{Duration, Instant};
///
/// let bounds = Bounds::new(point(px(0.), px(0.)), size(px(402.), px(874.)));
/// let mut dock = GlassTabSearch::default();
/// let now = Instant::now();
/// let tabs = dock.sample(Stage::Tabs, bounds, now, false).unwrap();
/// let next = tabs.hit_test(tabs.field.center()).unwrap().stage();
/// assert_eq!(next, Stage::Selected); // leave keyboard hidden
/// dock.sample(next, bounds, now, false);
/// let later = now + Duration::from_millis(100);
/// let frame = dock.sample(next, bounds, later, false).unwrap();
/// assert!(frame.active && frame.field.size.width > tabs.field.size.width);
/// // Turning on reduced motion completes even an interrupted transition.
/// let restored = dock.sample(Stage::Tabs, bounds, later, true).unwrap();
/// assert_eq!(restored, tabs);
/// ```
#[derive(Clone, Default)]
pub struct GlassTabSearch {
    /// Keep the bottom presentation even at widths of 700 points and above.
    pub compact: bool,
    /// Offer desktop users an explicit Close beside the wide editor.
    pub wide_close: bool,
    pub direction: GlassLayoutDirection,
    /// Top of the visible keyboard including accessories, in the same
    /// coordinates as the viewport. For an overlay pass its live edge.
    /// For a resized viewport pass `Some(viewport.bottom())` to use the
    /// keyboard gap instead of the resting inset. Use None without a keyboard.
    pub keyboard_top: Option<Pixels>,
    last: Option<Instant>,
    fold: Axis,
    edit: Axis,
    keyboard_center: Option<f32>,
    released_at: f32,
    departure: Option<Axis>,
}

impl GlassTabSearch {
    /// Sample at the event time when changing stage and each display tick
    /// while active. The first sample and reduced motion place immediately.
    /// A stale timestamp cannot rewind the display. A resize, direction
    /// change or keyboard movement does not restart either transition.
    ///
    /// Returns None without advancing for nonfinite geometry or insufficient
    /// space for the row (160 × 62 points compact, 44 points tall wide).
    pub fn sample(
        &mut self,
        stage: GlassTabSearchStage,
        viewport: Bounds<Pixels>,
        now: Instant,
        reduce_motion: bool,
    ) -> Option<GlassTabSearchFrame> {
        let width = f32::from(viewport.size.width);
        let wide = !self.compact && width >= 700.;
        let bottom = self.keyboard_top.unwrap_or(viewport.bottom());
        let height = f32::from(viewport.bottom().min(bottom) - viewport.top());
        if ![
            viewport.left(),
            viewport.right(),
            viewport.top(),
            viewport.bottom(),
            bottom,
        ]
        .into_iter()
        .all(|v| f32::from(v).is_finite())
            || width < 160.
            || height < if wide { 44. } else { 62. }
        {
            return None;
        }
        let now = self.last.map_or(now, |last| last.max(now));
        let snap = self.last.replace(now).is_none() || reduce_motion;
        let was_editing = self.edit.target == 1.;
        // Refocusing can precede the next keyboard notification. Preserve
        // the outgoing axis before retargeting the horizontal field.
        if !was_editing && stage == GlassTabSearchStage::Editing && self.released_at > 0. {
            self.departure.get_or_insert(self.edit);
        }
        // Evaluate at input time even if no display tick saw the button
        // detach. Editing the tab in flight still inherits the rail launch.
        let toolbar = wide
            && !was_editing
            && stage == GlassTabSearchStage::Editing
            && self.fold.target == 1.
            && self.fold.at(now).0.value >= 1.;
        let (editing, _) = self
            .edit
            .aim(stage == GlassTabSearchStage::Editing, now, snap, toolbar);
        let back = stage == GlassTabSearchStage::Tabs
            && !wide
            && !was_editing
            && self.edit.start.is_none();
        let (fold, pull) = self
            .fold
            .aim(stage != GlassTabSearchStage::Tabs, now, snap, back);
        let f = fold.clamp(0., 1.02);
        let e = editing.clamp(0., f.min(1.));
        let active = self.fold.start.is_some() || self.edit.start.is_some();
        let rect = |x: f32, y: f32, w: f32, h: f32| {
            let x = if self.direction.is_rtl() {
                width - x - w
            } else {
                x
            };
            Bounds::new(viewport.origin + point(px(x), px(y)), size(px(w), px(h)))
        };
        if wide {
            self.keyboard_center = None;
            self.released_at = 0.;
            self.departure = None;
            let y = 32_f32.min(height - 44.);
            let x = (width - 300.) / 2.;
            let side = 49. - 5. * f.min(1.);
            let span = side + 236. * e;
            // Bound overshoot on unusually wide desktop windows.
            let end = ((x + 4.) * (1. - f) + 10. * f).max(4.);
            let left = width - end - span;
            // On iPadOS 27.3 the trailing rim grows to 53 pt in both
            // directions. Keep the input itself and its leading edge fixed.
            let rise = 36. * e * (1. - e);
            let reach = rise.min(end - 1.);
            let visible = (1. - 2. * e).max(0.);
            return Some(GlassTabSearchFrame {
                stage,
                wide,
                active,
                fold: f,
                editing: e,
                rail: rect(x, y, 300., 44.),
                rail_opacity: visible,
                tabs: rect(x + 4., y, 243., 44.),
                tabs_opacity: visible,
                field: rect(left, y, span, 44.),
                field_plate: rect(left, y - rise / 2., span + reach, 44. + rise),
                input_opacity: e,
                back: rect(x + 247., y, 49., 44.),
                back_opacity: (3. * f).min(1.) * visible,
                close: self.wide_close.then(|| rect(left - 52., y, 44., 44.)),
                close_opacity: if self.wide_close { e } else { 0. },
            });
        }

        let side = 62. - 14. * f;
        let edge = 21. + 7. * f;
        // The keyboard can disappear in one host update or retreat over
        // several frames. Return from the last visible editor center on
        // the same spring as Close, independent of the keyboard clock.
        let resting = f32::from(viewport.size.height) - 52.;
        let docked = self.keyboard_top.is_some() && bottom <= viewport.bottom();
        let keyboard = height - 8. - side / 2.;
        let remaining = self
            .departure
            .as_mut()
            .map_or(editing, |axis| axis.at(now).0.value as f32);
        if stage == GlassTabSearchStage::Editing && (docked || self.departure.is_none()) {
            self.keyboard_center = docked.then_some(keyboard);
            self.released_at = 0.;
            self.departure = None;
        } else if snap || remaining <= 0. {
            self.keyboard_center = None;
            self.released_at = 0.;
            self.departure = None;
        } else if was_editing && self.keyboard_center.is_some() && self.released_at == 0. {
            self.released_at = remaining;
        }
        let center = match self.keyboard_center {
            Some(origin) if self.released_at > 0. => {
                resting + (origin - resting) * (remaining / self.released_at).min(1.)
            }
            _ if docked => keyboard,
            _ => resting,
        };
        let y = (center - side / 2.).clamp(0., height - side);
        let span = width - 112.;
        let pull = pull.clamp(0., 2. * f);
        let tuck = 46_f32.min(0.12 * width) * pull;
        // The rims close the gap during the first eighth of inward pull.
        // Release the extra width smoothly before the Back button settles.
        let slack = (1. - 8. * pull).max(0.);
        // Mirror editor.css. Follow the field through the middle third,
        // then let the rim relax with the pull as Back becomes visible.
        let handoff = (3. * f - 1.).max(0.);
        let return_rim = (3. * f - 2.).max(0.);
        let bridge = 8.
            * (1. - slack * slack)
            * (1. - f).max(0.).powi(2)
            * (1. + f + 3. * handoff * handoff)
            - 1.5 * pull * return_rim * return_rim;
        let left = ((width - 83.) * (1. - f) + 88. * f - 80. * e).max(0.);
        let right = width - edge - 36. * e - tuck;
        let field = rect(left, y, (right - left).max(side), side);
        // A compact Back carries the two inner rims past rest. Keep the
        // original field and tab slots for input throughout the landing.
        let recoil = if self.fold.back {
            (-360. * fold).clamp(0., 4.)
        } else {
            0.
        };
        Some(GlassTabSearchFrame {
            stage,
            wide,
            active: active || self.departure.is_some(),
            fold: f,
            editing: e,
            rail: rect(
                edge,
                y,
                ((span * (1. - f) + 48. * f).min(left - edge - 8.) + bridge).max(44.)
                    + 0.75 * recoil,
                side,
            ),
            rail_opacity: (3. - 2. * f - e).clamp(0., 1.),
            tabs: rect(21., (y + side / 2. - 31.).max(0.), span, 62.),
            tabs_opacity: (1. - 2. * f).max(0.),
            field,
            field_plate: rect(left + recoil, y, (right - left).max(side) - recoil, side),
            input_opacity: (2. * f - 0.55).clamp(0., 1.),
            back: rect(edge, y, side, side),
            back_opacity: (3. * f.min(1.) - 2. - e).max(0.),
            close: Some(rect(
                width - 76. + 20. * f.min(1.),
                y + side / 2. - 24.,
                48.,
                48.,
            )),
            close_opacity: (2. * e).min(1.),
        })
    }
}

const REST: GlassSpringSample = GlassSpringSample {
    value: 0.,
    velocity: 0.,
};

#[derive(Clone, Copy)]
struct Axis {
    target: f64,
    start: Option<Instant>,
    from: GlassSpringSample,
    pull: GlassSpringSample,
    launch: bool,
    from_rest: bool,
    back: bool,
}

impl Default for Axis {
    fn default() -> Self {
        Self {
            target: 0.,
            start: None,
            from: REST,
            pull: REST,
            launch: false,
            from_rest: false,
            back: false,
        }
    }
}

impl Axis {
    const PERIOD: Duration = Duration::from_millis(400);

    #[cfg(test)]
    fn sample(&mut self, open: bool, now: Instant, snap: bool) -> (f32, f32) {
        self.aim(open, now, snap, false)
    }

    fn aim(&mut self, open: bool, now: Instant, snap: bool, from_button: bool) -> (f32, f32) {
        let target = f64::from(open);
        if snap {
            self.start = None;
            self.target = target;
            return (target as f32, 0.);
        }
        let (state, pull) = self.at(now);
        if self.target != target {
            self.launch = open && !from_button && self.start.is_none();
            self.from_rest = !self.launch && self.start.is_none();
            self.back = (!open && from_button && self.from_rest) || (self.back && state.value < 0.);
            self.target = target;
            self.from = state;
            if self.launch {
                self.from.velocity = std::f64::consts::TAU / Self::PERIOD.as_secs_f64() * 1.10;
            }
            self.pull = pull;
            self.start =
                (state.value != target || state.velocity != 0. || pull != REST).then_some(now);
        }
        (state.value as f32, pull.value as f32)
    }

    // Re-evaluate from the input timestamp, including the derivative of
    // the launch clock. Both edges inherit their own velocity on reversal.
    fn at(&mut self, now: Instant) -> (GlassSpringSample, GlassSpringSample) {
        if let Some(start) = self.start {
            let mut time = (now - start).as_secs_f64();
            let mut scale = 1.;
            // As in tab-search.mjs, join real time at unit speed with
            // zero clock acceleration, so neither edge kicks at the join.
            let u = time / 0.0425;
            if self.launch && u < 1. {
                let rest = 1. - u;
                time *= u.powi(4) * (1. + rest * (4. + 10. * rest));
                scale = u.powi(4) * (1. + rest * (4. + 70. * rest));
            }
            // Close and the detached iPad field cross halfway near 90 ms.
            // Preserve the ordinary period on a mid-flight reversal.
            // Without a keyboard, compact Back reaches halfway in 61–63 ms.
            let (period, bounce) = if self.back && self.from_rest {
                (Duration::from_millis(260), 0.18)
            } else if self.from_rest {
                (Duration::from_millis(360), 0.09)
            } else {
                (Self::PERIOD, 0.09)
            };
            let spring = GlassSpring::new(period, bounce).unwrap();
            let wave =
                |v: GlassSpringSample, target| spring.at_seconds(v.value, target, v.velocity, time);
            let mut state = wave(self.from, self.target);
            let mut pull = if self.pull == REST {
                REST
            } else {
                wave(self.pull, 0.)
            };
            let peak = Self::PERIOD.as_secs_f64() / 4.;
            let phase = time / peak;
            if self.launch && phase < 5. {
                let envelope = (2. * (1. - phase)).exp();
                pull.value += phase * phase * envelope;
                pull.velocity += 2. * phase * (1. - phase) * envelope / peak;
            }
            state.velocity *= scale;
            pull.velocity *= scale;
            // A re-open dismissed before the rims reach rest inherits
            // the compression. Catch its first crossing even if no
            // intervening display frame saw the turn.
            let landed = if self.from_rest {
                self.back && time >= 0.375
            } else {
                self.back && self.target == 0. && time >= spring.landing_seconds(self.from, false)
            };
            if !landed
                && ((state.value - self.target).abs() > 0.0005
                    || state.velocity.abs() > 0.005
                    || pull.value.abs() > 0.001
                    || pull.velocity.abs() > 0.01)
            {
                return (state, pull);
            }
            self.start = None;
        }
        (
            GlassSpringSample {
                value: self.target,
                ..REST
            },
            REST,
        )
    }
}

#[cfg(test)]
mod tests {
    use super::GlassTabSearchStage::*;
    use super::GlassTabSearchTarget as Target;
    use super::*;

    fn rect(x: f32, y: f32, width: f32, height: f32) -> Bounds<Pixels> {
        Bounds::new(point(px(x), px(y)), size(px(width), px(height)))
    }
    fn phone() -> Bounds<Pixels> {
        rect(0., 0., 402., 874.)
    }

    // Portrait XCTest taps on iPhone 17 and iPad A16 simulators, 27.3.
    // Source frames in Git at 5e0c9739a:evidence/interaction/convergence/search-apple.
    #[test]
    fn phone_separates_selection_from_focus_and_close_restores_the_previous_row() {
        let t = Instant::now();
        let mut dock = GlassTabSearch::default();
        let tabs = dock.sample(Tabs, phone(), t, false).unwrap();
        assert_eq!(tabs.rail, rect(21., 791., 290., 62.));
        assert_eq!(tabs.field, rect(319., 791., 62., 62.));
        let selected = dock.sample(Selected, phone(), t, true).unwrap();
        assert_eq!(selected.back, rect(28., 798., 48., 48.));
        assert_eq!(selected.field, rect(88., 798., 286., 48.));
        assert_eq!(
            selected.hit_test(selected.back.center()),
            Some(Target::Back)
        );
        assert_eq!(selected.hit_test(point(px(81.), px(822.))), None);
        dock.keyboard_top = Some(px(546.));
        let edit = dock.sample(Editing, phone(), t, true).unwrap();
        assert_eq!(edit.field, rect(8., 490., 330., 48.));
        assert_eq!(edit.close, Some(rect(346., 490., 48., 48.)));
        assert_eq!(edit.hit_test(edit.back.center()), Some(Target::Field));
        let close = edit.hit_test(edit.close.unwrap().center()).unwrap();
        dock.keyboard_top = None;
        assert_eq!(dock.sample(close.stage(), phone(), t, true), Some(tabs));
    }

    #[test]
    fn resized_and_overlay_keyboards_share_the_same_gap_in_an_offset_pane() {
        let now = Instant::now();
        let mut dock = GlassTabSearch::default();
        let full = rect(47., 58., 402., 874.);
        let resized = rect(47., 58., 402., 546.);
        dock.keyboard_top = Some(resized.bottom());
        let overlay = dock.sample(Editing, full, now, false).unwrap();
        let shrunk = dock.sample(Editing, resized, now, false).unwrap();
        assert_eq!(overlay, shrunk);
        assert_eq!(shrunk.field, rect(47. + 8., 58. + 490., 330., 48.));
        assert_eq!(shrunk.close.unwrap().bottom(), resized.bottom() - px(8.));
        dock.keyboard_top = None;
        let resting = dock.sample(Editing, resized, now, false).unwrap();
        assert_eq!(resting.field.bottom(), resized.bottom() - px(28.));
    }

    #[test]
    fn refocusing_before_the_keyboard_returns_keeps_the_departing_center() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        let pane = rect(30., 60., 402., 874.);
        let mut source = GlassTabSearch::default();
        source.keyboard_top = Some(pane.top() + px(546.));
        source.sample(Editing, pane, start, false).unwrap();
        source.keyboard_top = None;
        source.sample(Tabs, pane, start, false).unwrap();
        for ms in [16, 48, 93, 127, 185] {
            let mut dock = source.clone();
            for (stage, delay) in [
                (Selected, 0),
                (Editing, 0),
                (Editing, 16),
                (Tabs, 20),
                (Editing, 32),
            ] {
                let time = at(ms + delay);
                let uninterrupted = source.clone().sample(Tabs, pane, time, false).unwrap();
                let changed = dock.sample(stage, pane, time, false).unwrap();
                assert!(
                    (changed.field.center().y - uninterrupted.field.center().y).abs() < px(0.01)
                );
            }
            let reduced = dock
                .clone()
                .sample(Editing, pane, at(ms + 33), true)
                .unwrap();
            assert_eq!(reduced.field.center().y, pane.top() + px(822.));
            assert!(!reduced.active);
            let end = dock.clone().sample(Editing, pane, at(1500), false).unwrap();
            assert_eq!(end, reduced);
            dock.keyboard_top = Some(pane.top() + px(616.));
            let raised = dock.sample(Editing, pane, at(ms + 34), false).unwrap();
            assert!((raised.field.bottom() - pane.top() - px(608.)).abs() < px(0.01));
        }
    }

    #[test]
    fn tablet_keeps_live_destinations_until_the_trailing_button_is_activated() {
        let t = Instant::now();
        let pad = rect(0., 0., 820., 1180.);
        let mut dock = GlassTabSearch::default();
        let tabs = dock.sample(Tabs, pad, t, false).unwrap();
        assert_eq!(tabs.rail, rect(260., 32., 300., 44.));
        assert_eq!(tabs.field, rect(507., 32., 49., 44.));
        let selected = dock.sample(Selected, pad, t, true).unwrap();
        assert_eq!(selected.field_plate, rect(766., 32., 44., 44.));
        assert_eq!(selected.field_plate, selected.field);
        assert_eq!(
            selected.hit_test(point(px(768.), px(54.))),
            Some(Target::Field)
        );
        assert_eq!(selected.hit_test(tabs.field.center()), Some(Target::Back));
        assert_eq!(selected.hit_test(tabs.tabs.center()), Some(Target::Tabs));
        dock.keyboard_top = Some(px(710.));
        let edit = dock.sample(Editing, pad, t, true).unwrap();
        assert_eq!(edit.field, rect(530., 32., 280., 44.));
        assert_eq!(edit.hit_test(tabs.tabs.center()), None);
        assert!(edit.close.is_none());
        assert_eq!(dock.sample(Selected, pad, t, true), Some(selected));
    }

    #[test]
    fn detached_tablet_field_expands_from_rest_even_after_a_skipped_frame() {
        let start = Instant::now();
        let pad = rect(0., 0., 820., 1180.);
        let focus = start + Duration::from_millis(1500);
        for skip in [false, true] {
            let mut dock = GlassTabSearch::default();
            dock.sample(Tabs, pad, start, false).unwrap();
            dock.sample(Selected, pad, start, false).unwrap();
            if !skip {
                dock.sample(Selected, pad, focus, false).unwrap();
            }
            dock.sample(Editing, pad, focus, false).unwrap();
            // Same 820 pt presentation samples as the Web replay.
            for (ms, left) in [(50, 712.63), (90, 650.13), (100, 636.19), (200, 552.67)] {
                let frame = dock
                    .sample(Editing, pad, focus + Duration::from_millis(ms), false)
                    .unwrap();
                assert_eq!(frame.field.size.height, px(44.));
                assert_eq!(frame.field_plate.left(), frame.field.left());
                assert_eq!(frame.field_plate.center().y, frame.field.center().y);
                if ms == 90 {
                    assert!((frame.field_plate.size.height - px(53.)).abs() < px(0.05));
                    assert!((frame.field_plate.right() - px(819.)).abs() < px(0.05));
                    assert_eq!(frame.hit_test(point(px(815.), px(54.))), None);
                }
                assert!((frame.field.left() - px(left)).abs() < px(0.05));
            }
        }
    }

    #[test]
    fn compact_field_tucks_before_the_leading_edge_overshoots() {
        let t = Instant::now();
        let mut dock = GlassTabSearch::default();
        dock.sample(Tabs, phone(), t, false);
        dock.sample(Selected, phone(), t, false);
        // Two identifiable landmarks of the recorded expansion. The first
        // touch and the unobserved edges between frames are not measured.
        for (us, rail, left, right) in [(101700, 105., 114., 328.), (196700, 72., 85., 348.)] {
            let f = dock
                .sample(Selected, phone(), t + Duration::from_micros(us), false)
                .unwrap();
            for (edge, expected) in [
                (f.rail.right(), rail),
                (f.field.left(), left),
                (f.field.right(), right),
            ] {
                assert!((f32::from(edge) - expected).abs() < 2.);
            }
        }
    }

    #[test]
    fn search_rims_approach_and_part_without_moving_the_pressed_field_target() {
        let t = Instant::now();
        for direction in [
            GlassLayoutDirection::LeftToRight,
            GlassLayoutDirection::RightToLeft,
        ] {
            let mut dock = GlassTabSearch {
                direction,
                ..Default::default()
            };
            dock.sample(Tabs, phone(), t, false);
            dock.sample(Selected, phone(), t, false);
            let gap = |rail: Bounds<Pixels>, field: Bounds<Pixels>| {
                if direction.is_rtl() {
                    rail.left() - field.right()
                } else {
                    field.left() - rail.right()
                }
            };
            let mut last_gap = px(0.);
            for ms in 1..=150 {
                let now = t + Duration::from_millis(ms);
                let frame = dock.sample(Selected, phone(), now, false).unwrap();
                let lifted = frame.pressed_field_plate(78. / 62.);
                assert!(gap(frame.rail, lifted) >= px(-0.001));
                // After the first squeeze, the gap should never close again
                // while the tab labels fade and Back becomes visible.
                if frame.fold >= 0.4 {
                    let separation = gap(frame.rail, frame.field);
                    assert!(separation >= last_gap);
                    last_gap = separation;
                }
                assert_eq!(frame.hit_test(frame.field.center()), Some(Target::Field));
                if matches!(ms, 25 | 50 | 100) {
                    // Same logical widths as the 402 pt browser replay.
                    let expected = match ms {
                        25 => 3.05,
                        50 => 5.95,
                        _ => 10.89,
                    };
                    assert!((gap(frame.rail, frame.field) - px(expected)).abs() < px(0.05));
                    let mut reverse = dock.clone();
                    let turn = reverse.sample(Tabs, phone(), now, false).unwrap();
                    assert_eq!(turn.rail, frame.rail);
                    assert_eq!(turn.field, frame.field);
                }
            }
        }
    }

    #[test]
    fn lift_fades_into_the_field_without_enlarging_its_hit_target() {
        let t = Instant::now();
        let mut dock = GlassTabSearch::default();
        let tabs = dock.sample(Tabs, phone(), t, false).unwrap();
        let scale = 78. / 62.;
        let lifted = tabs.pressed_field_plate(scale);
        assert_eq!(lifted.size, size(px(78.), px(78.)));
        assert_eq!(lifted.center(), tabs.field.center());
        assert_eq!(tabs.hit_test(point(px(384.), px(822.))), None);
        assert_eq!(tabs.pressed_field_plate(f32::NAN), tabs.field);
        let start = dock.sample(Selected, phone(), t, false).unwrap();
        assert_eq!(start.pressed_field_plate(scale), lifted);
        let mid = dock
            .sample(Selected, phone(), t + Duration::from_millis(25), false)
            .unwrap();
        let growth = mid.pressed_field_plate(scale).size.width - mid.field.size.width;
        assert!(growth > px(0.) && growth < px(16.));
        let after = dock
            .sample(Selected, phone(), t + Duration::from_millis(70), false)
            .unwrap();
        assert_eq!(after.pressed_field_plate(scale), after.field);
        let wide = dock
            .sample(Tabs, rect(0., 0., 820., 1180.), t, true)
            .unwrap();
        assert_eq!(wide.pressed_field_plate(scale), wide.field_plate);
    }

    #[test]
    fn compact_back_carries_lift_and_returns_before_keyboard_close() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        let mut dock = GlassTabSearch::default();
        let selected = dock.sample(Selected, phone(), start, false).unwrap();
        let first = dock.sample(Tabs, phone(), start, false).unwrap();
        assert_eq!(first.rail, selected.back);
        assert_eq!(
            first.pressed_rail_plate(64. / 48.),
            rect(20., 790., 64., 64.)
        );
        assert_eq!(first.pressed_rail_plate(f32::NAN), first.rail);
        assert_eq!(first.hit_test(point(px(23.), px(822.))), None);
        assert_eq!(selected.pressed_rail_plate(1.3), selected.rail);

        // Two SwiftUI taps cross x 203.5 at 61–63 ms. Skip the first
        // callbacks and compare with a 1 ms clock at the same instant.
        let mut dense = dock.clone();
        for ms in 1..63 {
            dense.sample(Tabs, phone(), at(ms), false).unwrap();
        }
        let mid = dock.sample(Tabs, phone(), at(63), false).unwrap();
        assert_eq!(dense.sample(Tabs, phone(), at(63), false), Some(mid));
        assert!((mid.field.left() - px(203.5)).abs() < px(6.));
        let reverse = dock.sample(Selected, phone(), at(63), false).unwrap();
        assert_eq!(mid.field, reverse.field);
        let later = dense.sample(Tabs, phone(), at(90), false).unwrap();
        assert_eq!(later.pressed_rail_plate(1.3), later.rail);
        let reduced = dock.sample(Tabs, phone(), at(64), true).unwrap();
        assert_eq!(reduced.fold, 0.);
        assert_eq!(reduced.pressed_rail_plate(1.3), reduced.rail);
        for (stage, bounds) in [(Editing, phone()), (Selected, rect(0., 0., 820., 1180.))] {
            let mut other = GlassTabSearch::default();
            other.sample(stage, bounds, start, false).unwrap();
            other.sample(Tabs, bounds, start, false).unwrap();
            let frame = other.sample(Tabs, bounds, at(63), false).unwrap();
            assert!(frame.fold > 0.65);
        }
    }

    #[test]
    fn back_rebounds_once_without_translating_hit_targets() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        for direction in [
            GlassLayoutDirection::LeftToRight,
            GlassLayoutDirection::RightToLeft,
        ] {
            let mut dock = GlassTabSearch {
                direction,
                ..Default::default()
            };
            let rest = dock.sample(Tabs, phone(), start, false).unwrap();
            dock.sample(Selected, phone(), start, true).unwrap();
            dock.sample(Tabs, phone(), start, false).unwrap();
            let mut sparse = dock.clone();
            for ms in 185..=430 {
                let frame = dock.sample(Tabs, phone(), at(ms), false).unwrap();
                assert_eq!(frame.field, rest.field);
                assert_eq!(frame.tabs, rest.tabs);
                let extra = rest.field.size.width - frame.field_plate.size.width;
                assert!((px(0.)..=px(4.)).contains(&extra));
                if ms == 236 {
                    assert!(extra > px(3.6));
                    assert!(frame.rail.size.width > rest.rail.size.width + px(2.7));
                    let mut reverse = dock.clone();
                    let changed = reverse.sample(Selected, phone(), at(ms), false).unwrap();
                    assert_eq!(changed.field_plate, frame.field_plate);
                    assert_eq!(changed.rail, frame.rail);
                    for delay in [0, 4, 8] {
                        let mut interrupted = reverse.clone();
                        let now = at(ms + delay);
                        let caught = interrupted.sample(Selected, phone(), now, false).unwrap();
                        let closed = interrupted.sample(Tabs, phone(), now, false).unwrap();
                        assert!(caught.field_plate.size.width < rest.field.size.width);
                        assert_eq!(closed.field_plate, caught.field_plate);
                        assert_eq!(closed.rail, caught.rail);
                        assert_eq!(closed.field, rest.field);
                        let settled = at(ms + if delay == 0 { 500 } else { 80 });
                        assert_eq!(
                            interrupted.sample(Tabs, phone(), settled, false),
                            Some(rest)
                        );
                    }
                }
                if ms >= 375 {
                    assert_eq!(frame, rest);
                }
            }
            assert_eq!(sparse.sample(Tabs, phone(), at(415), false), Some(rest));
        }
    }

    #[test]
    fn close_keeps_the_editors_center_and_clips_the_returning_tabs() {
        // iPhone 17, two SwiftUI releases. Sample a sparse and dense clock
        // with both an immediate and a progressively retreating keyboard.
        let start = Instant::now();
        let at = |us| start + Duration::from_micros(us);
        let pane = rect(30., 60., 402., 874.);
        for direction in [
            GlassLayoutDirection::LeftToRight,
            GlassLayoutDirection::RightToLeft,
        ] {
            let mut dock = GlassTabSearch {
                direction,
                keyboard_top: Some(px(606.)),
                ..Default::default()
            };
            let field = dock.sample(Editing, pane, start, false).unwrap();
            dock.keyboard_top = None;
            let first = dock.sample(Tabs, pane, start, false).unwrap();
            assert_eq!(first.field, field.field);
            assert_eq!(first.close, field.close);
            assert_eq!(first.hit_test(first.rail.center()), Some(Target::Search));
            let mut dense = dock.clone();
            for ms in 1..=400 {
                let f = dense.sample(Tabs, pane, at(ms * 1000), false).unwrap();
                let gap = if direction.is_rtl() {
                    f.rail.left() - f.field.right()
                } else {
                    f.field.left() - f.rail.right()
                };
                if f.tabs_opacity > 0. {
                    assert!(gap >= px(7.99));
                } else {
                    assert_ne!(f.hit_test(f.rail.center()), Some(Target::Tabs));
                }
                if ms == 93 {
                    assert_eq!(dock.clone().sample(Tabs, pane, at(93000), false), Some(f));
                }
            }
            let mut overlay = dock.clone();
            for (us, keyboard, x, y) in [
                (48_300, 621., 365.71, 580.14),
                (93_300, 751., 359.78, 671.37),
                (108_300, 757., 358.08, 697.49),
                (126_700, 787., 356.28, 725.23),
                (185_000, 851., 352.51, 783.41),
            ] {
                overlay.keyboard_top = Some(px(keyboard) + pane.top());
                let f = dock.sample(Tabs, pane, at(us), false).unwrap();
                assert_eq!(overlay.sample(Tabs, pane, at(us), false), Some(f));
                let close = f.close.unwrap();
                let x = if direction.is_rtl() { 402. - x } else { x };
                assert!((close.center().x - pane.left() - px(x)).abs() < px(0.02));
                assert!((close.center().y - pane.top() - px(y)).abs() < px(0.02));
                assert_eq!(close.size, size(px(48.), px(48.)));
            }
            let rest = dock.sample(Tabs, pane, at(190_000), true).unwrap();
            assert_eq!(rest.field.center().y, pane.top() + px(822.));
            assert!(!rest.active);
            assert_eq!(dense.sample(Tabs, pane, at(2_000_000), false), Some(rest));
        }
    }

    #[test]
    fn a_return_reversed_while_moving_keeps_position_and_velocity() {
        let t = Instant::now();
        let mut axis = Axis::default();
        axis.sample(true, t, true);
        axis.sample(false, t, false);
        for us in [10_000, 48_300, 108_300, 185_000] {
            let now = t + Duration::from_micros(us);
            let mut copy = axis.clone();
            let before = copy.at(now);
            assert!(before.0.velocity < 0.);
            copy.sample(true, now, false);
            assert_eq!(copy.at(now), before);
        }
    }

    #[test]
    fn both_edge_velocities_survive_reversal_during_launch_and_spring_travel() {
        let start = Instant::now();
        for us in [17000, 33000, 40000, 42500, 90000, 196000] {
            let t = start + Duration::from_micros(us);
            let h = Duration::from_nanos(100);
            let mut axis = Axis::default();
            axis.sample(true, start, false);
            let before = axis.at(t - h);
            let at = axis.at(t);
            let next = axis.at(t + h);
            // Before a reversal, the ramp must join the spring without
            // a step in acceleration on either edge.
            for (a, b, c) in [(before.0, at.0, next.0), (before.1, at.1, next.1)] {
                let delta = (c.velocity - b.velocity) - (b.velocity - a.velocity);
                assert!(delta.abs() / h.as_secs_f64() < 1.);
            }
            axis.sample(false, t, false);
            assert_eq!(axis.at(t), at);
            let after = axis.at(t + h);
            for (a, b, c) in [(before.0, at.0, after.0), (before.1, at.1, after.1)] {
                let slope = |x: f64, y: f64| (y - x) / h.as_secs_f64();
                assert!((slope(a.value, b.value) - b.velocity).abs() < 0.001);
                assert!((slope(b.value, c.value) - b.velocity).abs() < 0.001);
            }
        }
    }

    #[test]
    fn focus_changes_and_skipped_frames_preserve_the_ongoing_transition() {
        let t = Instant::now();
        let at = |ms| t + Duration::from_millis(ms);
        let mut dense = GlassTabSearch::default();
        let initial = dense.sample(Tabs, phone(), t, false).unwrap();
        dense.sample(Selected, phone(), t, false);
        let mut sparse = dense.clone();
        for ms in 1..90 {
            dense.sample(Selected, phone(), at(ms), false);
        }
        let turn = dense.sample(Selected, phone(), at(90), false).unwrap();
        let edit = sparse.sample(Editing, phone(), at(90), false).unwrap();
        assert_eq!(turn.field, edit.field);
        assert_eq!(turn.rail, edit.rail);
        let flight = sparse.sample(Editing, phone(), at(130), false).unwrap();
        assert_eq!(sparse.sample(Editing, phone(), at(95), false), Some(flight));
        let back = sparse.sample(Tabs, phone(), at(130), false).unwrap();
        assert_eq!(flight.field, back.field);
        assert!(back.active);
        assert_eq!(sparse.sample(Tabs, phone(), at(150), true), Some(initial));
        assert_eq!(sparse.sample(Tabs, phone(), at(160), false), Some(initial));
        sparse.sample(Editing, phone(), at(175), false);
        assert_eq!(sparse.sample(Tabs, phone(), at(175), false), Some(initial));
        sparse.sample(Editing, phone(), at(180), false);
        assert!(
            !sparse
                .sample(Editing, phone(), at(1180), false)
                .unwrap()
                .active
        );
    }

    #[test]
    fn resize_and_rtl_transform_the_current_sample_without_changing_its_clock() {
        let t = Instant::now();
        let mut dock = GlassTabSearch::default();
        dock.wide_close = true;
        dock.sample(Tabs, phone(), t, false);
        dock.sample(Editing, phone(), t, false);
        let later = t + Duration::from_millis(90);
        let current = dock.sample(Editing, phone(), later, false).unwrap();
        for width in [160., 402., 699., 700., 820., 2560.] {
            let pane = rect(73., 26., width, 800.);
            dock.direction = GlassLayoutDirection::LeftToRight;
            let ltr = dock.sample(Editing, pane, later, false).unwrap();
            assert_eq!(ltr.wide, width >= 700.);
            assert_eq!(ltr.fold, current.fold);
            assert_eq!(ltr.editing, current.editing);
            dock.direction = GlassLayoutDirection::RightToLeft;
            let rtl = dock.sample(Editing, pane, later, false).unwrap();
            for (a, b) in [
                (ltr.rail, rtl.rail),
                (ltr.field, rtl.field),
                (ltr.field_plate, rtl.field_plate),
                (ltr.back, rtl.back),
                (ltr.close.unwrap(), rtl.close.unwrap()),
            ] {
                assert_eq!(a.size, b.size);
                assert!(
                    (f32::from(a.left() - pane.left()) - f32::from(pane.right() - b.right())).abs()
                        < 0.001
                );
            }
            assert_eq!(rtl.hit_test(rtl.field.center()), Some(Target::Field));
        }
    }

    #[test]
    fn invalid_geometry_cannot_advance_a_later_valid_request() {
        let t = Instant::now();
        let later = t + Duration::from_secs(1);
        let mut dock = GlassTabSearch::default();
        let tabs = dock.sample(Tabs, phone(), t, false).unwrap();
        dock.sample(Selected, phone(), t, false);
        for bad in [
            rect(0., 0., 159., 800.),
            rect(f32::INFINITY, 0., 300., 800.),
            rect(0., 0., 800., 43.),
        ] {
            assert!(dock.sample(Tabs, bad, later, true).is_none());
        }
        dock.keyboard_top = Some(px(f32::NAN));
        assert!(dock.sample(Tabs, phone(), later, true).is_none());
        dock.keyboard_top = None;
        assert_eq!(
            dock.sample(Selected, phone(), t, false).unwrap().field,
            tabs.field
        );
    }
}

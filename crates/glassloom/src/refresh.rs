//! Pull-to-refresh for a bounded viewport. The host owns the asynchronous
//! work and can use the same action for an accessible refresh button.
mod motion;
use crate::{
    pair_motion::reduced_motion,
    touch::{self, DragSource},
};
use gpui::{
    App, Axis, Bounds, ElementId, Entity, HitboxBehavior, KeyDownEvent, MouseButton, Pixels, Point,
    TouchDragEvent, TouchPhase, Window, canvas, div, prelude::*, px,
};
use motion::Motion;
use std::{rc::Rc, time::Instant};

#[derive(Clone, Copy, PartialEq, Default)]
struct Response {
    elastic: bool,
    threshold: Option<f32>,
    pickup: Option<f32>,
}

#[derive(Default)]
struct Pull {
    origin: Option<(DragSource, Point<Pixels>)>,
    pending: Option<Point<Pixels>>,
    viewport: Option<Bounds<Pixels>>,
    response: Response,
    motion: Motion,
    fraction: f32,
    claimed: bool,
}

impl Pull {
    fn configure(&mut self, enabled: bool, response: Response) {
        if !enabled || self.response != response {
            self.reset();
            self.response = response;
        }
    }

    fn owns(&self, source: DragSource) -> bool {
        self.origin.is_some_and(|(owner, _)| owner == source)
    }

    fn reset(&mut self) {
        self.origin = None;
        self.pending = None;
        self.fraction = 0.;
        self.claimed = false;
        self.motion = Motion::default();
    }

    fn displayed(&self) -> (f32, f32) {
        (self.fraction, self.motion.distance())
    }

    fn begin(&mut self, source: DragSource, at: Point<Pixels>, spacious: bool) {
        self.pending = None;
        self.fraction = 0.;
        self.claimed = false;
        self.origin = Some((source, at));
        if self.response.elastic {
            let height = self
                .viewport
                .map_or(1., |bounds| f32::from(bounds.size.height));
            self.motion.begin(
                height.into(),
                spacious,
                self.response.pickup.map(f64::from),
                self.response.threshold.map(f64::from),
            );
        }
    }

    fn update(&mut self, point: Point<Pixels>) -> bool {
        if let Some((_, start)) = self.origin {
            let dx = f32::from(point.x - start.x).abs();
            let dy = f32::from(point.y - start.y);
            if dx > 6. && dx > dy.abs() {
                self.reset();
            } else if self.response.elastic {
                if !self.claimed {
                    if dx.max(dy.abs()) < 6. {
                        return false;
                    }
                    if dy <= 0. {
                        self.reset();
                        return false;
                    }
                    self.claimed = true;
                }
                let (fraction, fire) = self.motion.update(dy.into(), Instant::now());
                self.fraction = fraction;
                return fire;
            } else {
                self.fraction = (dy / self.response.threshold.unwrap_or(64.)).clamp(0., 1.);
            }
        }
        false
    }

    fn release(&mut self, point: Point<Pixels>) -> bool {
        if self.origin.is_none() {
            return false;
        }
        // An up alone cannot claim motion handled by another control.
        if self.response.elastic && !self.claimed {
            self.reset();
            return false;
        }
        let fire = self.update(point);
        if self.response.elastic {
            self.origin = None;
            self.pending = None;
            self.claimed = false;
            self.fraction = 0.;
            self.motion.release();
            fire
        } else {
            let armed = self.fraction == 1.;
            self.reset();
            armed
        }
    }
}

type Refresh = Rc<dyn Fn(&mut Window, &mut App)>;

// Mounted behind the content. Sliders, swipe rows and other nested controls
// see the gesture first. Only a downward pan can take the refresh route.
fn direct_input(pull: Entity<Pull>, refresh: Refresh) -> impl IntoElement {
    canvas(
        |bounds, w, _| w.insert_hitbox(bounds, HitboxBehavior::Normal),
        move |bounds, hit, w, cx| {
            if pull.read(cx).viewport != Some(bounds) {
                pull.update(cx, |p, cx| {
                    p.viewport = Some(bounds);
                    if p.displayed() != (0., 0.) {
                        cx.notify();
                    }
                    p.reset();
                });
            }
            touch::watch_drag(w, &[hit.clone()], &pull, |p| &mut p.pending, |at, _, _| at);
            w.on_mouse_event(move |e: &TouchDragEvent, phase, w, cx| {
                if !phase.bubble() {
                    return;
                }
                let direct = DragSource::Direct;
                let at = e.position;
                if matches!(e.phase, TouchPhase::Started) {
                    let down = e.start_position;
                    // Also offer the stationary down to GPUI so it registers
                    // interest in a directional drag on Linux.
                    if pull.read(cx).pending != Some(down)
                        || w.default_prevented()
                        || at.y < down.y
                        || !hit.is_hovered_at(down, w)
                        || !w.claim_touch_drag_along(e, Axis::Vertical)
                    {
                        return;
                    }
                    let size = w.viewport_size();
                    let spacious = size.width.min(size.height) >= px(700.);
                    pull.update(cx, |p, _| p.begin(direct, down, spacious));
                } else if pull.read(cx).origin != Some((direct, e.start_position)) {
                    return;
                }
                let fire = pull.update(cx, |p, cx| {
                    let prior = p.displayed();
                    let fire = match e.phase {
                        TouchPhase::Ended if hit.is_hovered_at(at, w) => p.release(at),
                        TouchPhase::Ended | TouchPhase::Cancelled => {
                            p.reset();
                            false
                        }
                        TouchPhase::Started | TouchPhase::Moved => p.update(at),
                    };
                    // A re-grip can return exactly to the down position.
                    // Its fraction is already zero but the carried offset
                    // still needs a first frame to restart the spring.
                    if prior != p.displayed() || p.motion.returning() {
                        cx.notify();
                    }
                    fire
                });
                if fire {
                    refresh(w, cx);
                }
                cx.stop_propagation();
            });
        },
    )
    .absolute()
    .inset_0()
    .size_full()
}

/// Wrap a sized viewport in a downward pull gesture. Render the progress
/// supplied to the content builder in 0..=1. The default response requires
/// an inside release at or beyond the threshold. [Elastic](Self::elastic)
/// fires on crossing and supplies the current vertical offset in pixels.
/// Disable when scrolled. Provide a keyboard-accessible refresh button that
/// calls the same action and checks the host's loading state.
/// A downward direct drag can refresh after nested controls decline it.
/// Moving the viewport or changing the threshold cancels the current pull.
#[derive(IntoElement)]
pub struct GlassRefreshable {
    id: ElementId,
    response: Response,
    reduce_motion: bool,
    enabled: bool,
    content: Box<dyn FnOnce(f32, Pixels) -> gpui::AnyElement>,
    refresh: Refresh,
}

impl GlassRefreshable {
    pub fn new<E: IntoElement + 'static>(
        id: impl Into<ElementId>,
        content: impl FnOnce(f32) -> E + 'static,
        refresh: impl Fn(&mut Window, &mut App) + 'static,
    ) -> Self {
        Self {
            id: id.into(),
            response: Response::default(),
            reduce_motion: false,
            enabled: true,
            content: Box::new(move |v, _| content(v).into_any_element()),
            refresh: Rc::new(refresh),
        }
    }
    /// Start refreshing as soon as the pull reaches the threshold. The
    /// content builder receives progress and the resisted vertical offset.
    /// Keep the viewport stationary and move its rows by that offset. Progress
    /// resets on lift while the offset springs to zero. Keep the control
    /// enabled through the return and guard concurrent work in the action.
    /// Disabling the control immediately cancels the gesture and its return.
    pub fn elastic<E: IntoElement + 'static>(
        id: impl Into<ElementId>,
        content: impl FnOnce(f32, Pixels) -> E + 'static,
        refresh: impl Fn(&mut Window, &mut App) + 'static,
    ) -> Self {
        Self {
            id: id.into(),
            response: Response {
                elastic: true,
                ..Response::default()
            },
            reduce_motion: false,
            enabled: true,
            content: Box::new(move |fraction, offset| content(fraction, offset).into_any_element()),
            refresh: Rc::new(refresh),
        }
    }

    /// Override the initial travel before elastic rows follow the pointer.
    /// The default is 10 pt for the mouse and compact touch layouts.
    /// Large direct touch layouts measure pickup from the first few moves.
    pub fn pickup(mut self, distance: Pixels) -> Self {
        self.response.pickup = Some(f32::from(distance).max(0.));
        self
    }

    /// Settle on lift without animation. The system preference always wins.
    pub fn reduce_motion(mut self, reduce: bool) -> Self {
        self.reduce_motion = reduce;
        self
    }

    pub fn enabled(mut self, enabled: bool) -> Self {
        self.enabled = enabled;
        self
    }
    /// Set total pull distance, including pickup. Defaults to 64 pt for
    /// release and pickup plus 86.5 pt for elastic pulls.
    pub fn threshold(mut self, distance: Pixels) -> Self {
        self.response.threshold = Some(f32::from(distance).max(1.));
        self
    }
}

impl RenderOnce for GlassRefreshable {
    fn render(self, w: &mut Window, cx: &mut App) -> impl IntoElement {
        let pull = w.use_keyed_state(self.id, cx, |_, _| Pull::default());
        let active = self.enabled && w.is_window_active();
        pull.update(cx, |p, _| p.configure(active, self.response));
        if pull.read(cx).motion.returning() {
            let reduced = self.reduce_motion || reduced_motion(cx);
            if pull.update(cx, |p, _| p.motion.frame(Instant::now(), reduced)) {
                w.request_animation_frame();
            }
        }
        let (fraction, distance) = pull.read(cx).displayed();
        let content = (self.content)(fraction, px(distance));
        let (start, drag, release) = (pull.clone(), pull.clone(), pull.clone());
        div()
            .relative()
            .size_full()
            .when(self.enabled, |el| {
                el.child(direct_input(pull.clone(), self.refresh.clone()))
            })
            .child(content)
            .when(self.enabled, move |el| {
                let cancel = pull.clone();
                let crossing = self.refresh.clone();
                el.on_key_down(move |event: &KeyDownEvent, _, cx| {
                    if event.keystroke.key == "escape" && cancel.read(cx).origin.is_some() {
                        cancel.update(cx, |p, cx| {
                            p.reset();
                            cx.notify();
                        });
                        cx.stop_propagation();
                    }
                })
                .on_mouse_down(MouseButton::Left, move |e, w, cx| {
                    if w.is_touch_tap() || w.default_prevented() {
                        return;
                    }
                    start.update(cx, |p, cx| {
                        p.begin(DragSource::Mouse, e.position, false);
                        cx.notify();
                    });
                })
                .on_mouse_move(move |e, w, cx| {
                    if !drag.read(cx).owns(DragSource::Mouse) {
                        return;
                    }
                    let fire = drag.update(cx, |p, cx| {
                        let prior = p.displayed();
                        let fire = if e.pressed_button == Some(MouseButton::Left) {
                            p.update(e.position)
                        } else {
                            p.reset();
                            false
                        };
                        if p.displayed() != prior {
                            cx.notify();
                        }
                        fire
                    });
                    if fire {
                        crossing(w, cx);
                    }
                })
                .on_mouse_up(MouseButton::Left, move |e, w, cx| {
                    if release.update(cx, |p, cx| {
                        if !p.owns(DragSource::Mouse) {
                            return false;
                        }
                        cx.notify();
                        p.release(e.position)
                    }) {
                        (self.refresh)(w, cx);
                    }
                })
                .on_mouse_up_out(MouseButton::Left, move |_, _, cx| {
                    if pull.read(cx).owns(DragSource::Mouse) {
                        pull.update(cx, |p, cx| {
                            p.reset();
                            cx.notify();
                        });
                    }
                })
            })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use gpui::{point, px};

    fn elastic() -> Pull {
        Pull {
            response: Response {
                elastic: true,
                ..Default::default()
            },
            viewport: Some(Bounds::new(
                point(px(0.), px(0.)),
                gpui::size(px(320.), px(360.)),
            )),
            ..Default::default()
        }
    }

    #[test]
    fn crossing_fires_once_and_regrip_only_inherits_visible_travel() {
        let at = |y| point(px(50.), px(y));
        for source in [DragSource::Mouse, DragSource::Direct] {
            let mut p = elastic();
            p.begin(source, at(0.), false);
            assert!(!p.update(at(70.)));
            assert_eq!(p.motion.distance(), 60.);
            assert!(!p.update(at(96.)));
            assert!(p.update(at(96.5)));
            assert!(!p.update(at(80.)));
            assert!(!p.update(at(160.)));
            assert!(!p.release(at(160.)));
            assert_eq!(p.fraction, 0.);
            assert!(p.motion.returning());
            let held = p.motion.distance();
            assert!(held > 60. && held < 150.);
            p.begin(source, at(0.), false);
            assert!(!p.update(at(8.)));
            assert_eq!(p.motion.distance(), held);
            assert!(!p.motion.returning());
            assert!(!p.release(at(60.)));
            assert!(!p.motion.frame(Instant::now(), true));
            assert_eq!(p.displayed(), (0., 0.));
        }
    }

    #[test]
    fn elastic_cancellation_disarms_late_up_and_stops_return_frames() {
        let at = |x, y| point(px(x), px(y));
        for exit in [at(20., 4.), at(0., -15.)] {
            let mut p = elastic();
            p.begin(DragSource::Direct, at(0., 0.), false);
            assert!(!p.update(exit));
            assert!(!p.update(at(0., 140.)));
            assert!(!p.release(at(0., 140.)));
            assert_eq!(p.displayed(), (0., 0.));
        }
        let mut p = elastic();
        p.begin(DragSource::Mouse, at(0., 0.), false);
        assert!(!p.release(at(0., 150.)));
        p.begin(DragSource::Mouse, at(0., 0.), false);
        assert!(!p.update(at(0., 50.)));
        assert!(p.release(at(0., 140.)));
        p.configure(false, p.response);
        assert!(!p.motion.returning());
        assert_eq!(p.displayed(), (0., 0.));
    }

    #[test]
    fn large_touch_pickup_and_explicit_distances_match_web_commands() {
        for (path, pickup, threshold, expected) in [
            (&[7., 11., 15.5, 100.][..], None, None, 0),
            (&[7., 11., 15.5, 102.], None, None, 1),
            (&[100.], None, Some(120.), 0),
            (&[65.], None, Some(60.), 1),
            (&[100.], Some(10.), None, 1),
            (&[3., 7., 10., 12., 100.], None, None, 1),
        ] {
            let mut p = elastic();
            p.response.pickup = pickup;
            p.response.threshold = threshold;
            p.begin(DragSource::Direct, point(px(0.), px(0.)), true);
            let requests = path
                .iter()
                .filter(|y| p.update(point(px(0.), px(**y))))
                .count();
            assert_eq!(requests, expected);
            assert!(!p.release(point(px(0.), px(*path.last().unwrap()))));
        }
    }

    #[test]
    fn an_interruption_clears_pending_and_active_pulls_but_allows_a_fresh_retry() {
        let start = point(px(30.), px(40.));
        let end = point(px(30.), px(124.));
        for (enabled, threshold) in [(false, 64.), (true, 120.)] {
            let mut p = Pull {
                response: Response::default(),
                pending: Some(start),
                ..Default::default()
            };
            p.configure(
                enabled,
                Response {
                    threshold: Some(threshold),
                    ..Default::default()
                },
            );
            p.configure(true, Response::default());
            assert!(p.pending.is_none());
            for owner in [DragSource::Direct, DragSource::Mouse] {
                p.begin(owner, start, false);
                p.update(end);
                p.configure(true, Response::default());
                assert_eq!(p.fraction, 1.);
                p.configure(
                    enabled,
                    Response {
                        threshold: Some(threshold),
                        ..Default::default()
                    },
                );
                p.configure(true, Response::default());
                assert!(!p.owns(owner));
                assert!(!p.release(end));
                p.begin(owner, start, false);
                assert!(p.release(end));
                assert!(!p.release(end));
            }
        }
    }

    #[test]
    fn pull_can_disarm_or_turn_sideways_and_only_fires_once() {
        let at = |x, y| point(px(x), px(y));
        let begin = || Pull {
            origin: Some((DragSource::Mouse, at(30., 40.))),
            response: Response::default(),
            ..Pull::default()
        };
        let mut p = begin();
        p.update(at(34., 115.));
        assert_eq!(p.fraction, 1.);
        assert!(!p.release(at(34., 100.)));
        let mut p = begin();
        p.update(at(62., 42.));
        assert!(!p.release(at(30., 122.)));
        let mut p = begin();
        p.update(at(30., 72.));
        assert_eq!(p.fraction, 0.5);
        assert!(p.release(at(30., 104.)));
        assert!(!p.release(at(30., 106.)));
    }
}

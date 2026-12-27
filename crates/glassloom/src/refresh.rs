//! Pull-to-refresh for a bounded viewport. The host owns the asynchronous
//! work and can use the same action for an accessible refresh button.
use crate::touch::{self, DragSource};
use gpui::{
    App, Axis, Bounds, ElementId, Entity, HitboxBehavior, MouseButton, Pixels, Point,
    TouchDragEvent, TouchPhase, Window, canvas, div, prelude::*,
};
use std::rc::Rc;

#[derive(Default)]
struct Pull {
    origin: Option<(DragSource, Point<Pixels>)>,
    pending: Option<Point<Pixels>>,
    viewport: Option<Bounds<Pixels>>,
    threshold: f32,
    fraction: f32,
}

impl Pull {
    fn configure(&mut self, enabled: bool, threshold: f32) {
        if !enabled || self.threshold != threshold {
            self.reset();
            self.threshold = threshold;
        }
    }

    fn owns(&self, source: DragSource) -> bool {
        self.origin.is_some_and(|(owner, _)| owner == source)
    }

    fn reset(&mut self) {
        self.origin = None;
        self.pending = None;
        self.fraction = 0.;
    }

    fn begin(&mut self, source: DragSource, at: Point<Pixels>) {
        self.reset();
        self.origin = Some((source, at));
    }

    fn update(&mut self, point: Point<Pixels>) {
        if let Some((_, start)) = self.origin {
            let dx = f32::from(point.x - start.x).abs();
            let dy = f32::from(point.y - start.y);
            if dx > 6. && dx > dy.abs() {
                self.reset();
            } else {
                self.fraction = (dy / self.threshold).clamp(0., 1.);
            }
        }
    }

    fn release(&mut self, point: Point<Pixels>) -> bool {
        self.update(point);
        let armed = self.fraction == 1.;
        self.reset();
        armed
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
                    if p.fraction != 0. {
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
                    pull.update(cx, |p, _| p.begin(direct, down));
                } else if pull.read(cx).origin != Some((direct, e.start_position)) {
                    return;
                }
                let fire = pull.update(cx, |p, cx| {
                    let prior = p.fraction;
                    let fire = match e.phase {
                        TouchPhase::Ended if hit.is_hovered_at(at, w) => p.release(at),
                        TouchPhase::Ended | TouchPhase::Cancelled => {
                            p.reset();
                            false
                        }
                        TouchPhase::Started | TouchPhase::Moved => {
                            p.update(at);
                            false
                        }
                    };
                    if prior != p.fraction {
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
/// supplied to the content builder in 0..=1. Only an inside release at or
/// beyond the threshold triggers a refresh. Disable while busy or scrolled.
/// A downward direct drag can refresh after nested controls decline it.
/// Moving the viewport or changing the threshold cancels the current pull.
#[derive(IntoElement)]
pub struct GlassRefreshable {
    id: ElementId,
    threshold: f32,
    enabled: bool,
    content: Box<dyn FnOnce(f32) -> gpui::AnyElement>,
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
            threshold: 64.,
            enabled: true,
            content: Box::new(move |v| content(v).into_any_element()),
            refresh: Rc::new(refresh),
        }
    }
    pub fn enabled(mut self, enabled: bool) -> Self {
        self.enabled = enabled;
        self
    }
    pub fn threshold(mut self, distance: Pixels) -> Self {
        self.threshold = f32::from(distance).max(1.);
        self
    }
}

impl RenderOnce for GlassRefreshable {
    fn render(self, w: &mut Window, cx: &mut App) -> impl IntoElement {
        let pull = w.use_keyed_state(self.id, cx, |_, _| Pull::default());
        pull.update(cx, |p, _| p.configure(self.enabled, self.threshold));
        let content = (self.content)(pull.read(cx).fraction);
        let (start, drag, release) = (pull.clone(), pull.clone(), pull.clone());
        div()
            .relative()
            .size_full()
            .when(self.enabled, |el| {
                el.child(direct_input(pull.clone(), self.refresh.clone()))
            })
            .child(content)
            .when(self.enabled, move |el| {
                el.on_mouse_down(MouseButton::Left, move |e, w, cx| {
                    if w.is_touch_tap() {
                        return;
                    }
                    start.update(cx, |p, cx| {
                        p.begin(DragSource::Mouse, e.position);
                        cx.notify();
                    });
                })
                .on_mouse_move(move |e, _, cx| {
                    if drag.read(cx).owns(DragSource::Mouse) {
                        drag.update(cx, |p, cx| {
                            let prior = p.fraction;
                            if e.pressed_button == Some(MouseButton::Left) {
                                p.update(e.position);
                            } else {
                                p.reset();
                            }
                            if p.fraction != prior {
                                cx.notify();
                            }
                        });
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

    #[test]
    fn an_interruption_clears_pending_and_active_pulls_but_allows_a_fresh_retry() {
        let start = point(px(30.), px(40.));
        let end = point(px(30.), px(124.));
        for (enabled, threshold) in [(false, 64.), (true, 120.)] {
            let mut p = Pull {
                threshold: 64.,
                pending: Some(start),
                ..Default::default()
            };
            p.configure(enabled, threshold);
            p.configure(true, 64.);
            assert!(p.pending.is_none());
            for owner in [DragSource::Direct, DragSource::Mouse] {
                p.begin(owner, start);
                p.update(end);
                p.configure(true, 64.);
                assert_eq!(p.fraction, 1.);
                p.configure(enabled, threshold);
                p.configure(true, 64.);
                assert!(!p.owns(owner));
                assert!(!p.release(end));
                p.begin(owner, start);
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
            threshold: 64.,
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

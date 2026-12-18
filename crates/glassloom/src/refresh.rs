//! Pull-to-refresh for a bounded viewport. The host owns the asynchronous
//! work and can use the same action for an accessible refresh button.
use gpui::{App, ElementId, MouseButton, Pixels, Point, Window, div, prelude::*};

#[derive(Default)]
struct Pull {
    origin: Option<Point<Pixels>>,
    fraction: f32,
}

impl Pull {
    fn update(&mut self, point: Point<Pixels>, threshold: f32) {
        if let Some(start) = self.origin {
            let dx = f32::from(point.x - start.x).abs();
            let dy = f32::from(point.y - start.y);
            if dx > 6. && dx > dy.abs() {
                self.origin = None;
                self.fraction = 0.;
            } else {
                self.fraction = (dy / threshold).clamp(0., 1.);
            }
        }
    }

    fn release(&mut self, point: Point<Pixels>, threshold: f32) -> bool {
        self.update(point, threshold);
        let armed = self.fraction == 1.;
        *self = Self::default();
        armed
    }
}

/// Wrap a sized viewport in a downward pull gesture. Render the progress
/// supplied to the content builder in 0..=1. Only an inside release at or
/// beyond the threshold triggers a refresh. Disable while busy or scrolled.
#[derive(IntoElement)]
pub struct GlassRefreshable {
    id: ElementId,
    threshold: f32,
    enabled: bool,
    content: Box<dyn FnOnce(f32) -> gpui::AnyElement>,
    refresh: Box<dyn Fn(&mut Window, &mut App)>,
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
            refresh: Box::new(refresh),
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
        if !self.enabled {
            pull.update(cx, |p, _| *p = Pull::default());
        }
        let content = (self.content)(pull.read(cx).fraction);
        let (start, drag, release) = (pull.clone(), pull.clone(), pull.clone());
        let distance = self.threshold;
        div()
            .size_full()
            .child(content)
            .when(self.enabled, move |el| {
                el.on_mouse_down(MouseButton::Left, move |e, _, cx| {
                    start.update(cx, |p, cx| {
                        p.origin = Some(e.position);
                        p.fraction = 0.;
                        cx.notify();
                    });
                })
                .on_mouse_move(move |e, _, cx| {
                    if drag.read(cx).origin.is_some() {
                        drag.update(cx, |p, cx| {
                            let prior = p.fraction;
                            if e.pressed_button == Some(MouseButton::Left) {
                                p.update(e.position, distance);
                            } else {
                                *p = Pull::default();
                            }
                            if p.fraction != prior {
                                cx.notify();
                            }
                        });
                    }
                })
                .on_mouse_up(MouseButton::Left, move |e, w, cx| {
                    if release.update(cx, |p, cx| {
                        if p.origin.is_none() {
                            return false;
                        }
                        cx.notify();
                        p.release(e.position, distance)
                    }) {
                        (self.refresh)(w, cx);
                    }
                })
                .on_mouse_up_out(MouseButton::Left, move |_, _, cx| {
                    if pull.read(cx).origin.is_some() {
                        pull.update(cx, |p, cx| {
                            *p = Pull::default();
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
    fn pull_can_disarm_or_turn_sideways_and_only_fires_once() {
        let at = |x, y| point(px(x), px(y));
        let begin = || Pull {
            origin: Some(at(30., 40.)),
            ..Pull::default()
        };
        let mut p = begin();
        p.update(at(34., 115.), 64.);
        assert_eq!(p.fraction, 1.);
        assert!(!p.release(at(34., 100.), 64.));
        let mut p = begin();
        p.update(at(62., 42.), 64.);
        assert!(!p.release(at(30., 122.), 64.));
        let mut p = begin();
        p.update(at(30., 72.), 64.);
        assert_eq!(p.fraction, 0.5);
        assert!(p.release(at(30., 104.), 64.));
        assert!(!p.release(at(30., 106.), 64.));
    }
}

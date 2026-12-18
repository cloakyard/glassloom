//! Keep the path to an open submenu while the pointer crosses other rows.
use super::{State, Tracking};
use gpui::{Bounds, Context, Pixels, Point, Task, Window};
use std::time::Duration;

// A ceiling from the first crossed row, never a delay on keyboard or click.
const GRACE: Duration = Duration::from_millis(280);

pub(super) struct Aim {
    depth: usize,
    origin: Point<Pixels>,
    last: Point<Pixels>,
    pending: Option<(Tracking, Task<()>)>,
}

impl Aim {
    pub fn new(depth: usize, origin: Point<Pixels>) -> Self {
        Self {
            depth,
            origin,
            last: origin,
            pending: None,
        }
    }

    // The near edge of the child and the last point on the parent command
    // form a triangle. Use the actual bounds, including vertical clamping.
    fn toward(&self, pos: Point<Pixels>, child: Bounds<Pixels>) -> bool {
        let edge = if self.origin.x < child.left() {
            child.left()
        } else if self.origin.x > child.right() {
            child.right()
        } else {
            return false;
        };
        let fraction = f32::from(pos.x - self.origin.x) / f32::from(edge - self.origin.x);
        if fraction <= 0.
            || fraction > 1.
            || (edge > self.origin.x && pos.x < self.last.x)
            || (edge < self.origin.x && pos.x > self.last.x)
        {
            return false;
        }
        let project = |end| self.origin.y + (end - self.origin.y) * fraction;
        pos.y >= project(child.top()) && pos.y <= project(child.bottom())
    }
}

impl State {
    pub(super) fn hover(
        &mut self,
        depth: usize,
        next: Tracking,
        pos: Point<Pixels>,
        window: &Window,
        cx: &mut Context<Self>,
    ) {
        let branch = next.path.get(depth);
        if let Some(aim) = &mut self.aim
            && aim.depth == depth
            && branch != self.tracking.path.get(depth)
            && let Some(child) = self.scrolls.get(depth + 1)
            && aim.toward(pos, child.bounds())
        {
            aim.last = pos;
            if let Some((target, _)) = &mut aim.pending {
                *target = next;
                return;
            }
            let timer = cx.background_executor().timer(GRACE);
            let task = cx.spawn_in(window, async move |state, cx| {
                timer.await;
                let _ = cx.update(|window, cx| {
                    let _ = state.update(cx, |s, cx| {
                        if let Some(aim) = s.aim.take()
                            && window.mouse_position() == aim.last
                            && let Some((mut target, _)) = aim.pending
                        {
                            // A release in the meantime must not restart a drag.
                            target.pressed = s.tracking.pressed;
                            s.set(target, cx);
                        }
                    });
                });
            });
            aim.pending = Some((next, task));
            return;
        }
        let aim = branch.map(|_| Aim::new(depth, pos));
        self.set(next, cx);
        self.aim = aim;
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use gpui::{point, px, size};

    #[test]
    fn grace_tracks_the_visible_edge_in_both_directions() {
        let aim = Aim::new(0, point(px(100.), px(100.)));
        for dir in [-1_f32, 1.] {
            let child = Bounds::new(
                point(px(if dir < 0. { 0. } else { 160. }), px(80.)),
                size(px(40.), px(100.)),
            );
            let toward = |dx: f32, y| aim.toward(point(px(100. + dir * dx), px(y)), child);
            assert!(toward(30., 130.));
            assert!(!toward(30., 141.));
            assert!(!toward(30., 89.));
            assert!(!toward(0., 120.));
            assert!(!toward(-10., 100.));
            assert!(!toward(65., 120.));
        }
    }

    #[test]
    fn changing_direction_or_overlapping_panels_cancels_grace() {
        let mut aim = Aim::new(1, point(px(40.), px(100.)));
        let mut child = Bounds::new(point(px(100.), px(20.)), size(px(90.), px(100.)));
        aim.last.x = px(80.);
        assert!(aim.toward(point(px(85.), px(65.)), child));
        assert!(!aim.toward(point(px(70.), px(65.)), child));
        child.origin.x = px(30.);
        assert!(!aim.toward(point(px(85.), px(65.)), child));
    }
}

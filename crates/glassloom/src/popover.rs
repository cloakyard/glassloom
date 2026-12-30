//! In-window presentations anchored to the current, clipped trigger geometry.
mod motion;
use crate::{
    GlassLayoutDirection, GlassSurface,
    focus::{ReturnFocus, focus, snapshot},
};
use gpui::{
    AnyElement, App, AvailableSpace, Bounds, ElementId, FocusHandle, KeyDownEvent, MouseButton,
    PathBuilder, Pixels, Point, SharedString, Size, Window, canvas, div, point, prelude::*, px,
    rgb, size,
};
use motion::Transition;
use std::{
    cell::{Cell, RefCell},
    rc::Rc,
    time::Instant,
};

/// Preferred side of the opener. Leading and trailing follow layout direction.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum GlassPopoverEdge {
    Top,
    #[default]
    Bottom,
    Leading,
    Trailing,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum GlassPopoverDismissal {
    /// The application called [GlassPopover::dismiss].
    Action,
    Escape,
    Outside,
    /// The anchor was removed or scrolled completely out of view.
    AnchorHidden,
}

struct Session {
    transition: Cell<Option<Transition>>,
    #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
    opener: Rc<crate::button_access::PopoverOpener>,
    backdrop: crate::touch::Backdrop,
    restore: ReturnFocus,
    scope: FocusHandle,
}

impl Session {
    fn closing(&self) -> bool {
        self.transition.get().is_some_and(|t| t.closing.is_some())
    }
}

type Dismiss = Rc<dyn Fn(GlassPopoverDismissal, &mut Window, &mut App)>;

/// Retain one popover per opener. Put [Self::anchor] around the opener and
/// [Self::overlay] last in the same window's relative, full-size container.
/// Keeping the layer outside the anchor's clipping ancestors lets its children
/// use their own menus, scroll views and other deferred elements.
#[derive(Clone)]
pub struct GlassPopover {
    session: Rc<RefCell<Option<Rc<Session>>>>,
    anchor: Rc<Cell<Option<Bounds<Pixels>>>>,
    extent: Size<Pixels>,
    edge: GlassPopoverEdge,
    direction: GlassLayoutDirection,
    strength: f32,
    backing: f32,
    opaque: bool,
    reduce: bool,
    label: SharedString,
    dismissed: Option<Dismiss>,
}

impl GlassPopover {
    pub fn new(extent: Size<Pixels>) -> Self {
        Self {
            session: Default::default(),
            anchor: Default::default(),
            extent: extent.map(|v| {
                if f32::from(v).is_finite() {
                    v.max(px(1.))
                } else {
                    px(1.)
                }
            }),
            edge: Default::default(),
            direction: Default::default(),
            strength: 0.5,
            backing: 0.,
            opaque: false,
            reduce: false,
            label: "Popover".into(),
            dismissed: None,
        }
    }

    pub(crate) fn anchor_bounds(&self) -> Option<Bounds<Pixels>> {
        self.anchor.get()
    }

    pub fn edge(mut self, edge: GlassPopoverEdge) -> Self {
        self.edge = edge;
        self
    }

    pub fn layout_direction(mut self, direction: GlassLayoutDirection) -> Self {
        self.direction = direction;
        self
    }

    pub fn strength(mut self, value: f32) -> Self {
        self.strength = value;
        self
    }

    /// Add neutral contrast behind the contents while keeping the shared
    /// surface and its adaptive foreground. The default is fully clear.
    pub fn content_backing(mut self, opacity: f32) -> Self {
        self.backing = opacity;
        self
    }

    pub fn opaque(mut self, enabled: bool) -> Self {
        self.opaque = enabled;
        self
    }

    /// Skip entry and interactive exit motion. The system setting also wins.
    pub fn reduce_motion(mut self, enabled: bool) -> Self {
        self.reduce = enabled;
        self
    }

    fn reduced(&self, cx: &App) -> bool {
        self.reduce || crate::pair_motion::reduced_motion(cx)
    }

    pub fn label(mut self, label: impl Into<SharedString>) -> Self {
        self.label = label.into();
        self
    }

    pub fn on_dismiss(
        mut self,
        f: impl Fn(GlassPopoverDismissal, &mut Window, &mut App) + 'static,
    ) -> Self {
        self.dismissed = Some(Rc::new(f));
        self
    }

    /// True during entry and interactive dismissal, until focus returns.
    pub fn is_presented(&self) -> bool {
        self.session.borrow().is_some()
    }

    /// Give a control inside the panel initial focus. Repeated requests leave
    /// an edit inside the panel alone. If the platform has focused the
    /// opener again, move back into the existing panel for keyboard input.
    /// Presenting during an Escape or outside dismissal resumes the current
    /// panel without firing its dismissal callback.
    pub fn present(
        &self,
        opener: &FocusHandle,
        initial: &FocusHandle,
        w: &mut Window,
        cx: &mut App,
    ) {
        // UI Automation can focus the trigger just before invoking it.
        // Without a focused descendant, Escape and Tab miss the open panel.
        // Only recover through the original trigger and a live child. Drop
        // the session borrow before focus callbacks can dismiss the panel.
        let current = self.session.borrow().clone();
        if let Some(session) = current {
            let pending = session.transition.get();
            let resuming = pending.is_some_and(|t| t.closing.is_some());
            if resuming {
                session.transition.set(
                    (!self.reduced(cx))
                        .then(|| Transition::retarget(pending, None, Instant::now())),
                );
                w.refresh();
            }
            if (resuming || session.restore.focused_opener(opener, w))
                && session.scope.contains(initial, w)
            {
                focus(initial, w, cx);
            }
            return;
        }
        self.anchor.take();
        self.session.replace(Some(Rc::new(Session {
            transition: Cell::new((!self.reduced(cx)).then(|| Transition::open(Instant::now()))),
            #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
            opener: crate::button_access::PopoverOpener::register(w, cx, opener),
            backdrop: Default::default(),
            restore: ReturnFocus::capture(opener, w),
            scope: cx.focus_handle(),
        })));
        w.refresh();
        focus(initial, w, cx);
    }

    /// Close immediately and return focus before invoking the dismissal handler.
    pub fn dismiss(&self, w: &mut Window, cx: &mut App) {
        self.close(GlassPopoverDismissal::Action, w, cx);
    }

    fn cancel(&self, reason: GlassPopoverDismissal, w: &mut Window, cx: &mut App) {
        let Some(session) = self.session.borrow().clone() else {
            return;
        };
        let pending = session.transition.get();
        if pending.is_some_and(|t| t.closing.is_some()) {
            return;
        }
        if self.reduced(cx) {
            self.close(reason, w, cx);
            return;
        }
        session.transition.set(Some(Transition::retarget(
            pending,
            Some(reason),
            Instant::now(),
        )));
        w.refresh();
        focus(&session.scope, w, cx);
    }

    fn close(&self, reason: GlassPopoverDismissal, w: &mut Window, cx: &mut App) {
        let Some(session) = self.session.take() else {
            return;
        };
        session.backdrop.retire();
        #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
        session.opener.backdrop.set(None);
        self.anchor.take();
        w.refresh();
        session.restore.clone().restore(w, cx);
        if let Some(f) = &self.dismissed {
            f(reason, w, cx);
        }
    }

    /// Size this wrapper to the opener. Its live bounds are sampled during
    /// prepaint, including movement since the last view render.
    pub fn anchor(&self, trigger: impl IntoElement) -> gpui::Div {
        let anchor = self.anchor.clone();
        div().relative().flex_none().child(trigger).child(
            canvas(
                move |bounds, w, _| {
                    let visible = bounds.intersect(&w.content_mask().bounds);
                    anchor.set((!visible.is_empty()).then_some(visible));
                },
                |_, _, _, _| {},
            )
            .absolute()
            .inset_0()
            .size_full(),
        )
    }

    /// Build the content only while presented. The outside press closes the
    /// popover without clicking through to the view beneath it.
    pub fn overlay<E: IntoElement>(
        &self,
        id: impl Into<ElementId>,
        build: impl FnOnce() -> E,
    ) -> AnyElement {
        let Some(session) = self.session.borrow().clone() else {
            return div().absolute().into_any_element();
        };
        let popover = self.clone();
        let content = build().into_any_element();
        let id = id.into();
        canvas(
            move |bounds: Bounds<Pixels>, w, cx| {
                let Some(anchor) = popover
                    .anchor
                    .take()
                    .map(|b| b.intersect(&bounds))
                    .filter(|b| !b.is_empty())
                else {
                    w.on_next_frame(move |w, cx| {
                        let current = popover
                            .session
                            .borrow()
                            .as_ref()
                            .is_some_and(|s| s.scope == session.scope);
                        if current {
                            popover.close(GlassPopoverDismissal::AnchorHidden, w, cx);
                        }
                    });
                    w.refresh();
                    return None;
                };
                let mut opacity = 1.;
                if let Some(transition) = session.transition.get() {
                    let (value, speed) = transition.sample(Instant::now(), popover.reduced(cx));
                    opacity = value;
                    if speed == 0. && value == 0. && transition.closing.is_some() {
                        // Prepaint holds the host borrow. A reopen or replacement
                        // before this runs must neither steal focus nor notify.
                        w.defer(cx, move |w, cx| {
                            let current = popover
                                .session
                                .borrow()
                                .as_ref()
                                .is_some_and(|active| Rc::ptr_eq(active, &session));
                            if current
                                && session.transition.get() == Some(transition)
                                && let Some(reason) = transition.closing
                            {
                                popover.close(reason, w, cx);
                            }
                        });
                        return None;
                    }
                    if speed == 0. && value == 1. && transition.closing.is_none() {
                        session.transition.set(None);
                    } else {
                        w.request_animation_frame();
                    }
                }
                // On AppKit insert the backdrop explicitly so AX can cross
                // exactly this hitbox, leaving other occluding layers intact.
                #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
                session.opener.backdrop.set(Some((
                    w.insert_hitbox(bounds, gpui::HitboxBehavior::BlockMouse).id,
                    anchor,
                )));
                let mut layer = popover
                    .layer(id, anchor, bounds, session, content, w)
                    .opacity(opacity)
                    .into_any_element();
                layer.prepaint_as_root(
                    bounds.origin,
                    bounds.size.map(AvailableSpace::Definite),
                    w,
                    cx,
                );
                Some(layer)
            },
            |_, layer: Option<AnyElement>, w, cx| {
                if let Some(mut layer) = layer {
                    layer.paint(w, cx);
                }
            },
        )
        .absolute()
        .inset_0()
        .size_full()
        .into_any_element()
    }

    #[cfg(target_os = "macos")]
    pub(crate) fn extent(&self) -> Size<Pixels> {
        self.extent
    }

    pub(crate) fn material(&self, w: &Window) -> (GlassSurface, gpui::Rgba) {
        GlassSurface::at_strength(self.strength, px(18.))
            .content_backing(self.backing)
            .opaque(self.opaque)
            .with_adaptive_foreground(w)
    }

    fn layer(
        &self,
        id: ElementId,
        anchor: Bounds<Pixels>,
        bounds: Bounds<Pixels>,
        session: Rc<Session>,
        content: AnyElement,
        w: &Window,
    ) -> impl IntoElement + gpui::Styled + use<> {
        let scope = session.scope.clone();
        let closing = session.closing();
        let placement = place(bounds, anchor, self.extent, self.edge, self.direction);
        let panel = placement.panel;
        let (surface, ink) = self.material(w);
        let arrow = match surface.paired_tones {
            Some([tone, _]) => rgb(u32::from(tone) * 0x010101),
            None => crate::GlassColor::adaptive(0xececf0, 0x39393e).resolve(w),
        };
        let tap = self.clone();
        let outside = self.clone();
        let painted = session.backdrop.clone();
        let dismiss = move |_: &gpui::MouseDownEvent, w: &mut Window, cx: &mut App| {
            // A dismissal callback can present a replacement before repaint.
            if !w.is_touch_tap() && !painted.retired() {
                outside.cancel(GlassPopoverDismissal::Outside, w, cx);
            }
            w.prevent_default();
            cx.stop_propagation();
        };
        let keys = self.clone();
        // Keep controls reachable even when the host is smaller than the editor.
        let content = if panel.size != self.extent {
            div()
                .id("popover-scroll")
                .size_full()
                .overflow_x_scroll()
                .overflow_y_scroll()
                .child(
                    div()
                        .w(self.extent.width)
                        .h(self.extent.height)
                        .child(content),
                )
                .into_any_element()
        } else {
            content
        };
        let body = div()
            .id("popover-body")
            .absolute()
            .left(panel.left() - bounds.left())
            .top(panel.top() - bounds.top())
            .w(panel.size.width)
            .h(panel.size.height)
            .rounded(px(18.))
            .shadow_lg()
            .occlude()
            .overflow_hidden()
            .text_color(ink)
            .child(surface)
            .child(content);
        #[cfg(gpui_accesskit)]
        let body = body.role(gpui::Role::Dialog).aria_label(self.label.clone());
        div()
            .id(id)
            .relative()
            .size_full()
            .track_focus(&scope)
            .child(
                div()
                    .absolute()
                    .inset_0()
                    .when(!cfg!(all(target_os = "macos", not(gpui_accesskit))), |d| {
                        d.occlude()
                    })
                    .child(session.backdrop.taps(true, move |w, cx| {
                        tap.cancel(GlassPopoverDismissal::Outside, w, cx)
                    }))
                    .on_mouse_down(MouseButton::Left, dismiss.clone())
                    .on_mouse_down(MouseButton::Right, dismiss),
            )
            .child(
                canvas(
                    |_, _, _| (),
                    move |_, _, w, _| {
                        if let Some([a, b, c]) = placement.arrow {
                            let mut path = PathBuilder::fill();
                            path.move_to(a);
                            // Rotate the same 32 × 13 pt profile as the Web
                            // popover. Join the rim tangentially, with a soft tip.
                            let across = (c - a) / 32.;
                            let depth = (b - (a + c) * 0.5) / 13.;
                            let at = |x: f32, y: f32| a + across * x + depth * y;
                            path.cubic_bezier_to(at(14., 12.), at(5., 0.), at(6., 3.));
                            path.curve_to(at(18., 12.), at(16., 14.));
                            path.cubic_bezier_to(c, at(26., 3.), at(27., 0.));
                            path.close();
                            if let Ok(path) = path.build() {
                                w.paint_path(path, arrow);
                            }
                        }
                    },
                )
                .absolute()
                .inset_0()
                .size_full(),
            )
            .child(body)
            .when(closing, |el| el.child(div().absolute().inset_0().occlude()))
            .on_key_down(move |event: &KeyDownEvent, w, cx| {
                // Recheck live state so Tab cannot leave a retiring scope,
                // even when input outruns the next paint.
                if session.backdrop.retired() || session.closing() {
                    w.prevent_default();
                    cx.stop_propagation();
                    return;
                }
                let key = &event.keystroke;
                if key.key == "escape" && key.modifiers == Default::default() {
                    // Repeated Escape must not close the parent after a
                    // child returns focus, or cancel a newly reopened panel.
                    if !event.is_held {
                        keys.cancel(GlassPopoverDismissal::Escape, w, cx);
                    }
                } else if key.key == "tab"
                    && !key.modifiers.control
                    && !key.modifiers.alt
                    && !key.modifiers.platform
                {
                    if let Some(current) = w.focused(cx) {
                        let stops = snapshot(&current, w);
                        let mut inside = stops
                            .iter()
                            .filter_map(|s| s.upgrade())
                            .filter(|h| scope.contains(h, w));
                        let next = if key.modifiers.shift {
                            inside.next_back()
                        } else {
                            inside.next()
                        };
                        if let Some(next) = next {
                            focus(&next, w, cx);
                        }
                    }
                } else {
                    return;
                }
                w.prevent_default();
                cx.stop_propagation();
            })
    }
}

struct Placement {
    panel: Bounds<Pixels>,
    arrow: Option<[Point<Pixels>; 3]>,
}

fn place(
    bounds: Bounds<Pixels>,
    anchor: Bounds<Pixels>,
    extent: Size<Pixels>,
    preferred: GlassPopoverEdge,
    direction: GlassLayoutDirection,
) -> Placement {
    use GlassPopoverEdge::*;
    let margin = px(8.)
        .min(bounds.size.width * 0.25)
        .min(bounds.size.height * 0.25);
    let min = bounds.origin + point(margin, margin);
    let max = bounds.bottom_right() - point(margin, margin);
    let width = extent.width.min(max.x - min.x);
    let height = extent.height.min(max.y - min.y);
    let center = anchor.center();
    // Distance from the anchor to the content in the macOS 26 reference.
    let gap = px(13.);
    let (left, right) = direction.edges(Leading, Trailing);
    let sides = match preferred {
        Bottom => [Bottom, Top, Trailing, Leading],
        Top => [Top, Bottom, Trailing, Leading],
        side if side == left => [left, right, Bottom, Top],
        _ => [right, left, Bottom, Top],
    };
    let x = (center.x - width * 0.5).clamp(min.x, (max.x - width).max(min.x));
    let y = (center.y - height * 0.5).clamp(min.y, (max.y - height).max(min.y));
    for side in sides {
        let vertical = side == Bottom || side == Top;
        let start = if side == Bottom {
            point(x, anchor.bottom() + gap)
        } else if side == Top {
            point(x, anchor.top() - gap - height)
        } else if side == right {
            point(anchor.right() + gap, y)
        } else {
            point(anchor.left() - gap - width, y)
        };
        if start.x < min.x || start.y < min.y || start.x + width > max.x || start.y + height > max.y
        {
            continue;
        }
        let panel = Bounds::new(start, size(width, height));
        // Keep the pointer's base on the straight portion of the rim.
        let (span, target) = if vertical {
            (width, center.x - x)
        } else {
            (height, center.y - y)
        };
        // A clipped trigger may no longer overlap a legal arrow tip.
        // Omit the arrow instead of pointing at an unrelated control.
        let inset = px(40.).min(span * 0.5);
        let pos = target.clamp(inset, (span - inset).max(inset));
        let anchor_span = if vertical {
            anchor.size.width
        } else {
            anchor.size.height
        };
        let arrow = (span >= px(68.) && (pos - target).abs() <= anchor_span * 0.5).then(|| {
            let at = |across: f32, depth: Pixels| {
                let offset = pos + px(across);
                if vertical {
                    point(
                        x + offset,
                        if side == Bottom {
                            panel.top() - depth
                        } else {
                            panel.bottom() + depth
                        },
                    )
                } else {
                    point(
                        if side == right {
                            panel.left() - depth
                        } else {
                            panel.right() + depth
                        },
                        y + offset,
                    )
                }
            };
            [at(-16., px(0.)), at(0., gap), at(16., px(0.))]
        });
        return Placement { panel, arrow };
    }
    // No side fits. Preserve as much content as the window allows.
    Placement {
        panel: Bounds::new(point(x, y), size(width, height)),
        arrow: None,
    }
}

#[cfg(test)]
mod tests {
    use super::{GlassLayoutDirection::*, GlassPopoverEdge::*, *};

    fn rect(x: f32, y: f32, w: f32, h: f32) -> Bounds<Pixels> {
        Bounds::new(point(px(x), px(y)), size(px(w), px(h)))
    }

    #[test]
    fn logical_sides_and_perpendicular_fallback_use_the_host_origin() {
        let host = rect(75., 52., 760., 280.);
        let anchor = rect(411., 174., 88., 36.);
        let extent = size(px(264.), px(216.));
        // Either horizontal side fits. Neither vertical side fits.
        for (dir, side) in [
            (LeftToRight, Trailing),
            (RightToLeft, Leading),
            (LeftToRight, Top),
        ] {
            let p = place(host, anchor, extent, side, dir);
            assert_eq!(p.panel, rect(512., 84., 264., 216.));
            assert_eq!(
                p.arrow.unwrap()[1],
                point(anchor.right(), anchor.center().y)
            );
        }
        for (dir, side) in [
            (LeftToRight, Leading),
            (RightToLeft, Trailing),
            (RightToLeft, Bottom),
        ] {
            let p = place(host, anchor, extent, side, dir);
            assert_eq!(p.panel, rect(134., 84., 264., 216.));
            assert_eq!(p.arrow.unwrap()[1], point(anchor.left(), anchor.center().y));
        }
    }

    #[test]
    fn clipped_anchor_keeps_arrow_off_corners_and_tiny_hosts_omit_it() {
        let extent = size(px(264.), px(216.));
        let host = rect(0., 0., 340., 460.);
        let clipped = place(host, rect(0., 12., 2., 12.), extent, Bottom, LeftToRight);
        assert!(clipped.arrow.is_none());
        let p = place(host, rect(0., 12., 50., 12.), extent, Bottom, LeftToRight);
        let [left, tip, _] = p.arrow.unwrap();
        assert_eq!(p.panel.origin, point(px(8.), px(37.)));
        assert_eq!(left.x, p.panel.left() + px(24.));
        assert_eq!(tip.x, px(48.));
        assert_eq!(tip.y, px(24.));
        let tiny = rect(11., 13., 50., 80.);
        let p = place(tiny, rect(30., 30., 10., 10.), extent, Top, RightToLeft);
        assert_eq!(p.panel, rect(19., 21., 34., 64.));
        assert_eq!(p.arrow, None);
    }
}

//! Two ordinary GPUI children separated by a draggable, one-point rule.
use crate::GlassLayoutDirection;
use gpui::{
    Along, AnyElement, App, Axis, Bounds, Context, CursorStyle, ElementId, FocusHandle,
    KeyDownEvent, MouseButton, MouseMoveEvent, MouseUpEvent, Pixels, SharedString, Window,
    WindowAppearance, canvas, div, prelude::*, px, rgb, rgba,
};
use std::rc::Rc;

mod inspector;
pub use inspector::GlassInspector;

type Resize = Rc<dyn Fn(Pixels, &mut Window, &mut App)>;

#[derive(Clone, Copy, PartialEq)]
struct Limits {
    first: Pixels,
    second: Pixels,
    maximum: Option<Pixels>,
}

impl Limits {
    fn adjustable(self, span: Pixels) -> bool {
        self.constrain(span, span) > self.first
    }

    fn constrain(self, requested: Pixels, span: Pixels) -> Pixels {
        let upper = (span - px(1.) - self.second).max(self.first);
        requested.clamp(self.first, self.maximum.map_or(upper, |max| max.min(upper)))
    }
}

// A drag starts in one coordinate system. A host can mirror or reconfigure
// a mounted split while a pointer is still down, even without resizing it.
#[derive(Clone, Copy, PartialEq)]
struct DragLayout {
    revision: u64,
    axis: Axis,
    reverse: bool,
    limits: Limits,
}

impl DragLayout {
    fn interrupts(self, pending: Option<Self>, grab: Option<Grab>) -> bool {
        pending.is_some_and(|down| down != self) || grab.is_some_and(|grab| grab.layout != self)
    }
}

#[derive(Clone, Copy)]
struct Grab {
    layout: DragLayout,
    origin: Pixels,
    start: Pixels,
    preview: Option<Pixels>,
    touch: bool,
}

impl Grab {
    fn superseded_by(self, button: MouseButton, tap: bool) -> bool {
        !tap && !self.touch && button == MouseButton::Left
    }
}

struct State {
    focus: FocusHandle,
    pending_focus: crate::focus::PressFocus,
    pending: Option<DragLayout>,
    preferred: Option<Pixels>,
    span: Pixels,
    bounds: Bounds<Pixels>,
    // Keep the preference intact while previewing. Cancelling a drag must
    // restore even an equal split or a temporarily constrained preference.
    grab: Option<Grab>,
    keyboard: bool,
    // AT-SPI reports numeric changes even during a drag. Only committed
    // sizes should reach the live region, including changes made via SetValue.
    #[cfg(gpui_accesskit)]
    announcement: Option<Pixels>,
}

impl State {
    // A claimed grip always takes focus. A pending finger may have
    // started on an unfocused divider and still needs its first claim.
    fn interrupted(&self, w: &Window) -> bool {
        !w.is_window_active()
            || (self.grab.is_some() && !self.focus.is_focused(w))
            || (self.pending.is_some() && self.pending_focus.transferred(&self.focus, w))
    }

    fn requested(&self) -> Option<Pixels> {
        self.grab.and_then(|grab| grab.preview).or(self.preferred)
    }

    fn begin(&mut self, origin: Pixels, layout: DragLayout, touch: bool) {
        self.pending = None;
        self.grab = None;
        self.grab = Some(Grab {
            layout,
            origin,
            start: self.position(layout.limits),
            preview: None,
            touch,
        });
        self.keyboard = false;
        #[cfg(gpui_accesskit)]
        {
            self.announcement = None;
        }
    }

    fn position(&self, limits: Limits) -> Pixels {
        limits.constrain(
            self.requested().unwrap_or((self.span - px(1.)) * 0.5),
            self.span,
        )
    }
    fn end(&mut self, cx: &mut Context<Self>) {
        self.pending = None;
        self.grab = None;
        self.keyboard = true;
        #[cfg(gpui_accesskit)]
        {
            self.announcement = None;
        }
        cx.notify();
    }
}

#[derive(Clone, Copy)]
enum Change {
    Preview(Pixels),
    Release(Pixels),
    Step(f32),
    Start,
    End,
    Set(Pixels),
}

fn key(axis: Axis, key: &str) -> Option<Change> {
    Some(match (axis, key) {
        (Axis::Horizontal, "left") | (Axis::Vertical, "up") => Change::Step(-8.),
        (Axis::Horizontal, "right") | (Axis::Vertical, "down") => Change::Step(8.),
        (_, "home") => Change::Start,
        (_, "end") => Change::End,
        _ => return None,
    })
}

/// Two resizable panes that fill a bounded parent. The leading pane starts at
/// half the available space. A stable ID retains the user's size while mounted.
#[derive(IntoElement)]
pub struct GlassSplitView {
    id: ElementId,
    axis: Axis,
    first: AnyElement,
    second: AnyElement,
    limits: Limits,
    size: Option<Pixels>,
    controlled: bool,
    revision: u64,
    label: SharedString,
    resize: Option<Resize>,
    reverse: bool,
    #[cfg(gpui_accesskit)]
    pub(crate) align_column: bool,
}

impl GlassSplitView {
    /// Arrange leading and trailing panes with a vertical divider.
    pub fn horizontal(
        id: impl Into<ElementId>,
        leading: impl IntoElement,
        trailing: impl IntoElement,
    ) -> Self {
        Self {
            id: id.into(),
            axis: Axis::Horizontal,
            first: leading.into_any_element(),
            second: trailing.into_any_element(),
            limits: Limits {
                first: px(0.),
                second: px(0.),
                maximum: None,
            },
            size: None,
            controlled: false,
            revision: 0,
            label: "Resize panes".into(),
            resize: None,
            reverse: false,
            #[cfg(gpui_accesskit)]
            align_column: false,
        }
    }

    /// Arrange upper and lower panes with a horizontal divider.
    pub fn vertical(
        id: impl Into<ElementId>,
        top: impl IntoElement,
        bottom: impl IntoElement,
    ) -> Self {
        Self {
            axis: Axis::Vertical,
            ..Self::horizontal(id, top, bottom)
        }
    }

    /// Place the leading pane on the right for right-to-left layouts.
    /// Vertical splits keep their top-to-bottom order. Changing direction
    /// preserves the committed size and discards an unfinished drag.
    pub fn layout_direction(mut self, direction: GlassLayoutDirection) -> Self {
        self.reverse = self.axis == Axis::Horizontal && direction.is_rtl();
        self
    }

    /// Reserve minimum sizes along the split axis. A parent smaller than
    /// their sum plus the divider clips the overflow at its trailing edge.
    pub fn minimums(mut self, first: Pixels, second: Pixels) -> Self {
        self.limits = Limits {
            first: valid(first),
            second: valid(second),
            maximum: None,
        };
        self
    }

    /// Restore a previously saved leading width or height on first mount.
    pub fn initial_size(mut self, size: Pixels) -> Self {
        self.size = Some(valid(size));
        self.controlled = false;
        self
    }

    /// Supply the leading pane's preferred size on every render. Save the
    /// sizes you accept from `on_resize` and pass them back here. A changed
    /// preference cancels an active drag without firing a resize callback.
    /// Temporary space constraints never overwrite the supplied preference.
    /// Pass `None` for equal shares that keep adapting on future resizes.
    /// A numeric half-width, by contrast, stays fixed when space returns.
    pub fn controlled_size(mut self, size: impl Into<Option<Pixels>>) -> Self {
        self.size = size.into().map(valid);
        self.controlled = true;
        self
    }

    /// Change this value when restoring or resetting a layout to cancel a
    /// pending drag even if its committed size is unchanged. Keep it stable
    /// across ordinary renders. The divider keeps its identity and focus.
    pub fn resize_revision(mut self, revision: u64) -> Self {
        self.revision = revision;
        self
    }

    /// Give the divider a descriptive name for accessibility.
    pub fn label(mut self, label: impl Into<SharedString>) -> Self {
        self.label = label.into();
        self
    }

    /// Observe committed sizes in logical pixels, excluding the divider.
    /// Each completed drag reports at most once. Cancelled drags report nothing.
    /// Moving or resizing the split view on either axis cancels a pending drag.
    pub fn on_resize(mut self, callback: impl Fn(Pixels, &mut Window, &mut App) + 'static) -> Self {
        self.resize = Some(Rc::new(callback));
        self
    }
}

fn valid(value: Pixels) -> Pixels {
    if f32::from(value).is_finite() {
        value.max(px(0.))
    } else {
        px(0.)
    }
}

impl RenderOnce for GlassSplitView {
    fn render(self, w: &mut Window, cx: &mut App) -> impl IntoElement {
        let Self {
            id,
            axis,
            first,
            second,
            limits,
            size,
            controlled,
            revision,
            label: _label,
            resize,
            reverse,
            #[cfg(gpui_accesskit)]
            align_column,
        } = self;
        let state = w.use_keyed_state(id.clone(), cx, |w, cx| {
            let focus = cx.focus_handle().tab_stop(true);
            cx.on_blur(&focus, w, |s: &mut State, _, cx| s.end(cx))
                .detach();
            cx.observe_window_activation(w, |s: &mut State, w, cx| {
                if !w.is_window_active() {
                    s.end(cx);
                }
            })
            .detach();
            State {
                focus,
                pending_focus: Default::default(),
                pending: None,
                preferred: size,
                span: px(0.),
                bounds: Bounds::default(),
                grab: None,
                keyboard: true,
                #[cfg(gpui_accesskit)]
                announcement: None,
            }
        });
        let layout = DragLayout {
            revision,
            axis,
            reverse,
            limits,
        };
        let current = state.read(cx);
        let replaced = controlled && current.preferred != size;
        // GPUI can paint once before blur fires. Restore the panes on
        // that paint and also guard input arriving before it.
        if replaced
            || layout.interrupts(current.pending, current.grab)
            || ((current.grab.is_some() || current.pending.is_some()) && current.interrupted(w))
        {
            state.update(cx, |s, cx| {
                s.pending = None;
                if replaced {
                    s.preferred = size;
                    #[cfg(gpui_accesskit)]
                    {
                        s.announcement = None;
                    }
                }
                if s.grab.is_some() {
                    s.end(cx);
                }
            });
        }
        let s = state.read(cx);
        let focus = s.focus.clone();
        // The rule remains visible when the two minimums exhaust the
        // available span, but it can no longer accept a resize.
        // Before the first layout, keep the normal tab order. Pointer and
        // touch handlers check the measured span again when claiming input.
        let adjustable = s.bounds == Bounds::default() || limits.adjustable(s.span);
        let focused = adjustable && s.keyboard && focus.is_focused(w) && w.is_window_active();
        let preferred = s.requested();
        if !adjustable {
            crate::focus::leave_disabled(&focus, w, cx);
        }
        // Linux GPUI snaps each authored length before flex layout. Navigation
        // widths include the rule. Snap that whole footprint first so nested
        // columns do not accumulate a half-pixel loss on each side of a rule.
        // Keep the original logical value for input, callbacks and restoration.
        #[cfg(gpui_accesskit)]
        let preferred = if align_column {
            preferred.map(|width| w.pixel_snap(width + px(1.)) - w.pixel_snap(px(1.)))
        } else {
            preferred
        };
        let horizontal = axis == Axis::Horizontal;
        // A physical arrow or pointer delta moves the rule. An accessible
        // increment always grows the sized pane, including on the right.
        let direction = if reverse { -1. } else { 1. };
        let target = state.clone();
        let change = Rc::new(move |action: Change, w: &mut Window, cx: &mut App| {
            let changed = target.update(cx, |s, cx| {
                let old = s.position(limits);
                let next = match action {
                    Change::Preview(pointer) | Change::Release(pointer) => {
                        if s.interrupted(w) {
                            s.end(cx);
                            return None;
                        }
                        let grab = s.grab.as_mut()?;
                        let value = limits
                            .constrain(grab.start + (pointer - grab.origin) * direction, s.span);
                        if matches!(action, Change::Preview(_)) {
                            if value != old {
                                grab.preview = (value != grab.start).then_some(value);
                                cx.notify();
                            }
                            return None;
                        }
                        let start = grab.start;
                        s.grab = None;
                        cx.notify();
                        if value == start {
                            return None;
                        }
                        value
                    }
                    action => {
                        s.keyboard = true;
                        s.pending = None;
                        s.grab = None;
                        cx.notify();
                        let old = s.position(limits);
                        let requested = match action {
                            Change::Step(delta) => old + px(delta),
                            Change::Start => px(0.),
                            Change::End => s.span,
                            Change::Set(value) => value,
                            _ => unreachable!(),
                        };
                        let next = limits.constrain(requested, s.span);
                        if next == old {
                            return None;
                        }
                        next
                    }
                };
                s.preferred = Some(next);
                #[cfg(gpui_accesskit)]
                {
                    s.announcement = Some(next);
                }
                cx.notify();
                Some(next)
            });
            if let (Some(value), Some(handler)) = (changed, &resize) {
                handler(value, w, cx);
            }
        });
        let tracking = state.clone();
        let drag = change.clone();
        let measure = canvas(
            |_, _, _| (),
            move |bounds: Bounds<Pixels>, _, w, cx| {
                let span = bounds.size.along(axis);
                let current = tracking.read(cx);
                // A parent can move or shorten a nested divider perpendicular
                // to its drag axis without changing its range.
                if current.span != span || current.bounds != bounds {
                    // This frame already laid out the preview and built the
                    // accessibility range. Restore them even if the pointer
                    // stays still. Idle scrolling needs no follow-up frame.
                    if current.grab.is_some()
                        || limits.adjustable(span) != adjustable
                        || (cfg!(any(gpui_accesskit, target_os = "windows"))
                            && current.span != span)
                    {
                        w.request_animation_frame();
                    }
                    tracking.update(cx, |s, cx| {
                        s.bounds = bounds;
                        s.pending = None;
                        if s.span != span || s.grab.is_some() {
                            s.span = span;
                            s.end(cx);
                        }
                    });
                }
                // A fresh press can arrive before any move reports the lost
                // button. Discard the old preview before the new target runs.
                let previous = tracking.clone();
                w.on_mouse_event(move |e: &gpui::MouseDownEvent, phase, w, cx| {
                    if phase.capture()
                        && previous
                            .read(cx)
                            .grab
                            .is_some_and(|g| g.superseded_by(e.button, w.is_touch_tap()))
                    {
                        previous.update(cx, |s, cx| s.end(cx));
                    }
                });
                w.on_mouse_event(move |e: &MouseMoveEvent, phase, w, cx| {
                    if !phase.capture() || tracking.read(cx).grab.is_none_or(|g| g.touch) {
                        return;
                    }
                    if e.pressed_button == Some(MouseButton::Left) {
                        drag(Change::Preview(e.position.along(axis)), w, cx);
                    } else {
                        tracking.update(cx, |s, cx| s.end(cx));
                    }
                });
            },
        )
        .absolute()
        .size_full();

        let up = change.clone();
        let released = state.clone();
        let release = move |e: &MouseUpEvent, w: &mut Window, cx: &mut App| {
            if !w.is_touch_tap() && released.read(cx).grab.is_some_and(|g| !g.touch) {
                up(Change::Release(e.position.along(axis)), w, cx);
                cx.stop_propagation();
            }
        };
        let pressed = state.clone();
        let handle = div()
            .id("divider")
            .absolute()
            .block_mouse_except_scroll()
            .when(adjustable, |el| el.track_focus(&focus).tab_stop(true))
            .when_else(
                horizontal,
                |el| {
                    el.when_else(reverse, |e| e.right(px(-4.)), |e| e.left(px(-4.)))
                        .top_0()
                        .w(px(7.))
                        .h_full()
                        .when(adjustable, |el| el.cursor(CursorStyle::ResizeColumn))
                },
                |el| {
                    el.top(px(-4.))
                        .left_0()
                        .h(px(7.))
                        .w_full()
                        .when(adjustable, |el| el.cursor(CursorStyle::ResizeRow))
                },
            )
            .when(focused, |el| el.bg(rgba(0x007aff66)));
        #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
        let update_peer = {
            use crate::slider_access::{Peer, Scale};
            use crate::value_range::{Adjust, Input};
            let update = change.clone();
            let adjust: Adjust = Rc::new(move |input, w, cx| {
                let action = match input {
                    Input::Key("up") => Change::Step(8.),
                    Input::Key("down") => Change::Step(-8.),
                    Input::Set(n) if (n as f32).is_finite() => Change::Set(px(n as f32)),
                    _ => return,
                };
                update(action, w, cx);
            });
            let current = state.clone();
            let peer_focus = focus.clone();
            // Key each peer by its split, and report the same clipped strip
            // used by pointer input. A separate layout box can end up outside
            // the panes when the strip occupies the full height.
            let peer = w.with_id(id.clone(), |w| {
                w.use_keyed_state("glass-split-ax", cx, |w, cx| {
                    Peer::new(w, cx, peer_focus.clone(), adjust.clone())
                })
            });
            move |bounds: Bounds<Pixels>, w: &mut Window, cx: &mut App| {
                let s = current.read(cx);
                let max = limits.constrain(s.span, s.span);
                let value = f64::from(f32::from(s.position(limits)));
                let visible = bounds.intersect(&w.content_mask().bounds);
                let active = peer_focus.is_focused(w) && w.is_window_active();
                peer.update(cx, |peer, _| {
                    if let Some(peer) = peer {
                        peer.update(
                            &_label,
                            visible,
                            Scale::Splitter {
                                min: limits.first,
                                max,
                                travel: axis,
                            },
                            value,
                            max > limits.first,
                            active,
                            adjust,
                        );
                    }
                });
            }
        };
        let handle = {
            use crate::touch::{self, Capture, Drag};
            use gpui::{HitboxBehavior, size};
            let target = state.clone();
            let touch_focus = focus.clone();
            let update = change.clone();
            handle.child(
                canvas(
                    |bounds, w, _| {
                        // The extended target is transparent to mouse hit testing.
                        // Keep the seven-point mouse strip alongside a touch grip.
                        let grip = Bounds::centered_at(bounds.center(), size(px(44.), px(44.)));
                        (
                            w.insert_hitbox(bounds, HitboxBehavior::Normal),
                            w.insert_hitbox(grip, HitboxBehavior::Normal),
                        )
                    },
                    move |_bounds, (strip, grip), w, _cx| {
                        #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
                        update_peer(_bounds, w, _cx);
                        if !limits.adjustable(target.read(_cx).span) {
                            return;
                        }
                        let targets = [strip, grip];
                        let offer = target.clone();
                        touch::drag_offer(w, &targets, move |at, w, cx| {
                            offer.update(cx, |s, _| {
                                s.pending = at.filter(|_| s.grab.is_none()).map(|_| layout);
                                if s.pending.is_some() {
                                    s.pending_focus.update(s.focus.is_focused(w));
                                }
                            });
                        });
                        touch::on_drag(
                            w,
                            axis,
                            targets,
                            target,
                            |s| match s.grab {
                                None if s.pending.is_some() => Capture::Available,
                                Some(g) if g.touch => Capture::Tracking,
                                _ => Capture::Blocked,
                            },
                            move |target, drag, w, cx| match drag {
                                Drag::Start { origin, .. } => {
                                    if target.read(cx).interrupted(w) {
                                        target.update(cx, |s, _| s.pending = None);
                                        return;
                                    }
                                    crate::focus::focus(&touch_focus, w, cx);
                                    target.update(cx, |s, cx| {
                                        s.begin(origin, layout, true);
                                        cx.notify();
                                    });
                                }
                                Drag::Move(position) => update(Change::Preview(position), w, cx),
                                Drag::End(position) => update(Change::Release(position), w, cx),
                                Drag::Cancel => target.update(cx, |s, cx| s.end(cx)),
                            },
                        );
                    },
                )
                .size_full(),
            )
        };
        #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
        let handle = {
            use crate::windows_access::{NumericRange, Role};
            use gpui::windows_accesskit::Orientation;
            let s = state.read(cx);
            let range = NumericRange {
                role: Role::Splitter,
                orientation: if horizontal {
                    Orientation::Horizontal
                } else {
                    Orientation::Vertical
                },
                min: f64::from(f32::from(limits.first)),
                max: f64::from(f32::from(limits.constrain(s.span, s.span))),
                value: f64::from(f32::from(s.position(limits))),
                step: 8.,
                disabled: !adjustable,
            };
            let set = change.clone();
            handle.child(range.element(&_label, &focus, move |n, w, cx| {
                if (n as f32).is_finite() {
                    set(Change::Set(px(n as f32)), w, cx);
                }
            }))
        };
        #[cfg(gpui_accesskit)]
        let handle = {
            let inc = change.clone();
            let dec = change.clone();
            let set = change.clone();
            let s = state.read(cx);
            let position = s.position(limits);
            let committed = s.announcement == Some(position);
            handle
                .role(gpui::Role::Splitter)
                .aria_disabled(!adjustable)
                .aria_label(_label.clone())
                // Orca reads a focused separator's role without its numeric
                // value. Keep its label and range stable for AT-SPI clients.
                .when(committed, |el| {
                    el.a11y_synthetic_children(move |tree| {
                        use gpui::accesskit::{Live, Node, Role};
                        let mut status = Node::new(Role::Status);
                        status.set_live(Live::Polite);
                        let points = (f32::from(position) * 100.).round() / 100.;
                        let unit = if points == 1. { "point" } else { "points" };
                        status.set_label(format!("{_label}, {points} {unit}"));
                        tree.push_child(tree.synthetic_node_id("size"), status);
                    })
                })
                .aria_orientation(if horizontal {
                    gpui::Orientation::Vertical
                } else {
                    gpui::Orientation::Horizontal
                })
                .aria_min_numeric_value(f32::from(limits.first) as f64)
                .aria_max_numeric_value(f32::from(limits.constrain(s.span, s.span)) as f64)
                .aria_numeric_value(f32::from(position) as f64)
                .aria_numeric_value_step(8.)
                .when(adjustable, |el| {
                    el.on_a11y_action(gpui::AccessibleAction::Increment, move |_, w, cx| {
                        inc(Change::Step(8.), w, cx)
                    })
                    .on_a11y_action(gpui::AccessibleAction::Decrement, move |_, w, cx| {
                        dec(Change::Step(-8.), w, cx)
                    })
                    .on_a11y_action(
                        gpui::AccessibleAction::SetValue,
                        move |data, w, cx| {
                            if let Some(gpui::accesskit::ActionData::NumericValue(value)) = data
                                && (*value as f32).is_finite()
                            {
                                set(Change::Set(px(*value as f32)), w, cx);
                            }
                        },
                    )
                })
        };
        let keys = state.clone();
        let handle = handle
            .on_mouse_down(MouseButton::Left, move |e, w, cx| {
                if !limits.adjustable(pressed.read(cx).span) {
                    return;
                }
                if w.is_touch_tap() {
                    // The recognizer sends a tap as a mouse pair. A few
                    // points of jitter may separate the endpoints, but
                    // only a claimed drag is allowed to resize either pane.
                    crate::touch::PendingPress::protect_mouse(w, cx);
                    let s = pressed.read(cx);
                    if s.grab.is_none() && s.pending.is_some() && !s.interrupted(w) {
                        crate::focus::focus(&focus, w, cx);
                        pressed.update(cx, |s, cx| {
                            s.pending = None;
                            s.keyboard = false;
                            cx.notify();
                        });
                    }
                    return;
                }
                if pressed.read(cx).grab.is_some_and(|g| g.touch) {
                    return;
                }
                crate::focus::focus(&focus, w, cx);
                pressed.update(cx, |s, cx| {
                    s.begin(e.position.along(axis), layout, false);
                    cx.notify();
                });
                cx.stop_propagation();
            })
            .on_mouse_up(MouseButton::Left, release.clone())
            .on_mouse_up_out(MouseButton::Left, release)
            .on_key_down(move |event: &KeyDownEvent, w, cx| {
                if event.keystroke.key == "escape" {
                    if keys.read(cx).grab.is_some() {
                        keys.update(cx, |s, cx| s.end(cx));
                        w.prevent_default();
                        cx.stop_propagation();
                    } else {
                        // An unclaimed offer does not own the key.
                        keys.update(cx, |s, _| s.pending = None);
                    }
                } else if event.keystroke.modifiers == Default::default()
                    && let Some(action) = key(axis, &event.keystroke.key)
                {
                    let action = match action {
                        Change::Step(delta) => Change::Step(delta * direction),
                        other => other,
                    };
                    change(action, w, cx);
                    w.prevent_default();
                    cx.stop_propagation();
                }
            });
        let dark = matches!(
            w.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        let divider = div()
            .relative()
            .flex_none()
            .bg(rgb(if dark { 0x393939 } else { 0xe5e5e5 }))
            .when_else(
                horizontal,
                |el| el.w(px(1.)).h_full(),
                |el| el.h(px(1.)).w_full(),
            );
        let leading = div().overflow_hidden().child(first).when_else(
            horizontal,
            |el| el.min_w(limits.first).h_full(),
            |el| el.min_h(limits.first).w_full(),
        );
        let leading = leading.when_some(limits.maximum, |el, maximum| el.max_w(maximum));
        let leading = match preferred {
            None => leading.flex_1(),
            Some(size) => leading.flex_basis(size),
        };
        // Mount the hit area after both panes so a row under either half
        // of the grab strip cannot also receive the press. Center its seven
        // points on the adjacent one-point rule. Keep clipping local to the
        // panes so the strip cannot escape the split or cover a later overlay.
        let trailing = div()
            .relative()
            .flex_1()
            .child(div().size_full().overflow_hidden().child(second))
            .child(handle)
            .when_else(
                horizontal,
                |el| el.min_w(limits.second).h_full(),
                |el| el.min_h(limits.second).w_full(),
            );
        div()
            .id(id)
            .relative()
            .size_full()
            .overflow_hidden()
            .flex()
            .when_else(horizontal, |el| el.flex_row(), |el| el.flex_col())
            .when(reverse, |el| el.flex_row_reverse())
            .child(measure)
            .child(leading)
            .child(divider)
            .child(trailing)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_splitter_needs_travel_beyond_both_minimums_and_the_rule() {
        let mut limits = Limits {
            first: px(164.),
            second: px(160.),
            maximum: Some(px(280.)),
        };
        for width in [0., 324., 325.] {
            assert!(!limits.adjustable(px(width)));
        }
        assert!(limits.adjustable(px(325.5)));
        limits.maximum = Some(limits.first);
        assert!(!limits.adjustable(px(720.)));
        limits.maximum = None;
        assert!(limits.adjustable(px(720.)));
    }

    fn horizontal() -> DragLayout {
        DragLayout {
            revision: 0,
            axis: Axis::Horizontal,
            reverse: false,
            limits: Limits {
                first: px(50.),
                second: px(50.),
                maximum: None,
            },
        }
    }

    #[test]
    fn a_new_left_press_retires_the_mouse_preview_before_the_next_release() {
        let mut grab = Grab {
            layout: horizontal(),
            origin: px(180.),
            start: px(180.),
            preview: Some(px(210.)),
            touch: false,
        };
        for preview in [None, Some(px(210.))] {
            grab.preview = preview;
            assert!(grab.superseded_by(MouseButton::Left, false));
            assert!(!grab.superseded_by(MouseButton::Left, true));
            assert!(!grab.superseded_by(MouseButton::Right, false));
            assert!(
                !Grab {
                    touch: true,
                    ..grab
                }
                .superseded_by(MouseButton::Left, false)
            );
        }
    }

    #[test]
    fn layout_changes_cancel_a_touch_on_either_side_of_the_first_motion() {
        let down = horizontal();
        let grab = Grab {
            layout: down,
            origin: px(202.),
            start: px(168.),
            preview: Some(px(188.)),
            touch: true,
        };
        for (pending, active) in [(Some(down), None), (None, Some(grab))] {
            assert!(!down.interrupts(pending, active));
            for changed in [
                DragLayout {
                    revision: 1,
                    ..down
                },
                DragLayout {
                    axis: Axis::Vertical,
                    ..down
                },
                DragLayout {
                    reverse: true,
                    ..down
                },
                DragLayout {
                    limits: Limits {
                        first: px(60.),
                        ..down.limits
                    },
                    ..down
                },
            ] {
                assert!(changed.interrupts(pending, active));
                assert!(!changed.interrupts(None, None));
            }
        }
    }

    #[test]
    fn divider_consumes_one_point_and_respects_asymmetric_limits() {
        let limits = Limits {
            first: px(88.),
            second: px(112.),
            maximum: None,
        };
        assert_eq!(limits.constrain(px(-30.), px(400.)), px(88.));
        assert_eq!(limits.constrain(px(399.), px(400.)), px(287.));
        assert_eq!(limits.constrain(px(199.5), px(400.)), px(199.5));
        assert_eq!(limits.constrain(px(160.), px(201.)), px(88.));
        assert_eq!(limits.constrain(px(40.), px(150.)), px(88.));
    }

    #[test]
    fn only_the_split_axis_accepts_arrow_keys() {
        assert!(key(Axis::Horizontal, "down").is_none());
        assert!(key(Axis::Vertical, "left").is_none());
        assert!(matches!(key(Axis::Vertical, "up"), Some(Change::Step(-8.))));
        assert!(matches!(
            key(Axis::Horizontal, "right"),
            Some(Change::Step(8.))
        ));
        assert!(matches!(key(Axis::Horizontal, "home"), Some(Change::Start)));
        assert!(matches!(key(Axis::Vertical, "end"), Some(Change::End)));
    }

    #[test]
    fn invalid_preferences_cannot_reach_layout() {
        for n in [f32::NAN, f32::INFINITY, f32::NEG_INFINITY, -1.] {
            assert_eq!(valid(px(n)), px(0.));
        }
    }
}

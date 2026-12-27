//! Logical-edge actions for a single, bounded row.
use crate::{
    GlassButton, GlassGeometryReader, GlassLayoutDirection, GlassSurface,
    focus::focus,
    touch::{self, Capture, Drag as Motion},
};
use gpui::{
    AnyElement, App, Axis, Bounds, Context, ElementId, Entity, FocusHandle, HitboxBehavior,
    KeyDownEvent, MouseButton, Pixels, Point, Rgba, SharedString, Window, canvas, div, point,
    prelude::*, px, rgb, rgba,
};
use std::rc::Rc;

type Command = Rc<dyn Fn(&mut Window, &mut App)>;

/// The first action added to an edge appears at the outside of the row.
/// Full swipe is opt-in and can only invoke that first action.
pub struct GlassSwipeAction {
    label: SharedString,
    tint: Rgba,
    full: bool,
    run: Command,
}

impl GlassSwipeAction {
    pub fn new(
        label: impl Into<SharedString>,
        run: impl Fn(&mut Window, &mut App) + 'static,
    ) -> Self {
        Self {
            label: label.into(),
            tint: rgb(0x165ca7),
            full: false,
            run: Rc::new(run),
        }
    }

    /// Choose a color with sufficient contrast against white action labels.
    pub fn tint(mut self, color: Rgba) -> Self {
        self.tint = color;
        self
    }

    pub fn allows_full_swipe(mut self, enabled: bool) -> Self {
        self.full = enabled;
        self
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Side {
    Left,
    Right,
}

impl Side {
    fn for_offset(offset: f32) -> Self {
        if offset > 0. { Self::Left } else { Self::Right }
    }
    fn sign(self) -> f32 {
        match self {
            Self::Left => 1.,
            Self::Right => -1.,
        }
    }
}

#[derive(Clone, Copy, PartialEq)]
struct Edges {
    width: f32,
    action_width: f32,
    counts: [usize; 2],
    full: [bool; 2],
}

impl Edges {
    fn span(self, side: Side) -> f32 {
        (self.counts[side as usize] as f32 * self.action_width).min(self.width * 0.8)
    }
    fn rest(self, side: Option<Side>) -> f32 {
        side.map_or(0., |s| s.sign() * self.span(s))
    }
}

#[derive(Clone, Copy)]
struct Drag {
    direct: bool,
    down: Point<Pixels>,
    axis: Option<bool>,
    dx: f32,
}

#[derive(Clone, Copy, Default)]
struct Swipe {
    open: Option<Side>,
    drag: Option<Drag>,
}

#[derive(Debug, PartialEq)]
enum Outcome {
    Activate,
    Perform(Side),
}

impl Swipe {
    fn start(&mut self, down: Point<Pixels>) {
        self.drag = Some(Drag {
            direct: false,
            down,
            axis: None,
            dx: 0.,
        });
    }

    // GPUI has already awarded the horizontal axis. A return to the
    // original point can close the tray but must never become a row tap.
    fn start_direct(&mut self, origin: Pixels, at: Pixels) {
        self.drag = Some(Drag {
            direct: true,
            down: point(origin, px(0.)),
            axis: Some(true),
            dx: f32::from(at - origin),
        });
    }

    fn direct(self) -> bool {
        self.drag.is_some_and(|drag| drag.direct)
    }

    fn update(&mut self, pos: Point<Pixels>) {
        let Some(drag) = &mut self.drag else { return };
        let dx = f32::from(pos.x - drag.down.x);
        let dy = f32::from(pos.y - drag.down.y);
        if drag.axis.is_none() && dx.abs().max(dy.abs()) >= 6. {
            drag.axis = Some(dx.abs() > dy.abs());
        }
        if drag.axis == Some(true) {
            drag.dx = dx;
        }
    }

    fn offset(self, edges: Edges) -> (f32, bool) {
        let mut x = edges.rest(self.open) + self.drag.map_or(0., |d| d.dx);
        // Closing an open row cannot accidentally activate the opposite edge.
        if let Some(side) = self.open
            && x * side.sign() < 0.
        {
            x = 0.;
        }
        let side = Side::for_offset(x);
        let span = edges.span(side);
        if span == 0. {
            return (0., false);
        }
        let full = edges.full[side as usize] && self.open.is_none();
        let limit = if full { edges.width } else { span };
        (
            x.clamp(-limit, limit),
            full && x.abs() >= (0.65 * edges.width).max(span),
        )
    }

    fn release(&mut self, pos: Point<Pixels>, edges: Edges) -> Option<Outcome> {
        self.update(pos);
        let (offset, armed) = self.offset(edges);
        let drag = self.drag.take()?;
        match drag.axis {
            None => self.open.take().is_none().then_some(Outcome::Activate),
            Some(false) => None,
            Some(true) => {
                let side = Side::for_offset(offset);
                if armed {
                    self.open = None;
                    return Some(Outcome::Perform(side));
                }
                self.open =
                    (offset != 0. && offset.abs() >= edges.span(side) * 0.4).then_some(side);
                None
            }
        }
    }
}

#[derive(Clone, PartialEq)]
struct Grip {
    frame: Bounds<Pixels>,
    edges: Edges,
    primary: [Option<SharedString>; 2],
}

struct Row {
    focus: FocusHandle,
    grip: Option<Grip>,
    swipe: Swipe,
    direction: GlassLayoutDirection,
}

impl Row {
    fn close(&mut self, cx: &mut Context<Self>) {
        self.grip = None;
        if self.swipe.drag.is_some() || self.swipe.open.is_some() {
            self.swipe = Swipe::default();
            cx.notify();
        }
    }
}

// Listen on the fixed row even when a full swipe carries the entire face
// out of the clip. Only the translated face may begin a new contact.
fn direct_input(
    row: Entity<Row>,
    grip: Grip,
    offset: f32,
    actions: [Option<Command>; 2],
) -> impl IntoElement {
    canvas(
        move |bounds, w, _| {
            let mut face = bounds;
            face.origin.x += px(offset);
            w.insert_hitbox(face.intersect(&bounds), HitboxBehavior::Normal)
        },
        move |_, hit, w, cx| {
            if row.read(cx).grip.as_ref().is_some_and(|down| down != &grip) {
                row.update(cx, |s, cx| {
                    s.grip = None;
                    if s.swipe.direct() {
                        s.swipe.drag = None;
                        cx.notify();
                    }
                });
            }
            let edges = grip.edges;
            let targets = [hit];
            touch::watch_drag(
                w,
                &targets,
                &row,
                |s| &mut s.grip,
                move |_, _, _| grip.clone(),
            );
            touch::on_drag(
                w,
                Axis::Horizontal,
                targets,
                row,
                move |s| {
                    if s.swipe.direct() {
                        Capture::Tracking
                    } else if s.grip.is_some() && s.swipe.drag.is_none() && edges.counts != [0, 0] {
                        Capture::Available
                    } else {
                        Capture::Blocked
                    }
                },
                move |row, motion, w, cx| {
                    if matches!(motion, Motion::Start { .. }) {
                        focus(&row.read(cx).focus.clone(), w, cx);
                    }
                    let outcome = row.update(cx, |s, cx| {
                        cx.notify();
                        match motion {
                            Motion::Start { origin, at } => s.swipe.start_direct(origin, at),
                            Motion::Move(at) => s.swipe.update(point(at, px(0.))),
                            Motion::End(at) => {
                                s.grip = None;
                                return s.swipe.release(point(at, px(0.)), edges);
                            }
                            Motion::Cancel => {
                                s.grip = None;
                                s.swipe.drag = None;
                            }
                        }
                        None
                    });
                    if let Some(Outcome::Perform(side)) = outcome
                        && let Some(run) = &actions[side as usize]
                    {
                        run(w, cx);
                    }
                },
            );
        },
    )
    .absolute()
    .inset_0()
    .size_full()
}

/// A glass-backed row. Size the parent, use a stable id per model item and put
/// noninteractive content in the row. Use on_activate for a click or Return.
/// Direct horizontal drags reveal actions. Vertical pans stay with the scroll host.
/// Left and Right expose physical edges. Tab visits the exposed buttons.
/// Escape cancels a pending drag or closes the actions without invoking one.
#[derive(IntoElement)]
pub struct GlassSwipeActions {
    id: ElementId,
    label: SharedString,
    content: AnyElement,
    leading: Vec<GlassSwipeAction>,
    trailing: Vec<GlassSwipeAction>,
    direction: GlassLayoutDirection,
    action_width: Pixels,
    strength: f32,
    opaque: bool,
    radius: Pixels,
    focus: Option<FocusHandle>,
    activate: Option<Command>,
}

impl GlassSwipeActions {
    pub fn new(
        id: impl Into<ElementId>,
        label: impl Into<SharedString>,
        content: impl IntoElement,
    ) -> Self {
        Self {
            id: id.into(),
            label: label.into(),
            content: content.into_any_element(),
            leading: Vec::new(),
            trailing: Vec::new(),
            direction: Default::default(),
            action_width: px(88.),
            strength: 0.5,
            opaque: false,
            radius: px(14.),
            focus: None,
            activate: None,
        }
    }
    pub fn leading(mut self, action: GlassSwipeAction) -> Self {
        self.leading.push(action);
        self
    }
    pub fn trailing(mut self, action: GlassSwipeAction) -> Self {
        self.trailing.push(action);
        self
    }
    pub fn layout_direction(mut self, direction: GlassLayoutDirection) -> Self {
        self.direction = direction;
        self
    }
    pub fn action_width(mut self, width: Pixels) -> Self {
        if f32::from(width).is_finite() {
            self.action_width = width.max(px(1.));
        }
        self
    }
    pub fn strength(mut self, value: f32) -> Self {
        self.strength = value;
        self
    }
    pub fn opaque(mut self, value: bool) -> Self {
        self.opaque = value;
        self
    }
    pub fn corner_radius(mut self, radius: Pixels) -> Self {
        if f32::from(radius).is_finite() {
            self.radius = radius.max(px(0.));
        }
        self
    }
    pub fn track_focus(mut self, handle: &FocusHandle) -> Self {
        self.focus = Some(handle.clone());
        self
    }
    pub fn on_activate(mut self, run: impl Fn(&mut Window, &mut App) + 'static) -> Self {
        self.activate = Some(Rc::new(run));
        self
    }
}

impl RenderOnce for GlassSwipeActions {
    fn render(self, w: &mut Window, cx: &mut App) -> impl IntoElement {
        let direction = self.direction;
        let row = w.use_keyed_state(self.id.clone(), cx, |w, cx| {
            let focus = self
                .focus
                .unwrap_or_else(|| cx.focus_handle())
                .tab_stop(true);
            cx.on_focus_out(&focus, w, |s: &mut Row, _, _, cx| s.close(cx))
                .detach();
            cx.observe_window_activation(w, |s: &mut Row, w, cx| {
                if !w.is_window_active() {
                    s.close(cx);
                }
            })
            .detach();
            Row {
                focus,
                grip: None,
                swipe: Swipe::default(),
                direction,
            }
        });
        let (left, right) = direction.edges(self.leading, self.trailing);
        let actions = [left, right];
        let counts = [actions[0].len(), actions[1].len()];
        let primary = actions
            .each_ref()
            .map(|items| items.first().map(|a| a.run.clone()));
        let labels = actions
            .each_ref()
            .map(|items| items.first().map(|a| a.label.clone()));
        let full = actions
            .each_ref()
            .map(|items| items.first().is_some_and(|a| a.full));
        let state = row.read(cx);
        let handle = state.focus.clone();
        let focused = handle.is_focused(w) && w.is_window_active();
        if state.direction != direction || state.swipe.open.is_some_and(|s| counts[s as usize] == 0)
        {
            row.update(cx, |s, cx| {
                s.direction = direction;
                s.close(cx);
            });
        }
        let swipe = row.read(cx).swipe;
        let (plate, ink) = GlassSurface::at_strength(self.strength, self.radius)
            .opaque(self.opaque)
            .with_adaptive_foreground(w);
        let mut root = div()
            .id(self.id)
            .relative()
            .size_full()
            .track_focus(&handle)
            .overflow_hidden()
            .rounded(self.radius);
        #[cfg(gpui_accesskit)]
        {
            root = root.role(gpui::Role::Group).aria_label(self.label.clone());
        }
        let _ = self.label;
        let keys = row.clone();
        let activate = self.activate.clone();
        let first = primary.clone();
        let outside = row.clone();
        root = root
            .on_mouse_down_out(move |_, _, cx| outside.update(cx, |s, cx| s.close(cx)))
            .on_key_down(move |event: &KeyDownEvent, w, cx| {
                if event.keystroke.modifiers != Default::default() {
                    return;
                }
                let key = event.keystroke.key.as_str();
                if keys.read(cx).grip.is_some() && !keys.read(cx).swipe.direct() {
                    keys.update(cx, |s, _| s.grip = None);
                }
                let current = keys.read(cx);
                let open = current.swipe.open;
                if key == "escape" && (open.is_some() || current.swipe.drag.is_some()) {
                    focus(&current.focus.clone(), w, cx);
                    keys.update(cx, |s, cx| s.close(cx));
                } else if current.focus.is_focused(w) {
                    match key {
                        "left" | "right" => {
                            let side = if key == "left" {
                                Side::Left
                            } else {
                                Side::Right
                            };
                            if open.is_none() && counts[side as usize] == 0 {
                                return;
                            }
                            if !event.is_held {
                                keys.update(cx, |s, cx| {
                                    s.grip = None;
                                    s.swipe.drag = None;
                                    s.swipe.open = open.is_none().then_some(side);
                                    cx.notify();
                                });
                            }
                        }
                        "enter" | "space" if current.swipe.drag.is_none() => {
                            let run = if let Some(side) = open {
                                first[side as usize].clone()
                            } else {
                                activate.clone()
                            };
                            let Some(run) = run else { return };
                            if !event.is_held {
                                keys.update(cx, |s, cx| s.close(cx));
                                run(w, cx);
                            }
                        }
                        _ => return,
                    }
                } else {
                    return;
                }
                cx.stop_propagation();
                w.prevent_default();
            });
        root.child(GlassGeometryReader::new(move |g| {
            let size = g.frame.size;
            let edges = Edges {
                width: f32::from(size.width),
                action_width: f32::from(self.action_width),
                counts,
                full,
            };
            let (offset, armed) = swipe.offset(edges);
            let mut layer = div().relative().size_full();
            if offset != 0. {
                let side = Side::for_offset(offset);
                let slot = side as usize;
                let span = edges.span(side);
                let mut tray = div()
                    .absolute()
                    .h_full()
                    .overflow_hidden()
                    .w(px(offset.abs()))
                    .left(px(if side == Side::Left {
                        0.
                    } else {
                        edges.width - offset.abs()
                    }))
                    .when(side == Side::Left, |d| d.rounded_l(self.radius))
                    .when(side == Side::Right, |d| d.rounded_r(self.radius))
                    .bg(actions[slot][0].tint);
                let width = if armed {
                    offset.abs()
                } else {
                    span / counts[slot] as f32
                };
                for (i, action) in actions
                    .into_iter()
                    .nth(slot)
                    .unwrap()
                    .into_iter()
                    .enumerate()
                {
                    if armed && i > 0 {
                        break;
                    }
                    let target = row.clone();
                    let stop = handle.clone();
                    let x = if side == Side::Left {
                        i as f32 * width
                    } else {
                        offset.abs() - (i + 1) as f32 * width
                    };
                    let mut cell = div()
                        .absolute()
                        .left(px(x))
                        .w(px(width))
                        .h_full()
                        .flex()
                        .items_center()
                        .justify_center()
                        .when(i == 0 && side == Side::Left, |d| d.rounded_l(self.radius))
                        .when(i == 0 && side == Side::Right, |d| d.rounded_r(self.radius))
                        .bg(action.tint)
                        .text_color(rgb(0xffffff))
                        .text_size(px(13.));
                    if swipe.drag.is_some() {
                        cell = cell.child(action.label);
                    } else {
                        cell = cell.child(
                            // Replacing a command in an exposed tray must retire its press.
                            GlassButton::new(
                                (action.label.clone(), i * 2 + slot),
                                action.label.clone(),
                                move |w, cx| {
                                    if target.read(cx).swipe.open != Some(side) {
                                        return;
                                    }
                                    focus(&stop, w, cx);
                                    target.update(cx, |s, cx| s.close(cx));
                                    (action.run)(w, cx);
                                },
                            )
                            .content(div().text_color(rgb(0xffffff)).child(action.label))
                            .on_shared_surface(gpui::size(px(width), size.height)),
                        );
                    }
                    tray = tray.child(cell);
                }
                layer = layer.child(tray);
            }
            let direct = direct_input(
                row.clone(),
                Grip {
                    frame: g.frame,
                    edges,
                    primary: labels,
                },
                offset,
                primary.clone(),
            );
            let down = row.clone();
            let track = row.clone();
            let up = row.clone();
            let body = div()
                .absolute()
                .left(px(offset))
                .w(size.width)
                .h_full()
                .text_color(ink)
                .child(plate)
                .child(self.content)
                .on_mouse_down(MouseButton::Left, move |e, w, cx| {
                    let armed = down.update(cx, |s, _| s.grip.take().is_some());
                    if !w.is_touch_tap() || armed {
                        focus(&handle, w, cx);
                        down.update(cx, |s, _| s.swipe.start(e.position));
                    }
                    w.prevent_default();
                    cx.stop_propagation();
                });
            layer
                .child(body)
                .child(direct)
                .when(focused, |el| {
                    el.child(
                        div()
                            .absolute()
                            .inset_0()
                            .border_2()
                            .border_color(rgba(0x007affcc))
                            .rounded(self.radius),
                    )
                })
                .on_mouse_move(move |e, _, cx| {
                    if track.read(cx).swipe.drag.is_some_and(|d| !d.direct) {
                        track.update(cx, |s, cx| {
                            if e.pressed_button == Some(MouseButton::Left) {
                                s.swipe.update(e.position);
                            } else {
                                s.swipe.drag = None;
                            }
                            cx.notify();
                        });
                    }
                })
                .on_mouse_up(MouseButton::Left, move |e, w, cx| {
                    if up.read(cx).swipe.drag.is_none_or(|d| d.direct) {
                        return;
                    }
                    let outcome = up.update(cx, |s, cx| {
                        cx.notify();
                        s.swipe.release(e.position, edges)
                    });
                    cx.stop_propagation();
                    if let Some(run) = match outcome {
                        Some(Outcome::Perform(side)) => primary[side as usize].as_ref(),
                        Some(Outcome::Activate) => self.activate.as_ref(),
                        None => None,
                    } {
                        run(w, cx);
                    }
                })
                .on_mouse_up_out(MouseButton::Left, move |_, _, cx| {
                    if row.read(cx).swipe.drag.is_some_and(|d| !d.direct) {
                        row.update(cx, |s, cx| {
                            s.swipe.drag = None;
                            cx.notify();
                        });
                    }
                })
        }))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use gpui::point;

    fn at(x: f32) -> Point<Pixels> {
        point(px(x), px(20.))
    }
    const EDGES: Edges = Edges {
        width: 400.,
        action_width: 80.,
        counts: [1, 2],
        full: [true, false],
    };

    #[test]
    fn direct_swipe_uses_the_final_position_once_and_cannot_turn_back_into_a_tap() {
        let mut row = Swipe::default();
        row.start_direct(px(50.), px(70.));
        assert!(row.direct());
        assert_eq!(
            row.release(at(310.), EDGES),
            Some(Outcome::Perform(Side::Left))
        );
        assert!(!row.direct());
        assert_eq!(row.release(at(330.), EDGES), None);
        row.start_direct(px(50.), px(350.));
        assert_eq!(row.release(at(50.), EDGES), None);
        assert_eq!(row.open, None);
    }

    #[test]
    fn direct_swipe_respects_manual_actions_and_does_not_arm_the_opposite_edge() {
        let mut row = Swipe::default();
        row.start_direct(px(350.), px(100.));
        assert_eq!(row.release(at(30.), EDGES), None);
        assert_eq!(row.open, Some(Side::Right));
        row.start_direct(px(30.), px(150.));
        assert_eq!(row.release(at(350.), EDGES), None);
        assert_eq!(row.open, None);
    }

    #[test]
    fn swipe_commits_once_at_release_and_can_retreat_before_then() {
        let mut row = Swipe::default();
        row.start(at(50.));
        row.update(at(370.));
        assert_eq!(row.offset(EDGES), (320., true));
        assert_eq!(row.release(at(60.), EDGES), None);
        assert_eq!(row.open, None);
        row.start(at(50.));
        assert_eq!(
            row.release(at(310.), EDGES),
            Some(Outcome::Perform(Side::Left))
        );
        assert_eq!(row.release(at(310.), EDGES), None);
        assert_eq!(row.offset(EDGES), (0., false));
    }

    #[test]
    fn revealing_and_closing_cannot_invoke_the_other_edge() {
        let mut row = Swipe::default();
        row.start(at(390.));
        assert_eq!(row.release(at(10.), EDGES), None);
        assert_eq!(row.open, Some(Side::Right));
        assert_eq!(row.offset(EDGES), (-160., false));
        row.start(at(10.));
        assert_eq!(row.release(at(390.), EDGES), None);
        assert_eq!(row.open, None);
        row.start(at(70.));
        row.release(at(112.), EDGES);
        assert_eq!(row.open, Some(Side::Left));
        row.start(at(180.));
        assert_eq!(row.release(at(180.), EDGES), None);
        assert_eq!(row.release(at(180.), EDGES), None);
        row.start(at(180.));
        assert_eq!(row.release(at(182.), EDGES), Some(Outcome::Activate));
    }

    #[test]
    fn no_action_for_a_vertical_drag_or_an_unconfigured_edge() {
        let mut row = Swipe::default();
        row.start(at(30.));
        row.update(point(px(31.), px(31.)));
        assert_eq!(row.release(at(390.), EDGES), None);
        assert_eq!(row.open, None);
        row.start(at(30.));
        assert_eq!(
            row.release(
                at(390.),
                Edges {
                    counts: [0, 1],
                    ..EDGES
                }
            ),
            None
        );
        assert_eq!(row.open, None);
    }
}

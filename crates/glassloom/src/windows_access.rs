//! Bind a painted Glassloom control and its real actions to the window's UIA tree.
pub(crate) use gpui::windows_accesskit::{Action, ActionData, ActionRequest, Node, NodeId, Role};
use gpui::{App, ElementId, FocusHandle, Window, WindowsAccessNode, canvas, prelude::*};
use std::{
    rc::Rc,
    sync::atomic::{AtomicU64, Ordering},
};

pub(crate) fn fresh_id() -> NodeId {
    static NEXT: AtomicU64 = AtomicU64::new(1);
    NodeId(NEXT.fetch_add(1, Ordering::Relaxed))
}

pub(crate) fn node_id(key: impl Into<ElementId>, w: &mut Window, cx: &mut App) -> NodeId {
    *w.use_keyed_state(key, cx, |_, _| fresh_id()).read(cx)
}

pub(crate) fn control(
    id: Option<NodeId>,
    parent: Option<NodeId>,
    node: Node,
    focus: Option<FocusHandle>,
    action: impl Fn(ActionRequest, &mut Window, &mut App) + 'static,
) -> impl IntoElement {
    control_with_node(id, parent, move |_| node, focus, action)
}

/// Build text nodes after layout so parent selection and child bounds
/// refer to the same wrapped lines, even on the first frame or a resize.
pub(crate) fn control_with_node(
    id: Option<NodeId>,
    parent: Option<NodeId>,
    build: impl FnOnce(&mut Window) -> Node + 'static,
    focus: Option<FocusHandle>,
    action: impl Fn(ActionRequest, &mut Window, &mut App) + 'static,
) -> impl IntoElement {
    canvas(
        |_, _, _| (),
        move |bounds, _, w, cx| {
            let bounds = bounds.intersect(&w.content_mask().bounds);
            if bounds.is_empty() {
                return;
            }
            let scale = f64::from(w.scale_factor());
            let coord = |v: gpui::Pixels| f64::from(f32::from(v)) * scale;
            let mut node = build(w);
            node.set_bounds(gpui::windows_accesskit::Rect {
                x0: coord(bounds.left()),
                y0: coord(bounds.top()),
                x1: coord(bounds.right()),
                y1: coord(bounds.bottom()),
            });
            let id = id.unwrap_or_else(|| node_id("windows-uia", w, cx));
            let window = w.to_async(cx);
            w.paint_windows_accessibility(WindowsAccessNode {
                id,
                parent,
                node: Rc::new(node),
                focus,
                action: Rc::new(move |request| {
                    let _ = window.clone().update(|w, cx| action(request, w, cx));
                }),
            });
        },
    )
    .absolute()
    .inset_0()
    .size_full()
}

/// Use the control's own committed state and action for both toggle styles.
/// The overlay follows the visible control, including its clipping mask.
pub(crate) fn toggle_control(
    role: Role,
    label: gpui::SharedString,
    value: gpui::windows_accesskit::Toggled,
    disabled: bool,
    focus: FocusHandle,
    activate: impl Fn(&mut Window, &mut App) + 'static,
) -> impl IntoElement {
    let mut node = Node::new(role);
    node.set_label(label.to_string());
    node.set_toggled(value);
    if disabled {
        node.set_disabled();
    } else {
        node.add_action(Action::Focus);
        node.add_action(Action::Click);
    }
    control(
        None,
        None,
        node,
        Some(focus.clone()),
        move |request, w, cx| match request.action {
            Action::Focus if !disabled => crate::focus::focus(&focus, w, cx),
            Action::Click if !disabled => activate(w, cx),
            _ => {}
        },
    )
}

/// Expose a single adjustable value. The owning control keeps its own
/// snapping, clamping, edit callbacks and paint state.
pub(crate) struct NumericRange {
    pub role: Role,
    pub orientation: gpui::windows_accesskit::Orientation,
    pub min: f64,
    pub max: f64,
    pub value: f64,
    pub step: f64,
    pub disabled: bool,
}

impl NumericRange {
    pub fn element<F: Fn(f64, &mut Window, &mut App) + 'static>(
        self,
        label: &str,
        focus: &FocusHandle,
        set: F,
    ) -> impl IntoElement + use<F> {
        // AccessKit 0.21 maps Splitter to a read-only UIA Separator even
        // when SetValue is present. Expose its movable axis as a writable
        // range while retaining the divider's name and spoken role.
        let mut node = if self.role == Role::Splitter {
            let mut node = Node::new(Role::Slider);
            node.set_role_description("splitter");
            node
        } else {
            Node::new(self.role)
        };
        node.set_label(label.to_string());
        node.set_orientation(self.orientation);
        node.set_min_numeric_value(self.min);
        node.set_max_numeric_value(self.max);
        node.set_numeric_value(self.value);
        node.set_numeric_value_step(self.step);
        node.set_numeric_value_jump((10. * self.step).min(self.max - self.min));
        if self.disabled {
            node.set_disabled();
            node.set_read_only();
        } else {
            node.add_action(Action::Focus);
            node.add_action(Action::SetValue);
        }
        let handle = focus.clone();
        control(
            None,
            None,
            node,
            Some(handle.clone()),
            move |request, w, cx| {
                if self.disabled {
                    return;
                }
                match (request.action, request.data) {
                    (Action::Focus, _) => crate::focus::focus(&handle, w, cx),
                    (Action::SetValue, Some(ActionData::NumericValue(n))) if n.is_finite() => {
                        set(n, w, cx)
                    }
                    _ => {}
                }
            },
        )
    }
}

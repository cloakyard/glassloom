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
    canvas(
        |_, _, _| (),
        move |bounds, _, w, cx| {
            let bounds = bounds.intersect(&w.content_mask().bounds);
            if bounds.is_empty() {
                return;
            }
            let scale = f64::from(w.scale_factor());
            let coord = |v: gpui::Pixels| f64::from(f32::from(v)) * scale;
            let mut node = node;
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

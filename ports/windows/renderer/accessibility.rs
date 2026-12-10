//! Publish the current GPUI paint tree to Windows UI Automation.
use crate::{FocusHandle, FocusId, ForegroundExecutor};
use accesskit::{
    ActionHandler, ActionRequest, ActivationHandler, Node, NodeId, Role, Tree, TreeUpdate,
};
use accesskit_windows::{HWND, SubclassingAdapter};
use futures::{StreamExt, channel::mpsc};
use std::{cell::RefCell, collections::BTreeMap, rc::Rc};

const ROOT: NodeId = NodeId(0);

/// A single painted control. IDs are stable for its lifetime and unique within its window.
#[derive(Clone)]
pub struct WindowsAccessNode {
    /// The stable ID of this control. Zero is reserved for the window.
    pub id: NodeId,
    /// The containing control, or the window root when absent.
    pub parent: Option<NodeId>,
    /// Accessible properties and bounds in physical client coordinates.
    pub node: Rc<Node>,
    /// The GPUI handle whose keyboard focus this control represents.
    pub focus: Option<FocusHandle>,
    /// Runs on the foreground executor for currently exposed actions.
    pub action: Rc<dyn Fn(ActionRequest)>,
}

#[derive(Default)]
struct State {
    title: String,
    items: Vec<WindowsAccessNode>,
    focus: Option<FocusId>,
}

impl State {
    fn snapshot(&self) -> TreeUpdate {
        let modal = self
            .items
            .iter()
            .rev()
            .find(|e| e.node.is_modal())
            .map(|e| e.id);
        let mut children = BTreeMap::<NodeId, Vec<&WindowsAccessNode>>::new();
        for item in &self.items {
            children
                .entry(item.parent.unwrap_or(ROOT))
                .or_default()
                .push(item);
        }
        let mut root = Node::new(Role::Window);
        root.set_label(self.title.clone());
        let top = children
            .get(&ROOT)
            .into_iter()
            .flatten()
            .copied()
            .filter(|e| modal.is_none_or(|id| e.id == id))
            .collect::<Vec<_>>();
        root.set_children(top.iter().map(|e| e.id).collect::<Vec<_>>());
        let mut nodes = vec![(ROOT, root)];
        let mut focus = ROOT;
        let mut stack = top;
        while let Some(item) = stack.pop() {
            let mut node = (*item.node).clone();
            if let Some(kids) = children.get(&item.id) {
                node.set_children(kids.iter().map(|e| e.id).collect::<Vec<_>>());
                stack.extend(kids);
            }
            if item
                .focus
                .as_ref()
                .is_some_and(|f| Some(f.id) == self.focus)
            {
                focus = item.id;
            }
            nodes.push((item.id, node));
        }
        TreeUpdate {
            nodes,
            tree: Some(Tree::new(ROOT)),
            focus,
        }
    }
}

struct Initial(Rc<RefCell<State>>);
impl ActivationHandler for Initial {
    fn request_initial_tree(&mut self) -> Option<TreeUpdate> {
        Some(self.0.borrow().snapshot())
    }
}

struct Actions(mpsc::UnboundedSender<ActionRequest>);
impl ActionHandler for Actions {
    fn do_action(&mut self, request: ActionRequest) {
        let _ = self.0.unbounded_send(request);
    }
}

pub(crate) struct WindowAccessibility {
    state: Rc<RefCell<State>>,
    adapter: RefCell<SubclassingAdapter>,
    previous: RefCell<Option<TreeUpdate>>,
}

impl WindowAccessibility {
    pub(crate) fn new(hwnd: HWND, executor: &ForegroundExecutor, title: String) -> Self {
        let state = Rc::new(RefCell::new(State {
            title,
            ..State::default()
        }));
        let (send, mut receive) = mpsc::unbounded();
        let adapter = SubclassingAdapter::new(hwnd, Initial(state.clone()), Actions(send));
        let weak = Rc::downgrade(&state);
        executor
            .spawn(async move {
                while let Some(request) = receive.next().await {
                    let Some(state) = weak.upgrade() else { break };
                    // A queued action may refer to a filtered row or a covered window control.
                    let callback = {
                        let current = state.borrow();
                        let visible = current.snapshot().nodes.into_iter().any(|(id, node)| {
                            id == request.target && node.supports_action(request.action)
                        });
                        current
                            .items
                            .iter()
                            .find(|item| visible && item.id == request.target)
                            .map(|item| item.action.clone())
                    };
                    if let Some(callback) = callback {
                        callback(request);
                    }
                }
            })
            .detach();
        Self {
            state,
            adapter: RefCell::new(adapter),
            previous: Default::default(),
        }
    }

    pub(crate) fn set_title(&self, title: &str) {
        self.state.borrow_mut().title = title.to_owned();
        self.update();
    }

    pub(crate) fn publish(&self, nodes: &[WindowsAccessNode], focus: Option<FocusId>) {
        {
            let mut state = self.state.borrow_mut();
            state.items.clear();
            state.items.extend_from_slice(nodes);
            state.focus = focus;
        }
        self.update();
    }

    fn update(&self) {
        let events = self.adapter.borrow_mut().update_if_active(|| {
            let mut update = self.state.borrow().snapshot();
            let mut previous = self.previous.borrow_mut();
            let old = previous.replace(update.clone());
            if let Some(old) = old {
                // An unchanged child keeps its prior entry in the consumer tree.
                let old: BTreeMap<_, _> = old.nodes.into_iter().collect();
                update.nodes.retain(|(id, node)| old.get(id) != Some(node));
                update.tree = None;
            }
            update
        });
        // Raising UIA events can synchronously request the native provider again.
        if let Some(events) = events {
            events.raise();
        }
    }
}

//! AppKit peers for flat and grouped tab bars on the Metal backend without AccessKit.
use super::{Select, lens::BarLens};
use gpui::{App, AsyncWindowContext, Bounds, Pixels, SharedString, Window, canvas, prelude::*};
use raw_window_handle::{HasWindowHandle, RawWindowHandle};
use std::{
    cell::{Cell, RefCell},
    ffi::c_void,
    ptr::NonNull,
    rc::Rc,
};

#[repr(C)]
struct Rect {
    x: f64,
    y: f64,
    width: f64,
    height: f64,
}

impl From<Bounds<Pixels>> for Rect {
    fn from(bounds: Bounds<Pixels>) -> Self {
        let n = |p: Pixels| f64::from(f32::from(p));
        Self {
            x: n(bounds.origin.x),
            y: n(bounds.origin.y),
            width: n(bounds.size.width),
            height: n(bounds.size.height),
        }
    }
}

#[repr(C)]
struct Tab {
    bounds: Rect,
    name: *const u8,
    len: usize,
    previous: usize,
}

unsafe extern "C" {
    fn glass_tabs_new(
        host: *mut c_void,
        context: *mut c_void,
        press: extern "C" fn(*mut c_void, usize) -> bool,
    ) -> *mut c_void;
    fn glass_tabs_update(
        view: *mut c_void,
        visible: Rect,
        tabs: *const Tab,
        count: usize,
        selected: usize,
        title: *const u8,
        title_len: usize,
        focused: bool,
    );
    fn glass_tabs_drop(view: *mut c_void);
}

type Cancel = Rc<dyn Fn(&mut App) -> bool>;

struct Action<K> {
    window: AsyncWindowContext,
    keys: Vec<K>,
    current: Option<usize>,
    pending: Cell<Option<usize>>,
    select: Select<K>,
    cancel: Option<Cancel>,
    focus: Option<gpui::FocusHandle>,
}

extern "C" fn press<K: Clone + 'static>(context: *mut c_void, index: usize) -> bool {
    // A callback can remove its own tab group. Copy all handles before
    // updating the window and never borrow the boxed context afterwards.
    let action = unsafe { &*context.cast::<Action<K>>() };
    let Some(key) = action.keys.get(index).cloned() else {
        return false;
    };
    let change =
        action.current != Some(index) && action.pending.replace(Some(index)) != Some(index);
    let mut window = action.window.clone();
    let select = action.select.clone();
    let cancel = action.cancel.clone();
    let focus = action.focus.clone();
    window
        .update(|w, cx| {
            if let Some(cancel) = cancel {
                cancel(cx);
            }
            if let Some(handle) = focus {
                crate::focus::focus(&handle, w, cx);
            }
            if change {
                // Even a controlled host that declines the request must allow a
                // fresh press after the next frame.
                w.refresh();
                select(key, w, cx);
            }
        })
        .is_ok()
}

type Labels = Vec<(SharedString, Bounds<Pixels>)>;

#[derive(PartialEq)]
struct Layout {
    // An unflipped AppKit view converts Y using the host height.
    viewport_height: Pixels,
    visible: Bounds<Pixels>,
    labels: Labels,
    title: SharedString,
    focused: bool,
}

struct Peer<K> {
    view: NonNull<c_void>,
    action: Box<Action<K>>,
    layout: Option<Layout>,
}

impl<K: Clone + 'static> Peer<K> {
    fn new(w: &Window, cx: &App, select: Select<K>) -> Option<Self> {
        let RawWindowHandle::AppKit(host) = HasWindowHandle::window_handle(w).ok()?.as_raw() else {
            return None;
        };
        let mut action = Box::new(Action {
            window: w.to_async(cx),
            keys: Vec::new(),
            current: None,
            pending: Cell::new(None),
            select,
            cancel: None,
            focus: None,
        });
        let view = unsafe {
            glass_tabs_new(
                host.ns_view.as_ptr(),
                (&mut *action as *mut Action<K>).cast(),
                press::<K>,
            )
        };
        Some(Self {
            view: NonNull::new(view)?,
            action,
            layout: None,
        })
    }
}

impl<K> Drop for Peer<K> {
    fn drop(&mut self) {
        unsafe { glass_tabs_drop(self.view.as_ptr()) }
    }
}

#[derive(Default)]
pub(super) struct Tabs {
    labels: Rc<RefCell<Labels>>,
    title: SharedString,
    focus: Option<gpui::FocusHandle>,
    focused: bool,
}

impl Tabs {
    pub fn section(title: SharedString, handle: gpui::FocusHandle, focused: bool) -> Self {
        Self {
            title,
            focus: Some(handle),
            focused,
            ..Self::default()
        }
    }

    // Absolute children start inside the border. Recover the original hit
    // rectangle, independent of text width, lens expansion and motion.
    pub fn measure(&self, name: SharedString, border: Pixels) -> gpui::Canvas<()> {
        let tabs = self.labels.clone();
        canvas(
            move |bounds, w, _| {
                let visible = bounds.dilate(border).intersect(&w.content_mask().bounds);
                tabs.borrow_mut().push((name, visible));
            },
            |_, _, _, _| {},
        )
        .absolute()
        .inset_0()
        .size_full()
    }

    pub fn publish<K: Eq + Clone + 'static>(
        self,
        keys: Vec<K>,
        current: Option<usize>,
        select: Select<K>,
        lens: Option<&BarLens>,
    ) -> gpui::Canvas<()> {
        let cancel = lens.map(|lens| Rc::new(lens.cancel_grip()) as Cancel);
        canvas(
            |_, _, _| (),
            move |bounds, _, w, cx| {
                let labels = std::mem::take(&mut *self.labels.borrow_mut());
                if keys.is_empty() || labels.len() != keys.len() {
                    return;
                }
                let visible = bounds.intersect(&w.content_mask().bounds);
                let layout = Layout {
                    viewport_height: w.viewport_size().height,
                    visible,
                    labels,
                    title: self.title,
                    focused: self.focused,
                };
                let peer = w.use_keyed_state("flat-tab-accessibility", cx, |w, cx| {
                    Peer::new(w, cx, select.clone())
                });
                peer.update(cx, |peer, _| {
                    let Some(peer) = peer else { return };
                    // A moving lens needs fresh callbacks but usually leaves the
                    // accessibility tree alone. Avoid sending each animation
                    // frame through AppKit and recreating every label there.
                    peer.action.pending.set(None);
                    peer.action.select = select;
                    peer.action.cancel = cancel;
                    peer.action.focus = self.focus;
                    if peer.action.current == current
                        && peer.action.keys == keys
                        && peer.layout.as_ref() == Some(&layout)
                    {
                        return;
                    }
                    let old = &peer.action.keys;
                    let tabs: Vec<_> = layout
                        .labels
                        .iter()
                        .enumerate()
                        .map(|(i, (name, rect))| {
                            let previous = if old.get(i) == Some(&keys[i]) {
                                i
                            } else {
                                old.iter().position(|k| k == &keys[i]).unwrap_or(usize::MAX)
                            };
                            Tab {
                                bounds: (*rect).into(),
                                name: name.as_ptr(),
                                len: name.len(),
                                previous,
                            }
                        })
                        .collect();
                    peer.action.keys = keys;
                    peer.action.current = current;

                    // AppKit copies all labels during this call. Only the boxed
                    // action stays attached until the last consecutive paint.
                    unsafe {
                        glass_tabs_update(
                            peer.view.as_ptr(),
                            visible.into(),
                            tabs.as_ptr(),
                            tabs.len(),
                            current.unwrap_or(usize::MAX),
                            layout.title.as_ptr(),
                            layout.title.len(),
                            layout.focused,
                        )
                    }
                    peer.layout = Some(layout);
                });
            },
        )
        .absolute()
        .inset_0()
        .size_full()
    }
}

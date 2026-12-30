use super::{GlassMenuBarExtra, GlassMenuBarStyle, GlassStatusItem};
use async_channel::Sender;
use gpui::{
    AnyElement, App, Bounds, Context, KeyDownEvent, Task, Window, WindowBackgroundAppearance,
    WindowBounds, WindowKind, WindowOptions, div, prelude::*,
};
use raw_window_handle::RawWindowHandle;
use std::{ffi::c_void, io, ptr::NonNull, rc::Rc};

#[repr(C)]
#[derive(Clone, Copy)]
pub(super) struct Anchor {
    x: f64,
    y: f64,
}

pub(super) type Intercept = Box<dyn Fn(Anchor, &mut Window, &mut App) -> bool>;

unsafe extern "C" {
    fn glass_status_create(
        bytes: *const u8,
        len: usize,
        context: *const c_void,
        press: extern "C" fn(*const c_void, Anchor),
    ) -> *mut c_void;
    fn glass_status_position(view: *mut c_void, anchor: Anchor) -> bool;
    fn glass_status_remove(item: *mut c_void);
}

extern "C" fn press(context: *const c_void, anchor: Anchor) {
    // Registration owns this stable box until the target is detached.
    let _ = unsafe { &*context.cast::<Sender<Anchor>>() }.try_send(anchor);
}
pub(super) struct Registration {
    item: NonNull<c_void>,
    _sender: Box<Sender<Anchor>>,
}

impl Drop for Registration {
    fn drop(&mut self) {
        unsafe { glass_status_remove(self.item.as_ptr()) }
    }
}

pub(super) fn register(
    title: String,
    send: Sender<Anchor>,
    _: &mut Window,
    _: &mut App,
) -> Task<io::Result<Registration>> {
    let send = Box::new(send);
    let item = unsafe {
        glass_status_create(
            title.as_ptr(),
            title.len(),
            std::ptr::from_ref(&*send).cast(),
            press,
        )
    };
    Task::ready(
        NonNull::new(item)
            .map(|item| Registration {
                item,
                _sender: send,
            })
            .ok_or_else(|| io::Error::other("No AppKit status item")),
    )
}

// GPUI queues makeKeyAndOrderFront on the foreground executor. Opening a
// popup before the key-window notification loses both the menu and its
// return focus. Only wait on the transition from an inactive owner.
pub(super) fn when_key(
    activate: impl Fn(&mut Window, &mut App) + 'static,
) -> impl FnMut(&mut Window, &mut App) {
    use gpui::Subscription;
    use std::time::{Duration, Instant};

    let activate = Rc::new(activate);
    let mut pending = None;
    move |w, cx| {
        // A new press supersedes a pending activation. Dropping the status
        // item also drops this observer, including when AppKit refused focus.
        pending.take();
        if w.is_window_active() {
            activate(w, cx);
            return;
        }
        let pressed = Instant::now();
        let activate = Rc::downgrade(&activate);
        pending = Some(cx.new(|cx| {
            Some(
                cx.observe_window_activation(w, move |once: &mut Option<Subscription>, w, cx| {
                    // Never replay a denied click on a later trip back to this app.
                    if once.take().is_some()
                        && w.is_window_active()
                        && pressed.elapsed() < Duration::from_secs(1)
                        && let Some(activate) = activate.upgrade()
                    {
                        activate(w, cx);
                    }
                }),
            )
        }));
    }
}

type Builder = Rc<dyn Fn(&mut App) -> AnyElement>;

struct Panel {
    // The owner can outlive many status presses. Unsubscribe on each close.
    _owner: [gpui::Subscription; 2],
    scope: gpui::FocusHandle,
    extra: GlassMenuBarExtra,
    build: Builder,
}

impl GlassMenuBarExtra {
    /// Present Panel-style status activations under the macOS status item,
    /// without activating the owning application. The builder should be the
    /// same one used by the toolbar overlay. It follows owner notifications.
    /// Menus and toolbar activations continue to use the owning window.
    pub fn install_with_panel<T: 'static, E: IntoElement + 'static>(
        &self,
        w: &mut Window,
        cx: &mut Context<T>,
        build: impl Fn(&T, &mut Context<T>) -> E + 'static,
    ) -> Task<io::Result<GlassStatusItem>> {
        let owner = cx.weak_entity();
        let source = owner.clone();
        let build: Builder = Rc::new(move |cx| {
            source
                .update(cx, |view, cx| build(view, cx).into_any_element())
                .unwrap_or_else(|_| div().into_any_element())
        });
        let extra = self.clone();
        let intercept = move |anchor, w: &mut Window, cx: &mut App| {
            if extra.style() != GlassMenuBarStyle::Panel {
                return false;
            }
            if extra.is_presented(cx) {
                extra.dismiss(w, cx);
                return true;
            }
            let Some(owner) = owner.upgrade() else {
                return true;
            };
            let options = WindowOptions {
                kind: WindowKind::PopUp,
                window_bounds: Some(WindowBounds::Windowed(Bounds::new(
                    Default::default(),
                    extra.panel.extent(),
                ))),
                window_background: WindowBackgroundAppearance::Blurred,
                titlebar: None,
                focus: false,
                show: false,
                is_movable: false,
                is_resizable: false,
                is_minimizable: false,
                ..Default::default()
            };
            let Ok(handle) = cx.open_window(options, |w, cx| {
                // A status click is a pointer action. With Keyboard Navigation
                // off, give Escape to the panel without painting a button ring.
                let scope = cx.focus_handle();
                w.focus(&scope);
                crate::GlassButton::focus_for_navigation(extra.panel_focus(), w, cx);
                cx.new(|cx| {
                    let changed = cx.observe(&owner, |_, _, cx| cx.notify());
                    let released =
                        cx.observe_release_in(&owner, w, |panel: &mut Panel, _, w, _| {
                            panel.close(w)
                        });
                    cx.observe_window_activation(w, |panel, w, _| {
                        if !w.is_window_active() {
                            panel.close(w);
                        }
                    })
                    .detach();
                    Panel {
                        _owner: [changed, released],
                        scope,
                        extra: extra.clone(),
                        build: build.clone(),
                    }
                })
            }) else {
                return false;
            };
            handle
                .update(cx, |panel, w, _| {
                    if let Some(RawWindowHandle::AppKit(host)) =
                        raw_window_handle::HasWindowHandle::window_handle(w)
                            .ok()
                            .map(|h| h.as_raw())
                        && unsafe { glass_status_position(host.ns_view.as_ptr(), anchor) }
                    {
                        panel.extra.detached.set(Some(w.window_handle()));
                        true
                    } else {
                        w.remove_window();
                        false
                    }
                })
                .unwrap_or(false)
        };
        let fallback = self.clone();
        GlassStatusItem::register(
            self.label.clone(),
            w,
            cx,
            move |w, cx| fallback.activate(w, cx),
            Some(Box::new(intercept)),
        )
    }
}

impl Panel {
    fn close(&self, w: &mut Window) {
        if self.extra.detached.get() == Some(w.window_handle()) {
            self.extra.detached.set(None);
        }
        w.remove_window();
    }
}

impl Render for Panel {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let (material, ink) = self.extra.panel.material(w);
        let extra = self.extra.clone();
        div()
            .relative()
            .size_full()
            .track_focus(&self.scope)
            .text_color(ink)
            .child(material)
            .child((self.build)(cx))
            .on_key_down(move |event: &KeyDownEvent, w, cx| {
                let key = &event.keystroke;
                if key.key == "escape" && key.modifiers == Default::default() {
                    extra.dismiss(w, cx);
                    w.prevent_default();
                    cx.stop_propagation();
                } else {
                    crate::GlassButton::handle_tab(event, w, cx);
                }
            })
    }
}

use super::{GlassMenuBarExtra, GlassMenuBarStyle, GlassStatusItem};
use crate::GlassMenu;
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
    held: bool,
}

pub(super) type Intercept = Box<dyn Fn(Anchor, &mut Window, &mut App) -> bool>;

unsafe extern "C" {
    fn glass_status_create(
        bytes: *const u8,
        len: usize,
        context: *const c_void,
        press: extern "C" fn(*const c_void, Anchor),
    ) -> *mut c_void;
    fn glass_status_position(view: *mut c_void, anchor: Anchor, menu: bool) -> bool;
    fn glass_status_track(
        view: *mut c_void,
        context: *const c_void,
        send: extern "C" fn(*const c_void, f64, f64, bool),
    ) -> *mut c_void;
    fn glass_status_untrack(drag: *mut c_void);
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

enum Content {
    Menu(Box<GlassMenu>),
    Panel {
        scope: gpui::FocusHandle,
        build: Builder,
    },
}

struct StatusWindow {
    // The owner can outlive many status presses. Unsubscribe on each close.
    _owner: [gpui::Subscription; 2],
    extra: GlassMenuBarExtra,
    content: Content,
    drag: Option<Task<()>>,
}

pub(super) fn invalidate_commands(handle: gpui::AnyWindowHandle, cx: &mut App) {
    if let Some(handle) = handle.downcast::<StatusWindow>() {
        let _ = handle.update(cx, |panel, _, cx| {
            if let Content::Menu(menu) = &panel.content {
                menu.invalidate_commands(cx);
            }
        });
    }
}

impl GlassMenuBarExtra {
    /// Present status menus and panels under the macOS status item without
    /// activating the owning application. Commands still use the focus path
    /// of the owning window. Reuse the toolbar overlay builder for the panel.
    /// Notify the owning view when its command handlers change. The open
    /// menu refreshes availability after the owner paints, provided its
    /// original focus path is still active.
    /// Both presentations fall back to the toolbar if no status window fits.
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
            if extra.is_presented(cx) {
                extra.dismiss(w, cx);
                return true;
            }
            let Some(owner) = owner.upgrade() else {
                return true;
            };
            let (menu, extent) = match extra.style() {
                GlassMenuBarStyle::Panel => (None, extra.panel.extent()),
                GlassMenuBarStyle::Menu => {
                    let Some((menu, size)) = extra
                        .commands
                        .trigger("extra-commands")
                        .strength(extra.strength)
                        .opaque(extra.opaque)
                        .status_window(w, cx)
                    else {
                        return true;
                    };
                    (Some(menu), size)
                }
            };
            let commands = menu.is_some();
            let origin = w;
            let options = WindowOptions {
                kind: WindowKind::PopUp,
                window_bounds: Some(WindowBounds::Windowed(Bounds::new(
                    Default::default(),
                    extent,
                ))),
                window_background: if commands {
                    WindowBackgroundAppearance::Transparent
                } else {
                    WindowBackgroundAppearance::Blurred
                },
                titlebar: None,
                focus: false,
                show: false,
                is_movable: false,
                is_resizable: false,
                is_minimizable: false,
                ..Default::default()
            };
            let content = |w: &mut Window, cx: &mut App| {
                let content = match menu {
                    Some(menu) => Content::Menu(Box::new(menu)),
                    None => {
                        // A pointer action shouldn't paint a focus ring when
                        // Keyboard Navigation is off. Escape still needs a scope.
                        let scope = cx.focus_handle();
                        #[cfg(gpui_accesskit)]
                        w.focus(&scope, cx);
                        #[cfg(not(gpui_accesskit))]
                        w.focus(&scope);
                        crate::GlassButton::focus_for_navigation(extra.panel_focus(), w, cx);
                        Content::Panel {
                            scope,
                            build: build.clone(),
                        }
                    }
                };
                cx.new(|cx| {
                    StatusWindow::new(extra.clone(), content, &owner, origin, w, cx, anchor)
                })
            };
            #[cfg(gpui_accesskit)]
            let opened = cx.open_window_sync(options, content);
            #[cfg(not(gpui_accesskit))]
            let opened = cx.open_window(options, content);
            let Ok(handle) = opened else {
                return false;
            };
            handle
                .update(cx, |panel, w, _| {
                    if let Some(RawWindowHandle::AppKit(host)) =
                        raw_window_handle::HasWindowHandle::window_handle(w)
                            .ok()
                            .map(|h| h.as_raw())
                        && unsafe { glass_status_position(host.ns_view.as_ptr(), anchor, commands) }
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

    fn close_status(&self, w: &mut Window) {
        if self.detached.get() == Some(w.window_handle()) {
            self.detached.set(None);
        }
        w.remove_window();
    }
}

impl StatusWindow {
    fn new<T: 'static>(
        extra: GlassMenuBarExtra,
        content: Content,
        owner: &gpui::Entity<T>,
        origin: &mut Window,
        w: &mut Window,
        cx: &mut Context<Self>,
        anchor: Anchor,
    ) -> Self {
        let changed = if matches!(content, Content::Panel { .. }) {
            cx.observe(owner, |_, _, cx| cx.notify())
        } else {
            // A notify precedes the owner draw. GPUI exposes the dispatch
            // tree of the previous paint, so cross one draw boundary before
            // asking which commands are active. Coalesce notifications for
            // the same frame and retain neither window between frames.
            let queued = Rc::new(std::cell::Cell::new(false));
            let focus = origin.focused(cx).map(|handle| handle.downgrade());
            cx.observe_in(owner, origin, move |_, _, w, cx| {
                if queued.replace(true) {
                    return;
                }
                let panel = cx.weak_entity();
                let queued = queued.clone();
                let focus = focus.clone();
                w.on_next_frame(move |w, _| {
                    queued.set(false);
                    w.on_next_frame(move |w, cx| {
                        if w.focused(cx).map(|handle| handle.downgrade()) != focus {
                            return;
                        }
                        let _ = panel.update(cx, |panel, cx| {
                            if let Content::Menu(menu) = &mut panel.content
                                && menu.refresh_status(&panel.extra.commands, w, cx)
                            {
                                cx.notify();
                            }
                        });
                    });
                });
            })
        };
        let released =
            cx.observe_release_in(owner, w, |panel, _, w, _| panel.extra.close_status(w));
        cx.observe_window_activation(w, move |panel, w, cx| {
            if !w.is_window_active() {
                panel.extra.close_status(w);
            } else if let Content::Menu(menu) = &mut panel.content {
                // The shared popup releases focus on an inactive window.
                // Wait for AppKit to make the nonactivating panel key.
                let extra = panel.extra.clone();
                if anchor.held && panel.drag.is_none() {
                    panel.drag = Self::follow_status_drag(w, cx);
                }
                menu.open_status(panel.drag.is_some(), w, cx, move |w| extra.close_status(w));
                cx.notify();
            }
        })
        .detach();
        Self {
            _owner: [changed, released],
            content,
            extra,
            drag: None,
        }
    }

    fn follow_status_drag(w: &mut Window, cx: &mut Context<Self>) -> Option<Task<()>> {
        type Sample = (gpui::Point<gpui::Pixels>, bool);
        extern "C" fn sample(context: *const c_void, x: f64, y: f64, end: bool) {
            // Main-thread callbacks stop before the stable sender is dropped.
            let sender = unsafe { &*context.cast::<Sender<Sample>>() };
            let at = gpui::point(gpui::px(x as f32), gpui::px(y as f32));
            let _ = sender.force_send((at, end));
        }
        struct Monitor {
            handle: NonNull<c_void>,
            _send: Box<Sender<Sample>>,
        }
        impl Drop for Monitor {
            fn drop(&mut self) {
                unsafe { glass_status_untrack(self.handle.as_ptr()) }
            }
        }

        let RawWindowHandle::AppKit(host) = raw_window_handle::HasWindowHandle::window_handle(w)
            .ok()?
            .as_raw()
        else {
            return None;
        };
        // Bound the queue even if command availability takes a frame to refresh.
        let (send, receive) = async_channel::bounded::<Sample>(2);
        let send = Box::new(send);
        let handle = unsafe {
            glass_status_track(
                host.ns_view.as_ptr(),
                std::ptr::from_ref(&*send).cast(),
                sample,
            )
        };
        let monitor = Monitor {
            handle: NonNull::new(handle)?,
            _send: send,
        };
        let panel = cx.weak_entity();
        Some(w.spawn(cx, async move |cx| {
            let _monitor = monitor;
            while let Ok((at, end)) = receive.recv().await {
                let live = cx.update(|w, cx| {
                    panel
                        .update(cx, |panel, cx| {
                            let Content::Menu(menu) = &panel.content else {
                                return false;
                            };
                            menu.track_status_drag(at, end, w, cx)
                        })
                        .unwrap_or(false)
                });
                if end || !matches!(live, Ok(true)) {
                    break;
                }
            }
        }))
    }
}

impl Render for StatusWindow {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let (scope, build) = match &self.content {
            Content::Menu(menu) => {
                return div()
                    .size_full()
                    .children(menu.is_popup_open(cx).then(|| menu.as_ref().clone()))
                    .into_any_element();
            }
            Content::Panel { scope, build } => (scope, build),
        };
        let (material, ink) = self.extra.panel.material(w);
        let extra = self.extra.clone();
        div()
            .relative()
            .size_full()
            .track_focus(scope)
            .text_color(ink)
            .child(material)
            .child(build(cx))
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
            .into_any_element()
    }
}

//! AppKit accessibility for the pinned GPUI view. Text input stays on its
//! NSTextInputClient. These non-intercepting views mirror painted controls.
use super::{Document, Editor, Layout, access_rows};
use gpui::{
    App, AsyncWindowContext, Bounds, FocusHandle, Pixels, SharedString, Window, canvas, prelude::*,
};
use raw_window_handle::{HasWindowHandle, RawWindowHandle};
use std::{ffi::c_void, ptr::NonNull, rc::Rc};

#[repr(C)]
struct State {
    x: f64,
    y: f64,
    width: f64,
    height: f64,
    start: usize,
    end: usize,
    kind: u8,
    selected: bool,
    focused: bool,
    lines: *const [usize; 2],
    line_count: usize,
    cells: *const Cell,
    cell_count: usize,
    insertion_line: usize,
    caret: [f64; 4],
}

#[repr(u8)]
#[derive(Clone, Copy)]
pub(crate) enum Role {
    Search,
    Scope,
    Completion,
    Field,
    Document,
    Secure,
}

#[repr(C)]
struct Cell {
    range: [usize; 2],
    frame: [f64; 4],
    leading: f64,
}

struct Text {
    value: String,
    layout: Layout,
    document: Option<Document>,
    head: usize,
    trailing: bool,
}

#[derive(Default)]
struct Geometry {
    lines: Vec<[usize; 2]>,
    cells: Vec<Cell>,
    insertion_line: usize,
    caret: [f64; 4],
}

fn points(x: Pixels) -> f64 {
    f32::from(x).into()
}

impl Geometry {
    fn read(text: &Text, visible: Bounds<Pixels>) -> Self {
        let mut result = Self::default();
        if let Some(doc) = &text.document {
            result.insertion_line = doc.caret_row(text.head);
        } else if text.value.is_empty() {
            // A placeholder has no accessible glyphs, but the empty input
            // still owns an insertion point at the start of the viewport.
            if let Some(p) = text.layout.borrow().as_ref() {
                let clip = p.viewport.intersect(&visible);
                if !clip.is_empty() {
                    result.caret = [
                        points(clip.left()),
                        points(clip.top()),
                        1.,
                        points(clip.size.height),
                    ];
                }
            }
            return result;
        }
        let mut start = 0;
        access_rows::visit(&text.value, &text.layout, text.document.as_ref(), |row| {
            let end = row.end(&text.value);
            let length = text.value[row.bytes.start..end].encode_utf16().count();
            result.lines.push([start, length]);
            let clip = row.clip.intersect(&visible);
            let top = row.origin.y.max(clip.top());
            let bottom = (row.origin.y + row.height).min(clip.bottom());
            if !clip.is_empty() && bottom > top {
                let x = |v: Pixels| row.origin.x + v;
                // An insertion point can sit on either side of a soft wrap
                // or a direction change. Use the same affinity as paint.
                if result.lines.len() == result.insertion_line + 1
                    && (row.bytes.start..=row.bytes.end).contains(&text.head)
                {
                    let edge = x(row.line.edge(text.head - row.bytes.start, text.trailing));
                    if edge >= clip.left() && edge <= clip.right() {
                        result.caret = [points(edge), points(top), 1., points(bottom - top)];
                    }
                }
                let mut offset = start;
                row.cells(&text.value, |bytes, span| {
                    let units = text.value[bytes.clone()].encode_utf16().count();
                    let left = x(span.start).max(clip.left());
                    let right = x(span.end).min(clip.right());
                    if right > left {
                        let leading = row.line.edge(bytes.start - row.bytes.start, false);
                        result.cells.push(Cell {
                            range: [offset, units],
                            frame: [
                                points(left),
                                points(top),
                                points(right - left),
                                points(bottom - top),
                            ],
                            leading: points(x(leading).clamp(left, right)),
                        });
                    }
                    offset += units;
                });
                // A trailing newline creates an empty row with its own caret.
                if row.bytes.end == text.value.len() {
                    let edge = x(row.line.x_for_index(row.bytes.len()));
                    if edge >= clip.left() && edge <= clip.right() {
                        result.cells.push(Cell {
                            range: [offset, 0],
                            frame: [points(edge), points(top), 0., points(bottom - top)],
                            leading: points(edge),
                        });
                    }
                }
            }
            start += length;
        });
        result
    }
}

unsafe extern "C" {
    fn glass_text_new(
        host: *mut c_void,
        context: *mut c_void,
        action: extern "C" fn(*mut c_void, u8, *const u8, usize, usize),
    ) -> *mut c_void;
    fn glass_text_update(
        view: *mut c_void,
        state: *const State,
        label: *const u8,
        length: usize,
        value: *const u8,
        bytes: usize,
    );
    fn glass_text_drop(view: *mut c_void);
}

pub(crate) enum Request {
    Focus,
    Press,
    Replace(String),
    ReplaceSelection(String),
    Select(std::ops::Range<usize>),
}

type Handler = Rc<dyn Fn(Request, &mut Window, &mut App)>;
struct Action {
    window: AsyncWindowContext,
    handler: Handler,
}

extern "C" fn perform(context: *mut c_void, kind: u8, text: *const u8, a: usize, b: usize) {
    // An AX action may dismiss its own popup. Copy everything we need first.
    let action = unsafe { &*context.cast::<Action>() };
    let (mut window, handler) = (action.window.clone(), action.handler.clone());
    let request = match kind {
        0 => Request::Focus,
        1 => Request::Press,
        2 | 4 if !text.is_null() => {
            let bytes = unsafe { std::slice::from_raw_parts(text, a) };
            let Ok(value) = std::str::from_utf8(bytes) else {
                return;
            };
            if kind == 2 {
                Request::Replace(value.to_owned())
            } else {
                Request::ReplaceSelection(value.to_owned())
            }
        }
        3 => Request::Select(a..b),
        _ => return,
    };
    let _ = window.update(|w, cx| handler(request, w, cx));
}

struct Peer {
    view: NonNull<c_void>,
    action: Box<Action>,
}

impl Peer {
    fn new(w: &Window, cx: &App, handler: Handler) -> Option<Self> {
        let RawWindowHandle::AppKit(host) = HasWindowHandle::window_handle(w).ok()?.as_raw() else {
            return None;
        };
        let mut action = Box::new(Action {
            window: w.to_async(cx),
            handler,
        });
        let view = unsafe {
            glass_text_new(
                host.ns_view.as_ptr(),
                (&mut *action as *mut Action).cast(),
                perform,
            )
        };
        Some(Self {
            view: NonNull::new(view)?,
            action,
        })
    }
}

impl Drop for Peer {
    fn drop(&mut self) {
        unsafe { glass_text_drop(self.view.as_ptr()) }
    }
}

pub(crate) fn element<F: Fn(Request, &mut Window, &mut App) + 'static>(
    label: SharedString,
    role: Role,
    editor: &Editor,
    layout: &Layout,
    focus: FocusHandle,
    selected: bool,
    current: bool,
    handler: F,
) -> impl IntoElement + use<F> {
    let handler: Handler = Rc::new(handler);
    // Never copy masked content or its length into an accessibility snapshot.
    let (text, selection) = match role {
        Role::Field | Role::Document | Role::Search => (
            Some(Text {
                value: editor.text.clone(),
                layout: layout.clone(),
                document: editor.document.clone(),
                head: editor.head,
                trailing: editor.trailing_edge().is_some(),
            }),
            editor.units(editor.selection()),
        ),
        _ => (None, 0..0),
    };
    canvas(
        |_, _, _| (),
        move |bounds, _, w, cx| {
            let visible = bounds.intersect(&w.content_mask().bounds);
            let geometry = text
                .as_ref()
                .map(|t| Geometry::read(t, visible))
                .unwrap_or_default();
            let value = text.as_ref().map_or("", |t| t.value.as_str());
            let state = State {
                x: f32::from(visible.left()).into(),
                y: f32::from(visible.top()).into(),
                width: f32::from(visible.size.width).into(),
                height: f32::from(visible.size.height).into(),
                start: selection.start,
                end: selection.end,
                kind: role as u8,
                selected,
                focused: current && focus.is_focused(w),
                lines: geometry.lines.as_ptr(),
                line_count: geometry.lines.len(),
                cells: geometry.cells.as_ptr(),
                cell_count: geometry.cells.len(),
                insertion_line: geometry.insertion_line,
                caret: geometry.caret,
            };
            let peer = w.use_keyed_state("glass-text-ax", cx, |w, cx| {
                Peer::new(w, cx, handler.clone())
            });
            peer.update(cx, |peer, _| {
                if let Some(peer) = peer {
                    peer.action.handler = handler;
                    unsafe {
                        glass_text_update(
                            peer.view.as_ptr(),
                            &state,
                            label.as_ptr(),
                            label.len(),
                            value.as_ptr(),
                            value.len(),
                        );
                    }
                }
            });
        },
    )
    .absolute()
    .inset_0()
    .size_full()
}

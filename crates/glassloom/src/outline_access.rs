//! AppKit peers for virtualized outlines on the pre-AccessKit Metal backend.
//! Child canvases collect only painted, clipped geometry. The last canvas
//! publishes one coherent hierarchy and one action handler for the control.
use gpui::{
    App, AsyncWindowContext, Bounds, Pixels, Point, SharedString, Window, canvas, point,
    prelude::*, px,
};
use raw_window_handle::{HasWindowHandle, RawWindowHandle};
use std::{
    cell::{OnceCell, RefCell},
    collections::{BTreeSet, HashMap},
    ffi::c_void,
    ptr::NonNull,
    rc::Rc,
};

pub(crate) enum Request {
    Focus,
    Navigate {
        id: usize,
        index: usize,
        select: bool,
    },
    Sort(usize),
    Disclose(usize, bool),
    Menu(usize, Point<Pixels>),
}

pub(crate) enum Part {
    Column {
        source: usize,
        index: usize,
        sortable: bool,
        focused: bool,
    },
    Cell {
        row: usize,
        source: usize,
        index: usize,
    },
    Row {
        index: usize,
        menu: bool,
    },
    Heading(usize),
}

#[repr(C)]
#[derive(Default)]
struct Rect {
    x: f64,
    y: f64,
    width: f64,
    height: f64,
}

impl From<Bounds<Pixels>> for Rect {
    fn from(b: Bounds<Pixels>) -> Self {
        let n = |p| f64::from(f32::from(p));
        Self {
            x: n(b.origin.x),
            y: n(b.origin.y),
            width: n(b.size.width),
            height: n(b.size.height),
        }
    }
}

// The receiving side copies UTF-8 strings during glass_outline_update.
#[repr(C)]
#[derive(Default)]
struct Record {
    bounds: Rect,
    text: *const u8,
    len: usize,
    row: usize,
    source: usize,
    index: usize,
    level: usize,
    kind: u8,
    selected: bool,
    focused: bool,
    branch: bool,
    expanded: bool,
    menu: bool,
    sortable: bool,
}

impl Part {
    fn record(&self, label: &str, bounds: Bounds<Pixels>, rows: &Rows) -> Record {
        let mut r = Record {
            bounds: bounds.into(),
            text: label.as_ptr(),
            len: label.len(),
            ..Record::default()
        };
        match *self {
            Self::Column {
                source,
                index,
                sortable,
                focused,
            } => {
                r.kind = 1;
                r.source = source;
                r.index = index;
                r.sortable = sortable;
                r.focused = focused;
            }
            Self::Cell { row, source, index } => {
                r.kind = 2;
                r.row = row;
                r.source = source;
                r.index = index;
            }
            Self::Row { index, menu } => {
                rows.describe(index, &mut r);
                r.menu = menu;
            }
            Self::Heading(index) => {
                r.kind = 4;
                r.index = index;
            }
        }
        r
    }
}

/// The virtual list and AppKit share the same projection. No cell builder
/// or GPUI entity is entered from an AppKit query during layout.
pub(crate) struct Row {
    pub title: SharedString,
    pub level: usize,
    pub focused: bool,
    pub expanded: Option<bool>,
}

pub(crate) struct Rows {
    ids: Rc<Vec<usize>>,
    selected: BTreeSet<usize>,
    reverse: OnceCell<HashMap<usize, usize>>,
    read: Box<dyn Fn(usize) -> Row>,
}

impl Rows {
    pub fn new(
        ids: Rc<Vec<usize>>,
        selected: BTreeSet<usize>,
        read: impl Fn(usize) -> Row + 'static,
    ) -> Self {
        Self {
            ids,
            selected,
            reverse: OnceCell::new(),
            read: Box::new(read),
        }
    }

    // Visible single selection is the usual case. A held drag, a scroll
    // request or multi-selection may also select unpainted rows.
    fn selection(&self, painted: &[Record]) -> Vec<[usize; 2]> {
        let mut indices: Vec<_> = painted
            .iter()
            .filter_map(|r| (r.kind == 3 && r.selected).then_some([r.index, r.row]))
            .collect();
        if indices.len() != self.selected.len() {
            indices = self
                .selected
                .iter()
                .filter_map(|&id| Some([self.locate(id, usize::MAX)?, id]))
                .collect();
            indices.sort_unstable();
        }
        indices
    }

    // Most retained elements stay at their old index. Build a reverse
    // index only when a client holds onto a row through a projection edit.
    fn locate(&self, id: usize, hint: usize) -> Option<usize> {
        if self.ids.get(hint) == Some(&id) {
            return Some(hint);
        }
        self.reverse
            .get_or_init(|| {
                self.ids
                    .iter()
                    .enumerate()
                    .map(|(index, &key)| (key, index))
                    .collect()
            })
            .get(&id)
            .copied()
    }

    fn describe(&self, index: usize, r: &mut Record) -> SharedString {
        let row = (self.read)(index);
        r.kind = 3;
        r.row = self.ids[index];
        r.index = index;
        r.level = row.level;
        r.selected = self.selected.contains(&r.row);
        r.focused = row.focused;
        r.branch = row.expanded.is_some();
        r.expanded = row.expanded.unwrap_or(false);
        row.title
    }
}

type Handler = Rc<dyn Fn(Request, &mut Window, &mut App)>;
struct Actions {
    window: AsyncWindowContext,
    handle: Handler,
    rows: Rows,
}

unsafe extern "C" {
    fn glass_outline_new(
        host: *mut c_void,
        context: *mut c_void,
        action: extern "C" fn(*mut c_void, u8, usize, usize, f64, f64),
        fetch: extern "C" fn(*mut c_void, *mut c_void, usize, usize, bool) -> bool,
    ) -> *mut c_void;
    fn glass_outline_update(
        view: *mut c_void,
        name: *const u8,
        len: usize,
        bounds: Rect,
        count: usize,
        focused: bool,
        records: *const Record,
        len_records: usize,
        selection: *const [usize; 2],
        len_selection: usize,
    );
    fn glass_outline_describe(node: *mut c_void, record: *const Record);
    fn glass_outline_drop(view: *mut c_void);
}

// Called synchronously by AppKit on the main thread. The native copy
// finishes before the temporary label and record go out of scope.
extern "C" fn fetch(
    context: *mut c_void,
    node: *mut c_void,
    index: usize,
    id: usize,
    retained: bool,
) -> bool {
    let actions = unsafe { &*context.cast::<Actions>() };
    let rows = &actions.rows;
    let index = if retained {
        let Some(i) = rows.locate(id, index) else {
            return false;
        };
        i
    } else if index < rows.ids.len() {
        index
    } else {
        return false;
    };
    let mut record = Record::default();
    let title = rows.describe(index, &mut record);
    record.text = title.as_ptr();
    record.len = title.len();
    unsafe { glass_outline_describe(node, &record) };
    true
}

extern "C" fn perform(context: *mut c_void, kind: u8, id: usize, index: usize, x: f64, y: f64) {
    let request = match kind {
        0 => Request::Focus,
        1 | 6 => Request::Navigate {
            id,
            index,
            select: kind == 1,
        },
        2 => Request::Sort(id),
        3 | 4 => Request::Disclose(id, kind == 3),
        5 => Request::Menu(id, point(px(x as f32), px(y as f32))),
        _ => return,
    };
    // Selection can replace the entire table, including this peer.
    let actions = unsafe { &*context.cast::<Actions>() };
    let (mut window, handle) = (actions.window.clone(), actions.handle.clone());
    let _ = window.update(|w, cx| handle(request, w, cx));
}

struct Peer {
    view: NonNull<c_void>,
    actions: Box<Actions>,
}

impl Peer {
    fn new(w: &Window, cx: &App, handle: Handler, rows: Rows) -> Option<Self> {
        let RawWindowHandle::AppKit(host) = HasWindowHandle::window_handle(w).ok()?.as_raw() else {
            return None;
        };
        let mut actions = Box::new(Actions {
            window: w.to_async(cx),
            handle,
            rows,
        });
        let view = unsafe {
            glass_outline_new(
                host.ns_view.as_ptr(),
                (&mut *actions as *mut Actions).cast(),
                perform,
                fetch,
            )
        };
        Some(Self {
            view: NonNull::new(view)?,
            actions,
        })
    }
}

impl Drop for Peer {
    fn drop(&mut self) {
        unsafe { glass_outline_drop(self.view.as_ptr()) }
    }
}

#[derive(Clone, Default)]
pub(crate) struct Outline(Rc<RefCell<Vec<(Part, SharedString, Bounds<Pixels>)>>>);

impl Outline {
    pub fn part(&self, part: Part, label: SharedString) -> impl IntoElement + use<> {
        let parts = self.0.clone();
        canvas(
            |_, _, _| (),
            move |bounds, _, w, _| {
                let visible = bounds.intersect(&w.content_mask().bounds);
                if !visible.is_empty() {
                    parts.borrow_mut().push((part, label, visible));
                }
            },
        )
        .absolute()
        .inset_0()
        .size_full()
    }

    pub fn publish<F: Fn(Request, &mut Window, &mut App) + 'static>(
        &self,
        label: SharedString,
        rows: Rows,
        focused: bool,
        action: F,
    ) -> impl IntoElement + use<F> {
        let parts = self.0.clone();
        let handle: Handler = Rc::new(action);
        canvas(
            |_, _, _| (),
            move |bounds, _, w, cx| {
                let mut source = Some(rows);
                let peer = w.use_keyed_state("outline-access", cx, |w, cx| {
                    Peer::new(w, cx, handle.clone(), source.take().unwrap())
                });
                let visible = bounds.intersect(&w.content_mask().bounds);
                peer.update(cx, |peer, _| {
                    let Some(peer) = peer else { return };
                    peer.actions.handle = handle;
                    if let Some(mut rows) = source {
                        let previous = &mut peer.actions.rows;
                        if Rc::ptr_eq(&previous.ids, &rows.ids) {
                            rows.reverse = std::mem::take(&mut previous.reverse);
                        }
                        peer.actions.rows = rows;
                    }
                    let rows = &peer.actions.rows;
                    let items = parts.take();
                    let records: Vec<_> = items
                        .iter()
                        .map(|(part, name, b)| part.record(name, *b, rows))
                        .collect();
                    let selection = rows.selection(&records);
                    unsafe {
                        glass_outline_update(
                            peer.view.as_ptr(),
                            label.as_ptr(),
                            label.len(),
                            visible.into(),
                            rows.ids.len(),
                            focused,
                            records.as_ptr(),
                            records.len(),
                            selection.as_ptr(),
                            selection.len(),
                        );
                    }
                });
            },
        )
        .absolute()
        .inset_0()
        .size_full()
    }
}

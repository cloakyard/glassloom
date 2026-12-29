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
    sync::Arc,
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
    badge: usize,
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
    pub badge: usize,
    pub focused: bool,
    pub expanded: Option<bool>,
}

pub(crate) enum Selection {
    // Selected [row index, stable ID] in the expanded sidebar, if present.
    Single(Option<[usize; 2]>),
    Multiple(Arc<BTreeSet<usize>>),
}

impl Selection {
    fn contains(&self, id: usize) -> bool {
        match self {
            Self::Single(row) => row.is_some_and(|[_, selected]| selected == id),
            Self::Multiple(rows) => rows.contains(&id),
        }
    }
}

pub(crate) struct Rows {
    ids: Rc<Vec<usize>>,
    selected: Selection,
    reverse: OnceCell<HashMap<usize, usize>>,
    read: Box<dyn Fn(usize) -> Row>,
}

impl Rows {
    pub fn new(
        ids: Rc<Vec<usize>>,
        selected: Selection,
        read: impl Fn(usize) -> Row + 'static,
    ) -> Self {
        Self {
            ids,
            selected,
            reverse: OnceCell::new(),
            read: Box::new(read),
        }
    }

    // The sidebar computes its complete selection pair while flattening.
    // The table only knows membership, so it also needs the same row order.
    // A retained row lookup always depends on the entire projection.
    fn inherit(&mut self, previous: &mut Rows) -> bool {
        let same_ids = Rc::ptr_eq(&previous.ids, &self.ids);
        if same_ids {
            self.reverse = std::mem::take(&mut previous.reverse);
        }
        match (&self.selected, &previous.selected) {
            (Selection::Single(a), Selection::Single(b)) => a == b,
            (Selection::Multiple(a), Selection::Multiple(b)) => same_ids && Arc::ptr_eq(a, b),
            _ => false,
        }
    }

    fn selection(&self, painted: &[Record]) -> Vec<[usize; 2]> {
        let ids = match &self.selected {
            Selection::Single(row) => return row.as_slice().to_vec(),
            Selection::Multiple(ids) => ids,
        };
        if ids.is_empty() {
            return Vec::new();
        }
        let mut indices: Vec<_> = painted
            .iter()
            .filter_map(|r| (r.kind == 3 && r.selected).then_some([r.index, r.row]))
            .collect();
        // An offscreen selection may include hidden rows. Resolve only the
        // IDs that still occur in this projection, preserving display order.
        if indices.len() != ids.len() {
            let locate = |&id: &usize| Some([self.locate(id, usize::MAX)?, id]);
            indices = ids.iter().filter_map(locate).collect();
        }
        indices.sort_unstable();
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
        r.badge = row.badge;
        r.selected = self.selected.contains(r.row);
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
        reuse_selection: bool,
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
                    let reuse_selection = if let Some(mut rows) = source {
                        let reuse = rows.inherit(&mut peer.actions.rows);
                        peer.actions.rows = rows;
                        reuse
                    } else {
                        false // A new peer has no native selection snapshot yet.
                    };
                    let rows = &peer.actions.rows;
                    let items = parts.take();
                    let records: Vec<_> = items
                        .iter()
                        .map(|(part, name, b)| part.record(name, *b, rows))
                        .collect();
                    let selection = if reuse_selection {
                        Vec::new()
                    } else {
                        rows.selection(&records)
                    };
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
                            reuse_selection,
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

#[cfg(test)]
mod tests {
    use super::*;

    fn rows(ids: &Rc<Vec<usize>>, selected: Selection) -> Rows {
        Rows::new(ids.clone(), selected, |_| {
            panic!("selection fetched labels")
        })
    }

    #[test]
    fn virtual_rows_keep_their_label_and_clear_omitted_badges() {
        let data = Rows::new(
            Rc::new(vec![8, 5]),
            Selection::Single(Some([0, 8])),
            |index| Row {
                title: ["Inbox", "Saved"][index].into(),
                badge: [999, 0][index],
                level: 1,
                expanded: (index == 0).then_some(false),
                focused: index == 0,
            },
        );
        let mut record = Record::default();
        assert_eq!(data.describe(0, &mut record).as_ref(), "Inbox");
        assert_eq!(record.badge, 999);
        assert!(record.branch && record.selected && !record.expanded);
        assert_eq!(data.describe(1, &mut record).as_ref(), "Saved");
        assert_eq!(record.badge, 0);
        assert!(!record.branch && !record.selected);
    }

    #[test]
    fn selection_reuse_requires_unchanged_ids_and_membership() {
        let ids = Rc::new(vec![8, 5, 3]);
        let selected = Arc::new(BTreeSet::from([3, 8, 99]));
        let mut first = rows(&ids, Selection::Multiple(selected.clone()));
        // 99 is hidden. The other two must follow display order, not ID order.
        assert_eq!(first.selection(&[]), [[0, 8], [2, 3]]);
        let mut redraw = rows(&ids, Selection::Multiple(selected.clone()));
        assert!(redraw.inherit(&mut first));
        assert!(redraw.reverse.get().is_some());
        let mut reordered = rows(&Rc::new(vec![99, 3, 5]), Selection::Multiple(selected));
        assert!(!reordered.inherit(&mut redraw));
        assert!(reordered.reverse.get().is_none());
        assert_eq!(reordered.selection(&[]), [[0, 99], [1, 3]]);
        let mut cleared = rows(&reordered.ids, Selection::Multiple(Arc::default()));
        assert!(!cleared.inherit(&mut reordered));
        assert!(cleared.selection(&[]).is_empty());
        assert!(cleared.reverse.get().is_some());
    }

    #[test]
    fn visible_and_offscreen_selection_use_the_same_order() {
        let ids = Rc::new(vec![8, 5, 3]);
        let selected = Arc::new(BTreeSet::from([3, 8]));
        let data = rows(&ids, Selection::Multiple(selected));
        let painted = [2, 0].map(|index| Record {
            kind: 3,
            index,
            selected: true,
            row: ids[index],
            ..Record::default()
        });
        assert_eq!(data.selection(&painted), [[0, 8], [2, 3]]);
        assert!(data.reverse.get().is_none());
        assert_eq!(data.selection(&painted[..1]), [[0, 8], [2, 3]]);
    }

    #[test]
    fn offscreen_sidebar_selection_needs_no_reverse_index() {
        let ids = Rc::new(vec![8, 5, 3]);
        let mut list = rows(&ids, Selection::Single(Some([2, 3])));
        assert_eq!(list.selection(&[]), [[2, 3]]);
        assert!(list.selected.contains(3));
        assert!(list.reverse.get().is_none());
        // An unrelated reorder can keep the selection, but a retained
        // accessibility node still needs to resolve its new position.
        assert_eq!(list.locate(8, 1), Some(0));
        let mut same = rows(&Rc::new(vec![5, 8, 3]), Selection::Single(Some([2, 3])));
        assert!(same.inherit(&mut list));
        assert!(same.reverse.get().is_none());
        assert_eq!(same.locate(8, 0), Some(1));
        let mut moved = rows(&Rc::new(vec![3, 8, 5]), Selection::Single(Some([0, 3])));
        assert!(!moved.inherit(&mut same));
        assert_eq!(moved.selection(&[]), [[0, 3]]);
        let mut other = rows(&ids, Selection::Single(Some([0, 8])));
        assert!(!other.inherit(&mut moved));
        assert_eq!(other.selection(&[]), [[0, 8]]);
        let mut collapsed = rows(&Rc::new(vec![5]), Selection::Single(None));
        assert!(!collapsed.inherit(&mut other));
        assert!(collapsed.selection(&[]).is_empty());
        assert!(collapsed.reverse.get().is_none());
    }
}

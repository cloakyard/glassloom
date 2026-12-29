//! WebAssembly boundary for the same measured grid used by GPUI.
//! Only plain numeric cells cross the ABI. Keep temporary allocations in
//! the instance and return their offset only until the next prepare call.
#[path = "../../crates/glassloom/src/collection/grid_layout.rs"]
mod grid_layout;
use grid_layout::{Cell, Grid, Row};
use std::cell::RefCell;

const _: () = assert!(size_of::<Cell>() == 36);
#[derive(Default)]
struct Buffers {
    cells: Vec<Cell>,
    tracks: Vec<f32>,
    rows: Vec<Row>,
}

thread_local! {
    static BUFFERS: RefCell<Buffers> = RefCell::default();
}

#[unsafe(no_mangle)]
pub extern "C" fn prepare(count: usize, columns: usize, rows: usize) -> *mut Cell {
    if count > 65535 || columns == 0 || columns > 65535 || rows > 65535 {
        return std::ptr::null_mut();
    }
    BUFFERS.with_borrow_mut(|b| {
        b.cells.resize(count, Cell::default());
        b.tracks.resize(columns + 1, 0.);
        b.rows.resize(rows, Row::default());
        b.cells.as_mut_ptr()
    })
}

#[unsafe(no_mangle)]
pub extern "C" fn place(
    width: f32,
    height: f32,
    column_gap: f32,
    row_gap: f32,
    rtl: bool,
    bottom: bool,
) -> bool {
    let grid = Grid {
        width,
        height,
        column_gap,
        row_gap,
        rtl,
        bottom,
    };
    BUFFERS.with_borrow_mut(|b| grid.place(&mut b.cells, &mut b.tracks, &mut b.rows))
}

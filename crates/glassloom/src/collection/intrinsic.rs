use super::{GlassGrid, GlassGridRow, grid_layout::*};
use crate::GlassLayoutDirection;
use gpui::{
    AnyElement, App, AvailableSpace, ElementId, Pixels, Window, canvas, point, prelude::*, px, size,
};

/// Eager, content-sized tracks in a bounded frame. Child views own their
/// controls, focus and accessibility. Rows follow logical reading order.
#[derive(IntoElement)]
pub struct GlassIntrinsicGrid {
    id: ElementId,
    trailing: Vec<bool>,
    rows: Vec<GlassGridRow>,
    grid: Grid,
}

impl GlassGrid {
    /// Measure tracks from their children. Place inside a bounded parent.
    pub fn intrinsic(id: impl Into<ElementId>, columns: u16) -> GlassIntrinsicGrid {
        GlassIntrinsicGrid {
            id: id.into(),
            trailing: vec![false; columns.max(1) as usize],
            rows: Vec::new(),
            grid: Grid {
                width: 0.,
                height: 0.,
                column_gap: 8.,
                row_gap: 8.,
                rtl: false,
                bottom: false,
            },
        }
    }
}

impl GlassIntrinsicGrid {
    pub fn row(mut self, row: GlassGridRow) -> Self {
        self.rows.push(row);
        self
    }

    pub fn spacing(mut self, horizontal: Pixels, vertical: Pixels) -> Self {
        self.grid.column_gap = horizontal.into();
        self.grid.row_gap = vertical.into();
        self
    }

    /// Align this zero-based column to its logical trailing edge.
    pub fn trailing_column(mut self, index: usize) -> Self {
        self.trailing[index] = true;
        self
    }

    pub fn direction(mut self, direction: GlassLayoutDirection) -> Self {
        self.grid.rtl = direction.is_rtl();
        self
    }

    /// Pin the grid to the bottom of its frame instead of centering vertically.
    pub fn bottom(mut self) -> Self {
        self.grid.bottom = true;
        self
    }
}

struct Item {
    row: ElementId,
    index: usize,
    child: AnyElement,
}

impl Item {
    fn scoped<T>(
        &mut self,
        w: &mut Window,
        f: impl FnOnce(&mut AnyElement, &mut Window) -> T,
    ) -> T {
        w.with_id(self.row.clone(), |w| {
            w.with_id(self.index, |w| f(&mut self.child, w))
        })
    }
}

impl RenderOnce for GlassIntrinsicGrid {
    fn render(self, _: &mut Window, _: &mut App) -> impl IntoElement {
        let id = self.id;
        let paint_id = id.clone();
        canvas(
            move |bounds, w, cx| {
                w.with_id(id, |w| {
                    let mut grid = self.grid;
                    grid.width = bounds.size.width.into();
                    grid.height = bounds.size.height.into();
                    let count = self.rows.iter().map(|r| r.cells.len()).sum();
                    let mut items = Vec::with_capacity(count);
                    let mut cells = Vec::with_capacity(count);
                    let mut tracks = vec![0.; self.trailing.len() + 1];
                    let mut rows = vec![Row::default(); self.rows.len()];
                    for (i, row) in self.rows.into_iter().enumerate() {
                        let key = row.key.unwrap_or_else(|| i.into());
                        let mut col = 0;
                        for (mut spec, child) in row.cells {
                            assert!(
                                spec.span as usize <= self.trailing.len() - col,
                                "grid row exceeds column count"
                            );
                            let mut item = Item {
                                row: key.clone(),
                                index: col,
                                child,
                            };
                            let ideal = item.scoped(w, |child, w| {
                                child.layout_as_root(
                                    size(AvailableSpace::MaxContent, AvailableSpace::MaxContent),
                                    w,
                                    cx,
                                )
                            });
                            spec.width = ideal.width.into();
                            spec.height = ideal.height.into();
                            spec.row = i as u32;
                            spec.column = col as u32;
                            if self.trailing[col] {
                                spec.flags |= TRAILING;
                            }
                            col += spec.span as usize;
                            items.push(item);
                            cells.push(spec);
                        }
                    }
                    assert!(
                        grid.place(&mut cells, &mut tracks, &mut rows),
                        "invalid intrinsic grid dimensions"
                    );
                    for (item, cell) in items.iter_mut().zip(cells) {
                        let origin = bounds.origin + point(px(cell.x), px(cell.y));
                        item.scoped(w, |child, w| {
                            if cell.flags & (FILL_WIDTH | FILL_HEIGHT) != 0 {
                                child.layout_as_root(
                                    size(px(cell.width), px(cell.height))
                                        .map(AvailableSpace::Definite),
                                    w,
                                    cx,
                                );
                            }
                            child.prepaint_at(origin, w, cx);
                        });
                    }
                    items
                })
            },
            move |_, items, w, cx| {
                w.with_id(paint_id, |w| {
                    for mut item in items {
                        item.scoped(w, |child, w| child.paint(w, cx));
                    }
                })
            },
        )
        .size_full()
    }
}

//! One layout pass for GPUI and WebAssembly. Inputs are logical sizes, never
//! device pixels. The host measures its children and paints the resolved boxes.

pub const FILL_WIDTH: u32 = 1;
pub const FILL_HEIGHT: u32 = 2;
pub const TRAILING: u32 = 4;
pub const BASELINE: u32 = 8;

// This is also the flat WebAssembly exchange buffer. Only scalar fields, all
// bit patterns valid. No host pointers or GPUI types cross the boundary.
#[repr(C)]
#[derive(Clone, Copy, Default, Debug)]
pub struct Cell {
    pub row: u32,
    pub column: u32,
    pub span: u32,
    pub flags: u32,
    pub width: f32,
    pub height: f32,
    pub guide: f32,
    pub x: f32,
    pub y: f32,
}

#[derive(Default, Clone, Copy)]
pub struct Row {
    top: f32,
    height: f32,
    descent: f32,
}

pub struct Grid {
    pub width: f32,
    pub height: f32,
    pub column_gap: f32,
    pub row_gap: f32,
    pub rtl: bool,
    pub bottom: bool,
}

impl Grid {
    /// The tracks slice includes a trailing offset. Reuse all three buffers
    /// across frames if the number of rows, columns and cells stays constant.
    pub fn place(&self, cells: &mut [Cell], tracks: &mut [f32], rows: &mut [Row]) -> bool {
        if tracks.len() < 2
            || ![self.width, self.height, self.column_gap, self.row_gap]
                .iter()
                .all(|v| v.is_finite() && *v >= 0.)
        {
            return false;
        }
        tracks.fill(0.);
        rows.fill(Row::default());
        let columns = tracks.len() - 1;
        let mut spans = false;
        for c in cells.iter() {
            let Some(row) = rows.get_mut(c.row as usize) else {
                return false;
            };
            let i = c.column as usize;
            if i >= columns
                || c.span == 0
                || c.span as usize > columns - i
                || !c.width.is_finite()
                || c.width < 0.
                || !c.height.is_finite()
                || c.height < 0.
                || !c.guide.is_finite()
            {
                return false;
            }
            if c.flags & FILL_WIDTH == 0 {
                if c.span == 1 {
                    tracks[i] = tracks[i].max(c.width);
                } else {
                    spans = true;
                }
            }
            if c.flags & FILL_HEIGHT == 0 {
                row.height = row.height.max(c.height);
                if c.flags & BASELINE != 0 {
                    row.descent = row.descent.max(c.height - c.guide);
                }
            }
        }
        // Single-track measurements take priority. Share any outstanding
        // width of a spanning item across just its covered columns.
        if spans {
            for c in cells
                .iter()
                .filter(|c| c.span > 1 && c.flags & FILL_WIDTH == 0)
            {
                let i = c.column as usize;
                let n = c.span as usize;
                let covered = &mut tracks[i..i + n];
                let available = covered.iter().sum::<f32>() + self.column_gap * (n - 1) as f32;
                if available < c.width {
                    let extra = (c.width - available) / n as f32;
                    for w in covered {
                        *w += extra;
                    }
                }
            }
        }
        let mut x = 0.;
        for value in tracks.iter_mut() {
            let next = x + *value + self.column_gap;
            *value = x;
            x = next;
        }
        let width = tracks[columns] - self.column_gap;
        let mut y = 0.;
        for row in rows.iter_mut() {
            row.top = y;
            y += row.height + self.row_gap;
        }
        let left = (self.width - width) / 2.;
        let top = (self.height - (y - self.row_gap)) * if self.bottom { 1. } else { 0.5 };
        for c in cells {
            let row = rows[c.row as usize];
            let i = c.column as usize;
            let slot = tracks[i + c.span as usize] - self.column_gap - tracks[i];
            if c.flags & FILL_WIDTH != 0 {
                c.width = slot.max(0.);
            }
            if c.flags & FILL_HEIGHT != 0 {
                c.height = row.height;
            }
            let dx = if c.flags & TRAILING != 0 {
                slot - c.width
            } else {
                0.
            };
            let logical = tracks[i] + dx;
            c.x = left
                + if self.rtl {
                    width - logical - c.width
                } else {
                    logical
                };
            // Preserve the tallest natural row, even when a first baseline
            // projects above it. Never push the following rows down.
            c.y = top
                + row.top
                + if c.flags & BASELINE != 0 {
                    row.height - row.descent - c.guide
                } else {
                    (row.height - c.height) / 2.
                };
            if ![c.x, c.y, c.width, c.height].iter().all(|v| v.is_finite()) {
                return false;
            }
        }
        true
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn fixture() -> Grid {
        Grid {
            width: 100.,
            height: 90.,
            column_gap: 4.,
            row_gap: 6.,
            rtl: false,
            bottom: true,
        }
    }

    #[test]
    fn spans_follow_their_tracks_and_fill_does_not_feed_back_into_measurement() {
        let mut grid = fixture();
        let a = Cell {
            span: 1,
            width: 20.,
            height: 12.,
            flags: TRAILING,
            ..Cell::default()
        };
        let mut cells = [
            a,
            Cell {
                column: 1,
                width: 16.,
                ..a
            },
            Cell {
                row: 1,
                span: 2,
                width: 60.,
                ..a
            },
            Cell {
                row: 2,
                span: 2,
                width: 500.,
                height: 2.,
                flags: FILL_WIDTH,
                ..a
            },
        ];
        let mut tracks = [0.; 3];
        let mut rows = [Row::default(); 3];
        assert!(grid.place(&mut cells, &mut tracks, &mut rows));
        assert_eq!(cells.map(|c| c.x), [30., 64., 20., 20.]);
        assert_eq!(cells[3].width, 60.);
        assert_eq!(cells[3].y, 88.);
        grid.rtl = true;
        cells[2].width = 28.;
        assert!(grid.place(&mut cells, &mut tracks, &mut rows));
        assert_eq!(cells.map(|c| c.x), [50., 30., 30., 30.]);
        assert_eq!(cells[3].width, 40.);
    }

    #[test]
    fn raised_baseline_does_not_displace_the_next_row() {
        let a = Cell {
            span: 1,
            height: 20.,
            flags: BASELINE,
            guide: 17.,
            ..Cell::default()
        };
        let mut cells = [
            a,
            Cell {
                column: 1,
                guide: 4.,
                ..a
            },
            Cell {
                row: 1,
                flags: 0,
                ..a
            },
        ];
        assert!(fixture().place(&mut cells, &mut [0.; 3], &mut [Row::default(); 2]));
        assert_eq!(cells[0].y + 17., cells[1].y + 4.);
        assert_eq!(cells.map(|c| c.y), [31., 44., 70.]);
    }

    #[test]
    fn reject_invalid_inputs_before_track_indexing() {
        let a = Cell {
            span: 1,
            ..Cell::default()
        };
        for cell in [
            Cell::default(),
            Cell {
                span: u32::MAX,
                ..a
            },
            Cell { row: 1, ..a },
            Cell {
                column: u32::MAX,
                ..a
            },
            Cell { height: -1., ..a },
            Cell {
                guide: f32::NAN,
                ..a
            },
            Cell {
                width: f32::INFINITY,
                ..a
            },
        ] {
            assert!(!fixture().place(&mut [cell], &mut [0.; 3], &mut [Row::default()]));
        }
    }
}

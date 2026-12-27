//! Stream path geometry to the same managed instance buffer as other Metal draws.
use super::{InstanceBuffer, Path, PathRasterizationVertex, PathSprite, ScaledPixels};
use std::mem::{MaybeUninit, size_of};

/// Reserve all slots before the first write. An oversized draw will be retried
/// with a larger buffer. Never form a pointer past the end on the failed try.
fn slots<T>(
    buffer: &mut InstanceBuffer,
    offset: usize,
    count: usize,
) -> Option<(&mut [MaybeUninit<T>], usize)> {
    let end = offset.checked_add(count.checked_mul(size_of::<T>())?)?;
    if end > buffer.size {
        return None;
    }
    if count == 0 {
        return Some((&mut [], end));
    }
    // SAFETY: the CPU owns this managed buffer exclusively until submission.
    // The pool allocates buffer.size bytes. Metal returns a page-aligned base
    // and the renderer aligns each draw to 256 bytes. The range above is
    // disjoint from earlier draws, and may contain uninitialized storage.
    let start = unsafe { buffer.metal_buffer.contents().byte_add(offset) }.cast::<MaybeUninit<T>>();
    assert!(start.is_aligned());
    Some((unsafe { std::slice::from_raw_parts_mut(start, count) }, end))
}

pub(super) fn vertices(
    paths: &[Path<ScaledPixels>],
    buffer: &mut InstanceBuffer,
    offset: usize,
) -> Option<(usize, usize)> {
    let count = paths
        .iter()
        .try_fold(0usize, |n, path| n.checked_add(path.vertices.len()))?;
    let (mut out, end) = slots::<PathRasterizationVertex>(buffer, offset, count)?;
    for path in paths {
        let bounds = path.clipped_bounds();
        let (head, tail) = out.split_at_mut(path.vertices.len());
        for (slot, v) in head.iter_mut().zip(&path.vertices) {
            slot.write(PathRasterizationVertex {
                xy_position: v.xy_position,
                st_position: v.st_position,
                color: path.color,
                bounds,
            });
        }
        out = tail;
    }
    Some((count, end))
}

pub(super) fn sprites(
    paths: &[Path<ScaledPixels>],
    buffer: &mut InstanceBuffer,
    offset: usize,
) -> Option<(usize, usize)> {
    let Some((first, rest)) = paths.split_first() else {
        return Some((0, offset));
    };
    // Equal-order paths are disjoint. For mixed orders composite the union
    // once so the overlap of translucent paths doesn't get blended twice.
    let disjoint = first.order == paths.last().unwrap().order;
    let count = if disjoint { paths.len() } else { 1 };
    let (out, end) = slots::<PathSprite>(buffer, offset, count)?;
    if disjoint {
        for (slot, path) in out.iter_mut().zip(paths) {
            slot.write(PathSprite {
                bounds: path.clipped_bounds(),
            });
        }
    } else {
        let mut bounds = first.clipped_bounds();
        for path in rest {
            bounds = bounds.union(&path.clipped_bounds());
        }
        out[0].write(PathSprite { bounds });
    }
    Some((count, end))
}

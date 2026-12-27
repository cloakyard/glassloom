//! Stream path geometry to the same managed instance buffer as other Metal draws.
use super::{
    InstanceBuffer, Path, PathRasterizationStyle, PathRasterizationVertex, PathSprite, ScaledPixels,
};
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

/// The first stream holds geometry, the second one fill and clip per path.
/// Return the vertex count, the second binding offset and the end of both.
pub(super) fn vertices(
    paths: &[Path<ScaledPixels>],
    buffer: &mut InstanceBuffer,
    offset: usize,
) -> Option<(usize, usize, usize)> {
    if paths.is_empty() {
        return Some((0, offset, offset));
    }
    // The shader indexes both streams with 32-bit unsigned integers.
    u32::try_from(paths.len()).ok()?;
    let count = paths
        .iter()
        .try_fold(0usize, |n, path| n.checked_add(path.vertices.len()))?;
    u32::try_from(count).ok()?;
    let bytes = count.checked_mul(size_of::<PathRasterizationVertex>())?;
    let style_offset = offset.checked_add(bytes)?.checked_next_multiple_of(256)?;

    // Reserve the trailing stream first. If it fits, the preceding vertex
    // range fits too. A short buffer is retried without touching either.
    let (styles, end) = slots::<PathRasterizationStyle>(buffer, style_offset, paths.len())?;
    for (slot, path) in styles.iter_mut().zip(paths) {
        slot.write(PathRasterizationStyle {
            color: path.color,
            bounds: path.clipped_bounds(),
        });
    }

    let (mut out, _) = slots::<PathRasterizationVertex>(buffer, offset, count)?;
    for (index, path) in paths.iter().enumerate() {
        let (head, tail) = out.split_at_mut(path.vertices.len());
        for (slot, v) in head.iter_mut().zip(&path.vertices) {
            slot.write(PathRasterizationVertex {
                xy_position: v.xy_position,
                st_position: v.st_position,
                style_index: index as u32,
            });
        }
        out = tail;
    }
    Some((count, style_offset, end))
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

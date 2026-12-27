//! Pack one draw into the existing Metal instance buffer. A glass pass
//! selects quads from one 32-entry planning window. Other draws can be longer.
use std::mem::{size_of, size_of_val};

/// Check the entire draw before issuing any writes. The renderer retries a
/// frame with a larger buffer if this returns None.
#[inline]
pub(crate) fn upload<T>(
    quads: &[T],
    mask: Option<u32>,
    offset: usize,
    capacity: usize,
    mut write: impl FnMut(usize, &[T]),
) -> Option<(usize, usize)> {
    let count = match mask {
        None => quads.len(),
        Some(bits) => {
            if bits == 0 || (u32::BITS - bits.leading_zeros()) as usize > quads.len() {
                return None;
            }
            bits.count_ones() as usize
        }
    };
    let end = offset.checked_add(count.checked_mul(size_of::<T>())?)?;
    if end > capacity {
        return None;
    }
    if let Some(mut bits) = mask {
        let mut cursor = offset;
        while bits != 0 {
            let first = bits.trailing_zeros();
            let len = (bits >> first).trailing_ones() as usize;
            let run = &quads[first as usize..][..len];
            write(cursor, run);
            cursor += size_of_val(run);
            // Adding the lowest set bit clears the entire low run. AND
            // removes the carry, including when the run ends at bit 31.
            bits &= bits.wrapping_add(1 << first);
        }
        debug_assert_eq!(cursor, end);
    } else if count > 0 {
        write(offset, quads);
    }
    Some((count, end))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn all_short_masks_and_high_bits_match_individually_gathered_quads() {
        let source = std::array::from_fn::<_, 32, _>(|i| [i as u8; 224]);
        let mut buffer = [0xff; 32 * 224 + 2];
        for bits in (1..=u16::MAX as u32).chain([1 << 31, 0xffff_0000, 0xaaaa_aaaa, u32::MAX]) {
            let count = bits.count_ones() as usize;
            let end = 1 + count * 224;
            let mut writes = 0;
            buffer[end] = 0xff;
            let result = upload(&source, Some(bits), 1, end, |at, slice| {
                writes += 1;
                buffer[at..at + size_of_val(slice)].copy_from_slice(slice.as_flattened());
            });
            assert_eq!(result, Some((count, end)));
            assert_eq!(writes, (bits & !(bits << 1)).count_ones());
            assert_eq!([buffer[0], buffer[end]], [0xff; 2]);
            let mut expected = source
                .iter()
                .enumerate()
                .filter(|(i, _)| bits & (1 << i) != 0);
            for written in buffer[1..end].chunks_exact(224) {
                assert_eq!(written, expected.next().unwrap().1);
            }
            assert!(expected.next().is_none());
        }
    }

    #[test]
    fn rejected_uploads_never_write_partial_data() {
        let src = [[0u8; 224]; 12];
        for (mask, start, capacity) in [
            (Some(0), 0, usize::MAX),
            (Some(1 << 12), 0, usize::MAX),
            (Some(0x801), 256, 256 + 448 - 1),
            (Some(1), usize::MAX - 4, usize::MAX),
            (None, 256, 256 + size_of_val(&src) - 1),
        ] {
            assert!(upload(&src, mask, start, capacity, |_, _| panic!()).is_none());
        }
    }

    #[test]
    fn plain_batches_have_no_mask_length_limit() {
        let src = [1_u32; 73];
        let mut writes = 0;
        let cap = 256 + size_of_val(&src);
        let result = upload(&src, None, 256, cap, |at, run| {
            assert_eq!((at, run), (256, src.as_slice()));
            writes += 1;
        });
        assert_eq!(result, Some((src.len(), cap)));
        assert_eq!(writes, 1);
        assert_eq!(
            upload::<u32>(&[], None, 2, 2, |_, _| panic!()),
            Some((0, 2))
        );
    }
}

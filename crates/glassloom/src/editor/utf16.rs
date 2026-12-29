//! UTF-16 offsets used by platform selection, marked text and accessibility.
use std::ops::Range;

/// Number of UTF-16 code units, without constructing the encoding.
pub(super) fn len(text: &str) -> usize {
    if text.is_ascii() {
        return text.len();
    }
    count(text)
}

fn count(text: &str) -> usize {
    // Short selections usually fit in one word.
    if text.len() < 8 {
        return text.chars().map(char::len_utf16).sum();
    }
    // In valid UTF-8 every lead byte contributes one unit, or two for a
    // four-byte scalar. Continuations contribute none, even across chunks.
    // Bounded sums fit in u8 so the compiler can use narrow vector lanes.
    text.as_bytes()
        .chunks(96)
        .map(|chunk| {
            chunk
                .iter()
                .map(|&b| u8::from(!(0x80..0xc0).contains(&b)) + u8::from(b >= 0xf0))
                .sum::<u8>() as usize
        })
        .sum()
}

pub(super) fn units(text: &str, bytes: Range<usize>) -> Range<usize> {
    if text[..bytes.end].is_ascii() {
        return bytes;
    }
    let start = count(&text[..bytes.start]);
    start..start + count(&text[bytes])
}

// Return the first scalar boundary at or after the requested UTF-16 offset
// in both encodings. Offsets past the end clamp to the end.
fn advance(text: &str, offset: usize) -> (usize, usize) {
    let mut rest = text;
    let mut used = 0;
    // A scalar never uses more UTF-16 units than UTF-8 bytes. We can
    // therefore skip a whole prefix without passing the requested offset.
    while offset - used >= 16 && !rest.is_empty() {
        let (prefix, suffix) = rest.split_at(rest.floor_char_boundary(offset - used));
        used += len(prefix);
        rest = suffix;
    }
    let mut bytes = text.len() - rest.len();
    if used < offset {
        for c in rest.chars() {
            bytes += c.len_utf8();
            used += c.len_utf16();
            if used >= offset {
                break;
            }
        }
    }
    (bytes, used)
}

/// Resolve both endpoints in a forward scan. A surrogate interior rounds
/// forward, so the tail starts at the *adjusted* position.
pub(super) fn resolve(text: &str, range: Range<usize>) -> (Range<usize>, Range<usize>) {
    // Check only the requested prefix. The numeric UTF-16 offset can
    // fall inside a UTF-8 scalar, so inspect raw bytes before slicing.
    let end = range.end.max(range.start).min(text.len());
    if text.as_bytes()[..end].is_ascii() {
        let bytes = range.start.min(end)..end;
        return (bytes.clone(), bytes);
    }
    let (start, actual) = advance(text, range.start);
    if range.end <= actual {
        return (start..start, actual..actual);
    }
    let (width, units) = advance(&text[start..], range.end - actual);
    (start..start + width, actual..actual + units)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn count_every_scalar_across_chunk_boundaries() {
        let mut text = String::new();
        for c in (0..=char::MAX as u32).filter_map(char::from_u32) {
            text.push(c);
            if text.len() >= 4096 {
                assert_eq!(len(&text), text.encode_utf16().count());
                text.clear();
            }
        }
        assert_eq!(len(&text), text.encode_utf16().count());
        for padding in 0..96 {
            let mixed = format!("{}{}", "x".repeat(padding), "🌊🌊a".repeat(20));
            assert_eq!(len(&mixed), mixed.encode_utf16().count());
        }
    }

    #[test]
    fn offsets_round_forward_even_when_the_prefix_ends_inside_a_scalar() {
        for text in [
            "",
            "a🌊水",
            "e\u{301}👩🏾‍💻 אב\n🇩🇪",
            "水水水",
            "🌊",
            "plain ASCII",
        ] {
            let text = text.repeat(27);
            // One entry for each UTF-16 boundary. Inside a pair, use the
            // next complete scalar, as the platform input contract requires.
            let mut boundaries = vec![(0, 0)];
            for (index, c) in text.char_indices() {
                let next = (index + c.len_utf8(), boundaries.len() - 1 + c.len_utf16());
                boundaries.extend(std::iter::repeat_n(next, c.len_utf16()));
            }
            let last = boundaries.len() - 1;
            for start in (0..=last + 1).chain([usize::MAX]) {
                for end in [
                    0,
                    start,
                    start.saturating_add(1),
                    start.saturating_add(17),
                    last,
                    usize::MAX,
                ] {
                    let (a, u) = boundaries[start.min(last)];
                    let (b, v) = boundaries[end.max(start).min(last)];
                    assert_eq!(resolve(&text, start..end), (a..b, u..v));
                    assert_eq!(units(&text, a..b), u..v);
                }
            }
        }
    }
}

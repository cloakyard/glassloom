//! IMM reports buffer sizes in bytes, but caret positions in UTF-16 code units.
//! Keep the translation independent of the Win32 calls so it can be replayed.
use std::ops::Range;

pub(super) fn read_utf16(mut read: impl FnMut(&mut [u16]) -> i32) -> Option<String> {
    let bytes = usize::try_from(read(&mut [])).ok()?;
    if bytes % 2 != 0 {
        return None;
    }
    if bytes == 0 {
        return Some(String::new());
    }
    let mut buffer = vec![0u16; bytes / 2];
    let actual = usize::try_from(read(&mut buffer)).ok()?;
    // A failed second call must never masquerade as an empty composition.
    if actual == 0 || actual % 2 != 0 || actual > bytes {
        return None;
    }
    Some(String::from_utf16_lossy(&buffer[..actual / 2]))
}

#[derive(Debug, PartialEq)]
pub(super) enum Edit {
    Commit(String),
    Mark(String, Option<Range<usize>>),
    Cancel,
}

pub(super) fn edits(
    result: Option<String>,
    pending: Option<String>,
    cursor: Option<i32>,
) -> impl Iterator<Item = Edit> {
    // Some IMEs commit a prefix and immediately begin another conversion.
    // Finish the old mark first, or the new text will be overwritten.
    let commit = result.map(|text| {
        if text.is_empty() {
            Edit::Cancel
        } else {
            Edit::Commit(text)
        }
    });
    let mark = pending.and_then(|text| {
        if text.is_empty() {
            return commit.is_none().then_some(Edit::Cancel);
        }
        let selection = cursor
            .and_then(|index| usize::try_from(index).ok())
            .filter(|&index| index <= text.encode_utf16().count())
            .map(|index| index..index);
        Some(Edit::Mark(text, selection))
    });
    commit.into_iter().chain(mark)
}

// Physical client pixels. Round the exclusion rectangle outwards so that a
// fractional origin cannot put the first candidate over the last row of ink.
pub(super) fn exclusion(x: f32, y: f32, w: f32, h: f32, scale: f32) -> [i32; 4] {
    let left = (x * scale).floor() as i32;
    let top = (y * scale).floor() as i32;
    let right = ((x + w) * scale).ceil() as i32;
    let bottom = ((y + h) * scale).ceil() as i32;
    [left, top, right.max(left + 1), bottom.max(top + 1)]
}

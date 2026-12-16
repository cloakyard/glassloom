//! GPUI reports wrap locations in glyph order. A reversed run can return
//! decreasing offsets. Fit graphemes in document order, then shape each row.
use super::*;
use unicode_bidi::{BidiClass::*, Direction, Level, bidi_class, get_base_direction};
use unicode_linebreak::{BreakOpportunity, linebreaks};

pub(super) fn needs_logical_breaks(text: &str) -> bool {
    !text.is_ascii()
        && text
            .chars()
            .any(|c| matches!(bidi_class(c), R | AL | RLE | RLO | RLI | AN))
}

pub(super) fn direction_marks(text: &str, base: Option<Level>) -> (&'static str, &'static str) {
    let direction = get_base_direction(text);
    let rtl = base.map_or(direction == Direction::Rtl, |level| level.is_rtl());
    let start = match (rtl, direction) {
        (true, Direction::Ltr | Direction::Mixed) => "\u{200f}",
        (false, Direction::Rtl) => "\u{200e}",
        _ => "",
    };
    // Keep a final space inside the RTL run. Some shapers position
    // trailing whitespace outside the left edge of a line.
    let end = if rtl && text.ends_with(char::is_whitespace) {
        "\u{200f}"
    } else {
        ""
    };
    (start, end)
}

// End byte, estimated advance and legal line break after each grapheme.
struct Stop {
    end: usize,
    width: Pixels,
    allowed: bool,
    mandatory: bool,
}

fn stops(text: &str, advances: Vec<(usize, Pixels)>) -> Vec<Stop> {
    let mut breaks = linebreaks(text).peekable();
    advances
        .into_iter()
        .map(|(end, width)| {
            while breaks.next_if(|&(byte, _)| byte < end).is_some() {}
            let opportunity = breaks.next_if(|&(byte, _)| byte == end);
            Stop {
                end,
                width,
                allowed: opportunity.is_some(),
                mandatory: matches!(opportunity, Some((_, BreakOpportunity::Mandatory))),
            }
        })
        .collect()
}

fn fitting(stops: &[Stop], width: Pixels) -> usize {
    let mut used = px(0.);
    let mut last = 0;
    for (i, stop) in stops.iter().enumerate() {
        used += stop.width;
        if used > width {
            // Allow a single oversized grapheme to guarantee progress.
            return if last > 0 { last } else { i.max(1) };
        }
        if stop.mandatory {
            return i + 1;
        }
        if stop.allowed {
            last = i + 1;
        }
    }
    stops.len()
}

pub(super) fn paragraph(
    full: TextLine,
    text: &str,
    offset: usize,
    width: Pixels,
    shape: &mut impl FnMut(Range<usize>, Option<Level>) -> TextLine,
    rows: &mut Vec<Row>,
) {
    if !full.has_visual_order() || full.width <= width {
        rows.push(Row {
            range: offset..offset + text.len(),
            line: full,
        });
        return;
    }
    let level = if full.base_rtl {
        Level::rtl()
    } else {
        Level::ltr()
    };
    let stops = stops(text, full.into_advances());
    let mut remaining = stops.as_slice();
    let mut start = 0;
    while !remaining.is_empty() {
        let mut count = fitting(remaining, width);
        loop {
            let end = remaining[count - 1].end;
            let line = shape(start..end, Some(level));
            // Contextual forms and ligatures may change at the new edge.
            if line.width <= width || count == 1 {
                rows.push(Row {
                    range: offset + start..offset + end,
                    line,
                });
                start = end;
                remaining = &remaining[count..];
                break;
            }
            count = remaining[..count - 1]
                .iter()
                .rposition(|stop| stop.allowed)
                .map_or(count - 1, |n| n + 1);
        }
    }
}

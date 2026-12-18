//! Horizontal OpenType GDEF carets, in physical left-to-right order.
//! The glyph ID belongs to the resolved run, including any fallback face.
use super::*;
use read_fonts::{
    FontData, FontRead,
    tables::gdef::{CaretValue, Gdef},
    types::GlyphId,
};

pub(super) fn carets(
    system: &gpui::TextSystem,
    font: gpui::FontId,
    glyph: gpui::GlyphId,
    size: Pixels,
    width: Pixels,
    count: usize,
) -> Option<Vec<Pixels>> {
    let (id, table) = system.glyph_definition(font, glyph)?;
    let em = system.units_per_em(font);
    if em == 0 {
        return None;
    }
    coordinates(&table, id, size / em as f32, width, count)
}

fn coordinates(
    table: &[u8],
    glyph: u32,
    unit: Pixels,
    width: Pixels,
    count: usize,
) -> Option<Vec<Pixels>> {
    let gdef = Gdef::read(FontData::new(table)).ok()?;
    let list = gdef.lig_caret_list()?.ok()?;
    let index = list.coverage().ok()?.get(GlyphId::new(glyph))?;
    let lig = list.lig_glyphs().get(index as usize).ok()?;
    // Never split a grapheme or guess which subset of stops was intended.
    if lig.caret_count() as usize != count {
        return None;
    }
    let mut stops = Vec::with_capacity(count);
    let values = lig.caret_values();
    let mut previous = px(0.);
    for i in 0..count {
        let coordinate = match values.get(i).ok()? {
            CaretValue::Format1(v) => v.coordinate(),
            // Use the design coordinate without device or variation deltas.
            CaretValue::Format3(v) => v.coordinate(),
            // Format 2 needs an outline point from the rasterizer.
            CaretValue::Format2(_) => return None,
        };
        let x = unit * f32::from(coordinate);
        if !(previous < x && x < width) {
            return None;
        }
        stops.push(x);
        previous = x;
    }
    Some(stops)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reject_incomplete_or_out_of_bounds_carets_as_a_set() {
        // The installed library has no examples directory. Build one tiny
        // GDEF table with two design coordinates for glyph 6 (ffi).
        let words = [
            1u16, 0, 0, 0, 12, 0, // GDEF 1.0
            6, 1, 12, // LigCaretList
            1, 1, 6, // Coverage
            2, 6, 10, // LigGlyph
            1, 240, 1, 820, // CaretValue records
        ];
        let bytes = words
            .into_iter()
            .flat_map(u16::to_be_bytes)
            .collect::<Vec<_>>();
        let bytes = bytes.as_slice();
        let read = |data: &[u8], width: f32, count| coordinates(data, 6, px(1.), px(width), count);
        assert_eq!(read(bytes, 1200., 2), Some(vec![px(240.), px(820.)]));
        assert_eq!(read(bytes, 820., 2), None);
        assert_eq!(read(bytes, 1200., 1), None);
        for prefix in 0..bytes.len() {
            assert_eq!(read(&bytes[..prefix], 1200., 2), None);
        }
    }
}

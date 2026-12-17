use super::*;

fn column(key: &'static str) -> GlassTableColumn {
    GlassTableColumn::new(key, key, px(120.))
}

#[test]
fn numeric_sort_preserves_subtrees_ties_and_missing_cells() {
    let row = |id, n| GlassTableRow::new(id).number("n", n);
    let folder = GlassDisclosureTableRow::new(row(1, 14), [row(4, 31), row(5, 3)]);
    let data = GlassTableData::new(
        [column("n")],
        [folder.into(), GlassTableRow::new(2), row(3, 2), row(6, 2)],
    );
    let mut s = GlassTableState::default();
    s.set_expanded(1, true);
    s.sort_by("n", false);
    let ascending = data.visible_rows(&s);
    assert_eq!(*ascending, [3, 6, 1, 5, 4, 2]);
    s.select(Some(5));
    s.set_width("n", px(100.));
    assert!(Rc::ptr_eq(&ascending, &data.clone().visible_rows(&s)));
    s.sort_by("n", true);
    assert_eq!(*data.visible_rows(&s), [1, 4, 5, 3, 6, 2]);
    s.clear_sort();
    assert_eq!(*data.visible_rows(&s), [1, 4, 5, 2, 3, 6]);
    assert_eq!(s.current(), Some(5));
}

#[test]
fn collapse_preserves_hidden_selection_and_resumes_at_visible_ancestor() {
    let row = GlassTableRow::new;
    let nested = GlassDisclosureTableRow::new(row(7), [row(8)]);
    let root = GlassDisclosureTableRow::new(row(6), [nested.into()]);
    let data = GlassTableData::new([column("n")], [root.into(), row(9)]);
    let mut s = GlassTableState::default();
    s.set_expanded(6, true);
    s.set_expanded(7, true);
    s.select(Some(8));
    s.set_expanded(6, false);
    data.reconcile(&mut s);
    assert_eq!(s.current(), Some(8));
    assert_eq!(*data.visible_rows(&s), [6, 9]);
    for (key, id) in [
        ("left", 6),
        ("right", 6),
        ("down", 7),
        ("down", 8),
        ("left", 7),
    ] {
        s.navigate(&data, &data.visible_rows(&s), key, false, 3);
        assert_eq!(s.current(), Some(id));
    }
    let replacement = GlassTableData::new([column("n")], [row(6)]);
    replacement.reconcile(&mut s);
    assert_eq!(s.current(), None);
    assert!(s.selection().is_empty() && !s.is_expanded(6) && !s.is_expanded(7));
}

#[test]
fn ranges_follow_the_anchor_across_sort_and_toggles_remove_individual_rows() {
    let data = GlassTableData::new(
        [column("n")],
        (1..=10).map(|n| GlassTableRow::new(n).number("n", n as i64)),
    );
    let mut s = GlassTableState::default();
    s.select(Some(4));
    s.sort_by("n", true);
    let ids = data.visible_rows(&s);
    s.navigate(&data, &ids, "pageup", true, 4);
    assert_eq!(*s.selection(), [4, 5, 6, 7, 8].into());
    s.navigate(&data, &ids, "down", true, 4);
    assert!(data.select_row(&mut s, 6, GlassTableSelection::Toggle));
    assert_eq!(*s.selection(), [4, 5, 7].into());
    assert!(data.select_row(&mut s, 10, GlassTableSelection::Toggle));
    let replacement = GlassTableData::new(
        [column("n")],
        [GlassTableRow::new(5), GlassTableRow::new(7)],
    );
    replacement.reconcile(&mut s);
    assert_eq!(*s.selection(), [5, 7].into());
    assert_eq!(s.current(), Some(5));
    s.navigate(&replacement, &replacement.visible_rows(&s), "end", true, 4);
    assert_eq!(*s.selection(), [5, 7].into());
}

#[test]
fn resize_is_measured_from_the_press_and_preserves_hidden_preferences() {
    let data = GlassTableData::new(
        [
            GlassTableColumn::new("title", "Title", px(242.)).min_width(px(154.)),
            GlassTableColumn::new("genre", "Genre", px(172.)).min_width(px(114.)),
            GlassTableColumn::new("count", "Tracks", px(109.)).min_width(px(84.)),
        ],
        [],
    );
    let mut s = GlassTableState::default();
    let start = data.fit(&s, px(523.));
    let widths = |s: &GlassTableState| {
        data.fit(s, px(523.))
            .iter()
            .map(|c| f32::from(c.width))
            .collect::<Vec<_>>()
    };
    s.resize(&data, &start, 0, px(500.));
    assert_eq!(widths(&s), [325., 114., 84.]);
    s.resize(&data, &start, 0, px(36.));
    assert_eq!(widths(&s), [278., 161., 84.]);
    let second_press = data.fit(&s, px(523.));
    s.resize(&data, &second_press, 0, px(-36.));
    assert_eq!(widths(&s), [242., 161., 120.]);
    s.set_column_visible("genre", false);
    assert_eq!(widths(&s), [242., 281.]);
    let hidden = data.fit(&s, px(523.));
    s.resize(&data, &hidden, 0, px(-120.));
    assert_eq!(widths(&s), [154., 369.]);
    s.set_column_visible("genre", true);
    assert_eq!(widths(&s), [154., 161., 208.]);
    s.reset_widths();
    assert_eq!(widths(&s), [242., 172., 109.]);
}

#[test]
#[should_panic(expected = "duplicate table row 2")]
fn row_ids_cannot_alias_a_closed_branch() {
    let folder = GlassDisclosureTableRow::new(GlassTableRow::new(1), [GlassTableRow::new(2)]);
    GlassTableData::new([column("n")], [folder.into(), GlassTableRow::new(2)]);
}

#[test]
fn a_second_view_cannot_cancel_a_drag_by_reading_the_same_snapshot() {
    let row = GlassTableRow::new;
    let folder = GlassDisclosureTableRow::new(row(1), [row(2)]);
    let data = GlassTableData::new([column("n")], [folder.into(), row(3)]);
    let state = GlassTableState::default();
    let initial = data.visible_rows(&state);
    let drag = Drag::Row(RowDrag::new(
        data.clone(),
        initial,
        1,
        Layout::new(GlassRowSize::Desktop, px(264.)),
        px(80.),
        px(0.),
    ));
    let mut other = state.clone();
    other.set_expanded(1, true);
    let expanded = data.visible_rows(&other);
    let restored = data.visible_rows(&state);
    assert!(drag.valid(&data, &restored, &[], true));
    assert!(!drag.valid(&data, &expanded, &[], true));
    assert!(!drag.valid(&data, &restored, &[], false));
    let replacement = GlassTableData::new([column("n")], [row(1), row(3)]);
    assert!(!drag.valid(&replacement, &replacement.visible_rows(&state), &[], true));
}

#[test]
fn catching_a_fling_keeps_the_same_thumb_height_and_reaches_both_ends() {
    let layout = Layout::new(GlassRowSize::Touch, px(269.));
    let body = px(269. - layout.header - TOP);
    let limit = layout.limit(20, body);
    for (scale, height) in [(1., 60.), (1.25, 75.), (1.5, 90.), (2., 120.)] {
        let raster = |y: Pixels| f32::from(y * scale).round();
        let mut previous = 0.;
        for i in 0..=1000 {
            let offset = limit * (i as f32 / 1000.);
            let thumb = layout.thumb(body, limit, offset, scale).unwrap();
            let top = raster(thumb.top);
            let bottom = raster(thumb.top + thumb.height);
            assert_eq!(bottom - top, height, "{scale} at {i}");
            assert!(top >= previous);
            if i == 0 {
                assert_eq!(top, raster(px(47.)));
                assert_eq!(
                    raster(thumb.top + thumb.travel + thumb.height),
                    raster(px(266.))
                );
            }
            if i == 1000 {
                assert_eq!(bottom, raster(px(266.)));
            }
            previous = top;
        }
    }
}

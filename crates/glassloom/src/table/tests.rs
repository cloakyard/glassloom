use super::*;

fn column(key: &'static str) -> GlassTableColumn {
    GlassTableColumn::new(key, key, px(120.))
}

#[test]
fn visibility_shares_device_pixels_and_respects_width_limits() {
    let data = GlassTableData::new(
        [
            GlassTableColumn::new("title", "Title", px(242.)).max_width(px(334.)),
            GlassTableColumn::new("genre", "Genre", px(161.)),
            GlassTableColumn::new("tracks", "Tracks", px(120.)).max_width(px(194.)),
        ],
        [],
    );
    for (scale, title) in [(1., 248.), (1.25, 248.2), (1.5, 248.33333), (2., 248.5)] {
        let mut state = GlassTableState::default();
        let toggle =
            |s: &mut GlassTableState| data.toggle_column_at_scale(s, "genre", px(560.), scale);
        assert!(toggle(&mut state));
        assert_eq!(state.width("tracks"), Some(px(194.)));
        assert_eq!(state.width("title"), Some(px(329.)));
        assert!(toggle(&mut state));
        let widths = data.fit(&state, px(523.));
        assert!((f32::from(widths[0].width) - title).abs() < 0.0001);
        assert_eq!(widths[1].width, px(161.));
        assert_eq!(widths.iter().map(|s| f32::from(s.width)).sum::<f32>(), 523.);
    }
    for scale in [0., -1., f32::INFINITY, f32::NAN] {
        let mut state = GlassTableState::default();
        assert!(!data.toggle_column_at_scale(&mut state, "genre", px(560.), scale));
        assert!(state.column_visible("genre"));
        assert_eq!(state.width("title"), None);
    }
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
fn collapsed_manual_projection_preserves_held_rows_across_moves() {
    let row = GlassTableRow::new;
    let folder = GlassDisclosureTableRow::new(row(1), [row(4)]);
    let mut data = GlassTableData::new([column("name")], [folder.into(), row(2), row(3)]);
    let mut state = GlassTableState::default();
    let initial = data.visible_rows(&state);
    state.set_expanded(1, true);
    let expanded = data.visible_rows(&state);
    state.set_expanded(1, false);
    assert!(Rc::ptr_eq(&initial, &data.visible_rows(&state)));
    assert!(data.move_to_start(3));
    assert_eq!(*initial, [1, 2, 3]);
    assert_eq!(*expanded, [1, 4, 2, 3]);
    assert_eq!(*data.visible_rows(&state), [3, 1, 2]);
    state.set_expanded(1, true);
    assert_eq!(*data.visible_rows(&state), [3, 1, 4, 2]);
}

#[test]
fn sort_keys_preserve_manual_ties_missing_values_and_nested_groups() {
    let row = GlassTableRow::new;
    let label = |id, title: &'static str| row(id).text("k", title);
    let nested = GlassDisclosureTableRow::new(label(3, "a"), [row(7)]);
    let folder = GlassDisclosureTableRow::new(
        label(9, "a"),
        [
            row(6),
            label(2, "a"),
            row(1).number("k", 5),
            nested.into(),
            row(4),
        ],
    );
    let mut data = GlassTableData::new(
        [column("k"), column("other").sortable(false)],
        [
            row(10),
            label(8, "a"),
            folder.into(),
            row(5).number("k", -2),
        ],
    );
    assert!(data.move_to_start(9));
    let mut state = GlassTableState::default();
    state.set_expanded(9, true);
    state.set_expanded(3, true);
    state.sort_by("k", false);
    let ascending = data.visible_rows(&state);
    state.sort_by("k", true);
    let descending = data.visible_rows(&state);
    state.sort_by("other", false);
    assert_eq!(*data.visible_rows(&state), [9, 6, 2, 1, 3, 7, 4, 10, 8, 5]);
    assert_eq!(*ascending, [5, 9, 1, 2, 3, 7, 6, 4, 8, 10]);
    assert_eq!(*descending, [9, 2, 3, 7, 1, 6, 4, 8, 5, 10]);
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
fn navigation_rechecks_both_positions_across_shared_orders_and_reordering() {
    let mut data = GlassTableData::new(
        [column("n")],
        [91, 4, 28, 15].map(|id| GlassTableRow::new(id).number("n", id as i64)),
    );
    let mut a = GlassTableState::default();
    let mut b = GlassTableState::default();
    a.select(Some(28));
    b.sort_by("n", false);
    b.select(Some(4));
    let step = |table: &GlassTableData, state: &mut GlassTableState, key, shift| {
        state.navigate(table, &table.visible_rows(state), key, shift, 2)
    };
    assert_eq!(step(&data, &mut a, "up", true), Some(1));
    assert_eq!(*a.selection(), [4, 28].into());
    assert_eq!(step(&data, &mut b, "down", true), Some(1));
    assert_eq!(*b.selection(), [4, 15].into());
    // Same index, different IDs in each view. Both the end and start of
    // this selection must be found in a's original manual order.
    assert_eq!(step(&data, &mut a, "up", true), Some(0));
    assert_eq!(*a.selection(), [4, 28, 91].into());
    let old = data.clone();
    assert!(data.move_to_start(15));
    assert_eq!(step(&data, &mut a, "down", true), Some(2));
    assert_eq!(*a.selection(), [4, 28].into());
    assert_eq!(step(&old, &mut a, "up", true), Some(0));
    assert_eq!(*a.selection(), [4, 28, 91].into());
}

#[test]
fn a_hidden_anchor_restarts_the_range_even_after_an_absolute_jump() {
    let row = GlassTableRow::new;
    let folder = GlassDisclosureTableRow::new(row(1), [row(2), row(3), row(4)]);
    let data = GlassTableData::new([column("n")], [folder.into(), row(5)]);
    let mut state = GlassTableState::default();
    state.set_expanded(1, true);
    state.select(Some(4));
    let ids = data.visible_rows(&state);
    assert_eq!(state.navigate(&data, &ids, "end", true, 2), Some(4));
    assert_eq!(*state.selection(), [4, 5].into());
    state.set_expanded(1, false);
    let ids = data.visible_rows(&state);
    assert_eq!(state.navigate(&data, &ids, "home", true, 2), Some(0));
    assert_eq!(*state.selection(), [1].into());
    assert_eq!(state.current(), Some(1));
    assert_eq!(state.navigate(&data, &ids, "end", true, 2), Some(1));
    assert_eq!(*state.selection(), [1, 5].into());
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

#[test]
fn sibling_moves_match_removal_and_insertion_at_every_gap() {
    use GlassTableMoveDirection::*;
    let row = GlassTableRow::new;
    let ids = [7, 4, 12, 8, 5, 2];
    let branch = GlassDisclosureTableRow::new(row(4), [row(40)]);
    let folder = GlassDisclosureTableRow::new(
        row(20),
        [row(7), branch.into(), row(12), row(8), row(5), row(2)],
    );
    let data = GlassTableData::new([column("n")], [folder.into(), row(30)]);
    for mask in 1..(1 << ids.len()) {
        let mut state = GlassTableState::default();
        state.set_expanded(20, true);
        state.set_expanded(4, true);
        let (selected, rest): (Vec<_>, Vec<_>) = ids
            .into_iter()
            .partition(|id| mask & (1 << ids.iter().position(|v| v == id).unwrap()) != 0);
        for &id in selected.iter().rev() {
            assert!(data.select_row(&mut state, id, GlassTableSelection::Add));
        }
        if rest.is_empty() {
            assert_eq!(data.selection_position(&state), None);
            assert!(data.group_drag(&state).is_none());
            continue;
        }
        let current = ids
            .windows(selected.len())
            .position(|w| w == selected)
            .map(|i| i + 1);
        assert_eq!(
            data.selection_position(&state),
            Some(GlassTablePosition {
                parent: Some(20),
                current,
                max_start: rest.len() + 1
            })
        );
        assert!(data.selection_move_to(&state, 0).is_none());
        assert!(data.selection_move_to(&state, rest.len() + 2).is_none());
        for (direction, delta) in [(Up, -1), (Down, 1)] {
            assert_eq!(
                data.adjacent_selection_move(&state, direction),
                current.and_then(
                    |p| data.selection_move_to(&state, p.checked_add_signed(delta).unwrap())
                )
            );
        }
        let drag = data.group_drag(&state).unwrap();
        assert_eq!(drag.rows, selected);
        let original = data.visible_rows(&state);
        for gap in 0..=ids.len() {
            let index = ids[..gap]
                .iter()
                .filter(|id| !selected.contains(id))
                .count();
            let mut expected = rest.clone();
            expected.splice(index..index, selected.iter().copied());
            let request = data.selection_move_to(&state, index + 1);
            assert_eq!(
                drag.anchor(ids.get(gap).copied()),
                request.as_ref().map(|m| m.before)
            );
            if expected == ids {
                assert!(request.is_none());
                continue;
            }
            let mut request = request.unwrap();
            assert_eq!(request.rows, selected);
            assert_eq!(request.before, rest.get(index).copied());
            expected.insert(0, 20);
            expected.insert(expected.iter().position(|&id| id == 4).unwrap() + 1, 40);
            expected.push(30);
            // Host commands can enumerate the selection backwards. Both
            // orders must preserve sibling order and the old projection.
            for _ in 0..2 {
                let mut moved = data.clone();
                assert!(moved.move_rows(request.clone()));
                let projection = moved.visible_rows(&state);
                assert_eq!(*projection, expected);
                assert!(!moved.move_rows(request.clone()));
                assert!(Rc::ptr_eq(&projection, &moved.visible_rows(&state)));
                assert!(Rc::ptr_eq(&original, &data.visible_rows(&state)));
                request.rows.reverse();
            }
        }
    }
}

#[test]
fn mixed_hidden_and_stale_selections_never_move_a_subset() {
    let row = GlassTableRow::new;
    let folder = GlassDisclosureTableRow::new(row(1), [row(2), row(3), row(4)]);
    let mut data = GlassTableData::new([column("n")], [folder.into(), row(5), row(6), row(7)]);
    let mut s = GlassTableState::default();
    s.set_expanded(1, true);
    s.select(Some(2));
    data.select_row(&mut s, 3, GlassTableSelection::Add);
    let request = data.selection_move_to(&s, 2).unwrap();
    s.set_expanded(1, false);
    assert!(data.selection_position(&s).is_none());
    s.set_expanded(1, true);
    s.sort_by("n", false);
    assert!(data.selection_move_to(&s, 2).is_none());
    s.clear_sort();
    data.select_row(&mut s, 5, GlassTableSelection::Add);
    assert!(data.group_drag(&s).is_none());
    s.select(Some(99));
    data.select_row(&mut s, 5, GlassTableSelection::Add);
    assert!(data.selection_position(&s).is_none());
    let original = data.visible_rows(&s);
    for (rows, parent, before) in [
        (vec![], None, None),
        (vec![5, 5], None, None),
        (vec![5, 99], None, None),
        (vec![5, 2], None, None),
        (vec![5, 6], Some(1), None),
        (vec![5, 6], None, Some(6)),
        (vec![7, 5], None, Some(7)),
        (vec![6, 5], None, Some(7)),
        (vec![6, 5, 6], None, None),
        (vec![5, 6], None, Some(2)),
        (vec![5, 6], None, Some(99)),
    ] {
        assert!(!data.move_rows(GlassTableGroupMove {
            rows,
            parent,
            before
        }));
        assert!(Rc::ptr_eq(&original, &data.visible_rows(&s)));
    }
    assert!(data.move_rows(request));
    assert_eq!(*data.visible_rows(&s), [1, 4, 2, 3, 5, 6, 7]);
}

#[test]
fn moved_group_reveals_both_ends_or_keeps_the_cursor_when_too_tall() {
    let row = GlassTableRow::new;
    let folder = GlassDisclosureTableRow::new(row(2), [row(3), row(4)]);
    let data = GlassTableData::new([column("n")], [row(1), folder.into(), row(5), row(6)]);
    let mut state = GlassTableState::default();
    let layout = Layout::new(GlassRowSize::default(), px(264.));
    let target = |state: &GlassTableState, body, offset| {
        let ids = data.visible_rows(state);
        let cursor = ids
            .iter()
            .position(|id| Some(*id) == state.current())
            .unwrap();
        layout.move_target(&ids, state, cursor, px(body), px(offset))
    };
    state.select(Some(2));
    data.select_row(&mut state, 5, GlassTableSelection::Add);
    assert_eq!(target(&state, 48., 40.), 1);
    state.set_expanded(2, true);
    assert_eq!(target(&state, 96., 40.), 1);
    assert_eq!(target(&state, 95., 40.), 4);
    state.select(Some(5));
    data.select_row(&mut state, 2, GlassTableSelection::Add);
    assert_eq!(target(&state, 96., 0.), 4);
    assert_eq!(target(&state, 95., 0.), 1);
}

#[test]
fn fitted_columns_follow_preferences_and_width_independently_of_row_state() {
    let data = GlassTableData::new(
        ["a", "b", "c", "d"].map(column),
        [GlassTableRow::new(1), GlassTableRow::new(2)],
    );
    let mut state = GlassTableState::default();
    let width = px(480.);
    let original = data.fitted_columns(&state, width);
    state.select(Some(2));
    state.set_expanded(1, true);
    state.sort_by("a", true);
    assert!(Rc::ptr_eq(
        &original,
        &data.clone().fitted_columns(&state, width)
    ));
    let saved = state.clone();
    state.set_width("a", px(144.));
    let adjusted = data.fitted_columns(&state, width);
    assert_eq!(adjusted[0].width, px(144.));
    assert_eq!(adjusted[3].width, px(96.));
    assert_eq!(original[0].width, px(120.));
    assert_eq!(saved.width("a"), None);
    let wider = data.fitted_columns(&state, px(480.5));
    assert_eq!(wider[3].width, px(96.5));
    assert_eq!(adjusted[3].width, px(96.));

    // A second view of the same source can hide and reorder independently.
    let mut other = state.clone();
    other.set_column_visible("b", false);
    assert_eq!(data.fitted_columns(&other, width).len(), 3);
    assert!(data.move_column(&mut other, "d", 1));
    let reordered = data.fitted_columns(&other, width);
    assert_eq!(reordered[0].index, 3);
    assert_eq!(reordered[1].width, px(144.));
    assert_eq!(*data.fitted_columns(&state, width), *adjusted);
    assert_eq!(*data.fitted_columns(&other, width), *reordered);
    other.reset_column_order();
    other.set_column_visible("b", true);
    assert_eq!(*data.fitted_columns(&other, width), *adjusted);
    other.reset_widths();
    assert_eq!(*data.fitted_columns(&other, width), *original);
    assert_eq!(saved, other);
    assert!(Rc::ptr_eq(
        &data.fitted_columns(&saved, width),
        &data.fitted_columns(&other, width)
    ));
}

#[test]
fn fitted_columns_keep_schema_order_for_new_keys_in_both_sort_paths() {
    let replacement = GlassTableData::new(["new", "b", "a", "extra", "c"].map(column), []);
    for count in [3, 6, 7, 8] {
        let keys = ["a", "b", "c", "d", "e", "f", "g", "h"];
        let original = GlassTableData::new(keys[..count].iter().copied().map(column), []);
        let mut state = GlassTableState::default();
        original.restore_column_order(&mut state, keys.iter().rev());
        for key in ["b", "d", "e", "f", "g", "h"] {
            state.set_column_visible(key, false);
        }
        let slots = replacement.fitted_columns(&state, px(490.));
        let order: Vec<_> = slots.iter().map(|s| (s.index, s.width)).collect();
        // Fit spare width to the final *declared* column before moving it.
        assert_eq!(
            order,
            [(4, px(130.)), (2, px(120.)), (0, px(120.)), (3, px(120.))]
        );
        replacement.reconcile(&mut state);
        assert_eq!(*slots, *replacement.fitted_columns(&state, px(490.)));
    }
}

#[test]
fn resizing_a_cached_layout_preserves_the_drag_origin_and_cancelled_widths() {
    let data = GlassTableData::new(["a", "b", "c"].map(column), []);
    let mut state = GlassTableState::default();
    state.set_width("b", px(110.));
    let original = state.widths().clone();
    let width = px(360.);
    let initial = data.fitted_columns(&state, width);
    let saved = state.clone();
    state.resize(&data, &initial, 0, px(22.));
    let dragged = data.fitted_columns(&state, width);
    assert_eq!(dragged[0].width, px(142.));
    assert_eq!(initial[0].width, px(120.));
    assert_eq!(saved.widths(), &original);
    assert_eq!(
        data.column_width_range(&state, "a", width + px(LEFT + RIGHT))
            .unwrap()
            .current,
        px(142.)
    );
    state.widths_mut().clone_from(&original);
    assert_eq!(state, saved);
    assert_eq!(*initial, *data.fitted_columns(&state, width));
    assert_eq!(dragged[0].width, px(142.));
}

#[test]
fn column_preferences_survive_hidden_keys_and_schema_changes() {
    let data = GlassTableData::new(
        [column("name"), column("price"), column("qty"), column("id")],
        [GlassTableRow::new(1)],
    );
    let mut s = GlassTableState::default();
    s.set_column_visible("price", false);
    s.set_width("price", px(93.));
    let initial = s.clone();
    for (key, to) in [
        ("gone", 1),
        ("price", 2),
        ("qty", 2),
        ("id", 0),
        ("name", 4),
    ] {
        assert!(!data.move_column(&mut s, key, to));
        assert!(s == initial);
    }
    assert!(data.move_column(&mut s, "name", 3));
    assert_eq!(data.column_order(&s), ["qty", "price", "id", "name"]);
    assert!(data.move_column(&mut s, "id", 1));
    let saved = data.column_order(&s);
    assert_eq!(saved, ["id", "price", "qty", "name"]);

    let replacement = GlassTableData::new(
        [
            column("name"),
            column("sku"),
            column("price"),
            column("id"),
            column("units"),
        ],
        [GlassTableRow::new(1)],
    );
    replacement.reconcile(&mut s);
    let mut restored = GlassTableState::default();
    replacement.restore_column_order(&mut restored, saved.iter().chain(saved.iter()));
    assert_eq!(
        replacement.column_order(&s),
        replacement.column_order(&restored)
    );
    assert_eq!(
        replacement.column_order(&s),
        ["id", "price", "name", "sku", "units"]
    );
    s.reset_column_order();
    assert_eq!(
        replacement.column_order(&s),
        ["name", "sku", "price", "id", "units"]
    );
    assert!(!s.column_visible("price"));
    assert_eq!(s.width("price"), Some(px(93.)));
}

#[test]
fn fitted_columns_move_with_widths_without_reordering_the_rows() {
    let data = GlassTableData::new(
        [column("a"), column("b"), column("c")],
        [
            GlassTableRow::new(1).number("b", 8),
            GlassTableRow::new(2).number("b", 2),
        ],
    );
    let mut state = GlassTableState::default();
    state.set_width("b", px(140.));
    state.select(Some(1));
    state.sort_by("b", false);
    let rows = data.visible_rows(&state);
    let before = data.fit(&state, px(430.));
    assert!(data.move_column(&mut state, "a", 3));
    let after = data.fit(&state, px(430.));
    assert_eq!(after, [before[1], before[2], before[0]]);
    assert_eq!(state.width("b"), Some(px(140.)));
    assert_eq!(state.current(), Some(1));
    assert!(Rc::ptr_eq(&rows, &data.visible_rows(&state)));
    assert_eq!(*rows, [2, 1]);
    assert_eq!(state.sort(), Some(("b", false)));
}

#[test]
fn exact_widths_match_divider_travel_and_preserve_host_state_on_rejection() {
    let data = GlassTableData::new(
        [
            column("title").min_width(px(64.)).max_width(px(240.)),
            column("genre").min_width(px(100.)).max_width(px(135.)),
            column("tracks").min_width(px(96.)).max_width(px(130.)),
        ],
        [GlassTableRow::new(1)],
    );
    let mut state = GlassTableState::default();
    state.select(Some(1));
    state.sort_by("genre", false);
    let total = px(397.);
    let before = data.fit(&state, px(360.));
    let range = data.column_width_range(&state, "title", total).unwrap();
    assert_eq!(
        (range.min, range.current, range.max),
        (px(95.), px(120.), px(164.))
    );
    for delta in [-500., -18.25, 44., 500.] {
        let drag = Slot::resized(&before, 0, px(delta));
        let mut edited = state.clone();
        assert!(data.resize_column(&mut edited, "title", drag[0].width, total));
        assert_eq!(data.fit(&edited, px(360.)), drag);
        assert_eq!(edited.current(), Some(1));
        assert_eq!(edited.sort(), Some(("genre", false)));
    }
    let initial = state.clone();
    for value in [94.99, 120., 164.01, f32::NAN, f32::INFINITY] {
        assert!(!data.resize_column(&mut state, "title", px(value), total));
    }
    for key in ["tracks", "unknown"] {
        assert_eq!(data.column_width_range(&state, key, total), None);
        assert!(!data.resize_column(&mut state, key, px(115.), total));
    }
    assert!(state == initial);
    let fixed = data.column_width_range(&state, "title", px(297.)).unwrap();
    assert_eq!((fixed.min, fixed.max), (px(64.), px(64.)));
    assert!(!data.resize_column(&mut state, "title", px(65.), px(297.)));
    assert!(state == initial);
}

#[test]
fn exact_widths_resolve_the_live_divider_by_key_after_hiding_and_moving() {
    let data = GlassTableData::new([column("a"), column("b"), column("c")], []);
    let mut state = GlassTableState::default();
    state.set_width("b", px(128.));
    state.set_column_visible("b", false);
    assert!(data.move_column(&mut state, "c", 1));
    assert!(!data.resize_column(&mut state, "a", px(95.), px(277.)));
    assert!(!data.resize_column(&mut state, "b", px(95.), px(277.)));
    assert!(data.resize_column(&mut state, "c", px(154.5), px(277.)));
    assert_eq!(state.width("b"), Some(px(128.)));
    assert_eq!(state.width("a"), Some(px(85.5)));
    assert_eq!(state.width("c"), Some(px(154.5)));
    assert_eq!(data.column_order(&state), ["c", "b", "a"]);
}

#[test]
fn snapshots_share_unchanged_rows_and_isolate_edits_during_drags() {
    use GlassTableSelection::*;
    let row = GlassTableRow::new;
    let data = GlassTableData::new(
        [column("n")],
        (0..256).map(|i| GlassDisclosureTableRow::new(row(2 * i), [row(2 * i + 1)]).into()),
    );
    let build = || {
        let mut state = GlassTableState::default();
        for id in (0..512).step_by(2) {
            state.set_expanded(id, true);
        }
        state.select(Some(0));
        assert!(data.select_row(&mut state, 511, Range));
        state
    };
    let host = build();
    let ids = data.visible_rows(&host);
    let restored = build();
    assert!(!std::ptr::eq(host.selection(), restored.selection()));
    assert!(host.same_selection(&restored));
    assert_eq!(host, restored);
    let mut live = host.clone();
    live.set_width("n", px(111.));
    live.set_expanded(50, true);
    data.reconcile(&mut live);
    assert!(data.select_row(&mut live, 51, Add));
    assert!(std::ptr::eq(host.selection(), live.selection()));
    assert!(Rc::ptr_eq(&ids, &data.visible_rows(&live)));
    assert_ne!(live, host);

    assert!(data.select_row(&mut live, 51, Toggle));
    assert!(!host.same_selection(&live));
    assert!(host.selection().contains(&51));
    assert!(!live.selection().contains(&51));
    live.set_expanded(50, false);
    assert!(host.is_expanded(50));
    assert!(!data.select_row(&mut live, 51, Add));
    assert_eq!(data.visible_rows(&live).len(), 511);
    assert_eq!(data.visible_rows(&host).len(), 512);
    assert!(data.select_row(&mut live, 52, Range));
    assert_eq!(*live.selection(), [52].into());
    assert!(data.select_row(&mut live, 54, AddRange));
    assert_eq!(*live.selection(), [52, 53, 54].into());
    assert!(data.select_row(&mut live, 53, Remove));
    assert_eq!(*live.selection(), [52, 54].into());

    let mut replaced = host.clone();
    let replacement = GlassTableData::new([column("n")], [row(0)]);
    replacement.reconcile(&mut replaced);
    assert_eq!(*replaced.selection(), [0].into());
    assert!(!replaced.is_expanded(0));
    assert_eq!(replaced.current(), Some(0));
    assert_eq!(host.selection().len(), 512);
    assert_eq!(host.current(), Some(511));
    assert!(host.is_expanded(0));
}

#[test]
fn deleting_the_last_selected_row_uses_display_order_then_the_parent() {
    let row = |id| GlassTableRow::new(id).number("n", id as i64);
    let snapshot = |children: &[usize]| {
        let folder = GlassDisclosureTableRow::new(row(1), children.iter().copied().map(row));
        GlassTableData::new([column("n")], [folder.into(), row(5)])
    };
    let mut state = GlassTableState::default();
    state.sort_by("n", true);
    state.set_expanded(1, true);
    state.select(Some(3));
    let old = snapshot(&[2, 3, 4]);
    let next = snapshot(&[2, 4]);
    next.reconcile_after_removal(&old, &mut state);
    assert_eq!(state.current(), Some(2));
    let previous = snapshot(&[4]);
    previous.reconcile_after_removal(&next, &mut state);
    assert_eq!(state.current(), Some(4));
    let empty = snapshot(&[]);
    empty.reconcile_after_removal(&previous, &mut state);
    assert_eq!(state.current(), Some(1));
    assert!(!state.is_expanded(1));
    let none = GlassTableData::new([column("n")], []);
    none.reconcile_after_removal(&empty, &mut state);
    assert_eq!(state.current(), None);
}

#[test]
fn deletion_preserves_other_members_and_never_replaces_an_empty_selection() {
    let row = GlassTableRow::new;
    let folder = GlassDisclosureTableRow::new(row(2), [row(3)]);
    let old = GlassTableData::new([column("n")], [row(1), folder.into(), row(4)]);
    let next = GlassTableData::new([column("n")], [row(1), row(4)]);
    let mut state = GlassTableState::default();
    next.reconcile_after_removal(&old, &mut state);
    assert!(state.selection().is_empty());
    state.set_expanded(2, true);
    state.select(Some(3));
    let mut multi = state.clone();
    multi.select(Some(1));
    old.select_row(&mut multi, 3, GlassTableSelection::Add);
    next.reconcile_after_removal(&old, &mut multi);
    assert_eq!(multi.selection(), &[1].into());
    assert_eq!(multi.current(), Some(1));
    next.reconcile_after_removal(&old, &mut state);
    assert_eq!(state.current(), Some(4));
    assert_eq!(state.selection(), &[4].into());
}

#[test]
fn collapsed_ancestors_share_one_visible_cursor_and_keep_the_hidden_selection() {
    let row = GlassTableRow::new;
    let inner = GlassDisclosureTableRow::new(row(2), [row(3)]);
    let outer = GlassDisclosureTableRow::new(row(1), [inner.into()]);
    let data = GlassTableData::new([column("n")], [outer.into(), row(4)]);
    let mut state = GlassTableState::default();
    state.select(Some(3));
    assert_eq!(data.visible_current(&state), Some(1));
    state.set_expanded(1, true);
    assert_eq!(data.visible_current(&state), Some(2));
    state.set_expanded(2, true);
    assert_eq!(data.visible_current(&state), Some(3));
    state.set_expanded(1, false);
    assert_eq!(state.current(), Some(3));
    assert_eq!(data.visible_current(&state), Some(1));
    let mut moving = state.clone();
    moving.navigate(&data, &data.visible_rows(&state), "down", false, 4);
    assert_eq!(moving.current(), Some(4));
    let next = GlassTableData::new([column("n")], [row(1), row(4)]);
    next.reconcile_after_removal(&data, &mut state);
    assert!(state.selection().is_empty());
    assert_eq!(next.visible_current(&state), None);
}

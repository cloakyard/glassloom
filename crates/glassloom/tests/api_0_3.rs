//! Consumer checks for shared 0.3 controls and app-owned actions.
use glassloom::{GlassMenu, gpui::IntoElement};

fn element(_: impl IntoElement) {}

#[test]
fn status_commands_can_be_invalidated_by_the_provider_without_a_window() {
    use glassloom::{GlassMenuBarExtra, gpui::App};
    let _: fn(&GlassMenuBarExtra, &mut App) = GlassMenuBarExtra::invalidate_commands;
}

#[test]
fn nested_menu_commands() {
    fn weight(m: glassloom::GlassMenuItems) -> glassloom::GlassMenuItems {
        m.item("Fine", |_, _| {})
            .disabled_item("Medium")
            .separator()
            .item("Heavy", |_, _| {})
    }
    element(
        GlassMenu::new("layers", "Layers")
            .submenu("Style", |m| m.submenu("Weight", weight))
            .submenu_delay(Some(std::time::Duration::from_millis(170)))
            .opaque_backdrop(glassloom::gpui::rgb(0x388fa3))
            .strength(0.35)
            .opaque(false),
    );
}

#[test]
fn menu_accessories_follow_the_same_saved_appearance_profile() {
    use glassloom::{
        GlassParameter::MenuPanelRadius,
        GlassProfiles,
        gpui::{WindowAppearance::*, rgb},
    };
    let profile: GlassProfiles = "glassloom-calibration-v2\nmenu.panel.radius=7\n\
        light.menu.opaque.closed=0\ndark.menu.opaque.open=1\n"
        .parse()
        .unwrap();
    let saved: GlassProfiles = profile.to_string().parse().unwrap();
    let host = rgb(0x388fa3);
    let defaults = GlassProfiles::default();
    for theme in [Light, VibrantLight, Dark, VibrantDark] {
        assert_eq!(saved.for_appearance(theme).value(MenuPanelRadius), 7.);
        assert_eq!(
            saved.opaque_menu_colors(theme, Some(host)),
            defaults.opaque_menu_colors(theme, Some(host))
        );
        let dark = matches!(theme, Dark | VibrantDark);
        let [fill, foreground] = saved.opaque_menu_trigger_colors(theme, Some(host), dark);
        assert_eq!(fill, if dark { rgb(0xffffff) } else { host });
        assert_eq!(foreground.r, 0.);
        assert_eq!(
            saved.opaque_menu_trigger_colors(theme, Some(host), !dark),
            defaults.opaque_menu_trigger_colors(theme, Some(host), !dark)
        );
    }
}

#[test]
fn share_panel_style_with_a_custom_preview() {
    use glassloom::{
        GlassMenuSurface,
        gpui::{App, Div, Window},
    };
    let panel = GlassMenuSurface::default()
        .strength(0.42)
        .opaque_backdrop(glassloom::gpui::rgb(0x388fa3))
        .opaque(false);
    element(
        GlassMenu::new("preview", "Layers")
            .surface(panel)
            .opaque_trigger_backdrop(glassloom::gpui::rgb(0x252830))
            .item("Layers", |_, _| {}),
    );
    let _: fn(GlassMenuSurface, &Window, &App) -> Div = GlassMenuSurface::element;
    let _: fn(GlassMenuSurface, &Window) -> bool = GlassMenuSurface::is_opaque;
}

#[test]
fn linked_controls_share_decimal_steps_and_a_short_last_interval() {
    use glassloom::{GlassGauge, GlassSlider, GlassStepper, GlassValueRange};

    let range = GlassValueRange::new(0.0..=1.04).step(0.1);
    for i in 0..10 {
        // Host input and repeated step arithmetic must converge on the same decimal stop.
        let midpoint = (i * 10 + 5) as f64 / 100.;
        let stop = f64::from(i + 1) / 10.;
        assert_eq!(range.snap(midpoint), stop);
        assert_eq!(range.snap(midpoint - 1e-9), f64::from(i) / 10.);
        assert_eq!(range.snap(f64::from(i + 1) * 0.1), stop);
        assert_eq!(range.snap(stop), stop);
    }
    assert_eq!(range.snap(1.019), 1.);
    assert_eq!(range.snap(1.02), 1.04);
    assert_eq!(range.fraction(1.02), 1.);
    assert_eq!(range.fraction(f64::NAN), 0.);
    let value = 0.15;
    element(
        GlassSlider::new("slider", "Strength", range, value, |_, _, _| {})
            .strength(range.fraction(value)),
    );
    element(GlassStepper::new(
        "stepper",
        "Fine adjustment",
        range,
        value,
        |_, _, _| {},
    ));
    element(GlassGauge::new("gauge", "Current strength", range, value));
}

#[test]
fn table_edits_share_cells_and_keep_moves_scoped_to_their_original_siblings() {
    use glassloom::{
        GlassDisclosureTableRow, GlassTableColumn, GlassTableData, GlassTableMove, GlassTableRow,
        GlassTableState, gpui::px,
    };
    let row = GlassTableRow::new;
    let folder = GlassDisclosureTableRow::new(
        row(1),
        [
            row(2).custom("title", "Zulu", |_, _, _| -> glassloom::gpui::Div {
                panic!("a data edit must not build a view")
            }),
            row(3).text("title", "Alpha"),
        ],
    );
    let original = GlassTableData::new(
        [GlassTableColumn::new("title", "Title", px(250.))],
        [folder.into(), row(4)],
    );
    let mut state = GlassTableState::default();
    state.select(Some(2));
    state.set_expanded(1, true);
    let previous = original.visible_rows(&state);
    let mut edited = original.clone();
    let request = GlassTableMove {
        row: 2,
        parent: Some(1),
        before: None,
    };
    use glassloom::GlassTableMoveDirection::{Down, Up};
    assert_eq!(original.adjacent_move(&state, 2, Down), Some(request));
    assert!(original.adjacent_move(&state, 2, Up).is_none());
    assert!(original.adjacent_move(&state, 3, Down).is_none());
    assert!(original.adjacent_move(&state, 999, Up).is_none());
    assert!(edited.move_row(request));
    assert_eq!(edited.adjacent_move(&state, 2, Up).unwrap().before, Some(3));
    assert!(
        !edited.move_row(request),
        "a replayed append must be a no-op"
    );
    assert!(!edited.move_row(GlassTableMove {
        before: Some(4),
        ..request
    }));
    assert!(!edited.move_row(GlassTableMove {
        parent: None,
        ..request
    }));
    assert!(!edited.move_row(GlassTableMove { row: 99, ..request }));
    assert!(edited.move_to_start(4));
    assert_eq!(*edited.visible_rows(&state), [4, 1, 3, 2]);
    assert_eq!(*previous, [1, 2, 3, 4]);
    assert!(std::rc::Rc::ptr_eq(
        &previous,
        &original.visible_rows(&state)
    ));
    state.sort_by("title", true);
    assert_eq!(*edited.visible_rows(&state), [4, 1, 2, 3]);
    assert!(edited.adjacent_move(&state, 2, Up).is_none());
    state.clear_sort();
    assert_eq!(*edited.visible_rows(&state), [4, 1, 3, 2]);
    assert_eq!(state.current(), Some(2));
}

#[test]
fn delayed_table_commands_respect_sorted_ranges_and_closed_branches() {
    use glassloom::{
        GlassDisclosureTableRow, GlassTableColumn, GlassTableData, GlassTableRow,
        GlassTableSelection::*, GlassTableState, gpui::px,
    };
    let row = |id| GlassTableRow::new(id).number("n", id as i64);
    let group = GlassDisclosureTableRow::new(row(5), [row(10), row(2)]);
    let data = GlassTableData::new(
        [GlassTableColumn::new("n", "Number", px(120.))],
        [row(8), group.into(), row(1), row(7)],
    );
    let mut s = GlassTableState::default();
    s.set_expanded(5, true);
    assert!(data.select_row(&mut s, 2, Replace));
    s.sort_by("n", false);
    assert_eq!(*data.visible_rows(&s), [1, 5, 2, 10, 7, 8]);
    assert!(data.select_row(&mut s, 7, Range));
    assert_eq!(*s.selection(), [2, 10, 7].into());
    // Reverse the range from the same anchor, then close its parent.
    assert!(data.select_row(&mut s, 5, Range));
    assert_eq!(*s.selection(), [5, 2].into());
    s.set_expanded(5, false);
    let frozen = s.clone();
    assert!(!data.select_row(&mut s, 2, Remove));
    assert!(!data.select_row(&mut s, 10, Range));
    assert!(!data.select_row(&mut s, 99, Replace));
    assert_eq!(s, frozen);
    assert!(data.select_row(&mut s, 8, AddRange));
    assert_eq!(*s.selection(), [5, 2, 8].into());
    assert!(data.select_row(&mut s, 7, Range));
    assert_eq!(*s.selection(), [7, 8].into());
    // Replaying an explicit Add or Remove must never invert its meaning.
    for _ in 0..2 {
        assert!(data.select_row(&mut s, 1, Add));
        assert!(data.select_row(&mut s, 8, Remove));
    }
    assert_eq!(*s.selection(), [1, 7].into());
    assert_eq!(s.current(), Some(8));
}

#[test]
fn table_column_limits_survive_hiding_restoring_and_refitting() {
    use glassloom::{GlassTable, GlassTableColumn, GlassTableData, GlassTableState, gpui::px};
    let data = GlassTableData::new(
        [
            GlassTableColumn::new("title", "Title", px(242.))
                .min_width(px(154.))
                .max_width(px(334.)),
            GlassTableColumn::new("genre", "Genre", px(172.))
                .min_width(px(114.))
                .max_width(px(244.)),
            GlassTableColumn::new("tracks", "Tracks", px(109.))
                .min_width(px(84.))
                .max_width(px(194.)),
        ],
        [],
    );
    let mut s = GlassTableState::default();
    s.set_width("genre", px(161.));
    let widths = |state: &GlassTableState, width| {
        GlassTable::new("table", "Releases", &data, state, |_, _, _| {})
            .size(px(width), px(264.))
            .column_widths()
    };
    assert_eq!(widths(&s, 560.), [px(242.), px(161.), px(120.)]);
    assert!(data.toggle_column(&mut s, "genre", px(560.)));
    assert_eq!(widths(&s, 560.), [px(329.), px(194.)]);
    assert!(data.toggle_column(&mut s, "genre", px(560.)));
    assert_eq!(widths(&s, 560.), [px(248.), px(161.), px(114.)]);
    assert_eq!(widths(&s, 1100.), [px(334.), px(244.), px(194.)]);
    assert_eq!(widths(&s, 200.), [px(154.), px(114.), px(84.)]);
    assert!(data.toggle_column(&mut s, "genre", px(560.)));
    assert!(data.toggle_column(&mut s, "tracks", px(560.)));
    assert!(!data.toggle_column(&mut s, "title", px(560.)));
    assert!(!data.toggle_column(&mut s, "unknown", px(560.)));
    assert_eq!(widths(&s, 560.), [px(334.)]);
}

#[test]
fn toolbar_commands_move_as_a_unit_while_the_host_retains_its_state() {
    use glassloom::{
        GlassControlGroup, GlassToolbar, GlassToolbarAction, GlassToolbarMetrics,
        GlassToolbarSpacer,
        gpui::{div, px},
    };
    use std::{cell::Cell, rc::Rc};

    let index = Rc::new(Cell::new(0_usize));
    let previous = index.clone();
    let history = GlassControlGroup::new("history")
        .overflow_label("History")
        .priority(10)
        .action(
            GlassToolbarAction::new("back", "Back", div(), move |_, _| {
                previous.set(previous.get().saturating_sub(1));
            })
            .disabled(index.get() == 0),
        )
        .action(GlassToolbarAction::new(
            "next",
            "Next",
            div(),
            move |_, _| {
                index.set(index.get() + 1);
            },
        ));
    element(GlassToolbar::titled("title", "Places").leading_inset(px(96.)));
    let title = GlassMenu::toolbar_title("term", "Winter studio")
        .item("Spring studio", |_, _| {})
        .strength(0.65);
    element(
        glassloom::GlassLink::new("guide", "Calendar guide", "https://example.invalid/guide")
            .on_open(|_, _, _| {})
            .into_help()
            .opaque_backdrop(glassloom::gpui::rgb(0xf2f4f5))
            .adaptive_material(true)
            .strength(0.65)
            .disabled(false),
    );
    let help = glassloom::GlassHelpLink::new("help", "Calendar help", |_, _| {})
        .strength(0.65)
        .opaque_backdrop(glassloom::gpui::rgb(0x202020))
        .adaptive_material(false);
    element(GlassToolbar::new("schedule", title).item(help));
    element(
        GlassToolbar::adaptive("browser", div(), px(120.))
            .metrics(GlassToolbarMetrics {
                diameter: px(32.),
                restore_margin: px(6.),
                live_restore_margin: px(2.),
                ..Default::default()
            })
            .group(history)
            .spacer(GlassToolbarSpacer::Flexible)
            .group(
                GlassControlGroup::new("changes").action(GlassToolbarAction::new(
                    "save",
                    "Save",
                    div(),
                    |_, _| {},
                )),
            )
            .strength(0.65)
            .overflow_label("More actions"),
    );
}

#[test]
fn collapsed_inspector_defers_panel_and_clamps_preferred_width() {
    use glassloom::{
        GlassInspector, GlassSafeAreaBar, GlassScrollEdgeStyle, GlassScrollReader, GlassScrollView,
        gpui::{Div, div, px},
    };
    let narrow = GlassInspector::new().column_width(px(130.), px(80.), px(240.));
    assert_eq!(narrow.preferred_width(), px(130.));
    let wide = GlassInspector::new().column_width(px(130.), px(300.), px(240.));
    assert_eq!(wide.preferred_width(), px(240.));
    let reader = GlassScrollReader::new();
    let page =
        GlassScrollView::vertical("swatches", &reader, px(250.))
            .start_bar(GlassSafeAreaBar::new(px(40.), div()).edge_style(GlassScrollEdgeStyle::Hard))
            .end_bar(GlassSafeAreaBar::new(px(32.), div()).edge_style(
                GlassScrollEdgeStyle::Material(glassloom::GlassMaterialThickness::Thin),
            ))
            .content(px(320.), div());
    element(wide.view("inspect", page, || -> Div {
        panic!("collapsed inspector built its controls")
    }));
}

#[test]
fn a_toolbar_role_retains_its_placement_until_removed() {
    use glassloom::{
        GlassDefaultToolbarItem::{Inspector, Sidebar},
        GlassToolbar,
        GlassToolbarPlacement::{Leading, Trailing},
        gpui::div,
    };
    let bar = GlassToolbar::new("tools", div())
        .default_item(Sidebar)
        .default_item(Inspector)
        .place_default(Sidebar, Trailing)
        .replace_default(Sidebar, div())
        .default_item(Sidebar);
    assert_eq!(bar.default_placement(Sidebar), Some(Trailing));
    let bar = bar.remove_default(Sidebar);
    assert_eq!(bar.default_placement(Sidebar), None);
    assert_eq!(bar.default_placement(Inspector), Some(Trailing));
    let restored = bar.default_item(Sidebar);
    assert_eq!(restored.default_placement(Sidebar), Some(Leading));
}

#[test]
fn command_groups_preserve_anchors_and_drop_replaced_shortcuts() {
    use glassloom::{
        GlassCommand, GlassCommandGroup, GlassCommandMenu, GlassCommandPlacement::*, GlassCommands,
        commands::*,
    };
    let entry =
        |id: &'static str| GlassCommandGroup::new(id).item(GlassCommand::new(id, ToggleSidebar));
    let menu = GlassCommandMenu::new("File")
        .group(GlassCommandGroup::new("print").item(GlassCommand::shortcut(
            "Old print",
            ToggleToolbar,
            "cmd-t",
            "ctrl-t",
        )))
        .place(
            "print",
            After,
            GlassCommandGroup::new("import")
                .item(GlassCommand::new("From file", Paste))
                .item(GlassCommand::new("From selection", Copy))
                .item(GlassCommand::new("From editor", Cut)),
        )
        .unwrap()
        .place("import", After, entry("after"))
        .unwrap()
        .place("print", Replace, entry("save"))
        .unwrap()
        .place("print", Before, entry("before"))
        .unwrap()
        .group(GlassCommandGroup::new("tools").item(GlassCommand::shortcut(
            "Tools",
            ToggleInspector,
            "cmd-t",
            "ctrl-t",
        )));
    let commands = GlassCommands::new([menu]).unwrap();
    assert_eq!(
        commands.menus()[0]
            .commands()
            .map(GlassCommand::title)
            .collect::<Vec<_>>(),
        [
            "before",
            "save",
            "From file",
            "From selection",
            "From editor",
            "after",
            "Tools"
        ]
    );
}

#[test]
fn reject_ambiguous_shortcuts_even_across_different_menus() {
    use glassloom::{
        GlassCommand, GlassCommandError, GlassCommandGroup, GlassCommandMenu,
        GlassCommandPlacement::Before, GlassCommands, commands::*,
    };
    let collision = GlassCommandMenu::new("File").group(GlassCommandGroup::new("saved").item(
        GlassCommand::shortcut("Duplicate", ToggleToolbar, "cmd-shift-z", "shift-ctrl-z"),
    ));
    assert!(matches!(
        GlassCommands::new([GlassCommandMenu::edit(), collision]),
        Err(GlassCommandError::DuplicateShortcut(_))
    ));
    assert!(matches!(
        GlassCommandMenu::view().place("missing", Before, GlassCommandGroup::sidebar()),
        Err(GlassCommandError::MissingGroup(_))
    ));
    assert!(matches!(
        GlassCommands::new([GlassCommandMenu::view().group(GlassCommandGroup::sidebar())]),
        Err(GlassCommandError::DuplicateGroup(_))
    ));
}

#[test]
fn compose_a_window_menu_without_the_default_view_menu() {
    use glassloom::{
        GlassCommand, GlassCommandGroup, GlassCommandMenu, GlassCommands, commands::*,
    };
    // A host can rearrange the View commands and still install the standard
    // editor bindings alongside them.
    let window = GlassCommandMenu::new("Window")
        .group(
            GlassCommandGroup::new("detail").item(GlassCommand::shortcut(
                "Show detail",
                ToggleInspector,
                "ctrl-cmd-i",
                "ctrl-shift-i",
            )),
        )
        .group(
            GlassCommandGroup::new("tools")
                .item(GlassCommand::shortcut(
                    "Toggle tools",
                    ToggleToolbar,
                    "alt-cmd-t",
                    "ctrl-shift-t",
                ))
                .item(GlassCommand::new("Customize tools", CustomizeToolbar)),
        )
        .group(GlassCommandGroup::sidebar());
    let commands = GlassCommands::new([GlassCommandMenu::edit(), window]).unwrap();
    assert_eq!(
        GlassCommandMenu::view()
            .commands()
            .map(GlassCommand::title)
            .collect::<Vec<_>>(),
        [
            "Toggle Sidebar",
            "Toggle Inspector",
            "Toggle Toolbar",
            "Customize Toolbar…"
        ]
    );
    let window = &commands.menus()[1];
    assert_eq!(
        window
            .commands()
            .map(GlassCommand::title)
            .collect::<Vec<_>>(),
        [
            "Show detail",
            "Toggle tools",
            "Customize tools",
            "Toggle Sidebar"
        ]
    );
    element(window.trigger("window").strength(0.25));
}

#[test]
fn constructing_scene_controls_does_not_allocate_documents_or_open_windows() {
    use glassloom::{GlassAlertScene, GlassDocumentGroup, GlassWindow, gpui::*};

    struct Draft;
    impl Render for Draft {
        fn render(&mut self, _: &mut Window, _: &mut Context<Self>) -> impl IntoElement {
            div()
        }
    }

    let documents = GlassDocumentGroup::new(
        |_: &u64, _| panic!("requested options during render"),
        |_, _, _| -> Entity<Draft> { panic!("created document during render") },
    );
    let tools = GlassWindow::utility(
        |_| panic!("requested utility options during render"),
        |_, _| -> Entity<Draft> { panic!("opened tools during render") },
    );
    let alert = GlassAlertScene::new("Discard?", "Cannot undo.", "Discard", |_, _| {
        panic!("answered before presentation")
    })
    .destructive(true)
    .strength(0.35);
    for _ in 0..2 {
        let drafts = documents.clone();
        let allocate = || -> u64 { panic!("allocated a key before the user clicked") };
        element(glassloom::GlassButton::new(
            "new",
            "New draft",
            move |_, cx| {
                drafts.open(allocate(), cx);
            },
        ));
        element(GlassWindow::visibility_toggle(
            &tools.clone(),
            "tools",
            "Tools",
        ));
    }
    let launcher = GlassDocumentGroup::launch_scene(
        &documents,
        |_| panic!("options during construction"),
        |_, _, _| -> Entity<Draft> { panic!("launcher built before show") },
    );
    let board = glassloom::GlassFieldClipboard::default();
    element(
        glassloom::GlassDocumentLaunchView::new("Recent", div())
            .edit_control(glassloom::GlassButton::edit("edit", false, |_, _, _| {
                panic!("edited while rendering")
            }))
            .template({
                let clipboard = board.clone();
                glassloom::GlassButton::new("paste", "Paste", move |_, _| {
                    assert!(clipboard.text().is_some());
                })
                .disabled(!board.has_text())
            })
            .strength(0.5),
    );
    assert!(!launcher.is_open() && launcher.handle().is_none());
    assert!(!documents.is_open(&1) && documents.handle(&1).is_none());
    assert!(!tools.is_open() && tools.handle().is_none());
    assert!(!alert.is_open());
}

mod file_operations {
    use glassloom::{GlassFileExporter, GlassFileImporter, GlassFileMover};
    use std::{
        fs,
        io::ErrorKind,
        path::PathBuf,
        sync::{
            Barrier,
            atomic::{AtomicUsize, Ordering},
        },
        thread,
    };

    struct Scratch(PathBuf);
    impl Scratch {
        fn new() -> Self {
            static NEXT: AtomicUsize = AtomicUsize::new(0);
            let dir = std::env::temp_dir().join(format!(
                "glassloom-files-{}-{}",
                std::process::id(),
                NEXT.fetch_add(1, Ordering::Relaxed)
            ));
            fs::create_dir(&dir).unwrap();
            Self(dir)
        }
    }
    impl Drop for Scratch {
        fn drop(&mut self) {
            fs::remove_dir_all(&self.0).unwrap();
        }
    }

    #[test]
    fn import_checks_every_item_and_preserves_first_selection_order() {
        let dir = Scratch::new();
        let (a, b, c) = (
            dir.0.join("café.MD"),
            dir.0.join("β.txt"),
            dir.0.join("image.png"),
        );
        for p in [&a, &b, &c] {
            fs::write(p, b"body").unwrap();
        }
        let single = GlassFileImporter::new(["txt", "md"]);
        assert!(single.finish(None).unwrap().is_none());
        assert!(single.finish(Some(vec![a.clone(), b.clone()])).is_err());
        let many = single.multiple(true);
        for bad in [c, dir.0.clone(), dir.0.join("missing.txt")] {
            assert!(many.finish(Some(vec![a.clone(), bad])).is_err());
        }
        let files = many
            .finish(Some(vec![b.clone(), a.clone(), dir.0.join("./β.txt")]))
            .unwrap()
            .unwrap();
        assert_eq!(
            files,
            [b.canonicalize().unwrap(), a.canonicalize().unwrap()]
        );
    }

    #[test]
    fn export_race_publishes_one_complete_payload_and_cleans_staging() {
        let dir = Scratch::new();
        let out = dir.0.join("note");
        let export = GlassFileExporter::new(&dir.0, "New.txt").unwrap();
        assert!(export.finish(None, b"cancelled").unwrap().is_none());
        assert!(
            export
                .finish(Some(out.with_extension("bin")), b"wrong format")
                .is_err()
        );
        assert_eq!(fs::read_dir(&dir.0).unwrap().count(), 0);
        let gate = Barrier::new(2);
        let write = |value: u8| {
            let data = vec![value; 65537];
            gate.wait();
            match export.finish(Some(out.clone()), &data) {
                Ok(Some(path)) => {
                    assert_eq!(path, out.with_extension("txt"));
                    assert_eq!(fs::read(path).unwrap(), data);
                    true
                }
                Err(e) => {
                    assert_eq!(e.kind(), ErrorKind::AlreadyExists);
                    false
                }
                Ok(None) => panic!("lost a confirmed export"),
            }
        };
        thread::scope(|s| {
            let first = s.spawn(|| write(1));
            let second = write(2);
            assert_ne!(first.join().unwrap(), second);
        });
        assert_eq!(fs::read_dir(&dir.0).unwrap().count(), 1);
    }

    #[test]
    fn failed_move_preserves_both_files_and_rename_stays_in_its_folder() {
        let dir = Scratch::new();
        let src = dir.0.join("map.txt");
        let dest = dir.0.join("archive");
        fs::create_dir(&dest).unwrap();
        fs::write(&src, b"original").unwrap();
        fs::write(dest.join("map.txt"), b"other").unwrap();
        let op = GlassFileMover::new(&src);
        assert!(op.finish(None).unwrap().is_none());
        for invalid in [
            "..",
            "../map",
            "a/b",
            "a\\b",
            "NUL.txt",
            "a:b",
            "trailing.",
            "",
        ] {
            assert_eq!(
                op.rename(invalid).unwrap_err().kind(),
                ErrorKind::InvalidInput
            );
        }
        assert_eq!(
            op.finish(Some(dest.clone())).unwrap_err().kind(),
            ErrorKind::AlreadyExists
        );
        assert_eq!(fs::read(dest.join("map.txt")).unwrap(), b"other");
        assert_eq!(fs::read(&src).unwrap(), b"original");
        let renamed = op.rename("京都.txt").unwrap();
        assert!(!src.exists());
        let moved = GlassFileMover::new(&renamed)
            .finish(Some(dest.clone()))
            .unwrap()
            .unwrap();
        assert_eq!(moved, dest.join("京都.txt"));
        assert!(!renamed.exists());
        assert_eq!(fs::read(moved).unwrap(), b"original");
    }

    #[cfg(unix)]
    #[test]
    fn symlinks_are_neither_imported_nor_followed_on_publish() {
        let dir = Scratch::new();
        let real = dir.0.join("real.txt");
        let link = dir.0.join("alias.txt");
        fs::write(&real, b"original").unwrap();
        std::os::unix::fs::symlink(&real, &link).unwrap();
        assert!(
            GlassFileImporter::default()
                .finish(Some(vec![link.clone()]))
                .is_err()
        );
        assert!(GlassFileMover::new(&link).rename("other.txt").is_err());
        assert!(
            GlassFileExporter::new(&dir.0, "file.txt")
                .unwrap()
                .finish(Some(link.clone()), b"replace")
                .is_err()
        );
        assert!(link.is_symlink());
        assert_eq!(fs::read(real).unwrap(), b"original");
    }
}

mod playback {
    use glassloom::{
        GlassInterpolation::*, GlassKeyframeAnimator, GlassPhaseAnimator, GlassTimelineView,
    };
    use std::time::{Duration, Instant};
    fn ms(n: u64) -> Duration {
        Duration::from_millis(n)
    }

    #[test]
    fn skips_missed_ticks_and_finishes_on_a_partial_interval() {
        let start = Instant::now();
        let mut clock = GlassTimelineView::new(ms(1010));
        clock.set_interval(Some(ms(200)));
        clock.play(start);
        clock.play(start + ms(50));
        let delayed = clock.frame_at(start + ms(675));
        assert_eq!(
            (delayed.elapsed, delayed.next_tick),
            (ms(675), Some(ms(125)))
        );
        clock.pause(start + ms(700));
        let idle = clock.frame_at(start + ms(3800));
        assert!(!idle.playing && !idle.finished && idle.next_tick.is_none());
        assert_eq!(idle.elapsed, ms(700));
        clock.play(start + ms(3900));
        clock.seek(ms(975), start + ms(4050));
        assert_eq!(clock.frame_at(start + ms(4050)).next_tick, Some(ms(35)));
        let end = clock.frame_at(start + ms(4085));
        assert!(end.finished && !end.playing && end.next_tick.is_none());
        clock.play(start + ms(4100));
        assert_eq!(clock.frame_at(start + ms(4123)).elapsed, ms(23));
    }

    #[test]
    fn mixed_tracks_cross_exact_boundaries_and_retarget_midflight() {
        let phases = GlassPhaseAnimator::new("dawn", ms(300))
            .then("skipped", ms(0))
            .then("day", ms(200))
            .then("rest", ms(0));
        let path = GlassKeyframeAnimator::new([0., 10.])
            .then([4., 2.], ms(100), Hold)
            .then([8., 6.], ms(200), Linear)
            .then([0., -2.], ms(200), Smooth);
        assert_eq!(phases.duration(), path.duration());
        assert_eq!(phases.sample(ms(300)), (&"day", 0.));
        assert_eq!(phases.sample(ms(350)), (&"day", 0.25));
        assert_eq!(phases.sample(ms(900)), (&"rest", 1.));
        assert_eq!(path.sample(ms(99)), [0., 10.]);
        assert_eq!(path.sample(ms(100)), [4., 2.]);
        assert_eq!(path.sample(ms(150)), [5., 3.]);
        assert_eq!(path.sample(ms(350)), [6.75, 4.75]);
        let reverse = path.retarget(ms(350), [0., 0.], ms(90), Smooth);
        assert_eq!(reverse.sample(ms(0)), path.sample(ms(350)));
        assert_eq!(reverse.sample(ms(45)), [3.375, 2.375]);
        assert_eq!(reverse.sample(ms(99)), [0., 0.]);
        assert_eq!(path.sample(ms(501)), [0., -2.]);
    }
}

#[test]
fn mesh_rejects_folds_and_out_of_bounds_vertices_before_render() {
    use glassloom::{GlassColor, GlassMeshError, GlassMeshGradient, gpui::point};
    let mut grid: Vec<_> = (0..9)
        .map(|i| {
            (
                point((i % 3) as f32 * 0.5, (i / 3) as f32 * 0.5),
                GlassColor::adaptive(0xfea400, 0x320047),
            )
        })
        .collect();
    element(
        GlassMeshGradient::new(3, 3, grid.clone())
            .unwrap()
            .max_raster_edge(192),
    );
    grid[4].0 = point(0.1, 0.1);
    assert!(matches!(
        GlassMeshGradient::new(3, 3, grid.clone()),
        Err(GlassMeshError::FoldedCell(0))
    ));
    grid[4].0 = point(f32::NAN, 0.4);
    assert!(matches!(
        GlassMeshGradient::new(3, 3, grid.clone()),
        Err(GlassMeshError::InvalidPoint(4))
    ));
    assert!(matches!(
        GlassMeshGradient::new(usize::MAX, 2, grid),
        Err(GlassMeshError::Dimensions)
    ));
}

#[test]
fn async_image_decodes_real_png_and_rejects_truncation() {
    use glassloom::{
        GlassAsyncImage, GlassImageData, GlassImagePhase, GlassRefreshable,
        gpui::{div, px},
    };
    let loader = GlassAsyncImage::default();
    assert_eq!(loader.phase(), GlassImagePhase::Empty);
    element(GlassRefreshable::new("pull", |_| div(), |_, _| {}).threshold(px(50.)));
    // A two-pixel straight-alpha PNG.
    let bytes = [
        137, 80, 78, 71, 13, 10, 26, 10, 0, 0, 0, 13, 73, 72, 68, 82, 0, 0, 0, 2, 0, 0, 0, 1, 8, 6,
        0, 0, 0, 244, 34, 127, 138, 0, 0, 0, 14, 73, 68, 65, 84, 120, 156, 99, 16, 73, 185, 19, 0,
        194, 0, 13, 161, 3, 73, 15, 114, 120, 17, 0, 0, 0, 0, 73, 69, 78, 68, 174, 66, 96, 130,
    ];
    assert!(GlassImageData::from_encoded(&bytes, 2.).is_ok());
    assert!(GlassImageData::from_encoded(&bytes[..32], 2.).is_err());
    assert!(GlassImageData::from_encoded(&bytes, 0.).is_err());
}

#[test]
fn calendar_round_trips_a_full_gregorian_cycle_and_checks_the_endpoints() {
    use glassloom::GlassDate;
    let start = GlassDate::new(2000, 1, 1).unwrap();
    let mut n = 0;
    // Enumerate nominal month lengths independently of the ordinal transform.
    for year in 2000..2400 {
        for (month, days) in [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
            .into_iter()
            .enumerate()
        {
            let february = month == 1 && (year == 2000 || year % 4 == 0 && year % 100 != 0);
            let last = days + u8::from(february);
            for day in 1..=last {
                let date = GlassDate::new(year, month as u8 + 1, day).unwrap();
                assert_eq!(start.checked_add_days(n), Some(date));
                assert_eq!(date.checked_add_days(-n), Some(start));
                assert_eq!(date.weekday(), ((6 + n) % 7) as u8);
                n += 1;
            }
            assert!(GlassDate::new(year, month as u8 + 1, last + 1).is_none());
        }
    }
    assert_eq!(n, 146097);
    assert_eq!(
        GlassDate::MIN.checked_add_days(3652058),
        Some(GlassDate::MAX)
    );
    assert_eq!(GlassDate::MIN.checked_add_days(-1), None);
    assert_eq!(GlassDate::MAX.checked_add_days(1), None);
    assert_eq!(start.checked_add_days(i32::MAX), None);
    assert_eq!(start.checked_add_months(i32::MIN), None);
    assert_eq!(
        GlassDate::new(2024, 2, 29).unwrap().checked_add_months(-12),
        GlassDate::new(2023, 2, 28)
    );
}

#[test]
fn measure_a_custom_tab_bar_without_constructing_its_views() {
    use glassloom::{
        GlassTab,
        GlassTabAccessoryPlacement::*,
        GlassTabBarMetrics, GlassTabSection, GlassTabView,
        gpui::{Div, px},
    };
    let tabs = |visible| {
        GlassTabView::new("tabs", 7usize, |_, _, _| unreachable!())
            .section(
                GlassTabSection::new("Library")
                    .visible(visible)
                    .tab(GlassTab::new(7, "Saved", || -> Div { unreachable!() })),
            )
            .bar_metrics(GlassTabBarMetrics {
                tab_height: px(38.),
                header_height: px(24.),
                accessory_height: px(47.),
                padding: px(5.),
                content_gap: px(9.),
                ..Default::default()
            })
    };
    let with_player =
        |visible| GlassTabView::bottom_accessory(tabs(visible), |_| -> Div { unreachable!() });
    let bar = with_player(true);
    let expanded = bar.bar_layout().unwrap();
    assert_eq!(expanded.accessory, Some(Expanded));
    assert_eq!(expanded.height, px(119.));
    assert_eq!(expanded.content_inset, px(128.));
    let compact = bar.minimized(true).bar_layout().unwrap();
    assert_eq!(compact.accessory, Some(Inline));
    assert_eq!(compact.header_height, px(0.));
    assert_eq!(compact.content_inset, px(57.));
    let accessory = with_player(false).minimized(true).bar_layout().unwrap();
    assert_eq!(accessory.accessory, Some(Expanded));
    assert_eq!(accessory.height, px(57.));
    assert_eq!(tabs(false).bar_layout().unwrap().content_inset, px(0.));
}

#[test]
fn presentation_validates_the_initial_detent_and_defers_closed_content() {
    use glassloom::{
        GlassPresentation,
        GlassPresentationDetent::*,
        gpui::{Div, px},
    };
    let sheet = GlassPresentation::sheet(
        "Details",
        [
            Fraction(f32::NAN),
            Height(px(-1.)),
            Fraction(2.),
            Medium,
            Large,
        ],
    );
    assert_eq!(sheet.selected(), Medium);
    assert_eq!(sheet.selected().resolve(px(501.)), Some(px(250.5)));
    assert_eq!(Height(px(140.)).resolve(px(70.)), Some(px(70.)));
    assert_eq!(Fraction(0.).resolve(px(600.)), None);
    assert_eq!(Large.resolve(px(f32::INFINITY)), None);
    let cover = GlassPresentation::full_screen_cover("Reader");
    assert_eq!(cover.selected(), Large);
    let backdrop =
        glassloom::GlassMaterialSurface::new(glassloom::GlassMaterialThickness::Regular, px(12.));
    element(backdrop.opaque(true));
    for panel in [
        sheet.material(glassloom::GlassMaterialThickness::Thick),
        cover,
    ] {
        element(panel.overlay("details", |_| -> Div { panic!("closed content built") }));
    }
}

mod sharing {
    use super::element;
    use glassloom::{GlassShareItem, GlassSharePreview};

    #[test]
    fn web_preview_matches_the_canonical_destination_and_cannot_expose_credentials() {
        for address in [
            "file:///etc/hosts",
            "data:text/plain,test",
            "javascript:void(0)",
            "/relative",
            "https://me@example.org",
            "https://name:secret@example.org",
            "https://example.\norg",
        ] {
            assert!(GlassShareItem::url(address).is_none(), "{address}");
        }
        let item = GlassShareItem::url("HTTPS://EXAMPLE.ORG:443/a b?x=1&y=2#view").unwrap();
        assert!(item.is_url());
        assert_eq!(item.title(), "example.org");
        let named = item.clone().preview(GlassSharePreview::new("Trail map"));
        element(GlassShareItem::review(&named));
        assert_eq!(named.title(), "Trail map");
        assert_eq!(named.value(), item.value());
        assert_eq!(item.value(), "https://example.org/a%20b?x=1&y=2#view");
    }

    #[test]
    fn metadata_cannot_replace_the_payload_or_add_draft_headers() {
        assert!(GlassShareItem::text(" \t\n").is_none());
        assert!(GlassShareItem::text("one\0two").is_none());
        let content = "  text\n + café & tea  ";
        let item = GlassShareItem::text(content)
            .unwrap()
            .preview(GlassSharePreview::new("Title\r\nBcc: other@example.org"));
        assert_eq!(item.title(), "Text");
        assert_eq!(item.value(), content);
        assert!(!item.is_url());
    }
}

#[test]
fn navigation_columns_accept_custom_limits_and_skipped_panes() {
    use glassloom::{
        GlassNavigationColumn::*,
        GlassNavigationSplitView, GlassNavigationVisibility,
        gpui::{div, px},
    };
    let view = GlassNavigationSplitView::new(div(), div())
        .content(div())
        .content_width(px(220.))
        .minimum_widths(px(90.), px(130.), px(200.))
        .visibility(GlassNavigationVisibility::All)
        .resizable("mail", |_, _, _, _| {})
        .resize_labels("Resize mailboxes", "Resize messages")
        .adaptive(px(420.), Detail);
    assert_eq!(view.visible_columns(), &[Sidebar, Content, Detail]);
    assert_eq!(
        view.sidebar_width(px(0.)).visible_columns(),
        &[Content, Detail]
    );
}

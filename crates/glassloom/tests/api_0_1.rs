//! Frozen consumer of the 0.1 API. Keep these calls working throughout 0.1.x.
//! Installed as an external integration test, with no access to crate internals.
use glassloom::{
    CheckState, GlassBuffering, GlassButton, GlassButtonSize, GlassButtonStyle, GlassCheckbox,
    GlassGauge, GlassLabel, GlassLabelStyle, GlassLink, GlassMaterial, GlassMenu, GlassPairMotion,
    GlassProgressView, GlassSegmentedPicker, GlassSheet, GlassSlider, GlassSliderThumb,
    GlassStepper, GlassSurface, GlassSwitch, GlassToolbarGroup, SheetAction,
    gpui::{
        App, Axis, Bounds, FocusHandle, IntoElement, KeyDownEvent, Pixels, Window, div, point, px,
        rgb, size,
    },
    request_glass_frame,
};

fn element(_: impl IntoElement) {}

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
            .strength(0.35)
            .opaque(false),
    );
}

#[test]
fn row_actions_and_dialogs() {
    use glassloom::{GlassList, GlassListState};
    element(
        GlassList::new("places", &GlassListState::default(), |_, _, _| {})
            .on_context_menu(|_, _, _, _| {}),
    );
    let _show = |opener: &FocusHandle, w: &mut Window, cx: &mut App| {
        element(
            GlassMenu::new("places", "Places")
                .item("Review", |_, _| {})
                .open_at(glassloom::gpui::point(px(20.), px(30.)), w, cx),
        );
        for panel in [
            GlassSheet::alert(opener, w, cx),
            GlassSheet::destructive_confirmation(opener, w, cx),
        ] {
            element(panel.confirmation("Confirm?", "Details", "Apply", |_, _, _| {}));
        }
    };
}

#[test]
fn window_and_toolbar() {
    use glassloom::gpui::{AppContext, EmptyView, Task, WindowHandle, WindowOptions};
    use glassloom::{GlassText, GlassToolbar, GlassWindowGroup};

    let group = GlassWindowGroup::new(
        |_: &App| WindowOptions::default(),
        |_: &mut Window, cx: &mut App| cx.new(|_| EmptyView),
    );
    let settings = glassloom::GlassSettingsWindow::<EmptyView>::default();
    let _show = |cx: &mut App| {
        settings.clone().show(
            cx,
            |_| WindowOptions::default(),
            |_, cx| cx.new(|_| EmptyView),
        )
    };
    let _open =
        |cx: &mut App| -> Task<glassloom::gpui::Result<WindowHandle<EmptyView>>> { group.open(cx) };
    element(
        GlassToolbar::new("toolbar", GlassText::new("title", "Library"))
            .item(GlassToolbarGroup::new("group", px(32.)))
            .item(GlassButton::new("new", "New Window", |_, _| {})),
    );
}

#[test]
fn materials_and_controls() {
    const STOPS: [f32; 3] = [
        GlassMaterial::Clear.strength(),
        GlassMaterial::Regular.strength(),
        GlassMaterial::Frosted.strength(),
    ];
    assert_eq!(STOPS, [0., 0.5, 1.]);
    assert_eq!(GlassMaterial::regular_strength_for_tint(0.5, true), 0.55);
    let face = GlassSurface::at_strength(0.35, px(18.))
        .opaque(false)
        .refraction(true);
    let _: fn(GlassSurface, &Window) -> (GlassSurface, glassloom::gpui::Rgba) =
        GlassSurface::with_adaptive_foreground;
    let gap = px(8.);
    let spacing = px(32.);
    let diameters = [px(36.), px(48.), px(44.)];
    element(face.horizontal_pair(gap, spacing));
    element(face.horizontal_group(8, gap, spacing));
    element(face.vertical_group(3, gap, spacing));
    element(face.circle_trio(Axis::Horizontal, diameters, spacing));
    element(face.circle_trio_with_gaps(Axis::Vertical, diameters, [gap, gap], spacing));
    let mut motion = GlassPairMotion::new(gap);
    motion.set_target(spacing);
    motion.finish();
    assert_eq!(motion.target(), spacing);
    let mut thumb = GlassSliderThumb::default();
    thumb.press(px(30.));
    thumb.move_to(px(90.));
    assert!(thumb.is_pressed());
    thumb.release();
    assert!(!thumb.is_pressed());

    element(
        GlassProgressView::new("download", "Download", 0.25)
            .tint(rgb(0xffb333))
            .circular(),
    );
    element(
        GlassGauge::new("storage", "Storage", 0.0..=256., 128.)
            .circular()
            .tint(rgb(0xffb333)),
    );
    element(
        GlassProgressView::indeterminate("sync", "Sync")
            .circular()
            .reduce_motion(true),
    );
    let start = std::time::Instant::now();
    element(
        GlassProgressView::timer_interval(
            "transfer",
            "Transfer",
            start..=start + std::time::Duration::from_secs(3),
        )
        .counts_down(false)
        .reduce_motion(true),
    );
    element(GlassLink::new("help", "Help", "https://example.invalid/").disabled(true));
    element(GlassLink::new("notes", "Notes", "app://notes").on_open(|_: &str, _, _| {}));
    for style in [
        GlassLabelStyle::TitleAndIcon,
        GlassLabelStyle::TitleOnly,
        GlassLabelStyle::IconOnly,
    ] {
        element(GlassLabel::new("saved", "Saved", div()).style(style));
    }
    let button = || GlassButton::new("save", "Save", |_, _| {});
    element(button().prominent(true).disabled(false));
    assert_eq!(GlassButtonStyle::default(), GlassButtonStyle::Glass);
    for style in [
        GlassButtonStyle::Bordered,
        GlassButtonStyle::Plain,
        GlassButtonStyle::GlassProminent,
    ] {
        element(button().style(style));
    }
    let (save, on_return) = button().disabled(true).into_default_action();
    element(save);
    let _: &dyn Fn(&KeyDownEvent, &mut Window, &mut App) = &on_return;
    assert_eq!(GlassButtonSize::default(), GlassButtonSize::Large);
    for size in [
        GlassButtonSize::Mini,
        GlassButtonSize::Small,
        GlassButtonSize::Regular,
        GlassButtonSize::Large,
        GlassButtonSize::ExtraLarge,
    ] {
        element(
            button()
                .control_size(size)
                .content(div())
                .disabled(false)
                .strength(0.3)
                .opaque(false),
        );
    }
    element(button().on_shared_surface(size(px(60.), px(28.))));
    element(button().on_shared_circle(px(44.)));
    element(
        GlassToolbarGroup::new("tools", px(44.))
            .capsule(px(40.))
            .toolbar_highlight(true)
            .axis(Axis::Horizontal)
            .gap(gap)
            .spacing(spacing)
            .opaque(false)
            .strength(0.6)
            .button(button()),
    );
    let mixed = CheckState::from_values([true, false]).unwrap();
    assert!(mixed.next_value());
    element(GlassButton::toggle("group", "Soundings", mixed, |_: bool, _, _| {}).disabled(true));
    element(GlassButton::toggle("pin", "Pin", false, |_, _, _| {}).strength(0.5));
    element(
        GlassCheckbox::new("all", "Select all", mixed, |_: bool, _, _| {})
            .labels_hidden(true)
            .accent(rgb(0x00aaff))
            .disabled(false),
    );
    element(
        GlassSwitch::new("wifi", "Wi-Fi", false, |_: bool, _, _| {})
            .accent(rgb(0x00aaff))
            .disabled(false)
            .finish_drag_when_disabled(true)
            .reduce_motion(false)
            .strength(0.)
            .opaque(false),
    );
    element(
        GlassMenu::new("file", "File")
            .item("New", |_, _| {})
            .separator()
            .disabled_item("Close")
            .accent(rgb(0x00aaff))
            .disabled(false)
            .strength(0.5)
            .opaque(false),
    );
    element(
        GlassSegmentedPicker::new("sort", "Sort", ["Date", "Name"], 0, |_: usize, _, _| {})
            .accent(rgb(0x00aaff))
            .disabled(false)
            .strength(0.5)
            .opaque(false),
    );
    element(
        GlassSlider::new("amount", "Amount", 0.0..=1.0, 0.5, |_: f64, _, _| {})
            .on_editing_change(|_: bool, _, _| {})
            .smooth_tracking(true)
            .step(0.1)
            .ticks(true)
            .disabled(false)
            .reduce_motion(false)
            .strength(0.5)
            .opaque(false)
            .accent(rgb(0x00aaff))
            .track_color(rgb(0x666666)),
    );
}

// Type-check calls requiring a real window without synthesizing input or a display.
#[allow(dead_code)]
fn in_window(focus: &FocusHandle, window: &mut Window, cx: &mut App) {
    element(GlassCheckbox::new("one", "One", true, |_, _, _| {}).track_focus(focus));
    let _: fn(&KeyDownEvent, &mut Window, &mut App) = GlassButton::handle_tab;
    GlassButton::focus_for_navigation(focus, window, cx);
    GlassButton::prepare_removal(focus, window);
    GlassButton::prepare_removals([focus], focus, window);
    let sheet = GlassSheet::present(focus, window, cx)
        .cancel_label("Back")
        .strength(0.5)
        .reduce_motion(false);
    let _: Option<SheetAction> = sheet.focused_action(window);
    element(
        sheet.confirmation("Title", "Message", "Save", |action, _, _| match action {
            SheetAction::Confirm | SheetAction::Cancel => (),
        }),
    );
    element(sheet.review(
        "Title",
        "Message",
        "Next",
        |_: GlassSheet, _, _| {},
        |_, _| {},
    ));
    element(
        GlassButton::new("save", "Save", |_, _| {})
            .track_focus(focus)
            .presenting_sheet(Some(&sheet)),
    );
    element(
        GlassStepper::new("quantity", "Quantity", 0.0..=20.0, 10., |_, _, _| {})
            .step(2.)
            .disabled(false)
            .opaque(false)
            .strength(0.5),
    );
    let _: fn(GlassStepper, &FocusHandle) -> GlassStepper = GlassStepper::track_focus;
    element(GlassSlider::new("s", "Amount", 0.0..=1.0, 0.5, |_, _, _| {}).track_focus(focus));
    element(GlassSwitch::new("t", "Wi-Fi", true, |_, _, _| {}).track_focus(focus));
    element(GlassSegmentedPicker::new("p", "Sort", ["A", "B"], 1, |_, _, _| {}).track_focus(focus));
    element(GlassMenu::new("m", "Menu").track_focus(focus));
    let face = GlassSurface::new(GlassMaterial::Regular, px(22.));
    let origin = point(px(0.), px(0.));
    face.paint(Bounds::new(origin, size(px(44.), px(44.))), window);
    GlassSliderThumb::default().paint(origin, rgb(0xffffff).into(), face, false, window);
    let _: Pixels = GlassPairMotion::new(px(4.)).gap(window, cx);
    let _: bool = request_glass_frame(window);
    for mode in [GlassBuffering::Double, GlassBuffering::Triple] {
        let _: bool = mode.apply(window);
    }
}

#[test]
fn stack_layout() {
    use glassloom::{GlassLayers, GlassStack, gpui::prelude::*};
    let column = GlassStack::spacer(GlassStack::vertical().h_full(), px(4.));
    element(GlassStack::divider(column));
    element(
        GlassLayers::new()
            .w(px(280.))
            .h(px(80.))
            .overflow_hidden()
            .child(GlassSurface::new(GlassMaterial::Regular, px(16.)))
            .child(
                GlassStack::horizontal()
                    .gap(px(6.))
                    .w_full()
                    .child("Start")
                    .spacer(px(12.))
                    .divider()
                    .child(GlassStack::vertical().child("End")),
            ),
    );
}

#[test]
fn collection_layout() {
    use glassloom::{
        GlassGrid, GlassGridRow, GlassScrollAnchor, GlassScrollReader, GlassScrollView,
        gpui::prelude::*,
    };
    element(
        GlassGrid::new(3)
            .w(px(244.))
            .gap(px(8.))
            .row(GlassGridRow::new().span(2, "Title").cell("Value"))
            .row(GlassGridRow::new().cell("Next")),
    );
    let reader = GlassScrollReader::new();
    for anchor in [
        GlassScrollAnchor::Start,
        GlassScrollAnchor::Center,
        GlassScrollAnchor::End,
    ] {
        reader.scroll_to(9, anchor);
        element(
            GlassScrollView::vertical("rows", &reader, px(120.))
                .lanes(3)
                .gap(px(4.))
                .items(100, size(px(24.), px(12.)), |i, _, _| i.to_string()),
        );
    }
    element(GlassScrollView::vertical("content", &reader, px(176.)).content(px(520.), div()));
    element(
        GlassScrollView::horizontal("rail", &reader, px(320.)).items(
            0,
            size(px(24.), px(20.)),
            |_, _, _| div(),
        ),
    );
}

#[test]
fn sidebar_outline() {
    use glassloom::{GlassList, GlassListRow, GlassListSection, GlassListState};
    let mut state = GlassListState::new(Some(2));
    state.set_expanded(1, true);
    assert!(state.is_expanded(1));
    let row = GlassListRow::new(1, "Folders")
        .children([GlassListRow::new(2, "Saved").marker(rgb(0xff4010)).badge(3)]);
    let section = GlassListSection::new("Library").rows([row]);
    element(
        GlassList::new("sidebar", &state, |next, _, _| {
            let _: Option<usize> = next.selection;
        })
        .size(px(248.), px(320.))
        .section(section),
    );
    let _: fn(GlassList, &FocusHandle) -> GlassList = GlassList::track_focus;
}

#[test]
fn shapes_and_glass_frames() {
    use glassloom::GlassShape;
    let frame = Bounds::new(point(px(0.), px(0.)), size(px(96.), px(48.)));
    let corner = GlassShape::UnevenRoundedRectangle {
        top_left: px(24.),
        top_right: px(0.),
        bottom_right: px(8.),
        bottom_left: px(0.),
    };
    for shape in [
        GlassShape::Rectangle,
        GlassShape::RoundedRectangle(px(8.)),
        corner.mirrored(),
        GlassShape::Circle,
        GlassShape::Ellipse,
        GlassShape::Capsule,
    ] {
        assert!(shape.contains(frame, frame.center()));
        element(shape.fill(rgb(0x387ace)));
        element(shape.stroke_border(rgb(0x387ace), px(2.)));
    }
    element(GlassShape::Circle.glass(GlassMaterial::Regular).unwrap());
    element(GlassSurface::default_shape(GlassMaterial::Clear));
    element(GlassSurface::default_shape_at_strength(0.35));
    element(GlassSurface::new(GlassMaterial::Regular, px(22.)).continuous_corners(true));
}

#[test]
fn settings_layout() {
    use glassloom::{GlassForm, GlassGroup, GlassGroupBox, GlassLabeledContent, gpui::prelude::*};
    let group = GlassGroup::new()
        .child("One")
        .child("Two")
        .each(|child| div().px(px(4.)).child(child));
    assert_eq!(GlassGroup::new().into_iter().len(), 0);
    element(div().children(group));
    element(GlassLabeledContent::new("Mode", "Regular").mirrored());
    element(
        GlassGroupBox::new("Notifications").mirrored().child(
            GlassForm::columns()
                .mirrored()
                .rows([GlassLabeledContent::text("Delivery", "Immediately")])
                .row(GlassLabeledContent::new("Preview", div()).centered()),
        ),
    );
}

#[test]
fn navigation() {
    use glassloom::{
        GlassNavigationLink, GlassNavigationSplitView, GlassNavigationStack, GlassTab, GlassTabView,
    };
    let mut stack = GlassNavigationStack::new();
    assert_eq!(stack.pop(), None);
    stack.push("album");
    stack.push("photo");
    assert_eq!(stack.current(), Some(&"photo"));
    let path = stack.pop_to_root();
    assert!(stack.path().is_empty());
    assert!(stack.replace(path).is_empty());
    assert_eq!(stack.pop(), Some("photo"));
    element(stack.destination(|route| {
        assert_eq!(route, Some(&"album"));
        GlassNavigationLink::new("open", "Photo", 7, |_, _, _| {}).disabled(false)
    }));
    let split = GlassNavigationSplitView::new(div(), div())
        .sidebar_width(px(180.))
        .detail_only(true);
    element(
        GlassTabView::new("tabs", "folders", |_, _, _| {})
            .tab(GlassTab::new("library", "Library", div))
            .tab(GlassTab::new("folders", "Folders", move || split)),
    );
}

#[test]
fn search_contract() {
    use glassloom::{GlassContentUnavailableView, GlassSearch, GlassSearchSubmit, gpui::Context};
    fn create(w: &mut Window, cx: &mut Context<GlassSearch>) -> GlassSearch {
        let field = GlassSearch::new("Find places", w, cx);
        let field = GlassSearch::scopes(field, ["All", "Water"]);
        GlassSearch::suggestions(field, |query, _| vec![format!("{query} lake").into()])
    }
    let _: fn(&mut Window, &mut Context<GlassSearch>) -> GlassSearch = create;
    let _: fn(&GlassSearch) -> &str = GlassSearch::query;
    let _: fn(&GlassSearch) -> usize = GlassSearch::scope;
    let _: fn(&GlassSearch) -> bool = GlassSearch::is_presented;
    let _: fn(&mut GlassSearch, &str, &mut Context<GlassSearch>) = GlassSearch::set_query;
    let _: fn(&mut GlassSearch, &mut Context<GlassSearch>) = GlassSearch::refresh;
    let event = GlassSearchSubmit {
        query: "Test".to_owned(),
        scope: 0,
    };
    element(GlassContentUnavailableView::search(&event.query).description("Try another query."));
}

#[test]
fn field_contract() {
    use glassloom::{
        GlassFieldClipboard, GlassFieldSubmit, GlassSecureField, GlassTextField, gpui::Context,
    };
    fn create(w: &mut Window, cx: &mut Context<GlassTextField>) -> GlassTextField {
        GlassTextField::new("Name", w, cx).private_clipboard(GlassFieldClipboard::default())
    }
    let _: fn(&mut Window, &mut Context<GlassTextField>) -> GlassTextField = create;
    let _: fn(&'static str, &mut Window, &mut Context<GlassSecureField>) -> GlassSecureField =
        GlassSecureField::new;
    let _: fn(&GlassTextField) -> &str = GlassTextField::text;
    let _: fn(&GlassSecureField) -> &str = GlassSecureField::expose_secret;
    let _: fn(&GlassSecureField) -> usize = GlassSecureField::len_utf16;
    let _: fn(&GlassSecureField) -> bool = GlassSecureField::is_empty;
    let _: fn(&GlassTextField) -> std::ops::Range<usize> = GlassTextField::selection_utf16;
    let _: fn(&mut GlassTextField, &str, &mut Context<GlassTextField>) = GlassTextField::set_text;
    let _: fn(&mut GlassSecureField, &mut Context<GlassSecureField>) = GlassSecureField::select_all;
    let board = GlassFieldClipboard::default();
    let other = board.clone();
    board.set_text(Some("example".into()));
    assert_eq!(other.text().as_deref(), Some("example"));
    other.set_text(None);
    assert!(board.text().is_none());
    assert_eq!(std::mem::size_of::<GlassFieldSubmit>(), 0);
}

#[test]
fn split_views_accept_arbitrary_panes() {
    use glassloom::GlassSplitView;
    element(
        GlassSplitView::horizontal("workspace", div(), "Detail")
            .minimums(px(80.), px(100.))
            .initial_size(px(120.))
            .label("Sidebar width")
            .on_resize(|_: Pixels, _, _| {}),
    );
    element(GlassSplitView::vertical("preview", "Preview", div()));
}

#[test]
fn adaptive_layout() {
    use glassloom::{GlassGeometry, GlassGeometryReader, GlassViewThatFits, gpui::prelude::*};
    element(GlassViewThatFits::horizontal().child("Library").child("…"));
    element(GlassViewThatFits::vertical().child(div()));
    element(GlassViewThatFits::both());
    element(GlassGeometryReader::new(|stage: GlassGeometry| {
        GlassGeometryReader::new(move |child| {
            let _ = (child.frame, child.local(), child.scale_factor);
            div().w(child.relative_to(stage).size.width)
        })
    }));
}

#[test]
fn adaptive_colors_and_gradient_fills() {
    use glassloom::{GlassColor, GlassGradient};
    let colors = [
        (0., GlassColor::rgb(0x2454ed)),
        (0.4, GlassColor::adaptive(0x17beb7, 0x35d699).opacity(0.75)),
        (1., GlassColor::rgb(0xff6040)),
    ];
    element(colors[0].1);
    element(GlassGradient::linear(point(0., 0.), point(1., 1.), colors));
    element(GlassGradient::radial(
        point(0.5, 0.5),
        px(12.),
        px(60.),
        colors,
    ));
    element(GlassGradient::angular(point(0.5, 0.5), -45., 270., colors));
}

#[test]
fn paths_and_inherited_corners() {
    use glassloom::{
        GlassCanvas, GlassContainerShape, GlassDrawing, GlassGeometryReader, GlassPath,
        gpui::{FillRule, prelude::*},
    };
    let frame = Bounds::new(point(px(0.), px(0.)), size(px(40.), px(32.)));
    let mut path = GlassPath::rect(frame);
    path.move_to(point(px(4.), px(4.)));
    path.line_to(point(px(16.), px(4.)));
    path.quad_to(point(px(24.), px(8.)), point(px(16.), px(24.)));
    path.cubic_to(
        point(px(14.), px(28.)),
        point(px(6.), px(22.)),
        point(px(4.), px(4.)),
    );
    path.close();
    assert!(path.contains(point(px(2.), px(2.)), FillRule::EvenOdd));
    element(GlassCanvas::new(move |ctx: &mut GlassDrawing<'_>, _| {
        ctx.clipped(frame, |draw| {
            draw.translated(point(px(1.), px(2.)), |draw| {
                draw.fill(&path, rgb(0x2277ee), FillRule::NonZero);
                draw.stroke(&path, rgb(0xff4444), px(2.));
            });
        });
    }));
    element(GlassGeometryReader::new(|g| {
        let container = GlassContainerShape::new(g, px(20.));
        let _ = container.radius_in(g.frame);
        div()
            .child(GlassContainerShape::relative(container, rgb(0xff0000)))
            .child(GlassContainerShape::concentric(container, rgb(0x00ffff)))
    }));
}

#[test]
fn decoded_bitmap_consumer_api() {
    let _: fn(&mut App) = |cx| {
        let image = glassloom::GlassImage::from_rgba8(1, 1, 2., vec![12, 34, 56, 128], cx).unwrap();
        assert_eq!(image.intrinsic_size(), size(px(0.5), px(0.5)));
        element(image.clone());
        element(image.clone().scaled_to_fit());
        element(
            image
                .clone()
                .scaled_to_fill()
                .aligned(point(1., 0.))
                .clipped(),
        );
        element(image.tinted(rgb(0x8946bd), cx).resizable());
    };
}

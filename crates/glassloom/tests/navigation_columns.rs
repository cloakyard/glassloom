#[test]
fn navigation_columns_match_the_shared_compact_cases() {
    use glassloom::{
        GlassLayoutDirection,
        GlassNavigationColumn::*,
        GlassNavigationSplitView,
        GlassNavigationVisibility::*,
        gpui::{div, px},
    };
    let cases: Vec<(f32, String, String, bool, Vec<String>)> =
        serde_json::from_str(include_str!("navigation-columns.json")).unwrap();
    for (width, visibility, preferred, triple, expected) in cases {
        let view = GlassNavigationSplitView::new(div(), div());
        let view = if triple { view.content(div()) } else { view };
        let view = view
            .visibility(match visibility.as_str() {
                "All" => All,
                "DoubleColumn" => DoubleColumn,
                "DetailOnly" => DetailOnly,
                _ => panic!("unknown visibility"),
            })
            .adaptive(
                px(width),
                match preferred.as_str() {
                    "Sidebar" => Sidebar,
                    "Content" => Content,
                    "Detail" => Detail,
                    _ => panic!("unknown column"),
                },
            )
            .layout_direction(GlassLayoutDirection::RightToLeft)
            .resizable("mail", |_, _, _, _| {})
            .resize_labels("Resize mailboxes", "Resize messages");
        let actual: Vec<_> = view
            .visible_columns()
            .iter()
            .map(|c| format!("{c:?}"))
            .collect();
        assert_eq!(actual, expected, "{width} {visibility} {preferred}");
    }
}

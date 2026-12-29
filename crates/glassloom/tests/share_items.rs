use glassloom::{GlassShareItem, GlassSharePreview};

#[derive(serde::Deserialize)]
struct Sample {
    text: Option<String>,
    url: Option<String>,
    title: Option<String>,
    value: Option<String>,
    caption: Option<String>,
}

#[test]
fn review_and_handoff_use_the_same_strings_as_the_web_controller() {
    let samples: Vec<Sample> = serde_json::from_str(include_str!("share-items.json")).unwrap();
    for sample in samples {
        let item = match (sample.text, sample.url) {
            (Some(text), None) => GlassShareItem::text(text),
            (None, Some(url)) => GlassShareItem::url(&url),
            _ => panic!("Each share fixture needs one field"),
        };
        assert_eq!(
            item.as_ref().map(GlassShareItem::value),
            sample.value.as_deref()
        );
        if let (Some(item), Some(title)) = (item, sample.title) {
            let original = item.title().to_owned();
            let item = item.preview(GlassSharePreview::new(title));
            assert_eq!(item.title(), sample.caption.unwrap_or(original));
            assert_eq!(Some(item.value()), sample.value.as_deref());
        }
    }
}

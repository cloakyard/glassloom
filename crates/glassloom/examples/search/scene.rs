use glassloom::{
    GlassButton, GlassButtonSize, GlassContentUnavailableView, GlassSearch, GlassSearchSubmit,
    gpui::{
        App, Context, Entity, FontWeight, Render, Window, WindowAppearance, div, prelude::*, px,
        rgb, rgba,
    },
};

const PLACES: [(&str, u32); 4] = [
    ("Lake", 0x00c3d0),
    ("Lagoon", 0xff8d28),
    ("Larch", 0xcb30e0),
    ("Pine", 0x34c759),
];

fn matches(query: &str, scope: usize) -> Vec<(&'static str, u32)> {
    let term = query.to_lowercase();
    PLACES
        .iter()
        .take(if scope == 0 { 4 } else { 2 })
        .copied()
        .filter(|(s, _)| s.to_lowercase().contains(&term))
        .collect()
}

pub struct Example {
    search: Entity<GlassSearch>,
    submits: usize,
    host_keys: bool,
}

impl Example {
    pub fn new(w: &mut Window, cx: &mut Context<Self>) -> Self {
        Self::with_search(w, cx, |search| search)
    }

    pub fn with_search(
        w: &mut Window,
        cx: &mut Context<Self>,
        configure: impl FnOnce(GlassSearch) -> GlassSearch,
    ) -> Self {
        let search = cx.new(|cx| {
            configure(
                GlassSearch::new("Find places", w, cx)
                    .scopes(["All", "Water"])
                    .suggestions(|query, scope| {
                        matches(query, scope)
                            .iter()
                            .map(|(name, _)| (*name).into())
                            .collect()
                    }),
            )
        });
        cx.observe(&search, |_, _, cx| cx.notify()).detach();
        cx.subscribe(&search, |s, _, _: &GlassSearchSubmit, cx| {
            s.submits += 1;
            cx.notify();
        })
        .detach();
        Self {
            search,
            submits: 0,
            host_keys: false,
        }
    }
    pub fn status(&self, cx: &App) -> String {
        let s = self.search.read(cx);
        format!(
            "query={} scope={} count={} submits={} presented={}",
            s.query(),
            s.scope(),
            matches(s.query(), s.scope()).len(),
            self.submits,
            s.is_presented()
        )
    }
}
impl Render for Example {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let night = matches!(
            w.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        let state = self.search.read(cx);
        let results = matches(state.query(), state.scope());
        let height = if state.is_presented() { 88. } else { 52. };
        let mut body = div()
            .absolute()
            .top(px(height))
            .w_full()
            .h(px(360.))
            .p(px(24.))
            .flex()
            .flex_col();
        if results.is_empty() {
            body = body.child(GlassContentUnavailableView::search(state.query()));
        }
        for (name, color) in results {
            body = body.child(
                div()
                    .flex()
                    .items_center()
                    .gap(px(14.))
                    .h(px(52.))
                    .text_size(px(16.))
                    .font_weight(FontWeight::MEDIUM)
                    .child(div().w(px(40.)).h(px(32.)).rounded(px(8.)).bg(rgb(color)))
                    .child(name),
            );
        }
        let search = self.search.clone();
        if std::env::var_os("GLASS_TRACE_FIXTURE").is_some() {
            println!("search state {}", self.status(cx));
        }
        div()
            .when(self.host_keys, |el| {
                let field = self.search.clone();
                el.on_key_down(move |event, _, cx| {
                    let scope = match event.keystroke.key.as_str() {
                        "f2" => 1,
                        "f3" => 2, // Exercise a stale index supplied by a host.
                        "f4" => 0,
                        _ => return,
                    };
                    field.update(cx, |s, cx| s.set_scope(scope, cx));
                })
            })
            .relative()
            .size_full()
            .bg(rgb(if night { 0x2c2c2b } else { 0xffffff }))
            .text_color(rgba(if night { 0xffffffdd } else { 0x000000dd }))
            .child(body)
            .child(
                div()
                    .absolute()
                    .top(px(height))
                    .h(px(1.))
                    .w_full()
                    .bg(rgba(if night { 0xffffff16 } else { 0x00000010 })),
            )
            .child(self.search.clone())
            .child(
                div()
                    .absolute()
                    .top_0()
                    .left(px(24.))
                    .h(px(52.))
                    .flex()
                    .items_center()
                    .font_weight(FontWeight::SEMIBOLD)
                    .child("Library"),
            )
            .child(
                div()
                    .absolute()
                    .top_0()
                    .right(px(296.))
                    .h(px(52.))
                    .flex()
                    .items_center()
                    .child(
                        GlassButton::new("reset", "Reset", move |_, cx| {
                            search.update(cx, |s, cx| s.set_query("", cx))
                        })
                        .control_size(GlassButtonSize::Regular),
                    ),
            )
    }
}

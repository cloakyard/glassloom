//! Additional starting points for the public search example and Metal replay.
use glassloom::{GlassTextStyle, gpui::Focusable};

include!("scene.rs");

pub fn water(w: &mut Window, cx: &mut Context<Example>) -> Example {
    let mut scene = Example::with_search(w, cx, |s| {
        s.render_suggestion(|label, selected| {
            let color = PLACES.iter().find(|p| p.0 == label.as_ref()).unwrap().1;
            let side = if selected { 12. } else { 10. };
            div()
                .flex()
                .gap(px(8.))
                .items_center()
                .child(div().size(px(side)).bg(rgb(color)).rounded(px(3.)))
                .child(label.clone())
        })
    });
    scene.host_keys = true;
    scene.search.update(cx, |s, cx| assert!(s.set_scope(1, cx)));
    scene
}

#[allow(dead_code)]
pub fn field(s: &Example) -> Entity<GlassSearch> {
    s.search.clone()
}

pub struct Recovery {
    root: gpui::FocusHandle,
    field: Entity<GlassSearch>,
    text: [String; 3],
    pub calls: usize,
    large: bool,
}

impl Recovery {
    pub fn new(text: [String; 3], large: bool, w: &mut Window, cx: &mut Context<Self>) -> Self {
        let root = cx.focus_handle().tab_stop(false);
        #[cfg(gpui_accesskit)]
        w.focus(&root, cx);
        #[cfg(not(gpui_accesskit))]
        w.focus(&root);
        Self {
            root,
            field: cx.new(|cx| GlassSearch::new("Find places", w, cx)),
            text,
            calls: 0,
            large,
        }
    }
}

impl Render for Recovery {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let host = cx.weak_entity();
        let body = div()
            .size_full()
            .track_focus(&self.root)
            .on_key_down(GlassButton::handle_tab)
            .bg(rgb(
                if matches!(
                    w.appearance(),
                    WindowAppearance::Dark | WindowAppearance::VibrantDark
                ) {
                    0x202020
                } else {
                    0xffffff
                },
            ));
        if std::env::var_os("GLASS_TRACE_FIXTURE").is_some() {
            println!("recovery calls {}", self.calls);
        }
        if self.calls != 0 {
            return body.child(self.field.clone());
        }
        let [title, description, action] = self.text.clone();
        let panel = GlassContentUnavailableView::new("empty", title).description(description);
        let panel = if self.large {
            panel.text_style(GlassTextStyle::TITLE_3.scaled(2.))
        } else {
            panel
        };
        body.child(
            panel.action(
                GlassButton::new("recover", action, move |w, cx| {
                    host.update(cx, |s, cx| {
                        s.calls += 1;
                        #[cfg(gpui_accesskit)]
                        w.focus(&s.field.focus_handle(cx), cx);
                        #[cfg(not(gpui_accesskit))]
                        w.focus(&s.field.focus_handle(cx));
                        cx.notify();
                    })
                    .unwrap();
                })
                .control_size(GlassButtonSize::Regular),
            ),
        )
    }
}

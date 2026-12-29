//! Two editing entities, independent of the chosen layout. Typing a name
//! narrows the proposal. Typing a city restores the original width.
use glassloom::{
    GlassButton, GlassControlPresentation, GlassGeometryReader, GlassTextField, GlassViewThatFits,
    gpui::{
        Context, Div, Entity, FocusHandle, KeyDownEvent, Render, Window, div, prelude::*, px, size,
    },
};

pub struct Address {
    name: Entity<GlassTextField>,
    city: Entity<GlassTextField>,
    root: FocusHandle,
    eager: bool,
}

impl Address {
    pub fn new(window: &mut Window, cx: &mut Context<Self>) -> Self {
        let mut editor = |prompt| {
            let field = cx.new(|cx| GlassTextField::new(prompt, window, cx));
            cx.observe(&field, |_, _, cx| cx.notify()).detach();
            field
        };
        let name = editor("Enter name");
        let city = editor("Enter city");
        let root = cx.focus_handle().tab_stop(false);
        #[cfg(gpui_accesskit)]
        window.focus(&root, cx);
        #[cfg(not(gpui_accesskit))]
        window.focus(&root);
        Self {
            name,
            city,
            root,
            eager: std::env::args().any(|arg| arg == "--measure-all"),
        }
    }
}

fn pair(name: Entity<GlassTextField>, city: Entity<GlassTextField>, row: bool) -> Div {
    println!("build {}", if row { "row" } else { "column" });
    let field = |value| div().w(px(168.)).h(px(24.)).child(value);
    div()
        .size_full()
        .flex()
        .when(row, |el| el.gap(px(12.)))
        .when(!row, |el| el.flex_col().gap(px(8.)))
        .child(field(name))
        .child(field(city))
}

impl Render for Address {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let narrow = !self.name.read(cx).is_empty() && self.city.read(cx).is_empty();
        let (name, city) = (self.name.clone(), self.city.clone());
        let eager = self.eager;
        let frame = GlassGeometryReader::new(move |root| {
            let width = px(if narrow { 346. } else { 348. });
            let left = (root.local().size.width - width) * 0.5 - px(if narrow { 20. } else { 0. });
            let top =
                (root.local().size.height - px(96.)) * 0.5 - px(if narrow { 16. } else { 0. });
            div().relative().size_full().child(
                div()
                    .absolute()
                    .left(left)
                    .top(top)
                    .w(width)
                    .h(px(96.))
                    .child(GlassGeometryReader::new(move |slot| {
                        let offset = slot.relative_to(root).origin;
                        println!(
                            "slot {} {} {} {}",
                            f32::from(offset.x),
                            f32::from(offset.y),
                            f32::from(slot.frame.size.width),
                            f32::from(slot.frame.size.height)
                        );
                        let fit = GlassViewThatFits::horizontal();
                        let row = size(px(348.), px(24.));
                        let column = size(px(168.), px(56.));
                        let wide = (name.clone(), city.clone());
                        if eager {
                            fit.child(
                                div()
                                    .w(row.width)
                                    .h(row.height)
                                    .child(pair(wide.0, wide.1, true)),
                            )
                            .child(
                                div()
                                    .w(column.width)
                                    .h(column.height)
                                    .child(pair(name, city, false)),
                            )
                        } else {
                            fit.fixed(row, move || pair(wide.0, wide.1, true))
                                .fixed(column, move || pair(name, city, false))
                        }
                    })),
            )
        });
        div()
            .size_full()
            .relative()
            .track_focus(&self.root)
            .on_key_down(GlassButton::handle_tab)
            .on_key_down(cx.listener(|_, event: &KeyDownEvent, _, cx| {
                if event.keystroke.key == "f2" {
                    let next = match GlassControlPresentation::current(cx) {
                        GlassControlPresentation::Desktop => GlassControlPresentation::Touch,
                        GlassControlPresentation::Touch => GlassControlPresentation::Desktop,
                    };
                    next.apply(cx);
                    println!("profile {next:?}");
                }
            }))
            .child(
                div()
                    .absolute()
                    .left(px(40.))
                    .top(px(34.))
                    .w(px(440.))
                    .h(px(312.))
                    .child(frame),
            )
    }
}

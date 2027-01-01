//! Hidden GPUI focus traversal in a stacked value taller than its pane.
//! Run with cargo run -p glassloom --example form_focus on macOS.
use glassloom::{
    GlassForm, GlassFormSection, GlassLabeledContent, GlassScrollReader, GlassTextField,
    gpui::{
        Application, Context, Entity, Focusable, Render, Window, WindowOptions, div, prelude::*,
        px, size,
    },
};
use std::{cell::Cell, rc::Rc};

struct Panel {
    fields: [Entity<GlassTextField>; 2],
    reader: GlassScrollReader,
    y: Rc<Cell<[f32; 2]>>,
}

impl Render for Panel {
    fn render(&mut self, _: &mut Window, _: &mut Context<Self>) -> impl IntoElement {
        let y = self.y.clone();
        let pair = div()
            .flex()
            .flex_col()
            .gap(px(120.))
            .children(self.fields.clone())
            .on_children_prepainted(move |rows, _, _| {
                y.set([rows[0].top().into(), rows[1].top().into()])
            });
        GlassForm::grouped()
            .section(
                GlassFormSection::new("Address").stacked(GlassLabeledContent::new("Lines", pair)),
            )
            .scrollable("form", &self.reader, size(px(320.), px(88.)))
    }
}

fn main() {
    #[cfg(gpui_accesskit)]
    let runtime: Application = gpui_linux::application();
    #[cfg(not(gpui_accesskit))]
    let runtime = Application::new();
    runtime.run(|cx| {
        let app = cx.open_window(
            WindowOptions {
                show: false,
                focus: false,
                titlebar: None,
                ..Default::default()
            },
            |w, cx| {
                cx.new(|cx| Panel {
                    fields: ["First", "Last"]
                        .map(|name| cx.new(|cx| GlassTextField::new(name, w, cx))),
                    reader: GlassScrollReader::new(),
                    y: Default::default(),
                })
            },
        );
        cx.spawn(async move |cx| {
            #[cfg(gpui_accesskit)]
            let app = app.await.unwrap();
            #[cfg(not(gpui_accesskit))]
            let app = app.unwrap();
            for (step, index) in [0, 1, 1, 0].into_iter().enumerate() {
                if step == 2 {
                    cx.update_window(app.into(), |_, w, cx| {
                        w.dispatch_keystroke(gpui::Keystroke::parse("pageup").unwrap(), cx);
                    })
                    .unwrap();
                } else {
                    app.update(cx, |panel, w, cx| {
                        let focus = panel.fields[index].focus_handle(cx);
                        #[cfg(gpui_accesskit)]
                        match step {
                            0 => w.focus(&focus, cx),
                            1 => w.focus_next(cx),
                            _ => w.focus_prev(cx),
                        };
                        #[cfg(not(gpui_accesskit))]
                        match step {
                            0 => w.focus(&focus),
                            1 => w.focus_next(),
                            _ => w.focus_prev(),
                        };
                        cx.notify();
                    })
                    .unwrap();
                }
                for _ in 0..3 {
                    cx.update_window(app.into(), |_, w, cx| {
                        let frame = w.draw(cx);
                        #[cfg(gpui_accesskit)]
                        frame.clear(cx);
                        #[cfg(not(gpui_accesskit))]
                        frame.clear();
                    })
                    .unwrap();
                }
                app.update(cx, |panel, w, cx| {
                    assert!(panel.fields[index].focus_handle(cx).is_focused(w));
                    let y = panel.y.get()[index];
                    if step == 2 {
                        // Explicit paging may scroll the current editor out of view.
                        assert!(y >= 88., "page movement snapped back to {y}");
                        println!("page up preserved at y={y}");
                        return;
                    }
                    // Both edges of a 24 pt editor plus its 4 pt ring must fit.
                    assert!(
                        y >= 4. && y + 24. + 4. <= 88.,
                        "field {index} outside the pane at {y}"
                    );
                    println!("field {index} visible at y={y}");
                })
                .unwrap();
            }
            #[cfg(gpui_accesskit)]
            cx.update(|cx| cx.quit());
            #[cfg(not(gpui_accesskit))]
            cx.update(|cx| cx.quit()).unwrap();
        })
        .detach();
    });
}

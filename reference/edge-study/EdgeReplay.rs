//! Use one virtualized GlassScrollView for all profile, bar and chart combinations.
use glassloom::{
    GlassButton, GlassControlPresentation as Presentation, GlassSafeAreaBar, GlassScrollAnchor,
    GlassScrollEdgeStyle as Style, GlassScrollReader, GlassScrollView,
    gpui::{
        Application, Bounds, Context, Render, Window, WindowBounds, WindowOptions, div, prelude::*,
        px, rgb, size,
    },
};
use serde_json::json;

#[derive(Default)]
struct Study {
    readers: [GlassScrollReader; 4],
    alternate: bool,
    local: Option<Presentation>,
    edges: [Style; 2],
}

impl Render for Study {
    fn render(&mut self, _: &mut Window, _: &mut Context<Self>) -> impl IntoElement {
        let alt = self.alternate;
        let mut row = div().flex().w(px(352.)).h(px(320.));
        for k in 0..4 {
            let bar = |end: usize| {
                let label = if end == 0 { "↑" } else { "↓" };
                let button = GlassButton::new(("pin", 2 * k + end), label, |_, _| {})
                    .content(div().child(label))
                    .on_shared_surface(size(px(40.), px(40.)));
                let height = [56., 44.][end] + if alt { 16. } else { 0. };
                let mut bar = GlassSafeAreaBar::new(
                    px(height),
                    div()
                        .size_full()
                        .flex()
                        .justify_center()
                        .items_center()
                        .child(button),
                )
                .edge_style(self.edges[end]);
                if let Some(mode) = self.local {
                    bar = bar.presentation(mode);
                }
                bar
            };
            let mut view = GlassScrollView::vertical(("view", k), &self.readers[k], px(320.));
            if k & 1 != 0 {
                view = view.start_bar(bar(0));
            }
            if k & 2 != 0 {
                view = view.end_bar(bar(1));
            }
            row = row.child(view.items(36, size(px(88.), px(20.)), move |i, _, _| {
                let swatches = if alt {
                    [0xcccccc, 0x333333]
                } else {
                    [0x404040, 0xbfbfbf]
                };
                div().w(px(88.)).h(px(20.)).bg(rgb(swatches[(i / 4) % 2]))
            }));
        }
        row
    }
}

fn main() {
    let dark = std::env::args().nth(1).unwrap() == "dark";
    Application::new().run(move |cx| {
        unsafe extern "C" { fn glassloom_edge_appearance(dark:bool); }
        unsafe { glassloom_edge_appearance(dark); }
        let app=cx.open_window(WindowOptions {
            window_bounds:Some(WindowBounds::Windowed(Bounds::centered(None,
                size(px(352.),px(320.)), cx))),
            titlebar:None,show:false,focus:false,..Default::default()
        },|_,cx| cx.new(|_|Study::default())).unwrap();
        cx.spawn(async move |cx| {
            use Presentation::*;
            use Style::*;
            let mut receipts=vec![];
            for alternate in [false,true] {
                for (tag,global,local) in [("desktop",Desktop,None),("touch",Touch,None),
                    ("overrideDesktop",Touch,Some(Desktop)),("overrideTouch",Desktop,Some(Touch))] {
                    cx.update(|cx|global.apply(cx)).unwrap();
                    for (name,edges) in [("soft",[Soft,Soft]),("hard",[Hard,Hard]),
                        ("hidden",[Hidden,Hidden]),("hideTop",[Hidden,Soft]),("hideBottom",[Soft,Hidden])] {
                        app.update(cx,|s,w,cx|{
                            w.inspect_activation(true,cx);
                            s.alternate=alternate;
                            s.local=local;
                            s.edges=edges;
                            for reader in &s.readers { reader.scroll_to(17,GlassScrollAnchor::Center); }
                            cx.notify();
                        }).unwrap();
                        cx.update(|cx|cx.update_window(app.into(),|_,w,cx|{
                            w.draw(cx).clear();
                            let (rgba,device,_,width,height,_,_)=w.inspect_frame(cx);
                            assert_eq!((width,height),(704,640));
                            let chart=if alternate {"alternate"}else{"original"};
                            let file=format!("{chart}-{tag}-{name}.png");
                            image::save_buffer(&file,&rgba,width,height,image::ColorType::Rgba8).unwrap();
                            receipts.push(json!({"file":file,"device":device,"scale":w.scale_factor(),
                               "appearance":format!("{:?}",w.appearance()),"reduced":w.reduced_transparency(),
                               "contrast":w.inspect_contrast()}));
                        }).unwrap()).unwrap();
                    }
                }
            }
            println!("{}",json!(receipts));
            cx.update(|cx| cx.quit()).unwrap();
        }).detach();
    });
}

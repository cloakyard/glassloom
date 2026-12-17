//! Resize both rules and narrow the window. Use 1, 2 and 3 for columns, R to mirror and 0 to reset widths.
//! Set GLASSLOOM_WAYPOINTS_DIR to an existing app directory to remember widths.
#[path = "waypoints/layout.rs"]
mod layout;
#[path = "support/pane_file.rs"]
mod pane_file;

use glassloom::{
    GlassButton, GlassLayoutDirection, GlassNavigationColumn as Column, GlassNavigationSplitView,
    gpui::{
        App, Application, Bounds, Context, FocusHandle, KeyDownEvent, Pixels, Render, Window,
        WindowBounds, WindowOptions, div, prelude::*, px, rgb, size,
    },
};

const BOOKS: [&str; 3] = ["Coast", "Highlands", "Woodlands"];
const PAGES: [[&str; 3]; 3] = [
    ["Low tide", "Island ferry", "West pier"],
    ["Blue hour", "Juniper pass", "Last light"],
    ["Fern gully", "River bend", "Pine trail"],
];
const TIMES: [[&str; 3]; 3] = [
    ["06:45", "10:20", "17:30"],
    ["05:40", "12:05", "19:50"],
    ["08:35", "13:10", "16:30"],
];

fn default_widths() -> [Pixels; 2] {
    [px(182.), px(240.)]
}

struct Journals {
    root: FocusHandle,
    journals: [FocusHandle; 3],
    entries: [[FocusHandle; 3]; 3],
    back: FocusHandle,
    book: usize,
    pages: [usize; 3],
    preferred: Column,
    layout: layout::Preferences,
    rtl: bool,
}

impl Journals {
    fn show(&mut self, column: Column, cx: &mut Context<Self>) {
        self.preferred = column;
        println!(
            "show {column:?} {} {}",
            BOOKS[self.book], PAGES[self.book][self.pages[self.book]]
        );
        cx.notify();
    }
}

impl Render for Journals {
    fn render(&mut self, window: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let panel = |color| {
            div()
                .size_full()
                .bg(rgb(color))
                .flex()
                .flex_col()
                .gap(px(16.))
                .items_center()
                .justify_center()
        };
        let book = self.book;
        let page = self.pages[book];
        let sidebar = panel(0xd1e7e6)
            .child("Journals")
            .children(BOOKS.iter().enumerate().map(|(i, &name)| {
                let view = cx.weak_entity();
                GlassButton::new(name, name, move |_, cx| {
                    let _ = view.update(cx, |s, cx| {
                        s.book = i;
                        s.show(Column::Content, cx);
                    });
                })
                .track_focus(&self.journals[i])
            }));
        let content =
            panel(0xe3ecf5)
                .child(BOOKS[book])
                .children(PAGES[book].iter().enumerate().map(|(i, &name)| {
                    let view = cx.weak_entity();
                    GlassButton::new(name, name, move |_, cx| {
                        let _ = view.update(cx, |s, cx| {
                            s.pages[book] = i;
                            s.show(Column::Detail, cx);
                        });
                    })
                    .track_focus(&self.entries[book][i])
                }));
        let view = cx.weak_entity();
        let detail = panel(0xfff8ed)
            .child(TIMES[book][page])
            .child(div().text_size(px(24.)).child(PAGES[book][page]))
            .child(
                GlassButton::new(
                    "pages",
                    format!("Pages for {}", PAGES[book][page]),
                    move |_, cx| {
                        let _ = view.update(cx, |s, cx| s.show(Column::Content, cx));
                    },
                )
                .content("Pages")
                .track_focus(&self.back),
            );
        let view = cx.weak_entity();
        let columns = GlassNavigationSplitView::new(sidebar, detail)
            .content(content)
            .minimum_widths(px(160.), px(212.), px(240.))
            .sidebar_width(self.layout.widths[0])
            .content_width(self.layout.widths[1])
            .resize_revision(self.layout.revision)
            .layout_direction(if self.rtl {
                GlassLayoutDirection::RightToLeft
            } else {
                GlassLayoutDirection::LeftToRight
            })
            .adaptive(window.viewport_size().width, self.preferred)
            .focus_target(Column::Sidebar, &self.journals[book])
            .focus_target(Column::Content, &self.entries[book][page])
            .focus_target(Column::Detail, &self.back)
            .resize_labels("Resize journals", "Resize pages")
            .resizable("journals", move |column, width, _, cx| {
                let _ = view.update(cx, |s, cx| {
                    s.layout.commit(column, width);
                    println!("resized {column:?} {}", f32::from(width));
                    cx.notify();
                });
            });
        let mut bar = div()
            .flex()
            .flex_none()
            .gap(px(8.))
            .h(px(60.))
            .w_full()
            .items_center()
            .justify_center()
            .bg(rgb(0xe8edef));
        for (label, column) in [
            ("Journals", Column::Sidebar),
            ("Pages", Column::Content),
            ("Note", Column::Detail),
        ] {
            let view = cx.weak_entity();
            bar = bar.child(GlassButton::new(
                ("go", column as usize),
                label,
                move |_, cx| {
                    let _ = view.update(cx, |s, cx| s.show(column, cx));
                },
            ));
        }
        div()
            .size_full()
            .flex()
            .flex_col()
            .text_color(rgb(0x162d3e))
            .track_focus(&self.root)
            .on_key_down(GlassButton::handle_tab)
            .on_key_down(cx.listener(|s, e: &KeyDownEvent, _, cx| {
                if e.keystroke.modifiers != Default::default() {
                    return;
                }
                match e.keystroke.key.as_str() {
                    "0" => {
                        s.layout.reset();
                        cx.notify();
                    }
                    "1" => s.show(Column::Sidebar, cx),
                    "2" => s.show(Column::Content, cx),
                    "3" => s.show(Column::Detail, cx),
                    "r" => {
                        s.rtl = !s.rtl;
                        println!("mirrored {}", s.rtl);
                        cx.notify();
                    }
                    _ => {}
                }
            }))
            .child(bar)
            .child(div().flex_1().min_h(px(0.)).w_full().child(columns))
    }
}

fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(840.), px(440.)), cx);
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            |window, cx| {
                window.set_window_title("Waypoints");
                let root = cx.focus_handle().tab_stop(false);
                #[cfg(gpui_accesskit)]
                window.focus(&root, cx);
                #[cfg(not(gpui_accesskit))]
                window.focus(&root);
                cx.new(|cx| Journals {
                    root,
                    journals: std::array::from_fn(|_| cx.focus_handle().tab_stop(true)),
                    entries: std::array::from_fn(|_| {
                        std::array::from_fn(|_| cx.focus_handle().tab_stop(true))
                    }),
                    back: cx.focus_handle().tab_stop(true),
                    book: 0,
                    pages: [0; 3],
                    preferred: Column::Sidebar,
                    layout: layout::Preferences::open(cx),
                    rtl: false,
                })
            },
        );
        #[cfg(gpui_accesskit)]
        opened.detach_and_log_err(cx);
        #[cfg(not(gpui_accesskit))]
        opened.unwrap();
        cx.activate(true);
    });
}

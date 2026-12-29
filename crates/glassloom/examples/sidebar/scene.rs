use glassloom::{
    GlassButton, GlassLayers, GlassList, GlassListRow, GlassListSection, GlassListState,
    GlassMaterial, GlassStack, GlassSurface,
    gpui::{
        App, Context, FocusHandle, FontWeight, KeyDownEvent, Render, Window, div, prelude::*, px,
        rgb,
    },
};

const LABELS: [&str; 11] = [
    "", "Inbox", "Saved", "Local", "Recent", "Archive", "Projects", "Design", "Icons", "Notes",
    "Shared",
];

pub struct Library {
    root: FocusHandle,
    state: GlassListState,
    favorites: Vec<usize>,
    study: bool,
    record_details: bool,
    inbox: usize,
}

fn folder(id: usize, inbox: usize) -> GlassListRow {
    let count = match id {
        1 => inbox,
        4 => 5,
        8 => 3,
        10 => 103,
        _ => 0,
    };
    GlassListRow::new(id, LABELS[id])
        .marker(rgb(0xf22900 + (id as u32 * 23)))
        .badge(count)
}

impl Library {
    pub fn new(study: bool, window: &mut Window, cx: &mut App) -> Self {
        // Tab needs a dispatch path even before the first pointer action.
        let root = cx.focus_handle();
        #[cfg(gpui_accesskit)]
        window.focus(&root, cx);
        #[cfg(not(gpui_accesskit))]
        window.focus(&root);
        let library = Self {
            root,
            state: GlassListState::new(Some(1)),
            favorites: vec![1, 2],
            study,
            record_details: study && std::env::args().any(|arg| arg == "--sidebar-study"),
            inbox: 12,
        };
        library.record();
        library
    }

    fn record(&self) {
        if self.record_details {
            let expanded = [3, 6, 7].map(|id| self.state.is_expanded(id));
            println!(
                r#"sidebar state {{"selection":{},"expanded":{:?},"favorites":{:?},"inbox":{}}}"#,
                self.state.selection.unwrap_or(0),
                expanded,
                self.favorites,
                self.inbox
            );
        }
        if self.study {
            println!(
                "sidebar {} {}",
                self.state.selection.unwrap_or(0),
                u8::from(self.state.is_expanded(3))
            );
        }
    }

    fn edit(&mut self, key: &str, cx: &mut Context<Self>) {
        match key {
            "b" => {
                self.inbox = match self.inbox {
                    12 => 0,
                    0 => 999,
                    _ => 12,
                }
            }
            "m" => self.favorites.reverse(),
            "i" if !self.favorites.contains(&10) => self.favorites.insert(0, 10),
            "d" => {
                self.favorites.retain(|&id| id != 10);
                if self.state.selection == Some(10) {
                    self.state.selection = Some(1);
                }
            }
            _ => return,
        }
        self.record();
        cx.notify();
    }

    fn details(&self, window: &Window, cx: &Context<Self>) -> impl IntoElement {
        let (surface, ink) =
            GlassSurface::new(GlassMaterial::Regular, px(24.)).with_adaptive_foreground(window);
        let id = self.state.selection.unwrap_or_default();
        let edit = |label: &'static str, key: &'static str| {
            let owner = cx.weak_entity();
            GlassButton::new(label, label, move |_, cx| {
                let _ = owner.update(cx, |view, cx| view.edit(key, cx));
            })
        };
        let action = if self.favorites.contains(&10) {
            edit("Remove Shared", "d")
        } else {
            edit("Add Shared", "i")
        };
        GlassLayers::new()
            .w(px(224.))
            .h(px(198.))
            .child(surface)
            .child(
                GlassStack::vertical()
                    .gap(px(12.))
                    .text_color(ink)
                    .child(
                        div()
                            .text_size(px(21.))
                            .font_weight(FontWeight::SEMIBOLD)
                            .child(LABELS[id]),
                    )
                    .child(div().w(px(172.)).child(GlassStack::vertical().divider()))
                    .child(edit("Reverse favorites", "m"))
                    .child(action),
            )
    }
}

impl Render for Library {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let owner = cx.weak_entity();
        let folder = |id| folder(id, self.inbox);
        let folders = GlassList::new("folders", &self.state, move |next, _, cx| {
            let _ = owner.update(cx, |view, cx| {
                view.state = next;
                view.record();
                cx.notify();
            });
        })
        .size(px(248.), w.viewport_size().height)
        .section(
            GlassListSection::new("Favorites").rows(self.favorites.iter().copied().map(folder)),
        )
        .section(GlassListSection::new("Library").rows([
            folder(3).children([folder(4), folder(5)]),
            folder(6).children([folder(7).children([folder(8)]), folder(9)]),
        ]));
        div()
            .size_full()
            .flex()
            .bg(rgb(0x1a3852))
            .child(folders)
            .when(!self.study, |el| {
                el.child(
                    div()
                        .relative()
                        .overflow_hidden()
                        .flex_1()
                        .h_full()
                        .flex()
                        .items_center()
                        .justify_center()
                        .child(
                            div()
                                .absolute()
                                .size(px(270.))
                                .top(px(-42.))
                                .left(px(55.))
                                .rounded_full()
                                .bg(rgb(0x2b909c)),
                        )
                        .child(self.details(w, cx)),
                )
            })
            .track_focus(&self.root)
            .on_key_down(GlassButton::handle_tab)
            .on_key_down(cx.listener(|view, event: &KeyDownEvent, _, cx| {
                if event.keystroke.modifiers == Default::default() && !event.is_held {
                    view.edit(&event.keystroke.key, cx);
                }
            }))
    }
}

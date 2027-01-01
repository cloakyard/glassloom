use glassloom::{
    GlassButton, GlassColor, GlassCommand, GlassCommandGroup, GlassCommandMenu,
    GlassCommandPlacement, GlassCommands,
    GlassDefaultToolbarItem::Inspector,
    GlassFieldClipboard, GlassInspector, GlassSlider, GlassTextField, GlassToolbar,
    GlassToolbarPlacement,
    commands::{CustomizeToolbar, ToggleInspector, ToggleSidebar, ToggleToolbar},
    gpui::{
        self, App, Context, Entity, FocusHandle, Focusable, FontWeight, Render, Window, div,
        prelude::*, px, rgb,
    },
};

gpui::actions!(
    notes,
    [PinNote, ArchiveCopy, MarkDraft, SaveSnapshot, PrintNote]
);
#[cfg(target_os = "macos")]
gpui::actions!(notes, [QuitNotes]);

fn commands() -> GlassCommands {
    use GlassCommandPlacement::*;
    let file = GlassCommandMenu::new("File")
        .group(GlassCommandGroup::new("new"))
        .group(GlassCommandGroup::new("print").item(GlassCommand::shortcut(
            "Print…", PrintNote, "cmd-p", "ctrl-p",
        )))
        .place(
            "new",
            After,
            GlassCommandGroup::new("draft").item(GlassCommand::new("Mark Draft", MarkDraft)),
        )
        .unwrap()
        .place(
            "print",
            Replace,
            GlassCommandGroup::new("snapshot").item(GlassCommand::shortcut(
                "Save Snapshot",
                SaveSnapshot,
                "cmd-p",
                "ctrl-p",
            )),
        )
        .unwrap();
    let notes = GlassCommandMenu::new("Notebook").group(
        GlassCommandGroup::new("note")
            .item(GlassCommand::shortcut(
                "Pin Note",
                PinNote,
                "shift-cmd-p",
                "ctrl-shift-p",
            ))
            .item(GlassCommand::shortcut(
                "Archive Copy",
                ArchiveCopy,
                "shift-cmd-k",
                "ctrl-shift-k",
            )),
    );
    let mut commands = GlassCommands::new([
        file,
        GlassCommandMenu::edit(),
        GlassCommandMenu::view(),
        notes,
    ])
    .unwrap();
    commands.set_title(&ToggleSidebar, "Hide Sidebar");
    commands
}

pub fn install(cx: &mut App) {
    let commands = commands();
    commands.bind_keys(cx);
    #[cfg(target_os = "macos")]
    {
        cx.on_action(|_: &QuitNotes, cx| cx.quit());
        cx.bind_keys([gpui::KeyBinding::new("cmd-q", QuitNotes, None)]);
        let mut menus = vec![gpui::Menu {
            #[cfg(gpui_accesskit)]
            disabled: false,
            name: "Field Notes".into(),
            items: vec![gpui::MenuItem::action("Quit Field Notes", QuitNotes)],
        }];
        menus.extend(commands.menus().iter().map(GlassCommandMenu::native_menu));
        cx.set_menus(menus);
    }
}

fn focus(handle: &FocusHandle, w: &mut Window, cx: &mut App) {
    #[cfg(gpui_accesskit)]
    w.focus(handle, cx);
    #[cfg(not(gpui_accesskit))]
    {
        let _ = cx;
        w.focus(handle);
    }
}

// Persist the choices, never focus handles or mounted controls. A missing
// or unreadable file opens the same layout as a new window.
#[derive(Clone, Copy, Default, serde::Serialize, serde::Deserialize)]
#[serde(rename_all = "lowercase")]
enum Detail {
    #[default]
    Label,
    System,
}

#[derive(Clone, Copy, serde::Serialize, serde::Deserialize)]
struct Layout {
    pin: bool,
    leading: bool,
    detail: Detail,
    #[serde(default)]
    hidden: bool,
}

impl Default for Layout {
    fn default() -> Self {
        Self {
            pin: true,
            leading: false,
            detail: Detail::Label,
            hidden: false,
        }
    }
}

impl Layout {
    fn load(path: Option<&std::path::Path>) -> Self {
        path.and_then(|p| std::fs::read(p).ok())
            .and_then(|data| serde_json::from_slice(&data).ok())
            .unwrap_or_default()
    }
}

pub struct Notebook {
    commands: GlassCommands,
    title: Entity<GlassTextField>,
    location: Entity<GlassTextField>,
    root: FocusHandle,
    shelf: FocusHandle,
    details: FocusHandle,
    inspector: GlassInspector,
    sidebar: bool,
    toolbar: bool,
    customize: bool,
    layout: Layout,
    preferences: Option<std::path::PathBuf>,
    study: bool,
    pinned: bool,
    archive: Vec<(String, String)>,
    snapshot: Option<(String, String)>,
    strength: f32,
}

impl Notebook {
    pub fn new(w: &mut Window, cx: &mut Context<Self>) -> Self {
        let preferences = std::env::args_os()
            .skip_while(|a| a != "--layout")
            .nth(1)
            .map(std::path::PathBuf::from);
        // Keep the replay out of the user's system clipboard.
        let board = GlassFieldClipboard::default();
        let mut field = |name, text: &str| {
            let entity = cx.new(|cx| {
                let mut field = GlassTextField::new(name, w, cx).private_clipboard(board.clone());
                field.set_text(text, cx);
                field
            });
            cx.observe(&entity, |_, _, cx| cx.notify()).detach();
            entity
        };
        let title = field("Title", "North");
        let location = field("Location", "Lake");
        focus(&title.read(cx).focus_handle(cx), w, cx);
        #[cfg(target_os = "macos")]
        cx.observe_window_activation(w, |s, w, cx| {
            if w.is_window_active() {
                s.commands.sync_native_titles(w, cx);
            }
        })
        .detach();
        Self {
            commands: commands(),
            title,
            location,
            root: cx.focus_handle(),
            shelf: cx.focus_handle().tab_stop(true),
            details: cx.focus_handle().tab_stop(true),
            inspector: GlassInspector::new()
                .column_width(px(160.), px(185.), px(240.))
                .content_minimum(px(450.)),
            sidebar: true,
            toolbar: true,
            customize: false,
            layout: Layout::load(preferences.as_deref()),
            preferences,
            study: std::env::args_os().any(|arg| arg == "--desk-study"),
            pinned: false,
            archive: vec![],
            snapshot: None,
            strength: 0.5,
        }
    }

    fn observation(&self, w: &Window, cx: &App) -> serde_json::Value {
        let focus = if self.title.read(cx).focus_handle(cx).is_focused(w) {
            "title"
        } else if self.location.read(cx).focus_handle(cx).is_focused(w) {
            "location"
        } else if self.details.is_focused(w) {
            "slider"
        } else {
            "other"
        };
        serde_json::json!({
            "focus": focus, "toolbar": self.toolbar, "editing": self.customize, "layout": self.layout,
            "inspector": self.inspector.is_presented(), "sidebar": self.sidebar,
            "strength": (self.strength * 100.).round() as i32, "pinned": self.pinned,
        })
    }

    fn change(&mut self, edit: fn(&mut Layout), cx: &mut Context<Self>) {
        edit(&mut self.layout);
        if let Some(file) = &self.preferences
            && let Err(error) = std::fs::write(file, serde_json::to_vec(&self.layout).unwrap())
        {
            eprintln!("Could not save toolbar layout: {error}");
        }
        cx.notify();
    }

    fn refresh_commands(&mut self, _w: &Window, _cx: &App) {
        let pin = self.commands.set_title(
            &PinNote,
            if self.pinned {
                "Unpin Note"
            } else {
                "Pin Note"
            },
        );
        let sidebar = self.commands.set_title(
            &ToggleSidebar,
            if self.sidebar {
                "Hide Sidebar"
            } else {
                "Show Sidebar"
            },
        );
        if pin || sidebar {
            #[cfg(target_os = "macos")]
            self.commands.sync_native_titles(_w, _cx);
        }
    }

    fn note(&self, cx: &App) -> (String, String) {
        (
            self.title.read(cx).text().to_owned(),
            self.location.read(cx).text().to_owned(),
        )
    }

    fn toggle_details(&self, w: &mut Window, cx: &mut App) {
        if self.inspector.is_presented() {
            self.inspector.dismiss(w, cx);
        } else {
            let opener = w
                .focused(cx)
                .unwrap_or_else(|| self.title.read(cx).focus_handle(cx));
            self.inspector.present(&opener, &self.details, w, cx);
        }
    }

    fn panel(&self, cx: &mut Context<Self>) -> impl IntoElement + use<> {
        let owner = cx.weak_entity();
        let close = self.inspector.clone();
        div()
            .size_full()
            .flex()
            .flex_col()
            .gap(px(16.))
            .p(px(18.))
            .bg(rgb(0x244454))
            .text_color(rgb(0xffffff))
            .child(
                div()
                    .font_weight(FontWeight::SEMIBOLD)
                    .child("Note details"),
            )
            .child(format!("Glass strength  {:.0}%", self.strength * 100.))
            .child(
                GlassSlider::new(
                    "strength",
                    "Glass strength",
                    0.0..=1.0,
                    self.strength.into(),
                    move |n, _, cx| {
                        let _ = owner.update(cx, |s, cx| {
                            s.strength = n as f32;
                            cx.notify()
                        });
                    },
                )
                .track_focus(&self.details)
                .step(0.05)
                .strength(self.strength),
            )
            .child(
                GlassButton::new("close", "Done", move |w, cx| close.dismiss(w, cx))
                    .strength(self.strength),
            )
    }
}

impl Render for Notebook {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        if self.study {
            println!("desk state {}", self.observation(w, cx));
        }
        let mut menus = div()
            .flex()
            .items_center()
            .h(px(56.))
            .flex_none()
            .pl(px(15.));
        for (i, menu) in self.commands.menus().iter().enumerate() {
            menus = menus.child(
                div()
                    .flex()
                    .justify_center()
                    .w(px(114.))
                    .child(menu.trigger(("command", i)).strength(self.strength)),
            );
        }
        let strength = self.strength;
        let mut toolbar = GlassToolbar::new(
            "toolbar",
            div().font_weight(FontWeight::SEMIBOLD).child("Field Notes"),
        );
        if self.layout.pin {
            toolbar = toolbar.item(
                GlassButton::new(
                    "pin",
                    if self.pinned { "Unpin" } else { "Pin Note" },
                    |w, cx| w.dispatch_action(Box::new(PinNote), cx),
                )
                .strength(strength),
            );
        }
        toolbar = toolbar.default_item(Inspector).strength(strength);
        if self.layout.leading {
            toolbar = toolbar.place_default(Inspector, GlassToolbarPlacement::Leading);
        }
        toolbar = match self.layout.detail {
            Detail::Label => toolbar.replace_default(
                Inspector,
                GlassButton::new("inspect", "Details", |w, cx| {
                    w.dispatch_action(Box::new(ToggleInspector), cx)
                })
                .strength(strength),
            ),
            Detail::System => toolbar,
        };
        if self.layout.hidden {
            toolbar = toolbar.remove_default(Inspector);
        }
        let entry = self.title.read(cx).focus_handle(cx);
        let owner = cx.weak_entity();
        let edit = move |id: &'static str, label: &'static str, update: fn(&mut Layout)| {
            let owner = owner.clone();
            GlassButton::new(id, label, move |_, cx| {
                let _ = owner.update(cx, |s, cx| s.change(update, cx));
            })
            .strength(strength)
        };
        let shelf = div()
            .w(px(175.))
            .h_full()
            .flex_none()
            .p(px(16.))
            .flex()
            .flex_col()
            .gap(px(15.))
            .bg(rgb(0x245a58))
            .text_color(rgb(0xffffff))
            .child(div().font_weight(FontWeight::SEMIBOLD).child("Notebook"))
            .child(
                GlassButton::new("entry", "Field Notes", move |w, cx| focus(&entry, w, cx))
                    .track_focus(&self.shelf)
                    .strength(strength),
            )
            .child(format!("Archive    {}", self.archive.len()));
        let (title, location) = self.note(cx);
        let card = div()
            .rounded(px(14.))
            .flex()
            .flex_col()
            .justify_center()
            .h(px(92.))
            .px(px(20.))
            .bg(rgb(if self.pinned { 0x9f482b } else { 0x336c8b }))
            .text_color(rgb(0xffffff))
            .child(
                div()
                    .text_size(px(22.))
                    .font_weight(FontWeight::SEMIBOLD)
                    .child(if title.is_empty() {
                        "Untitled".to_owned()
                    } else {
                        title
                    }),
            )
            .child(format!(
                "{}   ·   {}",
                if self.pinned { "Pinned" } else { "Draft" },
                location
            ));
        let form = div()
            .flex_1()
            .min_w_0()
            .flex()
            .flex_col()
            .p(px(24.))
            .gap(px(10.))
            .child(card)
            .child("Title")
            .child(self.title.clone())
            .child("Location")
            .child(self.location.clone())
            .child(
                self.snapshot
                    .as_ref()
                    .map_or("No snapshot".to_owned(), |(t, l)| {
                        format!("Snapshot   ·   {t}   ·   {l}")
                    }),
            );
        let main = div()
            .size_full()
            .flex()
            .when(self.sidebar, |d| d.child(shelf))
            .child(form);
        let body = self
            .inspector
            .clone()
            .adaptive(w.viewport_size().width)
            .view("details", main, || self.panel(cx));
        div()
            .size_full()
            .flex()
            .flex_col()
            .track_focus(&self.root)
            .bg(GlassColor::adaptive(0xf5f6f8, 0x202326).resolve(w))
            .text_color(GlassColor::adaptive(0x202326, 0xf5f6f8).resolve(w))
            .text_size(px(14.))
            .on_key_down(GlassButton::handle_tab)
            .on_action(cx.listener(|s, _: &PinNote, w, cx| {
                s.pinned = !s.pinned;
                s.refresh_commands(w, cx);
                cx.notify()
            }))
            .when(self.pinned, |d| {
                d.on_action(cx.listener(|s, _: &ArchiveCopy, _, cx| {
                    s.archive.push(s.note(cx));
                    cx.notify()
                }))
            })
            .on_action(cx.listener(|s, _: &MarkDraft, w, cx| {
                s.pinned = false;
                s.refresh_commands(w, cx);
                cx.notify()
            }))
            .on_action(cx.listener(|s, _: &SaveSnapshot, _, cx| {
                s.snapshot = Some(s.note(cx));
                cx.notify()
            }))
            .on_action(cx.listener(|s, _: &ToggleSidebar, w, cx| {
                if s.sidebar && s.shelf.is_focused(w) {
                    focus(&s.title.read(cx).focus_handle(cx), w, cx);
                }
                s.sidebar = !s.sidebar;
                s.refresh_commands(w, cx);
                cx.notify()
            }))
            .on_action(cx.listener(|s, _: &ToggleInspector, w, cx| {
                s.toggle_details(w, cx);
                cx.notify()
            }))
            .on_action(cx.listener(|s, _: &ToggleToolbar, w, cx| {
                s.toolbar = !s.toolbar;
                s.customize = false;
                if !s.toolbar
                    && !s.title.read(cx).focus_handle(cx).is_focused(w)
                    && !s.location.read(cx).focus_handle(cx).is_focused(w)
                {
                    focus(&s.title.read(cx).focus_handle(cx), w, cx);
                }
                cx.notify()
            }))
            .when(self.toolbar, |d| {
                d.on_action(cx.listener(|s, _: &CustomizeToolbar, w, cx| {
                    s.customize = !s.customize;
                    if !s.customize {
                        focus(&s.title.read(cx).focus_handle(cx), w, cx);
                    }
                    cx.notify()
                }))
            })
            .child(menus)
            .when(self.toolbar, |d| {
                d.child(
                    div()
                        .flex_none()
                        .bg(GlassColor::adaptive(0xdde9ec, 0x324349).resolve(w))
                        .child(toolbar),
                )
            })
            .when(self.customize, |d| {
                d.child(
                    div()
                        .flex()
                        .flex_none()
                        .gap(px(12.))
                        .p(px(6.))
                        .justify_center()
                        .child(
                            div()
                                .w(px(164.))
                                .flex()
                                .gap(px(8.))
                                .justify_end()
                                .child(
                                    edit("move", "Move", |l| l.leading = !l.leading)
                                        .disabled(self.layout.hidden),
                                )
                                .child(edit(
                                    "visibility",
                                    if self.layout.hidden { "Show" } else { "Hide" },
                                    |l| l.hidden = !l.hidden,
                                )),
                        )
                        .child(edit(
                            "change-pin",
                            if self.layout.pin {
                                "Remove Pin Note"
                            } else {
                                "Add Pin Note"
                            },
                            |l| l.pin = !l.pin,
                        ))
                        .child(
                            GlassButton::new("finish", "Done", |w, cx| {
                                w.dispatch_action(Box::new(CustomizeToolbar), cx)
                            })
                            .strength(strength),
                        )
                        .child(
                            div()
                                .w(px(164.))
                                .flex()
                                .gap(px(8.))
                                .child(edit("system", "System", |l| {
                                    l.detail = Detail::System;
                                    l.hidden = false;
                                }))
                                .child(edit("reset", "Reset", |l| *l = Layout::default())),
                        ),
                )
            })
            .child(div().flex_1().min_h_0().child(body))
    }
}

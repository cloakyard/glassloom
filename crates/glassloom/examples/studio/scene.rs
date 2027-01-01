use glassloom::{
    GlassAlertScene, GlassButton, GlassButtonStyle, GlassCommand, GlassCommandGroup,
    GlassCommandMenu, GlassCommands, GlassDocumentGroup, GlassFieldClipboard, GlassMenu,
    GlassSlider, GlassTextField, GlassWindow, SheetAction,
    gpui::{
        self, App, Bounds, Context, Div, Entity, FocusHandle, Focusable, FontWeight, Render,
        Window, WindowBounds, WindowOptions, div, prelude::*, px, rgb, size,
    },
};
use std::collections::BTreeMap;

gpui::actions!(
    studio,
    [
        NewDraft,
        ToggleCreation,
        CancelPreparation,
        Desk,
        First,
        Second,
        Save,
        Close,
        Tools,
        ToggleTools,
        Review,
        Clear,
        Quit
    ]
);

const APP_ID: &str = "com.cloakyard.glassloom.WritingDesk";

type Drafts = GlassDocumentGroup<usize, Editor>;
type Panel = GlassWindow<Palette>;

#[derive(Default)]
struct Records {
    saved: BTreeMap<usize, String>,
    board: GlassFieldClipboard,
    strength: f32,
    reviews: usize,
    cancelled: usize,
    locked: bool,
    cancel_next: bool,
    attempts: usize,
}

fn options(width: f32, height: f32, cx: &App) -> WindowOptions {
    let extent = size(px(width), px(height));
    WindowOptions {
        window_bounds: Some(WindowBounds::Windowed(Bounds::centered(None, extent, cx))),
        window_min_size: Some(extent),
        app_id: Some(APP_ID.into()),
        ..Default::default()
    }
}

fn focus(handle: &FocusHandle, w: &mut Window, _cx: &mut App) {
    #[cfg(gpui_accesskit)]
    w.focus(handle, _cx);
    #[cfg(not(gpui_accesskit))]
    w.focus(handle);
}

fn prepare(records: &Entity<Records>, cx: &mut App) -> Option<usize> {
    records.update(cx, |data, cx| {
        if data.locked {
            return None;
        }
        data.attempts += 1;
        if std::mem::take(&mut data.cancel_next) {
            cx.notify();
            return None;
        }
        let id = data.saved.len() + 1;
        let initial = match id {
            1 => "North".into(),
            2 => "Lake".into(),
            _ => format!("Draft {id}"),
        };
        data.saved.insert(id, initial);
        cx.notify();
        Some(id)
    })
}

fn base() -> Div {
    div()
        .flex()
        .flex_col()
        .size_full()
        .bg(rgb(0xf2f4f5))
        .text_color(rgb(0x203740))
        .text_size(px(14.))
}

fn heading(title: impl Into<String>, right: impl Into<String>, color: u32) -> Div {
    div()
        .h(px(58.))
        .flex_none()
        .flex()
        .justify_between()
        .items_center()
        .px(px(24.))
        .bg(rgb(color))
        .text_color(rgb(0xffffff))
        .child(
            div()
                .text_size(px(19.))
                .font_weight(FontWeight::SEMIBOLD)
                .child(title.into()),
        )
        .child(right.into())
}

fn button_slot(b: GlassButton) -> Div {
    div()
        .w(px(160.))
        .flex()
        .items_center()
        .justify_center()
        .child(b)
}

// A closing native window can still be reported as the active window.
// Return to a known scene without dispatching through that retiring window.
struct DeskScene(GlassWindow<Home>);
impl gpui::Global for DeskScene {}

fn return_to_desk(w: &mut Window, cx: &mut App) {
    let desk = cx.global::<DeskScene>().0.clone();
    // Wayland activation needs the keypress serial and its live source.
    // Submit the request before retiring that surface.
    #[cfg(gpui_accesskit)]
    if let Some(target) = desk.handle()
        && target.update(cx, |_, w, _| w.activate_window()).is_ok()
    {
        w.remove_window();
        return;
    }
    w.remove_window();
    desk.show(cx);
}

struct Home {
    data: Entity<Records>,
    docs: Drafts,
    panel: Panel,
    focus: FocusHandle,
}

impl Render for Home {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let data = self.data.read(cx);
        let strength = data.strength;
        let records = self.data.clone();
        let docs = self.docs.clone();
        let buttons = div()
            .flex()
            .h(px(76.))
            .flex_none()
            .justify_center()
            .items_center()
            .child(button_slot(
                GlassButton::new("new", "New Draft", move |_, cx| {
                    if let Some(key) = prepare(&records, cx) {
                        docs.open(key, cx);
                    }
                })
                .disabled(data.locked)
                .style(GlassButtonStyle::GlassProminent)
                .track_focus(&self.focus)
                .strength(strength),
            ))
            .child(button_slot(
                self.panel
                    .visibility_toggle("tools", "Tools")
                    .strength(strength),
            ))
            .child(button_slot(
                GlassButton::new("review", "Review", |w, cx| {
                    w.dispatch_action(Box::new(Review), cx)
                })
                .strength(strength),
            ));
        let mut cards = div().flex().px(px(24.)).gap(px(16.));
        // The desk shows the last saved text, even while an editor has unsaved edits.
        for id in 1..=2 {
            let saved = data.saved.get(&id);
            let docs = self.docs.clone();
            cards = cards.child(
                div()
                    .flex_1()
                    .min_w_0()
                    .rounded(px(16.))
                    .h(px(116.))
                    .p(px(14.))
                    .flex()
                    .flex_col()
                    .justify_between()
                    .bg(rgb(if saved.is_none() { 0xdce3e5 } else { 0xd0e7e3 }))
                    .child(
                        div()
                            .text_size(px(18.))
                            .overflow_hidden()
                            .child(match saved {
                                None => "No draft".to_string(),
                                Some(text) if text.is_empty() => "Untitled".to_string(),
                                Some(text) => text.clone(),
                            }),
                    )
                    .child(
                        div()
                            .flex()
                            .items_center()
                            .justify_between()
                            .child(
                                GlassButton::new(
                                    ("draft", id),
                                    format!("Open {id}"),
                                    move |_, cx| docs.open(id, cx),
                                )
                                .disabled(saved.is_none())
                                .strength(strength),
                            )
                            .child(if self.docs.is_open(&id) { "Open" } else { "" }),
                    ),
            );
        }
        let mut all = GlassMenu::new("drafts", "All Drafts").strength(strength);
        for (&id, title) in &data.saved {
            let docs = self.docs.clone();
            let title = if title.is_empty() { "Untitled" } else { title };
            all = all.item(format!("{id}   {title}"), move |_, cx| docs.open(id, cx));
        }
        base()
            .child(heading(
                "Writing desk",
                if data.locked {
                    "Creation unavailable".to_owned()
                } else if data.attempts > data.saved.len() {
                    format!("{} drafts · {} attempts", data.saved.len(), data.attempts)
                } else {
                    format!("{} drafts", data.saved.len())
                },
                0x214b57,
            ))
            .child(buttons)
            .child(cards)
            .child(div().px(px(24.)).pt(px(22.)).child(format!(
                "Reviewed {}     ·     Cancelled {}     ·     Glass {:.0}%",
                data.reviews,
                data.cancelled,
                100. * strength
            )))
            .child(
                div()
                    .px(px(24.))
                    .pt(px(8.))
                    .text_size(px(12.))
                    .flex()
                    .items_center()
                    .gap(px(14.))
                    .child(all)
                    .child("Saved in memory for this session."),
            )
    }
}

struct Editor {
    id: usize,
    data: Entity<Records>,
    title: Entity<GlassTextField>,
}

impl Render for Editor {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let data = self.data.read(cx);
        let current = self.title.read(cx).text();
        let saved = &data.saved[&self.id];
        let dirty = saved != current;
        let strength = data.strength;
        base()
            .on_action(cx.listener(|s, _: &Save, _, cx| {
                let text = s.title.read(cx).text().to_owned();
                s.data.update(cx, |d, cx| {
                    d.saved.insert(s.id, text);
                    cx.notify()
                });
            }))
            .on_action(cx.listener(|_, _: &Close, w, cx| {
                return_to_desk(w, cx);
            }))
            .child(heading(
                format!("Draft {}", self.id),
                if dirty { "Edited" } else { "Saved" },
                if dirty { 0x9a502c } else { 0x256358 },
            ))
            .child(
                div()
                    .flex()
                    .flex_col()
                    .p(px(24.))
                    .gap(px(13.))
                    .child("Title")
                    .child(self.title.clone())
                    .child(
                        div()
                            .h(px(59.))
                            .rounded(px(12.))
                            .bg(rgb(0xd8e5eb))
                            .p(px(15.))
                            .text_size(px(18.))
                            .overflow_hidden()
                            .child(
                                if current.is_empty() {
                                    "Untitled"
                                } else {
                                    current
                                }
                                .to_owned(),
                            ),
                    )
                    .child(
                        div()
                            .flex()
                            .gap(px(12.))
                            .items_center()
                            .child(
                                GlassButton::new("save", "Save", |w, cx| {
                                    w.dispatch_action(Box::new(Save), cx)
                                })
                                .strength(strength),
                            )
                            .child(
                                cx.global::<DeskScene>()
                                    .0
                                    .visibility_toggle("desk", "Writing Desk")
                                    .strength(strength),
                            )
                            .child(
                                GlassButton::new("panel", "Tools", |w, cx| {
                                    w.dispatch_action(Box::new(Tools), cx)
                                })
                                .strength(strength),
                            ),
                    ),
            )
    }
}

struct Palette {
    data: Entity<Records>,
    slider: FocusHandle,
}

impl Render for Palette {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let strength = self.data.read(cx).strength;
        let owner = self.data.clone();
        base()
            .on_action(cx.listener(|_, _: &Close, w, cx| {
                return_to_desk(w, cx);
            }))
            .child(heading(
                "Tools",
                format!("{:.0}%", strength * 100.),
                0x484869,
            ))
            .child(
                div()
                    .flex()
                    .flex_col()
                    .p(px(24.))
                    .gap(px(12.))
                    .child("Glass strength")
                    .child(
                        GlassSlider::new(
                            "strength",
                            "Glass strength",
                            0.0..=1.0,
                            strength.into(),
                            move |value, _, cx| {
                                owner.update(cx, |data, cx| {
                                    data.strength = value as f32;
                                    cx.notify()
                                })
                            },
                        )
                        .step(0.25)
                        .track_focus(&self.slider)
                        .strength(strength),
                    )
                    .child(
                        GlassButton::new("done", "Done", |w, cx| {
                            w.dispatch_action(Box::new(Close), cx)
                        })
                        .strength(strength),
                    ),
            )
    }
}

fn commands() -> GlassCommands {
    let file = GlassCommandMenu::new("File").group(
        GlassCommandGroup::new("document")
            .item(GlassCommand::shortcut(
                "New Draft",
                NewDraft,
                "cmd-n",
                "ctrl-n",
            ))
            .item(GlassCommand::shortcut("Save", Save, "cmd-s", "ctrl-s"))
            .item(GlassCommand::shortcut("Close", Close, "cmd-w", "ctrl-w")),
    );
    let windows = GlassCommandMenu::new("Window").group(
        GlassCommandGroup::new("windows")
            .item(GlassCommand::shortcut(
                "Writing Desk",
                Desk,
                "cmd-l",
                "ctrl-l",
            ))
            .item(GlassCommand::shortcut("Draft 1", First, "cmd-1", "ctrl-1"))
            .item(GlassCommand::shortcut("Draft 2", Second, "cmd-2", "ctrl-2"))
            .item(GlassCommand::shortcut(
                "Show Tools",
                Tools,
                "cmd-u",
                "ctrl-u",
            ))
            .item(GlassCommand::shortcut(
                "Toggle Tools",
                ToggleTools,
                "cmd-t",
                "ctrl-t",
            ))
            .item(GlassCommand::shortcut("Review", Review, "cmd-r", "ctrl-r"))
            .item(GlassCommand::shortcut(
                "Clear Reviews",
                Clear,
                "cmd-d",
                "ctrl-d",
            )),
    );
    GlassCommands::new([file, GlassCommandMenu::edit(), windows]).unwrap()
}

pub fn install(cx: &mut App, configure: fn(&Window)) {
    let data = cx.new(|_| Records {
        strength: 0.5,
        ..Default::default()
    });
    let model = data.clone();
    let docs = GlassDocumentGroup::new(
        |_: &usize, cx| options(480., 300., cx),
        move |&id, w, cx| {
            configure(w);
            w.set_window_title(&format!("Draft {id}"));
            cx.new(|cx| {
                let board = model.read(cx).board.clone();
                let title = cx.new(|cx| {
                    let mut field = GlassTextField::new("Title", w, cx).private_clipboard(board);
                    let initial = model.read(cx).saved[&id].clone();
                    field.set_text(&initial, cx);
                    field
                });
                focus(&title.read(cx).focus_handle(cx), w, cx);
                cx.observe(&title, |_, _, cx| cx.notify()).detach();
                cx.observe(&model, |_, _, cx| cx.notify()).detach();
                Editor {
                    id,
                    data: model.clone(),
                    title,
                }
            })
        },
    );
    let model = data.clone();
    let panel = GlassWindow::utility(
        |cx| options(360., 222., cx),
        move |w, cx| {
            configure(w);
            w.set_window_title("Desk Tools");
            cx.new(|cx| {
                let slider = cx.focus_handle().tab_stop(true);
                focus(&slider, w, cx);
                cx.observe(&model, |_, _, cx| cx.notify()).detach();
                Palette {
                    data: model.clone(),
                    slider,
                }
            })
        },
    );
    let (model, palette) = (data.clone(), panel.clone());
    let home = docs.launch_scene(
        |cx| options(540., 340., cx),
        move |drafts, w, cx| {
            configure(w);
            w.set_window_title("Writing Desk");
            cx.new(|cx| {
                let handle = cx.focus_handle().tab_stop(true);
                focus(&handle, w, cx);
                cx.observe(&model, |_, _, cx| cx.notify()).detach();
                Home {
                    data: model.clone(),
                    docs: drafts.clone(),
                    panel: palette.clone(),
                    focus: handle,
                }
            })
        },
    );

    cx.set_global(DeskScene(home.clone()));
    let alert = |title, message, action, destructive| {
        let model = data.clone();
        let desk = home.clone();
        GlassAlertScene::new(title, message, action, move |answer, cx| {
            model.update(cx, |d, cx| {
                match answer {
                    SheetAction::Cancel => d.cancelled += 1,
                    SheetAction::Confirm if destructive => d.reviews = 0,
                    SheetAction::Confirm => d.reviews += 1,
                }
                cx.notify();
            });
            desk.show(cx);
        })
        .app_id(APP_ID)
        .destructive(destructive)
    };
    let review = alert(
        "Review drafts",
        "Add a review to this workspace?",
        "Review",
        false,
    );
    let clear = alert("Clear reviews", "Remove the review count?", "Clear", true);
    let bind = commands();
    bind.bind_keys(cx);
    cx.on_action(|_: &Quit, cx| cx.quit());
    #[cfg(target_os = "macos")]
    {
        cx.bind_keys([gpui::KeyBinding::new("cmd-q", Quit, None)]);
        let mut menus = vec![gpui::Menu {
            #[cfg(gpui_accesskit)]
            disabled: false,
            name: "Writing Desk".into(),
            items: vec![gpui::MenuItem::action("Quit Writing Desk", Quit)],
        }];
        menus.extend(bind.menus().iter().map(GlassCommandMenu::native_menu));
        cx.set_menus(menus);
    }
    let desk = home.clone();
    cx.on_action(move |_: &Desk, cx| desk.show(cx));
    let (drafts, model) = (docs.clone(), data.clone());
    cx.on_action(move |_: &NewDraft, cx| {
        if let Some(id) = prepare(&model, cx) {
            drafts.open(id, cx);
        }
    });
    if std::env::args_os().any(|arg| arg == "--studio-study") {
        // Exercise host changes between presentation and activation. No
        // special file or window backend is used for these two inputs.
        let model = data.clone();
        cx.on_action(move |_: &ToggleCreation, cx| {
            model.update(cx, |state, cx| {
                state.locked = !state.locked;
                cx.notify();
            });
        });
        let model = data.clone();
        cx.on_action(move |_: &CancelPreparation, cx| {
            model.update(cx, |state, _| state.cancel_next = true);
        });
        #[cfg(target_os = "macos")]
        let keys = ("cmd-p", "cmd-k");
        #[cfg(not(target_os = "macos"))]
        let keys = ("ctrl-p", "ctrl-k");
        cx.bind_keys([
            gpui::KeyBinding::new(keys.0, ToggleCreation, None),
            gpui::KeyBinding::new(keys.1, CancelPreparation, None),
        ]);
    }
    let (drafts, model) = (docs.clone(), data.clone());
    cx.on_action(move |_: &First, cx| {
        if model.read(cx).saved.contains_key(&1) {
            drafts.open(1, cx)
        }
    });
    let model = data.clone();
    cx.on_action(move |_: &Second, cx| {
        if model.read(cx).saved.contains_key(&2) {
            docs.open(2, cx)
        }
    });
    let utility = panel.clone();
    cx.on_action(move |_: &Tools, cx| utility.show(cx));
    let desk = home.clone();
    cx.on_action(move |_: &ToggleTools, cx| {
        panel.toggle(cx);
        if !panel.is_open() {
            desk.show(cx)
        }
    });
    let model = data.clone();
    cx.on_action(move |_: &Review, cx| review.clone().strength(model.read(cx).strength).show(cx));
    cx.on_action(move |_: &Clear, cx| clear.clone().strength(data.read(cx).strength).show(cx));
    home.show(cx);
    cx.activate(true);
}

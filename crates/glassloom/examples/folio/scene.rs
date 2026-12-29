use glassloom::{
    GlassButton, GlassDocumentGroup, GlassDocumentLaunchView, GlassFieldClipboard,
    GlassFileExporter, GlassFileImporter, GlassFileMover, GlassFileResult, GlassRenameButton,
    GlassRenameEvent, GlassText, GlassWindow,
    gpui::{
        self, App, Bounds, Context, Div, Entity, FocusHandle, Focusable, FontWeight, Render, Task,
        Window, WindowBounds, WindowOptions, div, prelude::*, px, rgb, size,
    },
};
use std::{
    collections::HashSet,
    fs,
    io::{self, Read},
    path::{Path, PathBuf},
    rc::Rc,
    time::SystemTime,
};

const STRENGTH: f32 = 0.65;
const SAMPLES: [(&str, &str); 3] = [
    ("River.txt", "Follow the water north."),
    ("Ridge.md", "Watch for the stone marker."),
    ("Map.csv", "x,y\n1,2"),
];
const TEMPLATES: [(&str, &str); 2] = [
    ("Notes.txt", "Today's observations"),
    ("Plan.txt", "Route, timing and supplies"),
];

fn folder() -> io::Result<PathBuf> {
    let root = std::env::var_os("GLASS_FOLIO_DIR")
        .map(PathBuf::from)
        .unwrap_or_else(|| {
            let stamp = SystemTime::now()
                .duration_since(SystemTime::UNIX_EPOCH)
                .unwrap()
                .as_nanos();
            std::env::temp_dir().join(format!("folio-{stamp}"))
        });
    // Never seed an existing folder or overwrite its contents.
    fs::create_dir(&root)?;
    let root = root.canonicalize()?;
    for name in ["Inbox", "Shelf", "Archive"] {
        fs::create_dir(root.join(name))?;
    }
    for (name, body) in SAMPLES {
        fs::write(root.join("Inbox").join(name), body)?;
    }
    eprintln!("Folio files in {}", root.display());
    Ok(root)
}

fn study() -> bool {
    std::env::var_os("GLASS_TRACE_FIXTURE").is_some()
        && std::env::args().any(|arg| arg == "--folio-study")
}

fn options(cx: &App, width: f32, height: f32) -> WindowOptions {
    let extent = size(px(width), px(height));
    WindowOptions {
        window_bounds: Some(WindowBounds::Windowed(Bounds::centered(None, extent, cx))),
        window_min_size: Some(extent),
        titlebar: if study() {
            None
        } else {
            WindowOptions::default().titlebar
        },
        app_id: Some("com.cloakyard.glassloom.Folio".into()),
        ..Default::default()
    }
}

fn focus(handle: &FocusHandle, w: &mut Window, _cx: &mut App) {
    #[cfg(gpui_accesskit)]
    w.focus(handle, _cx);
    #[cfg(not(gpui_accesskit))]
    w.focus(handle);
}

fn line(h: f32) -> Div {
    div().h(px(h)).w_full().flex_none().flex().items_center()
}
fn slot(button: impl IntoElement) -> Div {
    div()
        .flex_1()
        .flex()
        .items_center()
        .justify_center()
        .child(button)
}
fn heading(title: &str, subtitle: String) -> Div {
    line(56.)
        .px(px(24.))
        .justify_between()
        .bg(rgb(0x214b57))
        .text_color(rgb(0xffffff))
        .child(
            div()
                .text_size(px(21.))
                .font_weight(FontWeight::SEMIBOLD)
                .child(title.to_owned()),
        )
        .child(GlassText::new("summary", subtitle))
}

struct Note {
    name: String,
    text: String,
    path: Option<PathBuf>,
}

impl Note {
    fn draft((name, text): (&str, impl Into<String>)) -> Self {
        Self {
            name: name.into(),
            text: text.into(),
            path: None,
        }
    }
    fn load(path: PathBuf) -> io::Result<Self> {
        let mut text = String::new();
        fs::File::open(&path)?
            .take(65537)
            .read_to_string(&mut text)?;
        if text.len() > 65536 {
            return Err(io::Error::new(io::ErrorKind::InvalidData, "File too large"));
        }
        Ok(Self {
            name: path.file_name().unwrap().to_string_lossy().into_owned(),
            text,
            path: Some(path),
        })
    }
}

struct Reader(Note, FocusHandle);
impl Render for Reader {
    fn render(&mut self, _: &mut Window, _: &mut Context<Self>) -> impl IntoElement {
        div()
            .size_full()
            .flex()
            .flex_col()
            .bg(rgb(0xf2f4f5))
            .text_color(rgb(0x203740))
            .child(heading("Reader", self.0.name.clone()))
            .child(
                div()
                    .id("body")
                    .flex_1()
                    .p(px(24.))
                    .overflow_y_scroll()
                    .child(GlassText::new("note", self.0.text.clone())),
            )
            .child(
                line(60.).justify_center().child(
                    GlassButton::new("close", "Close", |w, _| w.remove_window())
                        .track_focus(&self.1)
                        .strength(STRENGTH),
                ),
            )
    }
}

type Documents = GlassDocumentGroup<PathBuf, Reader>;
struct Launcher(GlassWindow<Folio>);
impl gpui::Global for Launcher {}

#[derive(Clone, Copy, Debug, PartialEq)]
enum Mode {
    Home,
    Import,
    Export,
    Move,
    Edit,
}
#[derive(Clone, Copy)]
enum Change {
    Imported,
    Exported,
    Moved,
    Renamed,
}
type Files = GlassFileResult<Vec<Note>>;

pub struct Folio {
    root: PathBuf,
    docs: Documents,
    // Only the foreground shares loaded notes. Building a row or selecting one
    // must not copy the entire file, which can be up to 64 KiB per entry.
    current: Rc<Note>,
    recent: Vec<Rc<Note>>,
    duplicates: HashSet<String>,
    board: GlassFieldClipboard,
    rename: Entity<GlassRenameButton>,
    start: FocusHandle,
    cancel: FocusHandle,
    edit: FocusHandle,
    mode: Mode,
    selected: Vec<usize>,
    busy: bool,
    message: String,
    color: u32,
    paste_count: Option<usize>,
}

impl Folio {
    fn new(root: PathBuf, docs: Documents, w: &mut Window, cx: &mut Context<Self>) -> Self {
        let start = cx.focus_handle().tab_stop(true);
        focus(&start, w, cx);
        let rename = cx.new(|cx| GlassRenameButton::new(w, cx).strength(STRENGTH));
        cx.subscribe(&rename, |s, _, event: &GlassRenameEvent, cx| match event {
            GlassRenameEvent::Began => {
                s.status("Type a name, then press Return or Escape.", 0x434f78, cx)
            }
            GlassRenameEvent::Cancelled => s.status("Rename cancelled", 0x526371, cx),
            GlassRenameEvent::Submitted(name) => {
                let Some(src) = s.current.path.clone() else {
                    return;
                };
                let ext = src.extension().unwrap().to_string_lossy();
                let name = format!("{name}.{ext}");
                if name.trim_start().starts_with('.') {
                    s.status("Enter a file name", 0x994729, cx);
                    return;
                }
                let task = cx.background_executor().spawn(async move {
                    let dest = GlassFileMover::new(src).rename(&name)?;
                    Ok(Some(vec![Note::load(dest)?]))
                });
                s.run(task, Change::Renamed, cx);
            }
        })
        .detach();
        Self {
            root,
            docs,
            current: Rc::new(Note::draft(TEMPLATES[0])),
            recent: vec![],
            duplicates: HashSet::new(),
            board: Default::default(),
            rename,
            start,
            cancel: cx.focus_handle().tab_stop(true),
            edit: cx.focus_handle().tab_stop(true),
            mode: Mode::Home,
            selected: vec![],
            busy: false,
            message: "Choose a template or import a file".into(),
            color: 0x526371,
            paste_count: study().then_some(0),
        }
    }

    // The hidden Metal replay uses the same launcher and isolated document store.
    #[allow(dead_code)]
    pub fn study(w: &mut Window, cx: &mut Context<Self>) -> Self {
        Self::new(folder().unwrap(), documents(|_| {}), w, cx)
    }

    fn trace(&self, renaming: bool, pastes: usize) {
        let relative = |note: &Note| {
            note.path
                .as_ref()?
                .strip_prefix(&self.root)
                .ok()
                .map(|p| p.to_string_lossy().replace('\\', "/"))
        };
        let state = serde_json::json!({
            "mode": format!("{:?}", self.mode),
            "busy": self.busy,
            "renaming": renaming,
            "pastes": pastes,
            "clipboard": self.board.has_text(),
            "name": self.current.name,
            "path": relative(&self.current),
            "recents": self.recent.iter().map(|n| relative(n)).collect::<Vec<_>>(),
            "selected": self.selected,
            "message": self.message,
        });
        println!("folio state {state}");
    }

    fn status(&mut self, msg: impl Into<String>, color: u32, cx: &mut Context<Self>) {
        self.message = msg.into();
        self.color = color;
        cx.notify();
    }

    fn select(&mut self, note: impl Into<Rc<Note>>, cx: &mut Context<Self>) {
        let note = note.into();
        let stem = Path::new(&note.name)
            .file_stem()
            .unwrap_or_default()
            .to_string_lossy()
            .into_owned();
        self.rename.update(cx, |r, _| r.set_name(stem));
        self.current = note;
    }

    // Rebuild only when Recents changes, never on a hover or key repeat.
    fn refresh_names(&mut self) {
        self.duplicates.clear();
        let mut seen = HashSet::new();
        for note in &self.recent {
            if !seen.insert(&note.name) {
                self.duplicates.insert(note.name.clone());
            }
        }
    }

    fn recent_label(&self, note: &Note) -> String {
        if self.duplicates.contains(&note.name)
            && let Some(parent) = note
                .path
                .as_deref()
                .and_then(Path::parent)
                .and_then(Path::file_name)
        {
            return format!("{} · {}", note.name, parent.to_string_lossy());
        }
        note.name.clone()
    }

    fn run(&mut self, task: Task<Files>, change: Change, cx: &mut Context<Self>) {
        self.busy = true;
        self.status("Working…", 0x434f78, cx);
        cx.spawn(async move |weak, cx| {
            let result = task.await;
            let _ = weak.update(cx, |s, cx| {
                s.busy = false;
                s.mode = Mode::Home;
                s.selected.clear();
                match result {
                    Ok(None) => s.status("Cancelled", 0x526371, cx),
                    Err(error) => {
                        let message = match error.kind() {
                            io::ErrorKind::AlreadyExists => "A file with that name already exists",
                            io::ErrorKind::InvalidInput => "Check the file name and type",
                            io::ErrorKind::InvalidData => "Choose a UTF-8 file up to 64 KiB",
                            _ => "Could not finish the file operation",
                        };
                        eprintln!("{error}");
                        s.status(message, 0x994729, cx)
                    }
                    Ok(Some(files)) => {
                        let count = files.len();
                        if matches!(change, Change::Moved | Change::Renamed) {
                            s.recent.retain(|n| n.path != s.current.path);
                        }
                        for note in files.into_iter().rev() {
                            s.recent.retain(|n| n.path != note.path);
                            s.recent.insert(0, Rc::new(note));
                        }
                        s.refresh_names();
                        s.select(s.recent[0].clone(), cx);
                        let message = match change {
                            Change::Imported => format!("Imported {count}"),
                            Change::Exported => "Exported".into(),
                            Change::Moved => "Moved".into(),
                            Change::Renamed => "Renamed".into(),
                        };
                        s.status(format!("{message}   ·   {}", s.current.name), 0x256358, cx);
                    }
                }
            });
        })
        .detach();
    }

    fn finish(&mut self, native: bool, cancel: bool, w: &mut Window, cx: &mut Context<Self>) {
        if self.busy {
            return;
        }
        focus(&self.start, w, cx);
        let (task, change) = match self.mode {
            Mode::Import => {
                let importer = GlassFileImporter::new(["txt", "md"]).multiple(true);
                let selected = (!cancel).then(|| {
                    self.selected
                        .iter()
                        .map(|&i| self.root.join("Inbox").join(SAMPLES[i].0))
                        .collect()
                });
                let paths = if native {
                    importer.prompt(cx)
                } else {
                    cx.background_executor()
                        .spawn(async move { importer.finish(selected) })
                };
                (
                    cx.background_executor().spawn(async move {
                        paths
                            .await?
                            .map(|paths| paths.into_iter().map(Note::load).collect())
                            .transpose()
                    }),
                    Change::Imported,
                )
            }
            Mode::Export | Mode::Move => {
                let (output, kind) = if self.mode == Mode::Export {
                    let dir = self.root.join("Shelf");
                    let Ok(export) = GlassFileExporter::new(&dir, &self.current.name) else {
                        self.status("Choose another name", 0x994729, cx);
                        return;
                    };
                    let dest = (!cancel).then(|| dir.join(&self.current.name));
                    let bytes = self.current.text.clone().into_bytes();
                    (
                        if native {
                            export.prompt(bytes, cx)
                        } else {
                            cx.background_executor()
                                .spawn(async move { export.finish(dest, &bytes) })
                        },
                        Change::Exported,
                    )
                } else {
                    let op = GlassFileMover::new(self.current.path.clone().unwrap());
                    let dest = (!cancel).then(|| self.root.join("Archive"));
                    (
                        if native {
                            op.prompt(cx)
                        } else {
                            cx.background_executor()
                                .spawn(async move { op.finish(dest) })
                        },
                        Change::Moved,
                    )
                };
                (
                    cx.background_executor().spawn(async move {
                        output
                            .await?
                            .map(|p| Note::load(p).map(|n| vec![n]))
                            .transpose()
                    }),
                    kind,
                )
            }
            _ => return,
        };
        self.run(task, change, cx);
    }
}

impl Folio {
    fn action(
        &self,
        id: impl Into<gpui::ElementId>,
        label: impl Into<gpui::SharedString>,
        cx: &Context<Self>,
        act: impl Fn(&mut Self, &mut Window, &mut Context<Self>) + 'static,
    ) -> GlassButton {
        let weak = cx.weak_entity();
        let mode = self.mode;
        GlassButton::new(id, label, move |w, cx| {
            let _ = weak.update(cx, |state, cx| {
                if !state.busy && state.mode == mode && !state.rename.read(cx).is_editing() {
                    act(state, w, cx)
                }
            });
        })
        .strength(STRENGTH)
        .disabled(self.busy)
    }

    fn mode(&mut self, next: Mode, w: &mut Window, cx: &mut Context<Self>) {
        let target = match next {
            Mode::Edit => &self.edit,
            Mode::Home => &self.start,
            _ => &self.cancel,
        };
        focus(target, w, cx);
        self.mode = next;
        self.selected.clear();
        self.status(
            match next {
                Mode::Import => "Select one or more text files from Inbox",
                Mode::Export => "Save a new file without replacing any existing copy",
                Mode::Move => "Choose a folder for this file",
                Mode::Edit => "Select recent items to forget. Files stay on disk.",
                Mode::Home => "Finished editing",
            },
            0x434f78,
            cx,
        );
    }

    fn selection(&self, index: usize, label: &str, cx: &Context<Self>) -> GlassButton {
        let weak = cx.weak_entity();
        let mode = self.mode;
        GlassButton::toggle(
            ("choose", index),
            label.to_string(),
            self.selected.contains(&index),
            move |active, _, cx| {
                let _ = weak.update(cx, |s, cx| {
                    if s.busy || s.mode != mode {
                        return;
                    }
                    s.selected.retain(|i| *i != index);
                    if active {
                        s.selected.push(index);
                    }
                    cx.notify();
                });
            },
        )
        .disabled(self.busy)
        .strength(STRENGTH)
    }

    fn preview(&self, cx: &Context<Self>) -> Div {
        let mut paper = div()
            .w_full()
            .h(px(132.))
            .flex_none()
            .flex()
            .flex_col()
            .justify_center()
            .gap(px(12.))
            .bg(rgb(if self.current.path.is_some() {
                0xd0e7e3
            } else {
                0xe8dfca
            }))
            .rounded(px(16.))
            .overflow_hidden();
        if self.mode == Mode::Import {
            paper = paper.child(
                line(36.).children(
                    SAMPLES
                        .iter()
                        .enumerate()
                        .map(|(i, (n, _))| slot(self.selection(i, n, cx))),
                ),
            );
        } else {
            let subtitle = match self.mode {
                Mode::Export => "Save to Shelf or choose another location".into(),
                Mode::Move => "Move to Archive or choose another folder".into(),
                Mode::Edit => format!("{} selected", self.selected.len()),
                _ => self
                    .current
                    .text
                    .lines()
                    .next()
                    .unwrap_or("")
                    .chars()
                    .take(45)
                    .collect::<String>(),
            };
            paper = paper
                .px(px(22.))
                .child(
                    div()
                        .text_size(px(23.))
                        .font_weight(FontWeight::SEMIBOLD)
                        .child(GlassText::new("name", self.current.name.clone())),
                )
                .child(GlassText::new("text", subtitle));
        }
        div().px(px(12.)).child(paper)
    }

    fn can_rename(&self) -> bool {
        self.current.path.as_ref().is_some_and(|path| {
            (path.starts_with(self.root.join("Shelf"))
                || path.starts_with(self.root.join("Archive")))
                && !self.docs.is_open(path)
        })
    }

    fn detail(&self, cx: &Context<Self>) -> Div {
        let mut details = div().flex().flex_col().child(self.preview(cx));
        if self.mode == Mode::Edit {
            return details.child(
                line(128.).justify_center().child(
                    self.action("forget", "Forget selected", cx, |s, _, cx| {
                        s.recent = std::mem::take(&mut s.recent)
                            .into_iter()
                            .enumerate()
                            .filter_map(|(i, n)| (!s.selected.contains(&i)).then_some(n))
                            .collect();
                        s.refresh_names();
                        s.selected.clear();
                        s.status("Removed from Recents only", 0x256358, cx);
                    })
                    .disabled(self.selected.is_empty()),
                ),
            );
        }
        if self.mode != Mode::Home {
            let accept = match self.mode {
                Mode::Import => "Import files",
                Mode::Export => "Save copy",
                _ => "Archive",
            };
            return details
                .child(
                    line(56.)
                        .justify_center()
                        .child(if self.mode == Mode::Import {
                            "Choose files or browse another folder"
                        } else {
                            "Choose a destination or cancel"
                        }),
                )
                .child(
                    line(72.)
                        .child(slot(
                            self.action("accept", accept, cx, |s, w, cx| {
                                s.finish(false, false, w, cx)
                            })
                            .prominent(true)
                            .disabled(
                                self.busy
                                    || (self.mode == Mode::Import && self.selected.is_empty()),
                            ),
                        ))
                        .child(slot(
                            self.action("cancel", "Cancel", cx, |s, w, cx| {
                                s.finish(false, true, w, cx)
                            })
                            .track_focus(&self.cancel),
                        ))
                        .child(slot(self.action("browse", "Browse…", cx, |s, w, cx| {
                            s.finish(true, false, w, cx)
                        }))),
                );
        }
        let editing = self.rename.read(cx).is_editing();
        let path = self.current.path.clone();
        let can_rename = self.can_rename();
        let in_use = path.as_ref().is_some_and(|p| self.docs.is_open(p));
        let locked = self.busy || editing;
        let folder = path
            .as_ref()
            .map(|p| {
                p.strip_prefix(&self.root)
                    .ok()
                    .and_then(|q| q.parent())
                    .and_then(Path::to_str)
                    .unwrap_or("External")
            })
            .unwrap_or("Template");
        let mut middle = line(56.).child(slot(
            self.action("read", "Read", cx, |s, _, cx| {
                if let Some(path) = &s.current.path {
                    s.docs.open(path.clone(), cx);
                }
            })
            .disabled(locked || path.is_none()),
        ));
        middle = if can_rename && !self.busy {
            middle.child(slot(self.rename.clone()))
        } else {
            middle.child(slot(div().child(if in_use {
                "Reader open"
            } else {
                "Export to edit"
            })))
        };
        details = details.child(middle.child(slot(GlassText::new("location", folder.to_string()))));
        let actions = line(72.)
            .child(slot(
                self.action("copy", "Copy", cx, |s, _, cx| {
                    s.board.set_text(Some(s.current.text.clone()));
                    s.status("Copied to the private clipboard", 0x256358, cx);
                })
                .disabled(locked || self.current.text.is_empty()),
            ))
            .child(slot(
                self.action("paste", "Paste", cx, |s, _, cx| {
                    if let Some(text) = s.board.text().filter(|s| !s.is_empty()) {
                        if let Some(count) = &mut s.paste_count {
                            *count += 1;
                        }
                        s.select(Note::draft(("Clipping.txt", text)), cx);
                        s.status("Pasted into a new draft", 0x256358, cx);
                    }
                })
                .disabled(locked || !self.board.has_text()),
            ))
            .child(slot(
                self.action("export", "Export", cx, |s, w, cx| {
                    s.mode(Mode::Export, w, cx)
                })
                .disabled(locked),
            ))
            .child(slot(
                self.action("move", "Move", cx, |s, w, cx| s.mode(Mode::Move, w, cx))
                    .disabled(locked || !can_rename || folder == "Archive"),
            ));
        details.child(actions)
    }
}

impl Render for Folio {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        // An accepted rename returns focus to its opener. If a later selection
        // removes that button, keep keyboard navigation in the launcher.
        if self.mode == Mode::Home
            && !self.busy
            && self.rename.read(cx).focus_handle(cx).is_focused(w)
            && !self.can_rename()
        {
            focus(&self.start, w, cx);
        }
        let editing = self.mode == Mode::Edit;
        let renaming = self.rename.read(cx).is_editing();
        if let Some(pastes) = self.paste_count {
            self.trace(renaming, pastes);
        }
        let locked = self.busy || renaming || (!editing && self.mode != Mode::Home);
        let weak = cx.weak_entity();
        let edit = GlassButton::edit("edit", editing, move |active, w, cx| {
            let _ = weak.update(cx, |s, cx| {
                // Ignore a deferred Edit or Done if its row has been replaced
                // by a picker, an inline rename or a running transfer.
                let expected = if active { Mode::Home } else { Mode::Edit };
                if s.mode == expected
                    && !s.busy
                    && !s.rename.read(cx).is_editing()
                    && (!active || !s.recent.is_empty())
                {
                    s.mode(if active { Mode::Edit } else { Mode::Home }, w, cx)
                }
            });
        })
        .track_focus(&self.edit)
        .disabled(locked || (!editing && self.recent.is_empty()));
        let mut view = GlassDocumentLaunchView::new("Recent", self.detail(cx))
            .edit_control(edit)
            .strength(STRENGTH);
        for (i, n) in self.recent.iter().enumerate() {
            let label = self.recent_label(n);
            let row = if editing {
                self.selection(i, &label, cx)
            } else {
                let note = n.clone();
                self.action(("recent", i), label, cx, move |s, _, cx| {
                    if s.mode == Mode::Home
                        && s.recent.get(i).is_some_and(|row| Rc::ptr_eq(row, &note))
                    {
                        s.select(note.clone(), cx);
                        s.status("Recent document selected", 0x256358, cx)
                    }
                })
                .disabled(locked)
                .prominent(self.current.path == n.path)
            };
            view = view.recent(row);
        }
        for (i, label) in ["Notes", "Plan"].into_iter().enumerate() {
            let mut template = self
                .action(label, label, cx, move |s, _, cx| {
                    s.select(Note::draft(TEMPLATES[i]), cx);
                    s.status("New draft from template", 0x256358, cx);
                })
                .disabled(locked || editing);
            if i == 0 {
                template = template.track_focus(&self.start);
            }
            view = view.template(template);
        }
        view = view.template(
            self.action("import", "Import", cx, |s, w, cx| {
                s.mode(Mode::Import, w, cx)
            })
            .prominent(true)
            .disabled(locked || editing),
        );
        div()
            .size_full()
            .bg(rgb(0xf2f4f5))
            .text_color(rgb(0x203740))
            .text_size(px(14.))
            .flex()
            .flex_col()
            .on_key_down(cx.listener(|s, event: &gpui::KeyDownEvent, w, cx| {
                if event.keystroke.key == "escape" {
                    if s.mode == Mode::Edit {
                        s.mode(Mode::Home, w, cx);
                    } else if s.mode != Mode::Home {
                        s.finish(false, true, w, cx);
                    }
                }
            }))
            .child(heading("Folio", format!("{} recent", self.recent.len())))
            .child(div().flex_1().min_h(px(0.)).child(view))
            .child(
                line(54.)
                    .px(px(24.))
                    .bg(rgb(self.color))
                    .text_color(rgb(0xffffff))
                    .child(GlassText::new("result", self.message.clone())),
            )
    }
}

fn documents(configure: fn(&Window)) -> Documents {
    GlassDocumentGroup::new(
        |_: &PathBuf, cx| options(cx, 480., 300.),
        move |path, w, cx| {
            configure(w);
            w.set_window_title("Folio Reader");
            let path = path.clone();
            cx.new(|cx| {
                let read = cx
                    .background_executor()
                    .spawn(async move { Note::load(path) });
                cx.spawn(async move |weak, cx| {
                    let note = read.await.unwrap_or_else(|_| {
                        Note::draft(("Unavailable", "Could not open this file."))
                    });
                    let _ = weak.update(cx, |s: &mut Reader, cx| {
                        s.0 = note;
                        cx.notify()
                    });
                })
                .detach();
                let close = cx.focus_handle().tab_stop(true);
                focus(&close, w, cx);
                Reader(Note::draft(("Loading…", "")), close)
            })
        },
    )
}

pub fn install(cx: &mut App, configure: fn(&Window)) {
    let root = folder().expect("create a fresh Folio sample directory");
    let docs = documents(configure);
    let launch = docs.launch_scene(
        |cx| options(cx, 696., 430.),
        move |docs, w, cx| {
            configure(w);
            w.set_window_title("Folio");
            cx.new(|cx| Folio::new(root.clone(), docs, w, cx))
        },
    );
    cx.set_global(Launcher(launch));
    cx.global::<Launcher>().0.clone().show(cx);
    cx.activate(true);
}

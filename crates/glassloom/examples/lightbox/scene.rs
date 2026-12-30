// A fixture provider supplies local images. No camera, scanner or paired phone is required.
use glassloom::{
    GlassAsyncImage, GlassButton, GlassButtonSize, GlassCommand, GlassCommandGroup,
    GlassCommandMenu,
    GlassDefaultToolbarItem::{Inspector, Sidebar},
    GlassImage, GlassImageData, GlassImagePhase, GlassMenuBarExtra, GlassMenuBarStyle,
    GlassSegmentedPicker, GlassStatusItem, GlassToolbar, GlassToolbarPlacement, GlassWindow,
    commands::{ToggleInspector, ToggleSidebar},
    gpui::{
        self, App, Bounds, Context, Div, Entity, FontWeight, KeyDownEvent, Render, Window,
        WindowBounds, WindowOptions, div, prelude::*, px, rgb, size,
    },
};
use std::{
    io::{self, Write},
    path::PathBuf,
};

gpui::actions!(lightbox, [TakePhoto, ScanDocument, AddSketch]);

const DEVICES: [&str; 4] = ["Scanner", "Tablet", "Offline", "Camera"];
// The sample provider owns device capabilities. The command menu stays the same.
const PHOTO: usize = 0;
const SCAN: usize = 1;
const SKETCH: usize = 2;
const CAPTURES: [&[usize]; DEVICES.len()] = [&[SCAN], &[PHOTO, SKETCH], &[], &[PHOTO]];
const LAYOUTS: [&str; 4] = ["Standard", "Moved", "Hidden", "Replaced"];
const TITLES: [&str; 3] = ["Delta survey", "Field record", "Contour study"];

// Generate two reproducible sample pages, each with its own paper and ink.
// The camera uses Fieldwork's embedded photograph.
fn page(sketch: bool) -> io::Result<GlassImageData> {
    let mut bytes = Vec::with_capacity(640 * 384 * 4);
    for y in 0..384 {
        for x in 0..640 {
            let color: u32 = if sketch {
                let dx = x as f32 - 318.;
                let dy = y as f32 - 191.;
                let angle = dy.atan2(dx);
                let radius = (dx * dx * 0.36 + dy * dy).sqrt()
                    + 19. * (3. * angle).sin()
                    + 7. * (6. * angle).cos();
                if (20.0..154.0).contains(&radius) && radius.rem_euclid(15.) < 3. {
                    0x136f6a
                } else if (x - 433_i32).pow(2) + (y - 166_i32).pow(2) < 24 * 24 {
                    0xe87540
                } else {
                    0xe4f2eb
                }
            } else if (48..592).contains(&x) && (46..54).contains(&y) {
                0xcb6235
            } else if (48..264).contains(&x) && (84..112).contains(&y) {
                0x253f56
            } else if (420..592).contains(&x) && (84..284).contains(&y) {
                if y > 152 + (x - 420) / 3 {
                    0x286d74
                } else if y > 115 + (592 - x) / 3 {
                    0x6ab5b2
                } else {
                    0xffc17c
                }
            } else if (48..384).contains(&x)
                && (145..292).contains(&y)
                && y % 26 < 7
                && (y / 26 % 3 != 1 || x < 282)
            {
                0x75858b
            } else if (48..148).contains(&x) && (320..334).contains(&y) {
                0xcb6235
            } else {
                0xfff7e7
            };
            bytes.extend_from_slice(&(color << 8 | 255).to_be_bytes());
        }
    }
    GlassImageData::from_rgba8(640, 384, 2., bytes)
}

fn heading(text: impl Into<glassloom::gpui::SharedString>) -> Div {
    div()
        .font_weight(FontWeight::SEMIBOLD)
        .text_size(px(18.))
        .child(text.into())
}

struct Lightbox {
    extra: GlassMenuBarExtra,
    status: Option<GlassStatusItem>,
    report: Option<PathBuf>,
    loader: Entity<GlassAsyncImage>,
    commands: u64,
    pending: Option<usize>,
    selected: Option<(usize, GlassImage)>,
    notice: Option<&'static str>,
    count: usize,
    device: usize,
    layout: usize,
    sidebar: bool,
    inspector: bool,
}

impl Lightbox {
    fn new(cx: &mut Context<Self>, report: Option<PathBuf>) -> Self {
        let menu = GlassCommandMenu::new("Capture").group(
            GlassCommandGroup::new("capture")
                .item(GlassCommand::new("Take Photo", TakePhoto))
                .item(GlassCommand::new("Scan Document", ScanDocument))
                .item(GlassCommand::new("Add Sketch", AddSketch)),
        );
        let extra = GlassMenuBarExtra::new("Capture", menu, size(px(288.), px(162.)), cx)
            .strength(0.68)
            .content_backing(0.72);
        let loader = cx.new(|_| GlassAsyncImage::default());
        cx.observe(&loader, |this, loader, cx| {
            let loader = loader.read(cx);
            let Some(index) = this.pending else { return };
            let event = match loader.phase() {
                GlassImagePhase::Ready => {
                    this.selected = Some((index, loader.image().unwrap().clone()));
                    this.count += 1;
                    TITLES[index]
                }
                GlassImagePhase::Failed => {
                    this.notice = Some(match loader.error().map(io::Error::kind) {
                        Some(io::ErrorKind::PermissionDenied) => "Access denied",
                        Some(io::ErrorKind::Interrupted) => "Import cancelled",
                        _ => "Import failed",
                    });
                    "failed"
                }
                _ => return,
            };
            this.pending = None;
            this.record(event);
            this.refresh_commands(cx);
        })
        .detach();
        Self {
            extra,
            status: None,
            report,
            loader,
            commands: 0,
            pending: None,
            notice: None,
            selected: None,
            count: 0,
            device: 0,
            layout: 0,
            sidebar: false,
            inspector: false,
        }
    }

    fn register(&mut self, w: &mut Window, cx: &mut Context<Self>) {
        #[cfg(gpui_accesskit)]
        w.focus(self.extra.focus_handle(), cx);
        #[cfg(not(gpui_accesskit))]
        w.focus(self.extra.focus_handle());
        #[cfg(target_os = "macos")]
        let registration = self.extra.install_with_panel(w, cx, Self::panel);
        #[cfg(not(target_os = "macos"))]
        let registration = self.extra.install(w, cx);
        cx.spawn(async move |weak, cx| {
            let result = registration.await;
            let _ = weak.update(cx, |this, cx| {
                this.status = result.ok();
                this.record(if this.status.is_some() {
                    "registered"
                } else {
                    "window-only"
                });
                cx.notify();
            });
        })
        .detach();
        cx.observe_window_activation(w, |this, w, cx| {
            if !w.is_window_active() && this.extra.is_presented_in(w, cx) {
                this.extra.dismiss(w, cx);
            }
        })
        .detach();
    }

    fn record(&self, event: &str) {
        if let Some(path) = &self.report {
            let mut f = std::fs::OpenOptions::new()
                .create(true)
                .append(true)
                .open(path)
                .unwrap();
            writeln!(
                f,
                "{}\t{}\t{}\t{}",
                event, DEVICES[self.device], LAYOUTS[self.layout], self.count
            )
            .unwrap();
        }
    }

    // Even an immediate reconnect to a source with the same capabilities
    // must retire action handlers queued against the preceding frame.
    fn refresh_commands(&mut self, cx: &mut Context<Self>) {
        self.commands = self.commands.wrapping_add(1);
        self.extra.invalidate_commands(cx);
        cx.notify();
    }

    fn available(&self) -> &'static [usize] {
        if self.pending.is_some() {
            &[]
        } else {
            CAPTURES[self.device]
        }
    }

    fn capture(&mut self, commands: u64, index: usize, cx: &mut Context<Self>) {
        self.request(
            commands,
            index,
            async move {
                match index {
                    PHOTO => {
                        GlassImageData::from_encoded(include_bytes!("../fieldwork/river.jpg"), 1.)
                    }
                    SCAN | SKETCH => page(index == SKETCH),
                    _ => Err(io::ErrorKind::Unsupported.into()),
                }
            },
            cx,
        );
    }

    // A real provider can await permission and transfer bytes in this future.
    // GlassAsyncImage cancels its worker and rejects stale completions. Keep the
    // committed image and its title together until a replacement succeeds.
    fn request(
        &mut self,
        commands: u64,
        index: usize,
        source: impl Future<Output = io::Result<GlassImageData>> + Send + 'static,
        cx: &mut Context<Self>,
    ) {
        if commands != self.commands || !self.available().contains(&index) {
            return;
        }
        if self
            .loader
            .update(cx, |loader, cx| loader.refresh(source, cx))
        {
            self.pending = Some(index);
            self.notice = None;
            self.refresh_commands(cx);
        }
    }

    fn cancel(&mut self, cx: &mut Context<Self>) {
        if self.pending.take().is_some() {
            self.loader.update(cx, |loader, cx| loader.cancel(cx));
            self.notice = Some("Import cancelled");
            self.record("cancel");
            self.refresh_commands(cx);
        }
    }

    fn clear(&mut self, cx: &mut Context<Self>) {
        self.pending = None;
        self.loader.update(cx, |loader, cx| loader.clear(cx));
        self.selected = None;
        self.count = 0;
        self.notice = None;
        self.record("clear");
        self.refresh_commands(cx);
    }

    fn layout(&mut self, cx: &mut Context<Self>) {
        self.layout = (self.layout + 1) % LAYOUTS.len();
        self.record("layout");
        cx.notify();
    }

    fn device(&mut self, index: usize, cx: &mut Context<Self>) {
        self.cancel(cx);
        self.notice = None;
        self.device = index;
        self.record("device");
        self.refresh_commands(cx);
    }

    fn change_style(&mut self, w: &mut Window, cx: &mut Context<Self>) {
        let next = match self.extra.style() {
            GlassMenuBarStyle::Menu => GlassMenuBarStyle::Panel,
            GlassMenuBarStyle::Panel => GlassMenuBarStyle::Menu,
        };
        self.extra.set_style(next, w, cx);
        self.record("style");
        cx.notify();
    }

    fn key(&mut self, e: &KeyDownEvent, w: &mut Window, cx: &mut Context<Self>) {
        if e.is_held || e.keystroke.modifiers != Default::default() {
            return;
        }
        match e.keystroke.key.as_str() {
            "d" => self.device((self.device + 1) % DEVICES.len(), cx),
            "l" => self.layout(cx),
            "v" => self.change_style(w, cx),
            "a" => self.extra.activate(w, cx),
            "escape" if !self.extra.is_presented(cx) => self.cancel(cx),
            _ => {}
        }
    }

    fn toolbar(&self, cx: &mut Context<Self>) -> GlassToolbar {
        let mut bar = GlassToolbar::new("tools", heading("Lightbox"))
            .default_item(Sidebar)
            .default_item(Inspector)
            .item(self.extra.trigger("status"))
            .strength(0.68);
        match self.layout {
            1 => bar = bar.place_default(Sidebar, GlassToolbarPlacement::Trailing),
            2 => bar = bar.remove_default(Sidebar),
            3 => {
                let weak = cx.weak_entity();
                bar = bar.replace_default(
                    Sidebar,
                    GlassButton::new("clear", "Clear", move |_, cx| {
                        let _ = weak.update(cx, Self::clear);
                    })
                    .prominent(true),
                );
            }
            _ => {}
        }
        bar
    }

    fn panel(&self, cx: &mut Context<Self>) -> Div {
        let weak = cx.weak_entity();
        let done = self.extra.clone();
        div()
            .size_full()
            .flex()
            .flex_col()
            .justify_center()
            .px(px(18.))
            .gap(px(9.))
            .text_size(px(13.))
            .child(
                div()
                    .font_weight(FontWeight::SEMIBOLD)
                    .child("Capture source"),
            )
            .child(format!(
                "{}    /    {} {}",
                DEVICES[self.device],
                self.count,
                if self.count == 1 { "import" } else { "imports" }
            ))
            .child(if CAPTURES[self.device].is_empty() {
                "No device connected"
            } else {
                "Sample device connected"
            })
            .child(
                div()
                    .w_full()
                    .flex()
                    .items_center()
                    .justify_between()
                    .child(
                        GlassButton::new("cycle", "Next device", move |_, cx| {
                            let _ = weak.update(cx, |this, cx| {
                                this.device((this.device + 1) % DEVICES.len(), cx)
                            });
                        })
                        .control_size(GlassButtonSize::Regular)
                        .track_focus(self.extra.panel_focus()),
                    )
                    .child(
                        GlassButton::new("done", "Done", move |w, cx| done.dismiss(w, cx))
                            .control_size(GlassButtonSize::Regular),
                    ),
            )
    }

    fn board(&self) -> Div {
        let mut board = div()
            .relative()
            .w_full()
            .h(px(288.))
            .rounded(px(18.))
            .overflow_hidden()
            .bg(rgb(0x143347))
            .text_color(rgb(0xffffff))
            .flex()
            .flex_col()
            .items_center()
            .justify_center()
            .gap(px(12.));
        if let Some((i, image)) = &self.selected {
            board = board
                .child(
                    div()
                        .w(px(320.))
                        .h(px(192.))
                        .child(image.clone().resizable().scaled_to_fill().clipped()),
                )
                .child(heading(format!("{:02}   /   {}", self.count, TITLES[*i])));
        } else {
            let (title, hint) = if self.pending.is_some() {
                ("Importing…", DEVICES[self.device])
            } else if self.available().is_empty() {
                ("No device connected", "Choose another capture source")
            } else {
                ("Ready to import", "Choose Capture to see available actions")
            };
            board = board
                .child(
                    div()
                        .w(px(70.))
                        .h(px(52.))
                        .rounded(px(10.))
                        .border_2()
                        .border_color(rgb(0x76d4c7))
                        .flex()
                        .items_center()
                        .justify_center()
                        .child(div().size(px(26.)).rounded_full().bg(rgb(0x76d4c7))),
                )
                .child(heading(title))
                .child(div().text_color(rgb(0xb1ced4)).child(hint));
        }
        if self.sidebar {
            board = board.child(
                div()
                    .absolute()
                    .left_0()
                    .top_0()
                    .h_full()
                    .w(px(136.))
                    .p(px(16.))
                    .bg(rgb(0x235767))
                    .flex()
                    .flex_col()
                    .gap(px(14.))
                    .child(heading("Sources"))
                    .children(DEVICES.into_iter().enumerate().map(|(i, name)| {
                        div()
                            .text_color(rgb(if i == self.device { 0xffcd79 } else { 0xd1e4e7 }))
                            .child(name)
                    })),
            );
        }
        if self.inspector {
            board = board.child(
                div()
                    .absolute()
                    .right_0()
                    .top_0()
                    .h_full()
                    .w(px(136.))
                    .p(px(16.))
                    .bg(rgb(0x415176))
                    .flex()
                    .flex_col()
                    .gap(px(14.))
                    .child(heading("Details"))
                    .child("Imports")
                    .child(heading(self.count.to_string()))
                    .child("Source")
                    .child(DEVICES[self.device]),
            );
        }
        board
    }
}

impl Render for Lightbox {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let pick = cx.weak_entity();
        let style = cx.weak_entity();
        let layout = cx.weak_entity();
        let commands = self.commands;
        let available = self.available();
        let next = if self.extra.style() == GlassMenuBarStyle::Menu {
            "Use panel"
        } else {
            "Use menu"
        };
        div()
            .relative()
            .size_full()
            .text_color(rgb(0x13324a))
            .bg(rgb(0xf2f4f5))
            .text_size(px(14.))
            .on_key_down(cx.listener(Self::key))
            .on_action(cx.listener(|this, _: &ToggleSidebar, _, cx| {
                this.sidebar = !this.sidebar;
                this.record("sidebar");
                cx.notify();
            }))
            .on_action(cx.listener(|this, _: &ToggleInspector, _, cx| {
                this.inspector = !this.inspector;
                this.record("inspector");
                cx.notify();
            }))
            .when(available.contains(&SCAN), |d| {
                d.on_action(cx.listener(move |this, _: &ScanDocument, _, cx| {
                    this.capture(commands, SCAN, cx)
                }))
            })
            .when(available.contains(&SKETCH), |d| {
                d.on_action(
                    cx.listener(move |this, _: &AddSketch, _, cx| {
                        this.capture(commands, SKETCH, cx)
                    }),
                )
            })
            .when(available.contains(&PHOTO), |d| {
                d.on_action(
                    cx.listener(move |this, _: &TakePhoto, _, cx| {
                        this.capture(commands, PHOTO, cx)
                    }),
                )
            })
            .child(self.toolbar(cx))
            .child(
                div()
                    .px(px(20.))
                    .pt(px(8.))
                    .flex()
                    .flex_col()
                    .gap(px(14.))
                    .child(self.board())
                    .child(
                        div()
                            .w_full()
                            .flex()
                            .items_center()
                            .justify_between()
                            .child(GlassSegmentedPicker::new(
                                "sources",
                                "Device",
                                DEVICES,
                                self.device,
                                move |index, _, cx| {
                                    let _ = pick.update(cx, |this, cx| this.device(index, cx));
                                },
                            ))
                            .child(GlassButton::new("style", next, move |w, cx| {
                                let _ = style.update(cx, |this, cx| this.change_style(w, cx));
                            }))
                            .child(GlassButton::new("layout", "Layout", move |_, cx| {
                                let _ = layout.update(cx, |this, cx| this.layout(cx));
                            })),
                    )
                    .child(
                        div()
                            .w_full()
                            .flex()
                            .items_center()
                            .justify_between()
                            .text_color(rgb(0x486578))
                            .child(format!(
                                "{} toolbar    /    {}",
                                LAYOUTS[self.layout],
                                if self.status.is_some() {
                                    "Status item installed"
                                } else {
                                    "In-window controls"
                                }
                            ))
                            .child(if self.pending.is_some() {
                                "Importing…    Esc  Cancel"
                            } else {
                                self.notice.unwrap_or("D  Device     V  View     L  Layout")
                            }),
                    ),
            )
            .child(self.extra.overlay("capture-layer", || self.panel(cx)))
    }
}

pub fn install(cx: &mut App, configure: fn(&Window), report: Option<PathBuf>) {
    let extent = size(px(680.), px(456.));
    GlassWindow::new(
        move |cx| WindowOptions {
            window_bounds: Some(WindowBounds::Windowed(Bounds::centered(None, extent, cx))),
            window_min_size: Some(extent),
            app_id: Some("com.cloakyard.glassloom.Lightbox".into()),
            ..Default::default()
        },
        move |w, cx| {
            configure(w);
            w.set_window_title("Lightbox");
            cx.new(|cx| {
                let mut lightbox = Lightbox::new(cx, report.clone());
                lightbox.register(w, cx);
                lightbox
            })
        },
    )
    .show(cx);
    cx.activate(true);
}

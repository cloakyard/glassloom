use glassloom::{
    GlassButton, GlassButtonSize, GlassNavigationLink, GlassNavigationSplitView,
    GlassNavigationStack, GlassTab, GlassTabView,
    gpui::{
        App, Context, Div, FontWeight, Render, WeakEntity, Window, WindowAppearance, div,
        prelude::*, px, rgb, rgba,
    },
};

#[derive(Default)]
pub struct Example {
    tab: usize,
    path: GlassNavigationStack<usize>,
    saved: Vec<usize>,
    folder: usize,
    collapsed: bool,
}

#[derive(Clone, Copy)]
enum Action {
    Open(usize),
    Back,
    Home,
    Restore,
    Tab(usize),
    Folder(usize),
    Toggle,
}

fn send(owner: &WeakEntity<Example>, action: Action, cx: &mut App) {
    let _ = owner.update(cx, |view, cx| {
        match action {
            Action::Open(route) => view.path.push(route),
            Action::Back => {
                view.path.pop();
            }
            Action::Home => view.saved = view.path.pop_to_root(),
            Action::Restore => {
                view.path.replace(view.saved.clone());
            }
            Action::Tab(tab) => view.tab = tab,
            Action::Folder(folder) => view.folder = folder,
            Action::Toggle => view.collapsed = !view.collapsed,
        }
        println!("navigation event {}", view.status());
        cx.notify();
    });
}

fn centered() -> Div {
    div().flex().items_center().justify_center()
}

fn card(index: usize) -> Div {
    centered()
        .flex_col()
        .gap(px(12.))
        .child(
            div()
                .w(px(100.))
                .h(px(68.))
                .rounded(px(16.))
                .bg(rgb([0x1a8f8f, 0xcf5738, 0x6952c9][index])),
        )
        .child(
            centered()
                .h(px(24.))
                .text_size(px(20.))
                .line_height(px(24.))
                .font_weight(FontWeight::SEMIBOLD)
                .child(["Library", "Landscapes", "Alpine lake"][index]),
        )
}

fn button(
    owner: &WeakEntity<Example>,
    title: &'static str,
    disabled: bool,
    action: Action,
) -> GlassButton {
    let owner = owner.clone();
    GlassButton::new(title, title, move |_, cx| send(&owner, action, cx))
        .control_size(GlassButtonSize::Regular)
        .disabled(disabled)
}

impl Example {
    pub fn status(&self) -> String {
        let path = self
            .path
            .path()
            .iter()
            .map(usize::to_string)
            .collect::<Vec<_>>()
            .join("/");
        let split = if self.collapsed { "detail" } else { "all" };
        format!(
            "tab={} path={path} folder={} split={split}",
            self.tab, self.folder
        )
    }

    fn library(&self, owner: WeakEntity<Self>) -> Div {
        let root = self.path.current().is_none();
        let restore = self.saved.is_empty() || self.path.path() == self.saved;
        let frame = |title, disabled, action| {
            centered()
                .w(px(96.))
                .child(button(&owner, title, disabled, action))
        };
        let footer = centered()
            .h(px(64.))
            .flex_none()
            .gap(px(16.))
            .child(frame("Back", root, Action::Back))
            .child(frame("Home", root, Action::Home))
            .child(frame("Restore", restore, Action::Restore));
        let page = self.path.destination(move |route| {
            let depth = route.copied().unwrap_or(0);
            let label = ["Open album", "View photo", "End of album"][depth];
            centered()
                .size_full()
                .flex_col()
                .gap(px(20.))
                .child(card(depth))
                .child(
                    GlassNavigationLink::new(label, label, depth + 1, move |route, _, cx| {
                        send(&owner, Action::Open(route), cx)
                    })
                    .disabled(depth == 2),
                )
        });
        div()
            .size_full()
            .flex()
            .flex_col()
            .child(div().flex_1().child(page))
            .child(footer)
    }

    fn folders(&self, owner: WeakEntity<Self>) -> GlassNavigationSplitView {
        let sidebar = centered()
            .size_full()
            .flex_col()
            .gap(px(16.))
            .child(button(
                &owner,
                "Landscapes",
                self.folder == 0,
                Action::Folder(0),
            ))
            .child(button(
                &owner,
                "Favorites",
                self.folder == 1,
                Action::Folder(1),
            ));
        let label = if self.collapsed {
            "Show sidebar"
        } else {
            "Hide sidebar"
        };
        let detail = centered()
            .relative()
            .size_full()
            .child(card(self.folder + 1))
            .child(
                centered()
                    .absolute()
                    .bottom_0()
                    .w_full()
                    .h(px(52.))
                    .child(button(&owner, label, false, Action::Toggle)),
            );
        GlassNavigationSplitView::new(sidebar, detail)
            .sidebar_width(px(176.))
            .detail_only(self.collapsed)
    }
}

impl Render for Example {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let dark = matches!(
            w.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        let owner = cx.weak_entity();
        let library = self.library(owner.clone());
        let folders = self.folders(owner.clone());
        div()
            .size_full()
            .bg(rgb(if dark { 0x292929 } else { 0xf0f0f0 }))
            .text_color(rgba(if dark { 0xffffffd9 } else { 0x000000d9 }))
            .child(
                GlassTabView::new("navigation", self.tab, move |key, _, cx| {
                    send(&owner, Action::Tab(key), cx)
                })
                .tab(GlassTab::new(0, "Library", move || library))
                .tab(GlassTab::new(1, "Folders", move || folders)),
            )
    }
}

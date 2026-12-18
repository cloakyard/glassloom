//! Column selection is logical. Only the rendered order changes in RTL.
use super::*;
use crate::{GlassLayoutDirection, GlassSplitView};
use GlassNavigationColumn::{Content, Detail, Sidebar};

/// A destination in a two- or three-column navigation hierarchy.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum GlassNavigationColumn {
    Sidebar,
    Content,
    Detail,
}

/// The most columns the host wants to present when space permits.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum GlassNavigationVisibility {
    #[default]
    All,
    /// Omit the sidebar of a three-column view.
    DoubleColumn,
    DetailOnly,
}

type Resize = Rc<dyn Fn(GlassNavigationColumn, Pixels, &mut Window, &mut App)>;

/// Host-controlled navigation. Widths include the one-point rule. The host
/// retains selection and committed widths when a column leaves the layout.
#[derive(IntoElement)]
pub struct GlassNavigationSplitView {
    panes: [Option<AnyElement>; 3],
    widths: [Pixels; 2],
    minima: [Pixels; 3],
    visibility: GlassNavigationVisibility,
    direction: GlassLayoutDirection,
    available: Option<Pixels>,
    preferred: GlassNavigationColumn,
    id: Option<ElementId>,
    targets: [Option<FocusHandle>; 3],
    resize: Option<Resize>,
    revision: u64,
    labels: [SharedString; 2],
}

fn extent(value: Pixels) -> Pixels {
    if f32::from(value).is_finite() {
        value.max(px(0.))
    } else {
        px(0.)
    }
}

impl GlassNavigationSplitView {
    pub fn new(sidebar: impl IntoElement, detail: impl IntoElement) -> Self {
        Self {
            panes: [
                Some(sidebar.into_any_element()),
                None,
                Some(detail.into_any_element()),
            ],
            widths: [px(176.), px(224.)],
            minima: [px(144.), px(180.), px(240.)],
            visibility: GlassNavigationVisibility::All,
            direction: GlassLayoutDirection::LeftToRight,
            available: None,
            preferred: Detail,
            id: None,
            targets: [None, None, None],
            resize: None,
            revision: 0,
            labels: ["Resize sidebar".into(), "Resize content".into()],
        }
    }

    /// Insert a middle column, typically a list of destinations.
    pub fn content(mut self, content: impl IntoElement) -> Self {
        self.panes[Content as usize] = Some(content.into_any_element());
        self
    }

    pub fn sidebar_width(mut self, width: Pixels) -> Self {
        self.widths[Sidebar as usize] = extent(width);
        self
    }

    pub fn content_width(mut self, width: Pixels) -> Self {
        self.widths[Content as usize] = extent(width);
        self
    }

    pub fn visibility(mut self, visibility: GlassNavigationVisibility) -> Self {
        self.visibility = visibility;
        self
    }

    pub fn detail_only(self, value: bool) -> Self {
        self.visibility(if value {
            GlassNavigationVisibility::DetailOnly
        } else {
            GlassNavigationVisibility::All
        })
    }

    pub fn layout_direction(mut self, direction: GlassLayoutDirection) -> Self {
        self.direction = direction;
        self
    }

    /// Reserve room for each column when adapting or resizing. Defaults are
    /// 144, 180 and 240 points. A single destination always fills its parent.
    pub fn minimum_widths(mut self, sidebar: Pixels, content: Pixels, detail: Pixels) -> Self {
        self.minima = [sidebar, content, detail].map(|value| extent(value).max(px(1.)));
        self
    }

    /// Supply the bounded parent's current width and the host's preferred
    /// compact destination. Wide layouts keep their own visibility setting.
    pub fn adaptive(mut self, available: Pixels, preferred: GlassNavigationColumn) -> Self {
        self.available = Some(extent(available));
        self.preferred = preferred;
        self
    }

    /// Use the same keyboard, touch and accessibility handling as GlassSplitView.
    /// Save the reported widths and pass them back on each render. Changing
    /// a width from the host replaces the preference even while mounted.
    pub fn resizable(
        mut self,
        id: impl Into<ElementId>,
        on_resize: impl Fn(GlassNavigationColumn, Pixels, &mut Window, &mut App) + 'static,
    ) -> Self {
        self.id = Some(id.into());
        self.resize = Some(Rc::new(on_resize));
        self
    }

    /// Change this value when applying a saved layout or resetting widths.
    /// Both dividers discard pending drags even if their widths are unchanged.
    /// Keep it stable for ordinary renders and user resize callbacks.
    pub fn resize_revision(mut self, revision: u64) -> Self {
        self.revision = revision;
        self
    }

    /// Give fixed columns a stable focus scope across layout changes.
    /// Resizable columns get this identity from `resizable` automatically.
    pub fn focus_scope(mut self, id: impl Into<ElementId>) -> Self {
        self.id = Some(id.into());
        self
    }

    /// Prefer this tab stop when focus inside the view would be lost as
    /// columns change. Use with `focus_scope` or `resizable`. A surviving
    /// control keeps focus. An absent target falls back to ordinary traversal.
    pub fn focus_target(mut self, column: GlassNavigationColumn, handle: &FocusHandle) -> Self {
        self.targets[column as usize] = Some(handle.clone());
        self
    }

    /// Accessible names for the sidebar and content dividers.
    pub fn resize_labels(
        mut self,
        sidebar: impl Into<SharedString>,
        content: impl Into<SharedString>,
    ) -> Self {
        self.labels = [sidebar.into(), content.into()];
        self
    }

    /// Leading to trailing, independent of text direction. Use this same
    /// decision to route focus and show a Back action in a compact window.
    pub fn visible_columns(&self) -> &'static [GlassNavigationColumn] {
        use GlassNavigationVisibility::*;
        if self.visibility == DetailOnly {
            return &[Detail];
        }
        let content = self.panes[Content as usize].is_some() && self.widths[1] > px(0.);
        let sidebar = self.widths[0] > px(0.) && (!content || self.visibility == All);
        let [s, c, d] = self.minima;
        let fits = |needed| self.available.is_none_or(|width| width >= needed);
        if sidebar && content && fits(s + c + d) {
            return &[Sidebar, Content, Detail];
        }
        // Keep the selected upstream list reachable when navigating back
        // through a window that only has space for two of the three panes.
        if sidebar && content && self.preferred == Sidebar {
            return if fits(s + c) {
                &[Sidebar, Content]
            } else {
                &[Sidebar]
            };
        }
        if content && fits(c + d) {
            return &[Content, Detail];
        }
        if sidebar && !content && fits(s + d) {
            return &[Sidebar, Detail];
        }
        match self.preferred {
            Sidebar if sidebar => &[Sidebar],
            Content if content => &[Content],
            _ => &[Detail],
        }
    }

    fn fixed_widths(&self, columns: &[GlassNavigationColumn]) -> [Pixels; 2] {
        let mut widths = self.widths;
        if let Some(mut space) = self.available {
            for (i, column) in columns[..columns.len() - 1].iter().enumerate() {
                let rest = columns[i + 1..]
                    .iter()
                    .fold(px(0.), |sum, c| sum + self.minima[*c as usize]);
                let index = *column as usize;
                widths[index] =
                    widths[index].clamp(self.minima[index], (space - rest).max(self.minima[index]));
                space -= widths[index];
            }
        }
        widths
    }
}

impl RenderOnce for GlassNavigationSplitView {
    fn render(mut self, window: &mut Window, cx: &mut App) -> impl IntoElement {
        let columns = self.visible_columns();
        let widths = self.fixed_widths(columns);
        let (last, leading) = columns.split_last().unwrap();
        let mut child = self.panes[*last as usize].take().unwrap();
        let mut rest = self.minima[*last as usize];
        let rtl = self.direction.is_rtl();
        let line = if dark(window) { 0xffffff15 } else { 0x0000000a };
        for &column in leading.iter().rev() {
            let i = column as usize;
            let pane = self.panes[i].take().unwrap();
            child = if let Some(notify) = &self.resize {
                let notify = notify.clone();
                let id = if column == Sidebar {
                    "navigation-sidebar"
                } else {
                    "navigation-content"
                };
                let split = GlassSplitView::horizontal(id, pane, child);
                #[cfg(gpui_accesskit)]
                let split = {
                    let mut split = split;
                    split.align_column = true;
                    split
                };
                split
                    .minimums(self.minima[i] - px(1.), rest)
                    .controlled_size(self.widths[i].max(self.minima[i]) - px(1.))
                    .resize_revision(self.revision)
                    .layout_direction(self.direction)
                    .label(self.labels[i].clone())
                    .on_resize(move |width, w, cx| notify(column, width + px(1.), w, cx))
                    .into_any_element()
            } else {
                let rule = div()
                    .absolute()
                    .top_0()
                    .bottom_0()
                    .w(px(1.))
                    .bg(rgba(line))
                    .when_else(rtl, |d| d.left_0(), |d| d.right_0());
                div()
                    .size_full()
                    .flex()
                    .overflow_hidden()
                    .when(rtl, |d| d.flex_row_reverse())
                    .child(
                        div()
                            .relative()
                            .flex_none()
                            .w(widths[i])
                            .h_full()
                            .overflow_hidden()
                            .child(pane)
                            .child(rule),
                    )
                    .child(
                        div()
                            .relative()
                            .flex_1()
                            .min_w(px(0.))
                            .h_full()
                            .overflow_hidden()
                            .child(child),
                    )
                    .into_any_element()
            };
            rest += self.minima[i];
        }
        // Scope the two stable splitter IDs to this navigation view.
        let root = div().relative().size_full().overflow_hidden().child(child);
        if let Some(id) = self.id {
            // Snapshot the old traversal before a column or its divider disappears.
            // The shared restoration policy leaves surviving and host-moved focus alone.
            let state = window.use_keyed_state(id.clone(), cx, |_, cx| {
                (cx.focus_handle().tab_stop(false), columns)
            });
            let (scope, previous) = state.read(cx).clone();
            if columns != previous {
                if scope.contains_focused(window, cx)
                    && let Some(current) = window.focused(cx)
                {
                    let destination = if columns.contains(&self.preferred) {
                        self.preferred
                    } else {
                        *last
                    };
                    GlassButton::recover_focus(
                        &current,
                        Some(&scope),
                        self.targets[destination as usize].as_ref(),
                        window,
                    );
                }
                state.update(cx, |value, _| value.1 = columns);
            }
            root.id(id).track_focus(&scope).into_any_element()
        } else {
            root.into_any_element()
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn fine_resizing_reserves_detail_without_destroying_wide_preferences() {
        let view = GlassNavigationSplitView::new(div(), div())
            .content(div())
            .sidebar_width(px(221.))
            .content_width(px(310.))
            .adaptive(px(600.), Detail);
        assert_eq!(
            view.fixed_widths(view.visible_columns()),
            [px(180.), px(180.)]
        );
        let view = view.adaptive(px(745.5), Detail);
        assert_eq!(
            view.fixed_widths(view.visible_columns()),
            [px(221.), px(284.5)]
        );
        let view = view.adaptive(px(900.), Detail);
        assert_eq!(
            view.fixed_widths(view.visible_columns()),
            [px(221.), px(310.)]
        );
    }
}

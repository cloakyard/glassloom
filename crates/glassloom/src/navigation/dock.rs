//! The host owns selection, visibility, order and minimized state. Only the
//! selected destination and the current accessory placement are constructed.
use super::*;
use crate::{GlassSurface, focus::focus};
use gpui::KeyDownEvent;
use std::ops::Range;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum GlassTabAccessoryPlacement {
    Expanded,
    Inline,
}

/// A labeled set of destinations. Hidden and empty sections consume no space.
pub struct GlassTabSection<K> {
    title: SharedString,
    tabs: Vec<GlassTab<K>>,
    visible: bool,
}

impl<K: Eq> GlassTabSection<K> {
    pub fn new(title: impl Into<SharedString>) -> Self {
        Self {
            title: title.into(),
            tabs: Vec::new(),
            visible: true,
        }
    }

    pub fn tab(mut self, tab: GlassTab<K>) -> Self {
        if tab.visible && !self.tabs.iter().any(|entry| entry.key == tab.key) {
            self.tabs.push(tab);
        }
        self
    }

    pub fn visible(mut self, visible: bool) -> Self {
        self.visible = visible;
        self
    }

    /// Apply saved keys in order. Ignore unknown keys and retain the original
    /// relative order of newly added tabs at the end.
    pub fn order(mut self, keys: &[K]) -> Self {
        self.tabs
            .sort_by_key(|t| keys.iter().position(|k| *k == t.key).unwrap_or(usize::MAX));
        self
    }
}

type Accessory = Box<dyn FnOnce(GlassTabAccessoryPlacement) -> AnyElement>;

pub(super) struct Dock {
    sections: Vec<(Range<usize>, SharedString)>,
    accessory: Option<Accessory>,
    focus: Option<FocusHandle>,
    minimized: bool,
    metrics: GlassTabBarMetrics,
    strength: f32,
    opaque: bool,
}

impl Default for Dock {
    fn default() -> Self {
        Self {
            sections: Vec::new(),
            accessory: None,
            focus: None,
            minimized: false,
            metrics: GlassTabBarMetrics::default(),
            strength: 0.5,
            opaque: false,
        }
    }
}

fn advance(current: usize, count: usize, key: &str) -> Option<usize> {
    if current >= count {
        return None;
    }
    match key {
        "home" => Some(0),
        "end" => Some(count - 1),
        "left" => Some(if current == 0 { count - 1 } else { current - 1 }),
        "right" => Some((current + 1) % count),
        _ => None,
    }
}

impl<K: Eq + Clone + Into<ElementId> + 'static> GlassTabView<K> {
    pub fn section(mut self, section: GlassTabSection<K>) -> Self {
        self.dock.get_or_insert_default();
        if section.visible {
            let first = self.tabs.len();
            for tab in section.tabs {
                self = self.tab(tab);
            }
            let end = self.tabs.len();
            if end > first {
                self.dock
                    .get_or_insert_default()
                    .sections
                    .push((first..end, section.title));
            }
        }
        self
    }

    /// Place content above the tab labels, or alongside them when minimized.
    pub fn bottom_accessory<E: IntoElement>(
        mut self,
        build: impl FnOnce(GlassTabAccessoryPlacement) -> E + 'static,
    ) -> Self {
        self.dock.get_or_insert_default().accessory =
            Some(Box::new(move |p| build(p).into_any_element()));
        self
    }

    pub fn minimized(mut self, minimized: bool) -> Self {
        self.dock.get_or_insert_default().minimized = minimized;
        self
    }

    /// Tune the bar without changing the selected key or rebuilding the accessory.
    /// Nonfinite inputs use the default. Row and header heights are at least
    /// 22 and 16 pt respectively to keep room for the built-in labels.
    pub fn bar_metrics(mut self, metrics: GlassTabBarMetrics) -> Self {
        self.dock.get_or_insert_default().metrics = metrics.resolved();
        self
    }

    /// Inspect the exact bottom inset without building destinations or the
    /// accessory. A flat tab view has no bottom bar and returns None.
    pub fn bar_layout(&self) -> Option<GlassTabBarLayout> {
        use GlassTabAccessoryPlacement::*;
        let dock = self.dock.as_ref()?;
        let m = dock.metrics;
        let empty = self.tabs.is_empty();
        let header_height = if dock.minimized || dock.sections.is_empty() {
            px(0.)
        } else {
            m.header_height
        };
        let accessory = dock.accessory.as_ref().map(|_| {
            if dock.minimized && !empty {
                Inline
            } else {
                Expanded
            }
        });
        let mut height = px(0.);
        if !empty {
            height += m.tab_height + header_height;
        }
        if accessory == Some(Expanded) {
            height += m.accessory_height;
        }
        let visible = !empty || accessory.is_some();
        if visible {
            height += m.padding * 2.;
        }
        Some(GlassTabBarLayout {
            height,
            content_inset: if visible {
                height + m.content_gap
            } else {
                px(0.)
            },
            header_height,
            accessory,
        })
    }

    /// One shared surface behind the tabs, headers and accessory.
    pub fn strength(mut self, strength: f32) -> Self {
        self.dock.get_or_insert_default().strength = strength;
        self
    }

    pub fn opaque(mut self, opaque: bool) -> Self {
        self.dock.get_or_insert_default().opaque = opaque;
        self
    }

    /// The bar has one keyboard stop. Left and Right move across visible
    /// sections and wrap. Home and End jump to the first and last tabs.
    /// Traversal away, Escape or a navigation key cancels a held preview.
    pub fn track_focus(mut self, handle: &FocusHandle) -> Self {
        self.dock.get_or_insert_default().focus = Some(handle.clone());
        self
    }

    /// The glass bar displays the first visible tab while a selected key is
    /// hidden. Showing that key again restores it unless the user chose another.
    pub fn visible_selection(&self) -> Option<&K> {
        self.tabs
            .iter()
            .find(|t| t.key == self.selected)
            .or_else(|| {
                if self.dock.is_some() {
                    self.tabs.first()
                } else {
                    None
                }
            })
            .map(|t| &t.key)
    }

    pub(super) fn render_dock(mut self, w: &mut Window, cx: &mut App) -> impl IntoElement + use<K> {
        let selected = self.visible_selection().cloned();
        let layout = self.bar_layout().unwrap();
        let dock = self.dock.take().unwrap();
        let m = dock.metrics;
        let handle = dock
            .focus
            .unwrap_or_else(|| {
                w.use_keyed_state(self.id.clone(), cx, |_, cx| cx.focus_handle())
                    .read(cx)
                    .clone()
            })
            .tab_stop(true);
        let active = handle.is_focused(w);
        let (surface, ink) = GlassSurface::at_strength(dock.strength, m.radius)
            .opaque(dock.opaque)
            .with_adaptive_foreground(w);
        let keys: Vec<K> = self.tabs.iter().map(|t| t.key.clone()).collect();
        let current = keys
            .iter()
            .position(|k| Some(k) == selected.as_ref())
            .unwrap_or_default();
        let lens = lens::BarLens::new(&self, &keys, current, Some(handle.clone()), w, cx);
        let landing = lens::Landing::Dock {
            radius: m.selection_radius,
            opaque: dock.opaque,
        };
        let [face, _, accent] = landing.tones(dark(w), 0.);
        let titles = self
            .tabs
            .iter()
            .map(|t| (t.key.clone(), t.title.clone()))
            .collect();
        let tabs_h = if keys.is_empty() {
            px(0.)
        } else {
            m.tab_height + layout.header_height
        };
        let mut body = div()
            .absolute()
            .top_0()
            .left_0()
            .right_0()
            .bottom(layout.content_inset)
            .overflow_hidden();
        let mut strip = div()
            .relative()
            .flex()
            .w_full()
            .h(tabs_h)
            .gap(m.section_gap)
            .items_center();
        let mut tabs = self.tabs.into_iter().enumerate().peekable();
        while let Some((start, _)) = tabs.peek() {
            let start = *start;
            let section = dock.sections.iter().find(|(r, _)| r.start == start);
            let end = section.map_or_else(
                || {
                    dock.sections
                        .iter()
                        .find(|(r, _)| r.start > start)
                        .map_or(keys.len(), |(r, _)| r.start)
                },
                |(r, _)| r.end,
            );
            let title =
                section.map_or_else(|| SharedString::from("Tabs"), |(_, name)| name.clone());
            let mut group = div()
                .id(("group", start))
                .relative()
                .flex()
                .flex_col()
                .flex_1()
                .min_w(px(0.))
                .h_full();
            if layout.header_height > px(0.) {
                group = group.child(
                    div()
                        .w_full()
                        .h(layout.header_height)
                        .text_size(px(11.))
                        .line_height(layout.header_height - px(2.))
                        .text_center()
                        .overflow_hidden()
                        .opacity(0.8)
                        .child(title.clone()),
                );
            }
            #[cfg(gpui_accesskit)]
            let group = group.role(gpui::Role::TabList).aria_label(title.clone());
            #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
            let (group, group_id) = {
                use crate::windows_access::*;
                let group_id = w.with_id(self.id.clone(), |w| node_id(("section", start), w, cx));
                let mut node = Node::new(Role::TabList);
                node.set_label(title.to_string());
                (
                    group.child(control(Some(group_id), None, node, None, |_, _, _| {})),
                    group_id,
                )
            };
            #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
            let peers = access::Tabs::section(title, handle.clone(), active);
            let mut row = div()
                .relative()
                .flex()
                .w_full()
                .h(m.tab_height)
                .gap(m.tab_gap)
                .rounded(m.section_radius)
                .bg(rgba(0x76839820));
            while let Some((index, tab)) = tabs.next_if(|(i, _)| *i < end) {
                let chosen = index == current;
                if chosen {
                    body = body.child((tab.build)());
                }
                let press = self.select.clone();
                let key = tab.key.clone();
                let stop = handle.clone();
                let item = div()
                    .id(tab.key.clone())
                    .relative()
                    .flex_1()
                    .min_w(px(0.))
                    .h_full()
                    .text_center()
                    .text_size(px(13.))
                    .line_height(m.tab_height - px(4.))
                    .rounded(m.selection_radius)
                    .border(landing.border())
                    .border_color(if active && chosen && !lens.held {
                        rgb(0xb9e7ff)
                    } else {
                        rgba(0)
                    })
                    .when(chosen, |d| d.track_focus(&handle))
                    .when(chosen && !lens.moving, |d| d.bg(face).text_color(accent))
                    .when(!chosen && !lens.moving, |d| {
                        d.hover(|h| h.bg(rgba(0x7482942b)))
                    })
                    .on_click(move |event, w, cx| {
                        if lens_owns_click(event, w.is_touch_tap()) {
                            return;
                        }
                        focus(&stop, w, cx);
                        if !chosen {
                            press(key.clone(), w, cx);
                        }
                    });
                #[cfg(gpui_accesskit)]
                let item = item
                    .role(gpui::Role::Tab)
                    .aria_label(tab.title.clone())
                    .aria_selected(chosen);
                #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
                let item = {
                    use crate::windows_access::*;
                    let mut node = Node::new(Role::Tab);
                    node.set_label(tab.title.to_string());
                    node.set_selected(chosen);
                    node.add_action(Action::Click);
                    node.add_action(Action::Focus);
                    let press = self.select.clone();
                    let stop = handle.clone();
                    let key = tab.key;
                    let tab_id = w.with_id(self.id.clone(), |w| {
                        w.with_id("tabs", |w| node_id(key.clone(), w, cx))
                    });
                    item.child(control(
                        Some(tab_id),
                        Some(group_id),
                        node,
                        chosen.then(|| handle.clone()),
                        move |req, w, cx| {
                            if matches!(req.action, Action::Click | Action::Focus) {
                                crate::focus::focus(&stop, w, cx);
                                if !chosen {
                                    press(key.clone(), w, cx);
                                }
                            }
                        },
                    ))
                };
                #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
                let item = item.child(peers.measure(tab.title.clone(), landing.border()));
                row = row.child(
                    item.child(lens.target(landing)).child(
                        div()
                            .w_full()
                            .truncate()
                            .when(lens.moving, |d| d.opacity(0.))
                            .child(tab.title),
                    ),
                );
            }
            let group = group.child(row);
            #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
            let group = group.child(peers.publish(
                keys[start..end].to_vec(),
                (start..end).contains(&current).then(|| current - start),
                self.select.clone(),
                Some(&lens),
            ));
            strip = strip.child(group);
        }
        let plate = lens.backdrop(move |bounds, w, cx| {
            surface.paint_with_calibration(bounds, w, crate::GlassCalibration::for_window(w, cx));
        });
        let cancel_grip = lens.cancel_grip();
        strip = strip.child(lens.overlay(titles, self.select.clone(), landing));
        let select = self.select;
        let mut panel = div()
            .relative()
            .flex()
            .flex_col()
            .flex_none()
            .w_full()
            .h(layout.height)
            .p(m.padding)
            .rounded(m.radius)
            .text_color(ink)
            .child(plate);
        if let Some(build) = dock.accessory {
            if layout.accessory == Some(GlassTabAccessoryPlacement::Expanded) {
                panel = panel.child(
                    div()
                        .w_full()
                        .h(m.accessory_height)
                        .child(build(GlassTabAccessoryPlacement::Expanded)),
                );
            } else {
                strip = strip.child(
                    div()
                        .flex_1()
                        .min_w(px(0.))
                        .h_full()
                        .overflow_hidden()
                        .child(build(GlassTabAccessoryPlacement::Inline)),
                );
            }
        }
        strip = strip.on_key_down(move |event: &KeyDownEvent, w, cx| {
            if !handle.is_focused(w) || event.keystroke.modifiers != Default::default() {
                return;
            }
            let key = event.keystroke.key.as_str();
            let next = advance(current, keys.len(), key);
            if next.is_none() && key != "escape" {
                return;
            }
            // Home on the first tab still supersedes any pointer preview.
            // Leave Escape to the host when no gesture owns it.
            if !cancel_grip(cx) && next.is_none() {
                return;
            }
            w.prevent_default();
            cx.stop_propagation();
            if let Some(next) = next.filter(|&i| i != current) {
                select(keys[next].clone(), w, cx);
            }
        });
        // Only the page is clipped. The floating selection may extend
        // outside the dock's padding at the first and last destinations.
        div().id(self.id).relative().size_full().child(body).child(
            div()
                .absolute()
                .bottom_0()
                .left_0()
                .right_0()
                .child(panel.child(strip)),
        )
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn saved_order_survives_hidden_sections_and_stale_keys() {
        let build = |show| {
            GlassTabView::new("tabs", 9usize, |_, _, _| unreachable!())
                .section(
                    GlassTabSection::new("Files")
                        .tab(GlassTab::new(1, "One", div))
                        .tab(GlassTab::new(2, "Hidden", div).visible(false))
                        .tab(GlassTab::new(3, "Three", div))
                        .tab(GlassTab::new(4, "Four", div))
                        .order(&[2, 42, 4, 4]),
                )
                .section(GlassTabSection::new("Empty").tab(GlassTab::new(1, "Duplicate", div)))
                .section(
                    GlassTabSection::new("Tools")
                        .visible(show)
                        .tab(GlassTab::new(9, "Nine", div)),
                )
        };
        let hidden = build(false);
        assert_eq!(
            hidden.tabs.iter().map(|t| t.key).collect::<Vec<_>>(),
            [4, 1, 3]
        );
        assert_eq!(hidden.visible_selection(), Some(&4));
        assert_eq!(hidden.dock.unwrap().sections.len(), 1);
        let restored = build(true);
        assert_eq!(restored.visible_selection(), Some(&9));
        assert_eq!(restored.dock.unwrap().sections[1].0, 3..4);
    }

    #[test]
    fn roving_focus_wraps_and_ignores_empty_or_unrelated_input() {
        assert_eq!(advance(0, 0, "left"), None);
        assert_eq!(advance(0, 4, "left"), Some(3));
        assert_eq!(advance(3, 4, "right"), Some(0));
        assert_eq!(advance(2, 4, "tab"), None);
        assert_eq!(advance(1, 4, "end"), Some(3));
        assert_eq!(advance(1, 4, "home"), Some(0));
    }
}

//! The title remains the accessible name in every presentation.
use crate::GlassTextStyle;
use gpui::{App, ElementId, SharedString, Window, WindowAppearance, div, prelude::*, px, rgba};

#[derive(Clone, Copy, Debug, Default, Eq, PartialEq)]
pub enum GlassLabelStyle {
    #[default]
    TitleAndIcon,
    TitleOnly,
    IconOnly,
}

/// A noninteractive label with a host-supplied decorative icon.
/// Give it a stable ID and a descriptive title even in icon-only layouts.
#[derive(IntoElement)]
pub struct GlassLabel {
    id: ElementId,
    title: SharedString,
    icon: gpui::AnyElement,
    style: GlassLabelStyle,
    text_style: Option<GlassTextStyle>,
}

impl GlassLabel {
    pub fn new(
        id: impl Into<ElementId>,
        title: impl Into<SharedString>,
        icon: impl IntoElement,
    ) -> Self {
        Self {
            id: id.into(),
            title: title.into(),
            icon: icon.into_any_element(),
            style: GlassLabelStyle::default(),
            text_style: None,
        }
    }

    pub fn style(mut self, style: GlassLabelStyle) -> Self {
        self.style = style;
        self
    }

    /// Choose a desktop text role. By default labels use body metrics and
    /// inherit the enclosing font weight.
    pub fn text_style(mut self, style: GlassTextStyle) -> Self {
        self.text_style = Some(style);
        self
    }
}

impl RenderOnce for GlassLabel {
    fn render(self, window: &mut Window, _: &mut App) -> impl IntoElement {
        let dark = matches!(
            window.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        let label = match self.text_style {
            Some(style) => style.apply(div()),
            None => GlassTextStyle::BODY.metrics(div()),
        };
        let label = label
            .id(self.id)
            .relative()
            .flex()
            .flex_none()
            .items_center()
            .gap(px(8.))
            .text_color(rgba(if dark { 0xffffffd9 } else { 0x000000d9 }))
            .when(self.style != GlassLabelStyle::TitleOnly, |el| {
                el.child(self.icon)
            })
            .when(self.style != GlassLabelStyle::IconOnly, |el| {
                el.child(self.title.clone())
            });
        accessible_text(label, self.title)
    }
}

/// A static text run inheriting its container's typography, with the same
/// accessible value on macOS and the AccessKit port.
#[derive(IntoElement)]
pub struct GlassText {
    id: ElementId,
    value: SharedString,
    announce: bool,
    text_style: Option<GlassTextStyle>,
}

impl GlassText {
    pub fn new(id: impl Into<ElementId>, value: impl Into<SharedString>) -> Self {
        Self {
            id: id.into(),
            value: value.into(),
            announce: false,
            text_style: None,
        }
    }

    /// Set a desktop text role. Omit this to inherit the container's style.
    pub fn text_style(mut self, style: GlassTextStyle) -> Self {
        self.text_style = Some(style);
        self
    }

    /// Request polite announcements of changed status text without focusing it.
    /// Keep the ID stable and opt in on committed updates only.
    pub fn announce_changes(mut self, announce: bool) -> Self {
        self.announce = announce;
        self
    }
}

impl RenderOnce for GlassText {
    fn render(self, _: &mut Window, _: &mut App) -> impl IntoElement {
        let text = div()
            .id(self.id)
            .relative()
            .when_some(self.text_style, |el, style| style.apply(el))
            .child(self.value.clone());
        text_peer(text, self.value, self.announce)
    }
}

pub(crate) fn accessible_text(
    label: gpui::Stateful<gpui::Div>,
    title: SharedString,
) -> gpui::Stateful<gpui::Div> {
    text_peer(label, title, false)
}

fn text_peer(
    label: gpui::Stateful<gpui::Div>,
    title: SharedString,
    announce: bool,
) -> gpui::Stateful<gpui::Div> {
    #[cfg(gpui_accesskit)]
    let label = if announce {
        label
            .role(gpui::Role::Group)
            .a11y_synthetic_children(move |tree| {
                use gpui::accesskit::{Live, Node, Role};
                let mut status = Node::new(Role::Status);
                status.set_live(Live::Polite);
                status.set_label(title.to_string());
                tree.push_child(tree.synthetic_node_id("status"), status);
            })
    } else {
        label.role(gpui::Role::Label).aria_value(title)
    };
    #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
    let label = label.child(
        gpui::canvas(
            |_, _, _| (),
            move |bounds, _, w, cx| {
                let peer = w.use_keyed_state("label-ax", cx, |w, _| access::Peer::new(w));
                if let Some(peer) = peer.read(cx) {
                    peer.update(&title, bounds.intersect(&w.content_mask().bounds), announce);
                }
            },
        )
        .absolute()
        .inset_0()
        .size_full(),
    );
    #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
    let label = {
        use crate::windows_access::*;
        let mut node = Node::new(if announce { Role::Status } else { Role::Label });
        if announce {
            node.set_live(gpui::windows_accesskit::Live::Polite);
            node.set_label(title.to_string());
        } else {
            node.set_value(title.to_string());
        }
        label.child(control(None, None, node, None, |_, _, _| {}))
    };
    #[cfg(all(
        not(any(target_os = "macos", target_os = "windows")),
        not(gpui_accesskit)
    ))]
    let _ = (title, announce);
    label
}

#[cfg(all(target_os = "macos", not(gpui_accesskit)))]
mod access {
    use gpui::{Bounds, Pixels, Window};
    use raw_window_handle::{HasWindowHandle, RawWindowHandle};
    use std::{ffi::c_void, ptr::NonNull};

    unsafe extern "C" {
        fn glass_label_new(host: *mut c_void) -> *mut c_void;
        fn glass_label_update(
            peer: *mut c_void,
            title: *const u8,
            length: usize,
            rect: *const f64,
            announce: bool,
        );
        fn glass_label_drop(peer: *mut c_void);
    }

    pub(super) struct Peer(NonNull<c_void>);

    impl Peer {
        pub fn new(window: &Window) -> Option<Self> {
            let RawWindowHandle::AppKit(host) =
                HasWindowHandle::window_handle(window).ok()?.as_raw()
            else {
                return None;
            };
            NonNull::new(unsafe { glass_label_new(host.ns_view.as_ptr()) }).map(Self)
        }
        pub fn update(&self, title: &str, bounds: Bounds<Pixels>, announce: bool) {
            let rect = [
                bounds.origin.x,
                bounds.origin.y,
                bounds.size.width,
                bounds.size.height,
            ]
            .map(|v| f64::from(f32::from(v)));
            unsafe {
                glass_label_update(
                    self.0.as_ptr(),
                    title.as_ptr(),
                    title.len(),
                    rect.as_ptr(),
                    announce,
                )
            }
        }
    }
    impl Drop for Peer {
        fn drop(&mut self) {
            unsafe { glass_label_drop(self.0.as_ptr()) }
        }
    }
}

// A flex child can be measured before its final width is known. Fit the
// painted line to the resolved slot, leaving the accessible name untouched.
pub(crate) fn fit_line(
    window: &Window,
    label: &SharedString,
    width: gpui::Pixels,
    size: gpui::Pixels,
    weight: Option<gpui::FontWeight>,
) -> SharedString {
    let mut style = window.text_style();
    if let Some(weight) = weight {
        style.font_weight = weight;
    }
    ellipsize(label, |text| {
        window
            .text_system()
            .shape_line(text.clone(), size, &[style.to_run(text.len())], None)
            .width
            <= width
    })
}

pub(crate) fn first_line(label: &SharedString) -> SharedString {
    let line = label.lines().next().unwrap_or_default();
    if line.len() == label.len() {
        label.clone()
    } else {
        line.to_owned().into()
    }
}

fn ellipsize(label: &SharedString, fits: impl Fn(&SharedString) -> bool) -> SharedString {
    use unicode_segmentation::UnicodeSegmentation;
    let text = first_line(label);
    if fits(&text) {
        return text;
    }
    let line: &str = &text;
    // Shape the suffix together with each candidate so kerning and fallback
    // fonts count. Never cut a combining sequence or joined emoji in half.
    let ends: Vec<_> = line.grapheme_indices(true).map(|(i, _)| i).collect();
    let candidate = |end| SharedString::from(format!("{}…", line[..end].trim_end()));
    let count = ends.partition_point(|&end| fits(&candidate(end)));
    match count {
        0 => "".into(),
        _ => candidate(ends[count - 1]),
    }
}

#[cfg(test)]
mod truncation_tests {
    use super::*;

    #[test]
    fn measuring_and_fitting_use_the_same_first_line_without_copying_plain_labels() {
        let plain = SharedString::from("An ordinary command".repeat(8));
        assert_eq!(first_line(&plain).as_ptr(), plain.as_ptr());
        for (input, expected) in [
            ("", ""),
            ("\nsecond", ""),
            ("Open\r\nDetails", "Open"),
            ("👩‍💻\n", "👩‍💻"),
        ] {
            let label = SharedString::from(input);
            assert_eq!(first_line(&label).as_ref(), expected);
            assert_eq!(ellipsize(&label, |_| true).as_ref(), expected);
            assert_eq!(label.as_ref(), input);
        }
    }

    #[test]
    fn shortened_labels_keep_composed_characters_and_the_suffix_together() {
        let label = SharedString::from("e\u{301}👩‍💻 places");
        let fit = |n| ellipsize(&label, |s| s.chars().count() <= n);
        assert_eq!(fit(0).as_ref(), "");
        assert_eq!(fit(2).as_ref(), "…");
        assert_eq!(fit(5).as_ref(), "e\u{301}…");
        assert_eq!(fit(6).as_ref(), "e\u{301}👩‍💻…");
        assert_eq!(fit(label.chars().count()), label);
    }
}

//! [Apple's macOS text styles](https://developer.apple.com/design/human-interface-guidelines/typography#macOS-built-in-text-styles).
use gpui::{FontWeight, Pixels, Styled, px};

/// Desktop text metrics in GPUI logical pixels, with the host's font family,
/// color and language. One logical pixel is one point on macOS.
///
/// Use a style on a [`GlassText`](crate::GlassText) or [`GlassLabel`](crate::GlassLabel)
/// or apply it to a GPUI container for its descendants to inherit.
///
/// ```
/// use glassloom::{GlassText, GlassTextStyle};
/// let title = GlassText::new("title", "Whitewater")
///     .text_style(GlassTextStyle::TITLE_2.emphasized().scaled(1.25));
/// ```
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct GlassTextStyle {
    pub font_size: Pixels,
    pub line_height: Pixels,
    pub weight: FontWeight,
    emphasized_weight: FontWeight,
}

impl GlassTextStyle {
    pub const LARGE_TITLE: Self = Self::new(26., 32., FontWeight::NORMAL, FontWeight::BOLD);
    pub const TITLE_1: Self = Self::new(22., 26., FontWeight::NORMAL, FontWeight::BOLD);
    pub const TITLE_2: Self = Self::new(17., 22., FontWeight::NORMAL, FontWeight::BOLD);
    pub const TITLE_3: Self = Self::new(15., 20., FontWeight::NORMAL, FontWeight::SEMIBOLD);
    pub const HEADLINE: Self = Self::new(13., 16., FontWeight::BOLD, FontWeight::EXTRA_BOLD);
    pub const BODY: Self = Self::new(13., 16., FontWeight::NORMAL, FontWeight::SEMIBOLD);
    pub const CALLOUT: Self = Self::new(12., 15., FontWeight::NORMAL, FontWeight::SEMIBOLD);
    pub const SUBHEADLINE: Self = Self::new(11., 14., FontWeight::NORMAL, FontWeight::SEMIBOLD);
    pub const FOOTNOTE: Self = Self::new(10., 13., FontWeight::NORMAL, FontWeight::SEMIBOLD);
    pub const CAPTION_1: Self = Self::new(10., 13., FontWeight::NORMAL, FontWeight::MEDIUM);
    pub const CAPTION_2: Self = Self::new(10., 13., FontWeight::MEDIUM, FontWeight::SEMIBOLD);

    const fn new(
        size: f32,
        height: f32,
        weight: FontWeight,
        emphasized_weight: FontWeight,
    ) -> Self {
        Self {
            font_size: px(size),
            line_height: px(height),
            weight,
            emphasized_weight,
        }
    }

    /// Use this role's emphasized weight without moving its baseline.
    #[must_use]
    pub const fn emphasized(mut self) -> Self {
        self.weight = self.emphasized_weight;
        self
    }

    /// Apply an app's text preference to both size and line height. Allow the
    /// container to grow or wrap. Display scaling is already handled by GPUI.
    /// Shrinking stops at 10 pt. Invalid multipliers leave the style unchanged.
    #[must_use]
    pub fn scaled(self, factor: f32) -> Self {
        if !factor.is_finite() || factor <= 0. {
            return self;
        }
        let factor = factor.max(10. / f32::from(self.font_size));
        let line_height = self.line_height * factor;
        if !f32::from(line_height).is_finite() {
            return self;
        }
        Self {
            font_size: self.font_size * factor,
            line_height,
            ..self
        }
    }

    /// Choose an installed family once for an application using system text.
    /// Apply it to the root container with `font_family`. Leave custom fonts
    /// alone. On macOS and Windows, let the platform resolve the system font.
    ///
    /// On Linux, asking for an unavailable system family can drop a requested
    /// weight. Resolve that name before requesting variants. When the fallback
    /// is DejaVu Sans, prefer an installed Nimbus Sans for closer SwiftUI text
    /// advances. Recompute after installing new fonts, never on every frame.
    pub fn system_family(_cx: &gpui::App) -> Option<gpui::SharedString> {
        #[cfg(gpui_accesskit)]
        return Self::linux_family(_cx, false);
        #[cfg(not(gpui_accesskit))]
        None
    }

    // At 1×, some system faces leave even the cores of emphasized 10 pt
    // digits partially transparent. Nimbus Sans has a static bold face that
    // preserves the requested ink and fits the same trailing alignment.
    #[cfg(gpui_accesskit)]
    pub(crate) fn linux_family(cx: &gpui::App, small_digits: bool) -> Option<gpui::SharedString> {
        let fonts = cx.text_system();
        let id = fonts.resolve_font(&Default::default());
        let family = fonts.get_font_for_id(id)?.family;
        if (small_digits || family.as_ref() == "DejaVu Sans")
            && fonts
                .all_font_names()
                .iter()
                .any(|name| name == "Nimbus Sans")
        {
            return Some("Nimbus Sans".into());
        }
        Some(family)
    }

    /// Set size, line height and weight together, preserving the font family.
    pub fn apply<E: Styled>(self, element: E) -> E {
        self.metrics(element).font_weight(self.weight)
    }

    // Controls measured with the enclosing font must also paint at that weight.
    pub(crate) fn metrics<E: Styled>(self, element: E) -> E {
        element
            .text_size(self.font_size)
            .line_height(self.line_height)
    }
}

#[cfg(test)]
mod tests {
    use super::{GlassTextStyle as Style, *};

    // GPUI 0.3 stores the refinement directly. The 0.2 desktop adapter
    // only creates it once a text property is set.
    fn applied_style(view: &mut impl Styled) -> &gpui::TextStyleRefinement {
        #[cfg(gpui_accesskit)]
        return view.text_style();
        #[cfg(not(gpui_accesskit))]
        view.text_style().as_ref().expect("text style applied")
    }

    #[test]
    fn desktop_size_and_line_advance_match_the_swiftui_reference() {
        for (style, size, advance, normal, emphasized) in [
            (Style::LARGE_TITLE, 26., 32., 400., 700.),
            (Style::TITLE_1, 22., 26., 400., 700.),
            (Style::TITLE_2, 17., 22., 400., 700.),
            (Style::TITLE_3, 15., 20., 400., 600.),
            (Style::HEADLINE, 13., 16., 700., 800.),
            (Style::BODY, 13., 16., 400., 600.),
            (Style::CALLOUT, 12., 15., 400., 600.),
            (Style::SUBHEADLINE, 11., 14., 400., 600.),
            (Style::FOOTNOTE, 10., 13., 400., 600.),
            (Style::CAPTION_1, 10., 13., 400., 500.),
            (Style::CAPTION_2, 10., 13., 500., 600.),
        ] {
            assert_eq!(style.weight, FontWeight(normal));
            let mut view = style.emphasized().scaled(2.).apply(gpui::div());
            let text = applied_style(&mut view);
            assert_eq!(text.font_weight, Some(FontWeight(emphasized)));
            assert_eq!(text.font_size, Some(px(size * 2.).into()));
            assert_eq!(text.line_height, Some(px(advance * 2.).into()));
            assert_eq!(style.emphasized(), style.emphasized().emphasized());
            assert_eq!(style.scaled(0.25).font_size, px(10.));
        }
    }

    #[test]
    fn scaling_preserves_leading_and_inherited_control_weight() {
        let body = Style::BODY;
        for invalid in [0., -1., f32::NAN, f32::INFINITY, f32::MAX] {
            assert_eq!(body.scaled(invalid), body);
        }
        let mut view = body
            .scaled(1.25)
            .metrics(gpui::div().font_weight(FontWeight::BOLD));
        let text = applied_style(&mut view);
        assert_eq!(text.font_weight, Some(FontWeight::BOLD));
        assert_eq!(text.font_size, Some(px(16.25).into()));
        assert_eq!(text.line_height, Some(px(20.).into()));
        assert_eq!(Style::FOOTNOTE.scaled(0.5), Style::FOOTNOTE);
    }
}

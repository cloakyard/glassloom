/// The reading direction of a control's layout. This determines which edge
/// is leading. Text, translations and custom images remain application content.
#[derive(Clone, Copy, Debug, Default, Eq, PartialEq)]
pub enum GlassLayoutDirection {
    #[default]
    LeftToRight,
    RightToLeft,
}

impl GlassLayoutDirection {
    pub fn is_rtl(self) -> bool {
        self == Self::RightToLeft
    }

    /// Convert logical leading and trailing values to physical left and right.
    pub(crate) fn edges<T>(self, leading: T, trailing: T) -> (T, T) {
        match self {
            Self::LeftToRight => (leading, trailing),
            Self::RightToLeft => (trailing, leading),
        }
    }
}

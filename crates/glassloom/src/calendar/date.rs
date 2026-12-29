//! Civil days have no time zone. In particular, crossing a DST boundary
//! must not add an hour to a selection or skip an item in a month grid.
use std::{collections::BTreeSet, fmt, ops::RangeInclusive, sync::Arc};

/// A validated proleptic Gregorian date, in years 1 through 9999.
#[derive(Debug, Copy, Clone, Eq, PartialEq, Ord, PartialOrd, Hash)]
pub struct GlassDate {
    year: u16,
    month: u8,
    day: u8,
}

impl GlassDate {
    pub const MIN: Self = Self {
        year: 1,
        month: 1,
        day: 1,
    };
    pub const MAX: Self = Self {
        year: 9999,
        month: 12,
        day: 31,
    };

    pub const fn new(year: u16, month: u8, day: u8) -> Option<Self> {
        let value = Self { year, month, day };
        if year == 0 || year > 9999 || day == 0 || day > value.days_in_month() {
            None
        } else {
            Some(value)
        }
    }
    pub const fn year(self) -> u16 {
        self.year
    }
    pub const fn month(self) -> u8 {
        self.month
    }
    pub const fn day(self) -> u8 {
        self.day
    }

    pub const fn days_in_month(self) -> u8 {
        match self.month {
            1 | 3 | 5 | 7 | 8 | 10 | 12 => 31,
            4 | 6 | 9 | 11 => 30,
            2 if self.year % 4 == 0 && (self.year % 100 != 0 || self.year % 400 == 0) => 29,
            2 => 28,
            _ => 0,
        }
    }

    pub(super) fn at(self, day: u8) -> Self {
        Self { day, ..self }
    }

    /// Shift calendar months, clamping to the last day of a shorter month.
    pub fn checked_add_months(self, months: i32) -> Option<Self> {
        let month = ((self.year as i32 - 1) * 12 + self.month as i32 - 1).checked_add(months)?;
        if !(0..9999 * 12).contains(&month) {
            return None;
        }
        let first = Self {
            year: (month / 12 + 1) as u16,
            month: (month % 12 + 1) as u8,
            day: 1,
        };
        Some(first.at(self.day.min(first.days_in_month())))
    }

    // Count days from March 1 of year zero, moving February to the end
    // of each year so the leap day never splits a month calculation.
    fn ordinal(self) -> i32 {
        let yr = self.year as i32 - i32::from(self.month <= 2);
        let mo = (self.month as i32 + 9) % 12;
        365 * yr + yr / 4 - yr / 100 + yr / 400 + (153 * mo + 2) / 5 + self.day as i32 - 1
    }

    // A visual cell can show the same day number in another month after a redraw.
    // Keep button presses bound to the exact date, independent of grid position.
    pub(super) fn cell_id(self) -> usize {
        self.ordinal() as usize
    }

    pub fn checked_add_days(self, days: i32) -> Option<Self> {
        let n = self.ordinal().checked_add(days)?;
        if !(Self::MIN.ordinal()..=Self::MAX.ordinal()).contains(&n) {
            return None;
        }
        let cycle = n / 146097;
        let d = n % 146097;
        let y = (d - d / 1460 + d / 36524 - d / 146096) / 365;
        let rest = d - (365 * y + y / 4 - y / 100);
        let m = (5 * rest + 2) / 153;
        let year = cycle * 400 + y + i32::from(m >= 10);
        Self::new(
            year as u16,
            ((m + 2) % 12 + 1) as u8,
            (rest - (153 * m + 2) / 5 + 1) as u8,
        )
    }

    /// Sunday is 0 and Saturday is 6.
    pub fn weekday(self) -> u8 {
        ((self.ordinal() + 3) % 7) as u8
    }
}

impl fmt::Display for GlassDate {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{:04}-{:02}-{:02}", self.year, self.month, self.day)
    }
}

/// An inclusive interval with optional unavailable days. A reversed
/// interval is empty. Changing availability never edits the host's value.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct GlassDateRange {
    range: RangeInclusive<GlassDate>,
    // Calendar cells and swipe handlers share a snapshot. Keep the common
    // unrestricted range allocation-free, even when a page is rebuilt.
    excluded: Option<Arc<BTreeSet<GlassDate>>>,
}

impl Default for GlassDateRange {
    fn default() -> Self {
        Self::new(GlassDate::MIN..=GlassDate::MAX)
    }
}

impl GlassDateRange {
    pub fn new(range: RangeInclusive<GlassDate>) -> Self {
        Self {
            range,
            excluded: None,
        }
    }

    pub fn excluding(mut self, dates: impl IntoIterator<Item = GlassDate>) -> Self {
        let mut dates = dates.into_iter().peekable();
        if dates.peek().is_some() {
            Arc::make_mut(self.excluded.get_or_insert_with(Arc::default)).extend(dates);
        }
        self
    }

    pub fn contains(&self, date: GlassDate) -> bool {
        self.range.contains(&date)
            && self
                .excluded
                .as_ref()
                .is_none_or(|set| !set.contains(&date))
    }

    pub(super) fn next(&self, mut date: GlassDate, step: i32) -> Option<GlassDate> {
        while self.range.contains(&date) {
            if self.contains(date) {
                return Some(date);
            }
            date = date.checked_add_days(step)?;
        }
        None
    }

    pub(super) fn initial(&self, date: GlassDate) -> Option<GlassDate> {
        if self.range.is_empty() {
            return None;
        }
        let date = date.clamp(*self.range.start(), *self.range.end());
        self.next(date, 1).or_else(|| self.next(date, -1))
    }

    pub(super) fn month_edge(&self, date: GlassDate, last: bool) -> Option<GlassDate> {
        let start = date.at(1).max(*self.range.start());
        let end = date.at(date.days_in_month()).min(*self.range.end());
        if start > end {
            return None;
        }
        (if last {
            self.next(end, -1)
        } else {
            self.next(start, 1)
        })
        .filter(|d| (start..=end).contains(d))
    }

    /// Prefer the requested day. A disabled target falls forward inside
    /// the same month, then back. Skip fully unavailable months.
    pub(super) fn page(&self, date: GlassDate, preferred: u8, delta: i32) -> Option<GlassDate> {
        let mut month = date.at(1).checked_add_months(delta)?;
        while month <= *self.range.end() && month.at(month.days_in_month()) >= *self.range.start() {
            let first = month.max(*self.range.start());
            let last = month.at(month.days_in_month()).min(*self.range.end());
            let day = month
                .at(preferred.min(month.days_in_month()))
                .clamp(first, last);
            if let Some(d) = (day.day()..=last.day())
                .chain((first.day()..day.day()).rev())
                .map(|n| month.at(n))
                .find(|d| self.contains(*d))
            {
                return Some(d);
            }
            month = month.checked_add_months(delta.signum())?;
        }
        None
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn same_weekday_and_number_in_a_replacement_month_is_a_different_button() {
        let jan = GlassDate::new(2024, 1, 17).unwrap();
        let apr = GlassDate::new(2024, 4, 17).unwrap();
        assert_eq!(jan.checked_add_days(91), Some(apr));
        assert_ne!(jan.cell_id(), apr.cell_id());
        assert_ne!(jan.cell_id(), jan.checked_add_months(12).unwrap().cell_id());
        assert_eq!(jan.cell_id(), jan.at(17).cell_id());
    }

    #[test]
    fn gesture_snapshots_share_exclusions_but_edits_are_isolated() {
        let leap = GlassDate::new(2024, 2, 29).unwrap();
        let next = leap.checked_add_days(1).unwrap();
        let empty = GlassDateRange::default().excluding([]);
        assert_eq!(empty, GlassDateRange::default());
        let range = empty.excluding([leap, leap]);
        let swipe = range.clone();
        assert!(Arc::ptr_eq(
            range.excluded.as_ref().unwrap(),
            swipe.excluded.as_ref().unwrap(),
        ));
        let edited = range.excluding([next]);
        assert!(!swipe.contains(leap) && swipe.contains(next));
        assert!(!edited.contains(leap) && !edited.contains(next));
        assert_eq!(edited, GlassDateRange::default().excluding([next, leap]));
    }

    #[test]
    fn paging_keeps_the_intended_day_and_passes_over_fully_blocked_months() {
        let date = |m, d| GlassDate::new(2024, m, d).unwrap();
        let days = GlassDateRange::new(date(1, 21)..=date(5, 16))
            .excluding((1..=30).map(|d| date(4, d)))
            .excluding([date(1, 21), date(5, 16)]);
        let leap = days.page(date(1, 31), 31, 1).unwrap();
        assert_eq!(leap, date(2, 29));
        let long = days.page(leap, 31, 1).unwrap();
        assert_eq!(long, date(3, 31));
        let short = days.page(long, 31, 1).unwrap();
        assert_eq!(short, date(5, 15));
        assert_eq!(days.page(short, 31, -1), Some(long));
        assert_eq!(days.month_edge(date(1, 31), false), Some(date(1, 22)));
        assert_eq!(days.page(short, 31, 1), None);
        assert_eq!(days.next(date(5, 16), 1), None);
        assert_eq!(days.initial(date(12, 31)), Some(short));
        let empty = GlassDateRange::new(leap..=leap).excluding([leap]);
        assert_eq!(empty.initial(leap), None);
        assert_eq!(GlassDateRange::new(long..=leap).initial(leap), None);
    }
}

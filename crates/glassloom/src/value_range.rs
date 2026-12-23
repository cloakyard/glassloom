//! The numeric domain shared by editable controls and capacity indicators.
use gpui::{App, Window};
use std::{ops::RangeInclusive, rc::Rc};

/// A finite, increasing interval with optional steps measured from the lower bound.
///
/// Pass the same range to a [slider](crate::GlassSlider), a [stepper](crate::GlassStepper)
/// and a [gauge](crate::GlassGauge). They share value rounding but keep their own
/// focus and interaction state. The host still owns the current value.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct GlassValueRange {
    pub(crate) min: f64,
    pub(crate) max: f64,
    step: Option<f64>,
    decimal_factor: f64,
}

impl From<RangeInclusive<f64>> for GlassValueRange {
    fn from(range: RangeInclusive<f64>) -> Self {
        Self::new(range)
    }
}

impl GlassValueRange {
    /// Start with continuous values. Panics on a nonpositive or nonfinite span.
    #[track_caller]
    pub fn new(range: RangeInclusive<f64>) -> Self {
        let (min, max) = range.into_inner();
        assert!(
            max > min && (max - min).is_finite(),
            "expected a finite increasing range"
        );
        Self {
            min,
            max,
            step: None,
            decimal_factor: 1.,
        }
    }

    /// Both endpoints stay reachable, including a shorter final interval.
    /// Panics for a nonpositive or nonfinite step or an unrepresentable step count.
    #[track_caller]
    pub fn step(mut self, step: f64) -> Self {
        assert!(
            step.is_finite() && step > 0. && (self.span() / step).is_finite(),
            "step must be finite and positive with a finite step count"
        );
        let step = step.min(self.span());
        self.step = Some(step);
        self.decimal_factor = self.grid_factor(step);
        self
    }

    // Use integral units for decimal grids, e.g. six tenths rather than
    // 6 * 0.1. Only use a scale if both inputs round-trip exactly and the
    // intermediate integers (including the total displacement) fit in f64.
    // Arbitrary fractional steps and very large ranges keep their precision.
    fn grid_factor(self, step: f64) -> f64 {
        let bound = self.min.abs().max(self.max.abs()).max(self.span());
        let mut factor = 1.;
        while factor <= 1e15 && bound * factor < (1u64 << 53) as f64 {
            let exact = |v: f64| (v * factor).round() / factor == v;
            if exact(self.min) && exact(step) {
                return factor;
            }
            factor *= 10.;
        }
        1.
    }

    /// The original inclusive endpoints, independent of the step size.
    pub fn bounds(self) -> RangeInclusive<f64> {
        self.min..=self.max
    }

    /// The effective step, capped to the span. Continuous ranges return `None`.
    pub fn step_size(self) -> Option<f64> {
        self.step
    }

    pub(crate) fn span(self) -> f64 {
        self.max - self.min
    }

    // Treat floating point noise at an exact multiple as a complete step.
    pub(crate) fn intervals(self, step: f64) -> f64 {
        let n = self.span() / step;
        if (n - n.round()).abs() <= 4. * f64::EPSILON * n {
            n.round()
        } else {
            n.ceil()
        }
    }

    // Use the declared endpoints even when a computed multiple falls one
    // representable value short. This keeps the last arrow press, drag and
    // accessibility write on exactly the same stop.
    fn stop(self, index: f64, step: f64, intervals: f64) -> f64 {
        if index <= 0. {
            self.min
        } else if index >= intervals {
            self.max
        } else if self.decimal_factor > 1. {
            let factor = self.decimal_factor;
            let units = (self.min * factor).round() + index * (step * factor).round();
            (units / factor).clamp(self.min, self.max)
        } else {
            (self.min + index * step).clamp(self.min, self.max)
        }
    }

    /// Clamp to the interval and snap to the closest stop. Ties go up.
    /// NaN maps to the lower endpoint.
    pub fn snap(self, value: f64) -> f64 {
        if value.is_nan() || value <= self.min {
            return self.min;
        }
        if value >= self.max {
            return self.max;
        }
        let Some(step) = self.step else { return value };
        let index = ((value - self.min) / step).floor();
        let intervals = self.intervals(step);
        let low = self.stop(index, step, intervals);
        let high = self.stop(index + 1., step, intervals);
        // Adjacent decimal stops can put a mathematical midpoint one ulp
        // below half. Bound the tolerance by the actual interval, including
        // a short last step. Construct both stops from their index to keep
        // a snapped value bit-identical across controls and repeated redraws.
        let magnitude = self.min.abs().max(low.abs()).max(high.abs());
        let tolerance = (4. * f64::EPSILON * magnitude).min((high - low) * 1e-9);
        if value - low + tolerance >= high - value {
            high
        } else {
            low
        }
    }

    /// Normalize the snapped value to 0 through 1, e.g. for a surface strength.
    pub fn fraction(self, value: f64) -> f32 {
        ((self.snap(value) - self.min) / self.span()) as f32
    }

    pub(crate) fn increment(self) -> f64 {
        self.step.unwrap_or(self.span() / 100.)
    }

    pub(crate) fn key(self, value: f64, key: &str) -> Option<f64> {
        let by = match key {
            "left" | "down" => -1.,
            "right" | "up" => 1.,
            "pageup" => 10.,
            "pagedown" => -10.,
            "home" => return Some(self.min),
            "end" => return Some(self.max),
            _ => return None,
        };
        if let Some(step) = self.step {
            // The control paints the snapped value, so a host value inside the
            // shorter final interval must step from that stop, not from the
            // uniform grid index it rounds to.
            let value = self.snap(value);
            let intervals = self.intervals(step);
            let index = if value >= self.max {
                intervals
            } else {
                ((value - self.min) / step).round()
            };
            Some(self.stop(index + by, step, intervals))
        } else {
            Some(self.snap(value + by * self.increment()))
        }
    }
}

#[derive(Clone, Copy)]
pub(crate) enum Input {
    Pointer(f64),
    Drag(f64),
    Set(f64),
    Key(&'static str),
}

impl Input {
    pub(crate) fn resolve(
        self,
        scale: GlassValueRange,
        old: f64,
        last_pointer: &mut Option<f64>,
    ) -> Option<f64> {
        let next = match self {
            // macOS repeats a stationary drag. The host may have rounded the
            // last continuous request before rendering it back to us.
            Self::Pointer(n) | Self::Drag(n) => {
                if last_pointer.replace(n) == Some(n) {
                    return None;
                }
                n
            }
            Self::Key(key) => scale.key(old, key)?,
            Self::Set(n) => scale.snap(n),
        };
        if next == old {
            return None;
        }
        if !matches!(self, Self::Pointer(_) | Self::Drag(_)) {
            *last_pointer = None;
        }
        Some(next)
    }
}

pub(crate) type Adjust = Rc<dyn Fn(Input, &mut Window, &mut App)>;

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn keys_from_the_short_last_interval_follow_the_painted_stop() {
        let scale = GlassValueRange::new(0.0..=100.0).step(30.);
        assert_eq!(scale.snap(95.), 100.);
        assert_eq!(scale.key(95., "left"), Some(90.));
        assert_eq!(scale.key(99., "left"), Some(90.));
    }
}

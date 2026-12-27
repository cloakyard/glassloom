//! A shared response for a changing glass outline. Positions belong to
//! the host so the lens can follow a pointer independently of its shape.
use crate::GlassSpring;
use std::time::Instant;

/// Dimensions in logical points, sampled at one instant. Keep using
/// the same frame for drawing, clipping and the rounded hit test.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct GlassMorphFrame {
    pub width: f64,
    pub height: f64,
    pub radius: f64,
    /// Request another display frame only while the outline is moving.
    pub active: bool,
}

/// Store one per lens. A first sample places it immediately. Subsequent
/// targets inherit the live position and velocity, including on reversal.
/// The three coordinates share one exponential and need no integration loop.
#[derive(Default, Clone)]
pub struct GlassMorph {
    last: Option<Instant>,
    start: Option<Instant>,
    target: [f64; 3],
    from: [f64; 3],
    launch: [f64; 3],
}

impl GlassMorph {
    /// Sample a new destination or continue the current one. Time is
    /// monotonic. A late event cannot rewind a displayed frame.
    /// Pass true to finish immediately and discard all inherited velocity.
    /// Invalid dimensions (nonpositive or nonfinite), or a nonfinite
    /// radius, leave the animation untouched and return None.
    pub fn sample(
        &mut self,
        width: f64,
        height: f64,
        radius: f64,
        now: Instant,
        reduce_motion: bool,
    ) -> Option<GlassMorphFrame> {
        if !width.is_finite()
            || width <= 0.
            || !height.is_finite()
            || height <= 0.
            || !radius.is_finite()
        {
            return None;
        }
        let target = [width, height, radius.clamp(0., width.min(height) * 0.5)];
        let now = self.last.map_or(now, |last| last.max(now));
        let first = self.last.replace(now).is_none();
        let (mut value, mut velocity) = (self.target, [0.; 3]);
        if let Some(start) = self.start {
            let t = (now - start).as_secs_f64();
            if reduce_motion || t >= 1. {
                self.start = None;
            } else {
                let omega = std::f64::consts::TAU / GlassSpring::SMOOTH_RESPONSE.as_secs_f64();
                let envelope = (-omega * t).exp();
                for i in 0..3 {
                    let delta = self.from[i] - self.target[i];
                    let coefficient = self.launch[i] + omega * delta;
                    value[i] = self.target[i] + (delta + coefficient * t) * envelope;
                    velocity[i] = (self.launch[i] - omega * coefficient * t) * envelope;
                }
                if at_rest(value, velocity, self.target) {
                    self.start = None;
                    value = self.target;
                    velocity = [0.; 3];
                }
            }
        }
        if target != self.target {
            self.target = target;
            self.start =
                (!first && !reduce_motion && !at_rest(value, velocity, target)).then_some(now);
            self.from = value;
            self.launch = velocity;
        }
        let active = self.start.is_some();
        let [width, height, radius] = if active { value } else { self.target };
        Some(GlassMorphFrame {
            width,
            height,
            radius: radius.clamp(0., width.min(height) * 0.5),
            active,
        })
    }
}

fn at_rest(value: [f64; 3], velocity: [f64; 3], target: [f64; 3]) -> bool {
    (0..3).all(|i| (value[i] - target[i]).abs() <= 0.01 && velocity[i].abs() <= 0.1)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::Duration;

    #[test]
    fn reversals_share_a_clock_with_skipped_frames_and_end_exactly() {
        let t = Instant::now();
        let mut path = GlassMorph::default();
        let at = |ms| t + Duration::from_millis(ms);
        let bar = path.sample(160., 52., 80., t, false).unwrap();
        assert_eq!(bar.radius, 26.);
        assert!(!bar.active);
        assert!(path.sample(70., 70., 8., t, false).unwrap().active);
        let mut sparse = path.clone();
        for ms in 1..100 {
            path.sample(70., 70., 8., at(ms), false).unwrap();
        }
        let mid = path.sample(70., 70., 8., at(100), false).unwrap();
        assert!((mid.width - 111.7841059518).abs() < 1e-8);
        let back = sparse.sample(160., 52., 26., at(100), false).unwrap();
        assert_eq!(mid, back);
        assert!(sparse.sample(160., 52., 26., at(101), false).unwrap().width < mid.width);
        assert_eq!(sparse.sample(160., 52., 26., at(1200), false), Some(bar));
    }

    #[test]
    fn invalid_input_and_late_frames_do_not_rewind_or_poison_motion() {
        let t = Instant::now();
        let mut m = GlassMorph::default();
        let later = t + Duration::from_millis(100);
        let distant = t + Duration::from_secs(3);
        assert_eq!(m.sample(0., 90., 30., distant, false), None);
        m.sample(90., 90., 45., t, false).unwrap();
        m.sample(200., 50., 15., t, false).unwrap();
        let mid = m.sample(200., 50., 15., later, false).unwrap();
        assert!(mid.active);
        assert_eq!(m.sample(20., 20., f64::NAN, distant, false), None);
        assert_eq!(m.sample(200., 50., 15., t, false), Some(mid));
        let reduced = m.sample(12., 16., 30., later, true).unwrap();
        assert_eq!((reduced.radius, reduced.active), (6., false));
        assert_eq!(m.sample(12., 16., 30., distant, false), Some(reduced));
    }
}

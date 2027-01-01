//! Read-only progress and capacity indicators. Values are supplied by the host.
use crate::{
    GlassValueRange,
    activity::{self, Activity},
    progress_timer::{Timer, Wake},
};
use gpui::{
    App, Bounds, ElementId, Hsla, PathBuilder, Pixels, SharedString, Window, WindowAppearance,
    canvas, div, fill, outline, point, prelude::*, px, rgb, size,
};
use std::{
    f32::consts::TAU,
    ops::RangeInclusive,
    sync::LazyLock,
    time::{Duration, Instant},
};

/// A progress bar, or a 32 pt circular indicator with [`Self::circular`].
/// The accessible name is independent of any visible label supplied by the host.
#[derive(IntoElement)]
pub struct GlassProgressView(Indicator);

impl GlassProgressView {
    /// Pass a fraction from zero to one. Values are clamped, with NaN treated as zero.
    pub fn new(id: impl Into<ElementId>, label: impl Into<SharedString>, fraction: f64) -> Self {
        Self(Indicator::new(
            id.into(),
            label.into(),
            0.0..=1.,
            fraction,
            false,
        ))
    }
    /// Use a moving bar when the total is unknown. With [`Self::circular`],
    /// this displays a neutral spinner. Reuse the same ID with [`Self::new`]
    /// once a fraction is available.
    pub fn indeterminate(id: impl Into<ElementId>, label: impl Into<SharedString>) -> Self {
        let mut control = Self::new(id, label, 0.);
        control.0.activity = Activity::Waiting { reduced: false };
        control
    }
    /// Count down over a monotonic interval. Store the endpoints in the host
    /// so a render never restarts the timer. Equal endpoints finish instantly.
    /// Like SwiftUI on Mac, the circular style shows a spinner until replaced.
    /// The linear style eases to each tick, settling up to 500 ms after the end.
    pub fn timer_interval(
        id: impl Into<ElementId>,
        label: impl Into<SharedString>,
        interval: RangeInclusive<Instant>,
    ) -> Self {
        let (start, end) = interval.into_inner();
        assert!(
            end >= start,
            "progress timer must end at or after its start"
        );
        let mut control = Self::new(id, label, 0.);
        control.0.activity = Activity::Timed(Timer {
            start,
            end,
            down: true,
            reduced: false,
        });
        control
    }
    /// A timer fills as time passes when set to false. Defaults to true.
    pub fn counts_down(mut self, enabled: bool) -> Self {
        if let Activity::Timed(timer) = &mut self.0.activity {
            timer.down = enabled;
        }
        self
    }
    /// Ease changes to a linear fraction over this interval (default 500 ms).
    /// Use [Duration::ZERO] for immediate updates. The first value, rings,
    /// accessibility values and timer intervals are independent of this setting.
    pub fn animation_duration(mut self, duration: Duration) -> Self {
        self.0.duration = duration;
        self
    }
    /// Show fractions immediately, hold a waiting symbol still or step a timer.
    /// System Reduce Motion takes precedence.
    pub fn reduce_motion(mut self, enabled: bool) -> Self {
        match &mut self.0.activity {
            Activity::Waiting { reduced } => *reduced = enabled,
            Activity::Timed(timer) => timer.reduced = enabled,
            Activity::Known => self.0.reduced = enabled,
        }
        self
    }
    /// Use the 4 pt linear track measured on iOS and iPadOS 27.3.
    /// The leading fill extends in proportion to the entire available width.
    pub fn compact_linear(mut self) -> Self {
        self.0.style = Style::Compact;
        self
    }
    pub fn circular(mut self) -> Self {
        self.0.style = Style::Circular;
        self
    }
    pub fn tint(mut self, color: impl Into<Hsla>) -> Self {
        self.0.tint = Some(color.into());
        self
    }
}

/// A read-only capacity bar, or a 58 pt capacity ring with [`Self::circular`].
#[derive(IntoElement)]
pub struct GlassGauge(Indicator);

impl GlassGauge {
    /// The range must be finite and increasing. The displayed value and accessibility
    /// value are clamped to it, with NaN treated as the lower bound.
    pub fn new(
        id: impl Into<ElementId>,
        label: impl Into<SharedString>,
        range: impl Into<GlassValueRange>,
        value: f64,
    ) -> Self {
        Self(Indicator::new(id.into(), label.into(), range, value, true))
    }
    /// Use the 4 pt linear track measured on iOS and iPadOS 27.3.
    /// The leading fill extends in proportion to the entire available width.
    pub fn compact_linear(mut self) -> Self {
        self.0.style = Style::Compact;
        self
    }
    pub fn circular(mut self) -> Self {
        self.0.style = Style::Circular;
        self
    }
    pub fn tint(mut self, color: impl Into<Hsla>) -> Self {
        self.0.tint = Some(color.into());
        self
    }
}

impl RenderOnce for GlassProgressView {
    fn render(self, _: &mut Window, cx: &mut App) -> impl IntoElement {
        self.0.element(cx)
    }
}
impl RenderOnce for GlassGauge {
    fn render(self, _: &mut Window, cx: &mut App) -> impl IntoElement {
        self.0.element(cx)
    }
}

#[derive(Clone, Copy, PartialEq)]
enum Style {
    Linear,
    Compact,
    Circular,
}

struct Indicator {
    id: ElementId,
    label: SharedString,
    scale: GlassValueRange,
    value: f64,
    gauge: bool,
    style: Style,
    tint: Option<Hsla>,
    activity: Activity,
    duration: Duration,
    reduced: bool,
}

impl Indicator {
    fn new(
        id: ElementId,
        label: SharedString,
        range: impl Into<GlassValueRange>,
        value: f64,
        gauge: bool,
    ) -> Self {
        let scale = range.into();
        Self {
            id,
            label,
            scale,
            value: scale.snap(value),
            gauge,
            style: Style::Linear,
            tint: None,
            activity: Activity::Known,
            duration: Duration::from_millis(500),
            reduced: false,
        }
    }

    fn element(mut self, cx: &App) -> impl IntoElement {
        let circular = self.style == Style::Circular;
        let mut wake = Wake::Done;
        if let Activity::Timed(timer) = self.activity {
            if circular {
                self.activity = Activity::Waiting {
                    reduced: timer.reduced,
                };
            } else {
                (self.value, wake) =
                    timer.sample(Instant::now(), crate::pair_motion::reduced_motion(cx));
            }
        }
        let Self {
            id,
            label,
            scale,
            value,
            gauge,
            style,
            tint,
            activity,
            duration,
            reduced,
        } = self;
        let fraction = scale.fraction(value);
        let bar_style = match (style, gauge) {
            (Style::Compact, _) => Bar::Compact,
            (_, true) => Bar::Gauge,
            _ => Bar::Progress,
        };
        // AT-SPI clients cache interfaces by node ID. A waiting bar lacks
        // Value, so give it a distinct identity while keeping the caller's ID.
        #[cfg(gpui_accesskit)]
        let id = if activity.busy() {
            ElementId::NamedChild(id.into(), "waiting".into())
        } else {
            id
        };
        let control = div().id(id);
        let control = if circular {
            control.flex_none().size(px(if gauge { 58. } else { 32. }))
        } else {
            control.w_full().h(px(bar_style.layout_height()))
        };
        #[cfg(gpui_accesskit)]
        let control = control
            .role(if gauge {
                gpui::Role::Meter
            } else {
                gpui::Role::ProgressIndicator
            })
            .aria_label(label)
            .when(!activity.busy(), |el| {
                el.aria_min_numeric_value(scale.min)
                    .aria_max_numeric_value(scale.max)
                    .aria_numeric_value(value)
                    .when_some(scale.step_size(), |el, step| {
                        el.aria_numeric_value_step(step)
                    })
            });
        #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
        let control = {
            use crate::windows_access::{self, Node, Role};
            let mut node = Node::new(if gauge {
                Role::Meter
            } else {
                Role::ProgressIndicator
            });
            node.set_label(label.to_string());
            node.set_read_only();
            if !activity.busy() {
                node.set_min_numeric_value(scale.min);
                node.set_max_numeric_value(scale.max);
                node.set_numeric_value(value);
                if let Some(step) = scale.step_size() {
                    node.set_numeric_value_step(step);
                }
            }
            control.relative().child(windows_access::control(
                None,
                None,
                node,
                None,
                |_, _, _| {},
            ))
        };
        #[cfg(all(
            not(gpui_accesskit),
            not(any(target_os = "macos", target_os = "windows"))
        ))]
        let _ = label;
        control.child(
            canvas(
                |_, _, _| (),
                move |bounds, _, w, _cx| {
                    let dark = matches!(
                        w.appearance(),
                        WindowAppearance::Dark | WindowAppearance::VibrantDark
                    );
                    let ink = Hsla::from(rgb(if dark { 0xffffff } else { 0 }));
                    let visible = !bounds.intersect(&w.content_mask().bounds).is_empty();
                    if visible {
                        wake.schedule(w, _cx);
                    }
                    let inactive = !gauge && !w.is_window_active();
                    let tint = if inactive && !circular {
                        Hsla::from(rgb(0xaaaaaa))
                    } else {
                        tint.unwrap_or_else(|| {
                            rgb(match (style, dark) {
                                (Style::Compact, false) => 0x0087fc,
                                (Style::Compact, true) => 0x0090fc,
                                _ => 0x0088ff,
                            })
                            .into()
                        })
                    };
                    if let Activity::Waiting { reduced } = activity {
                        let ink = if inactive && circular {
                            ink.opacity(0.5)
                        } else {
                            ink
                        };
                        activity::paint(w, _cx, bounds, circular, tint, ink, dark, reduced);
                    } else if visible && circular {
                        // SwiftUI's 32 pt progress ring leaves a 22 pt opening.
                        let thickness = if gauge { 5.5 } else { 5. };
                        let track = if gauge {
                            // The empty arc is slightly lighter than a plain
                            // tint overlay in both SwiftUI appearances.
                            tint.blend(Hsla::from(rgb(0xffffff)).opacity(0.08))
                                .opacity(0.39)
                        } else {
                            ink.opacity(if dark { 0.11 } else { 0.06 })
                        };
                        ring_track(w, bounds, thickness, track);
                        let color = if inactive {
                            if dark {
                                ink.opacity(0.32)
                            } else {
                                rgb(0xb9b9b9).into()
                            }
                        } else if gauge || fraction <= 0. {
                            tint
                        } else {
                            progress_tint(tint, dark)
                        };
                        ring(w, bounds, fraction, thickness, color);
                    } else if visible {
                        let width = f32::from(bounds.size.width);
                        let mut fill = bar_style.filled_width(width, fraction);
                        // Only retain motion while displaying a numeric bar. A
                        // timer or waiting symbol must never become its origin.
                        if !gauge
                            && matches!(activity, Activity::Known)
                            && !inactive
                            && !reduced
                            && !duration.is_zero()
                        {
                            fill = BarMotion::paint(w, _cx, width, fill, duration);
                        }
                        bar(w, bounds, px(fill), tint, ink, dark, bar_style);
                    }
                    #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
                    {
                        let peer =
                            w.use_keyed_state("indicator-ax", _cx, |w, _| access::Peer::new(w));
                        let visible = bounds.intersect(&w.content_mask().bounds);
                        if let Some(peer) = peer.read(_cx) {
                            peer.update(&label, visible, scale, value, gauge, activity.busy());
                        }
                    }
                },
            )
            .size_full(),
        )
    }
}

#[derive(Clone, Copy, PartialEq)]
enum Bar {
    Progress,
    Gauge,
    Compact,
}

impl Bar {
    fn layout_height(self) -> f32 {
        match self {
            Self::Progress => 20.,
            Self::Gauge => 16.,
            Self::Compact => 4.,
        }
    }

    fn filled_width(self, width: f32, fraction: f32) -> f32 {
        let edge = width * fraction;
        match self {
            // Desktop progress retains a cap at zero. The compact SwiftUI
            // track and accessory capacity gauge share a proportional fill.
            Self::Progress => (edge - 1.).max(4.).min(width),
            Self::Gauge => edge.round().min(width),
            Self::Compact => edge,
        }
    }
}

// Interpolate the actual cap edge in points. Interpolating the raw value
// would leave the minimum cap stalled for the first part of a small step.
struct BarMotion {
    width: f32,
    duration: Duration,
    from: f32,
    target: f32,
    start: Option<Instant>,
    launch: f32,
}

impl BarMotion {
    fn settled(width: f32, target: f32, duration: Duration) -> Self {
        Self {
            width,
            duration,
            from: target,
            target,
            start: None,
            launch: 0.,
        }
    }

    fn paint(w: &mut Window, cx: &App, width: f32, target: f32, duration: Duration) -> f32 {
        w.with_global_id("progress-fill".into(), |id, w| {
            w.with_element_state(id, |state: Option<Self>, w| {
                let Some(mut motion) = state.filter(|m| m.width == width && m.duration == duration)
                else {
                    return (target, Self::settled(width, target, duration));
                };
                if motion.start.is_none() && motion.target == target {
                    return (target, motion);
                }
                if crate::pair_motion::reduced_motion(cx) {
                    return (target, Self::settled(width, target, duration));
                }
                let edge = motion.advance(target, Instant::now());
                if motion.start.is_some() {
                    w.request_animation_frame();
                }
                (edge, motion)
            })
        })
    }

    fn advance(&mut self, target: f32, now: Instant) -> f32 {
        let mut edge = self.target;
        let mut velocity = 0.;
        if let Some(start) = self.start {
            let t = now.duration_since(start).as_secs_f32() / self.duration.as_secs_f32();
            if t < 1. {
                // Fit to the 0 → 25% linear step in the light and dark
                // SwiftUI activity and timer recordings on macOS 27.2.1.
                let u = 1. - t;
                let distance = self.target - self.from;
                // Apply the slow onset only from rest. During a stream of
                // edits use the velocity-matched cubic alone, so repeatedly
                // retargeting at display rate doesn't reapply the slow start.
                let k = if self.launch == 0. { 1.75 } else { 0. };
                let ease = t * t * (3. - 2. * t - k * u * u) + self.launch * t * u * u;
                edge = self.from + distance * ease;
                velocity = distance
                    * u
                    * (t * (6. - 2. * k * (1. - 2. * t)) + self.launch * (1. - 3. * t));
            } else {
                self.start = None;
                self.from = self.target;
            }
        }
        if target != self.target {
            self.from = edge;
            self.target = target;
            self.start = (target != edge).then_some(now);
            // Preserve forward speed on streaming updates. A turn starts
            // from rest and a smaller remaining step cannot overshoot.
            self.launch = if target == edge {
                0.
            } else {
                (velocity / (target - edge)).clamp(0., 3.)
            };
        }
        edge
    }
}

fn bar(
    w: &mut Window,
    bounds: Bounds<Pixels>,
    filled: Pixels,
    tint: Hsla,
    ink: Hsla,
    dark: bool,
    style: Bar,
) {
    let thickness = if style == Bar::Progress {
        8.
    } else {
        style.layout_height()
    };
    let height = px(thickness).min(bounds.size.height);
    let width = bounds.size.width;
    if width <= px(0.) || height <= px(0.) {
        return;
    }
    let track = Bounds::new(
        point(bounds.origin.x, bounds.center().y - height / 2.),
        size(width, height),
    );
    let radius = px(if style == Bar::Gauge { 2. } else { 4. })
        .min(width / 2.)
        .min(height / 2.);
    // The same compact track has to work over the GroupBox and the
    // plain page. Composite one neutral tint per appearance, as on Web.
    let background = match (dark, style) {
        (false, Bar::Progress) => ink.opacity(0.065),
        (true, Bar::Progress) => ink.opacity(0.08),
        (false, Bar::Gauge) => ink.opacity(0.075),
        (true, Bar::Gauge) => ink.opacity(0.11),
        (false, Bar::Compact) => Hsla::from(rgb(0x8e8e93)).opacity(0.24),
        (true, Bar::Compact) => Hsla::from(rgb(0x787880)).opacity(0.36),
    };
    w.paint_quad(fill(track, background).corner_radii(radius));
    let border = |w: &mut Window, color: Hsla| {
        // The Linux backend snaps any nonzero stroke to at least one
        // device pixel. Preserve the coverage of a half-point keyline.
        #[cfg(gpui_accesskit)]
        let color = color.opacity((0.5 * w.scale_factor()).min(1.));
        w.paint_quad(
            outline(track, color, Default::default())
                .border_widths(px(0.5))
                .corner_radii(radius),
        )
    };
    if style == Bar::Progress {
        border(w, ink.opacity(if dark { 0.045 } else { 0.06 }));
    }
    if filled > px(0.) {
        let visible = Bounds::new(track.origin, size(filled, height));
        let face = Bounds::new(track.origin, size(filled.max(radius * 2.), height));
        w.with_content_mask(Some(gpui::ContentMask { bounds: visible }), |w| {
            w.paint_quad(fill(face, tint).corner_radii(radius));
        });
    }
    if style == Bar::Gauge {
        border(w, Hsla::from(rgb(0)).opacity(0.13));
    }
}

// The progress ring has its own tint response. Keep the linear progress
// bar and both capacity fills in the caller's original tint.
fn progress_tint(mut tint: Hsla, dark: bool) -> Hsla {
    // Every chromatic SwiftUI sample rotates by about five degrees.
    // In encoded sRGB the spread between the brightest and darkest
    // channels retains 96% of the input in Aqua and about 81% in Dark Aqua.
    tint.h = (tint.h + 5. / 360.).fract();
    let gpui::Rgba { r, g, b, .. } = tint.to_rgb();
    let low = r.min(g).min(b);
    let spread = r.max(g).max(b) - low;
    // Fit one neutral offset across the six captures. Limit the spread
    // before rebuilding HSL so clipping a saturated tint preserves its hue.
    let mut floor = 0.12 * low + 0.02 * r + 0.085 * g + 0.19 * r.min(b);
    let mut chroma = 0.96 * spread;
    if dark {
        floor = 0.84 * floor + 0.057;
        chroma *= 0.84;
    }
    chroma = chroma.min(1. - floor);
    tint.l = floor + 0.5 * chroma;
    tint.s = if chroma > 0. {
        (chroma / (2. * tint.l.min(1. - tint.l))).min(1.)
    } else {
        0.
    };
    tint
}

fn ring_track(w: &mut Window, bounds: Bounds<Pixels>, thickness: f32, color: Hsla) {
    let stroke = |width, ink| {
        outline(bounds, ink, Default::default())
            .border_widths(px(width))
            .corner_radii(bounds.size.width / 2.)
    };
    // On the pixel-snapped backend the 5.5 pt capacity track loses
    // half a pixel at 1×. Cover just the fractional row, then composite
    // the narrower stroke to restore the requested alpha in the overlap.
    #[cfg(gpui_accesskit)]
    {
        let scale = w.scale_factor();
        let pixels = thickness * scale;
        let edge = pixels.fract();
        if edge > 0. && pixels > 1. {
            let outer = color.opacity(edge);
            let inner = color.opacity((1. - edge) / (1. - outer.a));
            w.paint_quad(stroke(pixels.ceil() / scale, outer));
            w.paint_quad(stroke(pixels.floor() / scale, inner));
            return;
        }
    }
    w.paint_quad(stroke(thickness, color));
}

// Use the same vertices as the value grows, so existing parts of the
// stroke stay still. Only the moving end needs a new angle.
const STEPS: usize = 96;
static ARC: LazyLock<[(f32, f32); STEPS]> =
    LazyLock::new(|| std::array::from_fn(|i| (TAU * i as f32 / STEPS as f32).sin_cos()));

fn ring(w: &mut Window, bounds: Bounds<Pixels>, fraction: f32, thickness: f32, tint: Hsla) {
    if fraction <= 0. {
        return;
    }
    let full = fraction >= 1.;
    if full && (thickness * w.scale_factor()).fract() == 0. {
        ring_track(w, bounds, thickness, tint);
        return;
    }
    let center = bounds.center();
    let radius = (bounds.size.width - px(thickness)) / 2.;
    let point_at = |(sin, cos): (f32, f32)| center + point(radius * sin, -radius * cos);
    let start = point_at((0., 1.));
    let end = point_at((fraction * TAU).sin_cos());
    let arc = activity::paths(w, (bounds, fraction, thickness), || {
        let segments = (fraction * STEPS as f32).ceil() as usize;
        let mut path = PathBuilder::stroke(px(thickness));
        path.move_to(start);
        for &vertex in &ARC[1..segments] {
            path.line_to(point_at(vertex));
        }
        if full {
            path.close();
        } else {
            path.line_to(end);
        }
        path.build().ok()
    });
    if let Some(path) = arc {
        w.paint_path(path, tint);
    }
    if full {
        return;
    }
    let half = px(thickness / 2.);
    for cap in [start, end] {
        w.paint_quad(
            fill(
                Bounds::new(cap - point(half, half), size(half * 2., half * 2.)),
                tint,
            )
            .corner_radii(half),
        );
    }
}

#[cfg(all(target_os = "macos", not(gpui_accesskit)))]
mod access {
    use super::*;
    use raw_window_handle::{HasWindowHandle, RawWindowHandle};
    use std::{ffi::c_void, ptr::NonNull};

    unsafe extern "C" {
        fn glass_indicator_new(host: *mut c_void) -> *mut c_void;
        fn glass_indicator_update(
            peer: *mut c_void,
            name: *const u8,
            length: usize,
            frame: *const f64,
            min: f64,
            max: f64,
            value: f64,
            gauge: bool,
            busy: bool,
        );
        fn glass_indicator_drop(peer: *mut c_void);
    }

    pub(super) struct Peer(NonNull<c_void>);
    impl Peer {
        pub fn new(window: &Window) -> Option<Self> {
            let RawWindowHandle::AppKit(host) =
                HasWindowHandle::window_handle(window).ok()?.as_raw()
            else {
                return None;
            };
            NonNull::new(unsafe { glass_indicator_new(host.ns_view.as_ptr()) }).map(Self)
        }
        pub fn update(
            &self,
            name: &str,
            bounds: Bounds<Pixels>,
            scale: GlassValueRange,
            value: f64,
            gauge: bool,
            busy: bool,
        ) {
            let frame = [
                bounds.origin.x,
                bounds.origin.y,
                bounds.size.width,
                bounds.size.height,
            ]
            .map(|v| f64::from(f32::from(v)));
            unsafe {
                glass_indicator_update(
                    self.0.as_ptr(),
                    name.as_ptr(),
                    name.len(),
                    frame.as_ptr(),
                    scale.min,
                    scale.max,
                    value,
                    gauge,
                    busy,
                )
            }
        }
    }
    impl Drop for Peer {
        fn drop(&mut self) {
            unsafe { glass_indicator_drop(self.0.as_ptr()) }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn compact_capacity_and_progress_share_the_full_track() {
        let progress = GlassProgressView::new("download", "Download", 0.25)
            .circular()
            .compact_linear();
        let gauge = GlassGauge::new("battery", "Battery", 20.0..=100., 80.).compact_linear();
        assert!(progress.0.style == Style::Compact && gauge.0.style == Style::Compact);
        assert!(!progress.0.gauge && gauge.0.gauge);
        assert_eq!(Bar::Compact.layout_height(), 4.);
        for (indicator, span) in [(progress.0, 72.), (gauge.0, 216.)] {
            let fraction = indicator.scale.fraction(indicator.value);
            assert_eq!(Bar::Compact.filled_width(288., fraction), span);
        }
        for width in [0., 1.5, 288.5] {
            assert_eq!(Bar::Compact.filled_width(width, 0.), 0.);
            assert_eq!(Bar::Compact.filled_width(width, 1.), width);
            assert_eq!(Bar::Compact.filled_width(width, 0.5), width / 2.);
        }
    }

    #[test]
    fn numeric_bar_follows_the_recorded_edge_without_restarting_on_repaint() {
        let mut bar = BarMotion::settled(240., 4., Duration::from_millis(500));
        let start = Instant::now();
        // Widths in points, sampled from the SwiftUI 0 → 25% step at 2×.
        for (ms, width) in [
            (0, 4.),
            (123, 9.),
            (212, 20.5),
            (302, 34.5),
            (393, 49.),
            (501, 59.),
        ] {
            let edge = bar.advance(59., start + Duration::from_millis(ms));
            assert!((edge - width).abs() <= 1.5, "{ms} ms: {edge}");
        }
        assert!(bar.start.is_none());
    }

    #[test]
    fn streaming_progress_preserves_momentum_and_turns_without_crossing_the_target() {
        let mut bar = BarMotion::settled(240., 4., Duration::from_millis(500));
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        let mut edge = 4.;
        for frame in 1..=100 {
            let target = 4. + frame as f32 * 2.;
            let next = bar.advance(target, at(10 * frame));
            assert!((edge..=target).contains(&next));
            edge = next;
        }
        // At 200 pt/s the visible edge should trail by less than one
        // animation interval (100 pt), even under sustained 100 Hz input.
        assert!(204. - edge < 100.);
        // A very short remaining step limits the launch velocity.
        let near = edge + 0.5;
        assert_eq!(bar.advance(near, at(1000)), edge);
        let turn = bar.advance(near, at(1200));
        assert!((edge..=near).contains(&turn));
        assert_eq!(bar.advance(4., at(1200)), turn);
        assert!((4.0..turn).contains(&bar.advance(4., at(1310))));
        assert_eq!(bar.advance(4., at(2100)), 4.);
        assert!(bar.start.is_none());
    }

    #[test]
    fn progress_ring_follows_the_swiftui_interior_and_preserves_alpha() {
        // Interior sRGB samples away from the antialiased caps. The warm
        // pair is from macOS 27.2.1 and the remaining four from 26.7.3.
        for (input, light, dark) in [
            (0xffb333, 0xeab125, 0xd3a42e),
            (0xf04f7a, 0xc22845, 0xb23048),
            (0x007aff, 0x0a6aff, 0x1768e5),
            (0x34c759, 0x20ad50, 0x2aa052),
            (0xaf52de, 0x9d38bf, 0x923eaf),
            (0x808080, 0x363636, 0x3c3c3c),
        ] {
            let tint = Hsla::from(rgb(input)).opacity(0.6);
            for (dark, expected) in [(false, light), (true, dark)] {
                let actual = progress_tint(tint, dark).to_rgb();
                let reference = rgb(expected);
                assert_eq!(actual.a, tint.a);
                for (a, b) in [
                    (actual.r, reference.r),
                    (actual.g, reference.g),
                    (actual.b, reference.b),
                ] {
                    assert!((a - b).abs() * 255. < 3., "{input:x} {actual:?}");
                }
            }
        }
        for dark in [false, true] {
            for gray in 0..=255 {
                let c = progress_tint(rgb(gray * 0x010101).into(), dark).to_rgb();
                assert!(c.r.is_finite() && c.r == c.g && c.g == c.b);
            }
        }
    }

    #[test]
    fn progress_clamps_and_keeps_the_leading_cap() {
        for value in [f64::NAN, -1., 0.] {
            assert_eq!(GlassProgressView::new("p", "Download", value).0.value, 0.);
        }
        assert_eq!(GlassProgressView::new("p", "Download", 1.3).0.value, 1.);
        assert_eq!(Bar::Progress.filled_width(240., 0.), 4.);
        assert_eq!(Bar::Progress.filled_width(2., 0.), 2.);
        assert_eq!(Bar::Progress.filled_width(240., 1.), 239.);
    }
    #[test]
    fn capacity_preserves_units_and_can_return_to_empty() {
        let gauge = GlassGauge::new("g", "Temperature", -40.0..=60., -15.).0;
        assert_eq!(gauge.value, -15.);
        assert_eq!(gauge.scale.fraction(gauge.value), 0.25);
        assert_eq!(Bar::Gauge.filled_width(240., 0.), 0.);
        assert_eq!(Bar::Gauge.filled_width(240., 1.), 240.);
    }
    #[test]
    #[should_panic(expected = "finite increasing range")]
    fn rejects_reversed_gauge_bounds() {
        GlassGauge::new("g", "Capacity", 1.0..=0., 0.);
    }
}

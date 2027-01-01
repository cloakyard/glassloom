//! Modal content over a bounded host. The sheet and cover share one focus
//! scope, return path and glass surface. Only sheets negotiate height.
use crate::{
    GlassGeometryReader, GlassMaterialSurface, GlassMaterialThickness, GlassSurface,
    focus::{ReturnFocus, focus, snapshot},
    pair_motion::reduced_motion,
    sheet_motion::{Frame, Motion},
    touch::DragSource,
};
#[cfg(gpui_accesskit)]
use gpui::ScrollEvent as Wheel;
#[cfg(not(gpui_accesskit))]
use gpui::ScrollWheelEvent as Wheel;
use gpui::{
    AnyElement, App, ElementId, FocusHandle, KeyDownEvent, MouseButton, MouseMoveEvent,
    MouseUpEvent, Pixels, SharedString, Size, TouchDragEvent, TouchPhase, Window, canvas, div,
    prelude::*, px, rgba, size,
};
use std::{
    cell::{Cell, RefCell},
    rc::Rc,
    time::Instant,
};

const GRIP: f32 = 28.;

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum GlassPresentationDetent {
    Medium,
    Large,
    Fraction(f32),
    Height(Pixels),
}

impl GlassPresentationDetent {
    /// Invalid heights and fractions outside (0, 1] are ignored. The grab
    /// handle always fits unless the entire host is shorter than the handle.
    pub fn resolve(self, available: Pixels) -> Option<Pixels> {
        let h = f32::from(available);
        if !h.is_finite() || h <= 0. {
            return None;
        }
        let raw = match self {
            Self::Medium => h * 0.5,
            Self::Large => h,
            Self::Fraction(f) if f > 0. && f <= 1. => h * f,
            Self::Height(v) if f32::from(v).is_finite() && v > px(0.) => f32::from(v),
            _ => return None,
        };
        Some(px(raw.max(GRIP).min(h)))
    }
}

type Detent = GlassPresentationDetent;
type Stops = Vec<(Detent, Pixels)>;

fn stops(detents: &[Detent], height: Pixels) -> Stops {
    let mut stops: Stops = detents
        .iter()
        .filter_map(|&d| Some((d, d.resolve(height)?)))
        .collect();
    stops.sort_by(|a, b| a.1.partial_cmp(&b.1).unwrap());
    stops.dedup_by_key(|s| s.1);
    if stops.is_empty() {
        stops.push((Detent::Large, px(0.)));
    }
    stops
}

// Detents cannot change during a session. Keep one resolved list across
// repaints, grip listeners and keyboard steps, replacing it on host resize.
#[derive(Default)]
struct StopCache(RefCell<Option<(Pixels, Rc<Stops>)>>);

impl StopCache {
    fn resolve(&self, detents: &[Detent], height: Pixels) -> Rc<Stops> {
        let mut cached = self.0.borrow_mut();
        if let Some((h, values)) = &*cached
            && *h == height
        {
            return values.clone();
        }
        let values = Rc::new(stops(detents, height));
        *cached = Some((height, values.clone()));
        values
    }
}

enum Step {
    Up,
    Down,
    Minimum,
    Maximum,
}

impl Step {
    fn next(self, values: &Stops, selected: Detent, available: Pixels) -> Option<Detent> {
        let current = selected.resolve(available)?;
        let (detent, height) = match self {
            Self::Up => values.iter().find(|v| v.1 > current),
            Self::Down => values.iter().rev().find(|v| v.1 < current),
            Self::Minimum => values.first(),
            Self::Maximum => values.last(),
        }?;
        // A resize can collapse two distinct detents to the same height.
        // Cancel an active preview at the endpoint without changing its ID.
        Some(if *height == current {
            selected
        } else {
            *detent
        })
    }
}

fn nearest(stops: &Stops, at: Pixels) -> Detent {
    stops
        .iter()
        .min_by(|a, b| (a.1 - at).abs().partial_cmp(&(b.1 - at).abs()).unwrap())
        .unwrap()
        .0
}

/// Geometry in the host's local coordinate system. The content excludes the
/// grab handle. During a drag the selected detent remains the last committed one.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct GlassPresentationLayout {
    pub height: Pixels,
    pub content: Size<Pixels>,
    pub selected: GlassPresentationDetent,
    pub full_screen: bool,
    /// Foreground paired with the resolved glass, including solid fallbacks.
    pub foreground: gpui::Rgba,
}

#[derive(Clone, Copy)]
enum Travel {
    Rest,
    Drag {
        source: DragSource,
        down: Pixels,
        start: Pixels,
        y: Pixels,
    },
    Settle {
        start: Pixels,
        hidden: Pixels,
        since: Instant,
    },
}

impl Travel {
    fn moved(self, source: DragSource, at: Option<Pixels>) -> Option<Self> {
        let Self::Drag {
            source: owner,
            down,
            start,
            ..
        } = self
        else {
            return None;
        };
        if owner != source {
            return None;
        }
        Some(match at {
            Some(y) => Self::Drag {
                source,
                down,
                start,
                y,
            },
            None => Self::Rest,
        })
    }

    fn released(
        self,
        source: DragSource,
        y: Pixels,
        values: &Stops,
        selected: Detent,
        available: Pixels,
    ) -> Option<(Pixels, Detent)> {
        let travel = self.moved(source, Some(y))?;
        let Self::Drag { down, start, .. } = travel else {
            return None;
        };
        let (height, _) = travel.sample(start, values, Instant::now(), true);
        let next = nearest(values, height);
        // A stationary pickup must resume the trip to the committed stop.
        // Resizing can also collapse several identifiers into one height.
        let keep =
            down == y || height == start || next.resolve(available) == selected.resolve(available);
        Some((height, if keep { selected } else { next }))
    }

    fn remaining(since: Instant, now: Instant) -> f32 {
        let t = (now.saturating_duration_since(since).as_secs_f32() / 0.18).min(1.);
        (1. - t).powi(3)
    }

    fn sample(self, target: Pixels, stops: &Stops, now: Instant, reduced: bool) -> (Pixels, bool) {
        match self {
            Self::Rest => (target, false),
            Self::Drag { down, start, y, .. } => (
                // During entry the visible grip can be below the lowest stop.
                // Catch it there without permitting any further downward pull.
                (start + down - y).clamp(start.min(stops[0].1), stops.last().unwrap().1),
                false,
            ),
            Self::Settle {
                start,
                hidden,
                since,
            } => {
                if reduced || (start == target && hidden == px(0.)) {
                    return (target, false);
                }
                let remaining = Self::remaining(since, now);
                if remaining == 0. {
                    return (target, false);
                }
                let value = target + (start - target) * remaining;
                (
                    value.clamp(start.min(stops[0].1), stops.last().unwrap().1),
                    true,
                )
            }
        }
    }
}

// The body keeps its full layout while entering. Once a grip or a detent
// command takes over, only the backdrop continues on the entry clock.
#[derive(Clone, Copy)]
struct Transition {
    motion: Motion,
    caught: bool,
    last: Option<(Frame, Pixels)>,
}

struct PanelFrame {
    frame: Frame,
    height: Pixels,
    moving: bool,
    finished: bool,
}

impl PanelFrame {
    fn visible_height(&self) -> Pixels {
        self.height * (1. - self.frame.rise)
    }
}

impl Transition {
    fn new(sheet: bool, now: Instant) -> Self {
        Self {
            motion: if sheet {
                Motion::Opening(now)
            } else {
                Motion::Ready
            },
            caught: false,
            last: None,
        }
    }

    fn settle(self, start: Pixels, since: Instant) -> Travel {
        // A detent selected before the first paint is the opening target.
        let Some((frame, layout)) = self.last else {
            return Travel::Rest;
        };
        let hidden = if frame.rise > 0. {
            (layout - start).max(px(0.))
        } else {
            px(0.)
        };
        Travel::Settle {
            start,
            hidden,
            since,
        }
    }

    fn closing(self) -> bool {
        matches!(self.motion, Motion::Closing(..) | Motion::Done)
    }

    // Reverse from the last painted geometry, even after a delayed event,
    // a grip release or a change of detent. A cover closes synchronously.
    fn cancel(&mut self, now: Instant) -> bool {
        let Some((frame, _)) = self.last else {
            return false;
        };
        if !self.closing() {
            self.motion = Motion::Closing(now, frame, crate::SheetAction::Cancel);
        }
        true
    }

    fn sample(
        &mut self,
        now: Instant,
        reduced: bool,
        travel: Travel,
        target: Pixels,
        stops: &Stops,
    ) -> PanelFrame {
        let entering = matches!(self.motion, Motion::Opening(_));
        let (mut frame, result) = self.motion.sample(now, reduced);
        if self.closing() {
            let height = self
                .last
                .map_or(target, |(_, height)| height)
                .min(stops.last().unwrap().1);
            return PanelFrame {
                frame,
                height,
                moving: !matches!(self.motion, Motion::Done),
                finished: result.is_some(),
            };
        }
        let (visible, settling) = travel.sample(target, stops, now, reduced);
        self.caught |= !matches!(travel, Travel::Rest);
        let height = if self.caught {
            // Preserve the offscreen part of a taller body on pickup. Settle
            // its layout and grip together, without reflow on the first frame.
            let body = match travel {
                Travel::Drag { .. } => self
                    .last
                    .filter(|(frame, _)| frame.rise > 0.)
                    .map_or(visible, |(_, h)| h),
                Travel::Settle { hidden, since, .. } if settling && hidden > px(0.) => {
                    visible + hidden * Travel::remaining(since, now)
                }
                _ => visible,
            };
            let layout = body.max(visible).clamp(stops[0].1, stops.last().unwrap().1);
            frame.rise = if layout > visible {
                (layout - visible) / layout
            } else {
                0.
            };
            layout
        } else {
            visible
        };
        if (entering || self.last.is_some()) && (102. * frame.backdrop).round() > 0. {
            self.last = Some((frame, height));
        }
        PanelFrame {
            frame,
            height,
            moving: settling || matches!(self.motion, Motion::Opening(_)),
            finished: false,
        }
    }
}

struct Session {
    stops: StopCache,
    backdrop: crate::touch::Backdrop,
    restore: ReturnFocus,
    scope: FocusHandle,
    travel: Cell<Travel>,
    transition: Cell<Transition>,
    height: Cell<Pixels>,
}

impl Session {
    // Listeners from the previous frame can run after cancellation or after
    // a dismissal callback has already presented a different session.
    fn accepts_input(&self) -> bool {
        !self.backdrop.retired() && !self.transition.get().closing()
    }

    fn begin(&self, source: DragSource, down: Pixels, w: &mut Window, cx: &mut App) {
        if !self.accepts_input() || matches!(self.travel.get(), Travel::Drag { .. }) {
            return;
        }
        focus(&self.scope, w, cx);
        self.travel.set(Travel::Drag {
            source,
            down,
            start: self.height.get(),
            y: down,
        });
        w.refresh();
    }

    fn track(&self, source: DragSource, at: Option<Pixels>) -> bool {
        let Some(moved) = self.travel.get().moved(source, at) else {
            return false;
        };
        if at.is_none() {
            self.settle();
        } else {
            self.travel.set(moved);
        }
        true
    }

    fn settle(&self) {
        self.travel.set(
            self.transition
                .get()
                .settle(self.height.get(), Instant::now()),
        );
    }

    fn release(
        &self,
        source: DragSource,
        y: Pixels,
        values: &Stops,
        selected: Detent,
        available: Pixels,
    ) -> Option<Detent> {
        let (height, next) = self
            .travel
            .get()
            .released(source, y, values, selected, available)?;
        self.height.set(height);
        Some(next)
    }
}

type Callback = Rc<dyn Fn(&mut Window, &mut App)>;
type Change = Rc<dyn Fn(Detent, &mut Window, &mut App)>;

/// Retain one per presentation in the host. Place overlay last in a bounded
/// relative container. Clones share the presentation and selected detent.
#[derive(Clone)]
pub struct GlassPresentation {
    label: SharedString,
    detents: Rc<[Detent]>,
    selected: Rc<Cell<Detent>>,
    session: Rc<RefCell<Option<Rc<Session>>>>,
    full_screen: bool,
    interactive: bool,
    strength: f32,
    material: Option<GlassMaterialThickness>,
    backing: f32,
    radius: Pixels,
    opaque: bool,
    reduce: bool,
    changed: Option<Change>,
    dismissed: Option<Callback>,
}

impl GlassPresentation {
    /// The first valid entry is initially selected. Up and Down traverse the
    /// distinct heights in physical order even when supplied out of order.
    /// Home and End take the focused grip to the lowest and highest stops.
    /// A direct contact or mouse drag catches the visible handle, including
    /// during entry and settling. Release commits the nearest detent. Escape
    /// first cancels an active drag, then dismisses the sheet on a new press.
    pub fn sheet(
        label: impl Into<SharedString>,
        detents: impl IntoIterator<Item = GlassPresentationDetent>,
    ) -> Self {
        let mut detents: Vec<_> = detents
            .into_iter()
            .filter(|d| d.resolve(px(512.)).is_some())
            .collect();
        if detents.is_empty() {
            detents.push(Detent::Large);
        }
        Self {
            label: label.into(),
            selected: Rc::new(Cell::new(detents[0])),
            detents: detents.into(),
            session: Default::default(),
            full_screen: false,
            interactive: true,
            strength: 0.5,
            material: None,
            backing: 0.85,
            radius: px(20.),
            opaque: false,
            reduce: false,
            changed: None,
            dismissed: None,
        }
    }

    /// Cover the host's entire content area without changing window mode.
    pub fn full_screen_cover(label: impl Into<SharedString>) -> Self {
        Self {
            full_screen: true,
            ..Self::sheet(label, [Detent::Large])
        }
    }

    /// Use a flat material instead of the default backed Liquid Glass surface.
    pub fn material(mut self, thickness: GlassMaterialThickness) -> Self {
        self.material = Some(thickness);
        self
    }

    /// Select Liquid Glass and tune its strength.
    pub fn strength(mut self, value: f32) -> Self {
        self.material = None;
        self.strength = value;
        self
    }
    /// Defaults to 0.85 to keep text readable over the presenting content.
    pub fn content_backing(mut self, opacity: f32) -> Self {
        self.backing = opacity;
        self
    }

    pub fn opaque(mut self, value: bool) -> Self {
        self.opaque = value;
        self
    }
    pub fn corner_radius(mut self, value: Pixels) -> Self {
        if f32::from(value).is_finite() {
            self.radius = value.max(px(0.));
        }
        self
    }
    pub fn reduce_motion(mut self, value: bool) -> Self {
        self.reduce = value;
        self
    }
    /// Gate Escape and backdrop presses. Explicit dismiss calls still work.
    pub fn interactive_dismissal(mut self, enabled: bool) -> Self {
        self.interactive = enabled;
        self
    }
    pub fn on_change(
        mut self,
        f: impl Fn(GlassPresentationDetent, &mut Window, &mut App) + 'static,
    ) -> Self {
        self.changed = Some(Rc::new(f));
        self
    }
    pub fn on_dismiss(mut self, f: impl Fn(&mut Window, &mut App) + 'static) -> Self {
        self.dismissed = Some(Rc::new(f));
        self
    }
    pub fn is_presented(&self) -> bool {
        self.session.borrow().is_some()
    }
    pub fn selected(&self) -> GlassPresentationDetent {
        self.selected.get()
    }

    /// Change to an offered detent, including while closed. No callback fires
    /// for repeated selections, but a repeated request cancels an active drag.
    pub fn select(&self, next: GlassPresentationDetent, w: &mut Window, cx: &mut App) -> bool {
        if !self.detents.contains(&next) {
            return false;
        }
        let changed = self.selected.replace(next) != next;
        if let Some(active) = self.session.borrow().as_ref()
            && (changed || matches!(active.travel.get(), Travel::Drag { .. }))
        {
            active.settle();
            w.refresh();
        }
        if changed && let Some(handler) = &self.changed {
            handler(next, w, cx);
        }
        changed
    }

    pub fn present(&self, opener: &FocusHandle, w: &mut Window, cx: &mut App) {
        if self.is_presented() {
            return;
        }
        let scope = cx.focus_handle().tab_stop(!self.full_screen);
        self.session.replace(Some(Rc::new(Session {
            stops: Default::default(),
            backdrop: Default::default(),
            restore: ReturnFocus::capture(opener, w),
            scope: scope.clone(),
            travel: Cell::new(Travel::Rest),
            transition: Cell::new(Transition::new(!self.full_screen, Instant::now())),
            height: Cell::new(px(0.)),
        })));
        focus(&scope, w, cx);
        w.refresh();
    }

    pub(crate) fn is_dismissing(&self) -> bool {
        self.session
            .borrow()
            .as_ref()
            .is_some_and(|active| active.transition.get().closing())
    }

    // User cancellation can reverse an entry. Imperative dismissal and
    // platform handoffs must still return focus synchronously.
    pub(crate) fn cancel(&self, w: &mut Window, cx: &mut App) {
        let Some(active) = self.session.borrow().clone() else {
            return;
        };
        // Do not keep an invisible modal around to animate a zero-distance
        // cancellation, even if the first paint was delayed by the host.
        let mut transition = active.transition.get();
        if transition.closing() {
            return;
        }
        if self.reduce || reduced_motion(cx) || !transition.cancel(Instant::now()) {
            self.dismiss(w, cx);
            return;
        }
        active.transition.set(transition);
        active.travel.set(Travel::Rest);
        focus(&active.scope, w, cx);
        w.refresh();
    }

    /// Close once, returning focus before the callback so the host can
    /// deliberately move it or present a replacement.
    pub fn dismiss(&self, w: &mut Window, cx: &mut App) {
        let Some(active) = self.session.take() else {
            return;
        };
        active.backdrop.retire();
        active.travel.set(Travel::Rest);
        active.restore.clone().restore(w, cx);
        w.refresh();
        if let Some(handler) = &self.dismissed {
            handler(w, cx);
        }
    }

    fn step(&self, step: Step, available: Pixels, w: &mut Window, cx: &mut App) {
        let Some(active) = self.session.borrow().clone() else {
            return;
        };
        let values = active.stops.resolve(&self.detents, available);
        if let Some(next) = step.next(&values, self.selected(), available)
            && self.select(next, w, cx)
        {
            crate::request_glass_frame(w);
        }
    }

    /// Build only the active presentation, from the live size of its host.
    pub fn overlay<E: IntoElement>(
        &self,
        id: impl Into<ElementId>,
        build: impl FnOnce(GlassPresentationLayout) -> E + 'static,
    ) -> AnyElement {
        let Some(active) = self.session.borrow().clone() else {
            return div().absolute().into_any_element();
        };
        let panel = self.clone();
        let id = id.into();
        div()
            .absolute()
            .inset_0()
            .child(GlassGeometryReader::new(move |g| Panel {
                id,
                panel,
                active,
                size: g.frame.size,
                build: Box::new(move |l| build(l).into_any_element()),
            }))
            .into_any_element()
    }
}

#[derive(IntoElement)]
struct Panel {
    id: ElementId,
    panel: GlassPresentation,
    active: Rc<Session>,
    size: Size<Pixels>,
    build: Box<dyn FnOnce(GlassPresentationLayout) -> AnyElement>,
}

impl RenderOnce for Panel {
    fn render(self, w: &mut Window, cx: &mut App) -> impl IntoElement {
        let Self {
            id,
            panel,
            active,
            size: extent,
            build,
        } = self;
        let scope = active.scope.clone();
        let backdrop = active.backdrop.clone();
        let watch = active.clone();
        w.use_keyed_state(&scope, cx, move |w, cx| {
            cx.observe_window_activation(w, move |_: &mut (), w, cx| {
                if !w.is_window_active() && matches!(watch.travel.get(), Travel::Drag { .. }) {
                    watch.settle();
                    cx.notify();
                }
            })
            .detach();
        });
        let full = panel.full_screen;
        let available = extent.height;
        let selected = panel.selected();
        let target = selected.resolve(available).unwrap_or(px(0.));
        let values = active.stops.resolve(&panel.detents, available);
        let now = Instant::now();
        let reduced = panel.reduce || reduced_motion(cx);
        let mut transition = active.transition.get();
        let travel = active.travel.get();
        let sample = transition.sample(now, reduced, travel, target, &values);
        active.height.set(sample.visible_height());
        let PanelFrame {
            frame,
            height,
            moving,
            finished,
        } = sample;
        active.transition.set(transition);
        let closing = transition.closing();
        if finished {
            // Rendering holds the host borrow. A queued completion must
            // never dismiss a new presentation installed in the meantime.
            let dismissed = active.clone();
            let owner = panel.clone();
            w.defer(cx, move |w, cx| {
                let current = owner
                    .session
                    .borrow()
                    .as_ref()
                    .is_some_and(|s| Rc::ptr_eq(s, &dismissed));
                if current {
                    owner.dismiss(w, cx);
                }
            });
        } else if moving {
            w.request_animation_frame();
        } else if matches!(travel, Travel::Settle { .. }) {
            active.travel.set(Travel::Rest);
        }
        let grip = if full { px(0.) } else { px(GRIP).min(height) };
        let radius = if full { px(0.) } else { panel.radius };
        let (surface, ink) = if let Some(thickness) = panel.material {
            let surface = GlassMaterialSurface::new(thickness, radius).opaque(panel.opaque);
            (surface.into_any_element(), surface.foreground(w).primary)
        } else {
            let (surface, ink) = GlassSurface::at_strength(panel.strength, radius)
                .content_backing(panel.backing)
                .opaque(panel.opaque)
                .with_adaptive_foreground(w);
            (surface.into_any_element(), ink)
        };
        let body = build(GlassPresentationLayout {
            height,
            content: size(extent.width, height - grip),
            selected,
            full_screen: full,
            foreground: ink,
        });
        #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
        let dialog_id = crate::windows_access::node_id(&scope, w, cx);
        #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
        let body = crate::windows_access::DialogBody(dialog_id, body);
        let mut face = div()
            .id("panel")
            .absolute()
            .bottom(-height * frame.rise)
            .w_full()
            .h(height)
            .occlude()
            .rounded(radius)
            .overflow_hidden()
            .text_color(ink)
            .child(surface)
            .child(
                div()
                    .absolute()
                    .top(grip)
                    .bottom_0()
                    .w_full()
                    .overflow_hidden()
                    .child(body),
            );
        let keys = active.clone();
        let wheel_session = active.clone();
        let outside_session = active.clone();
        if !full {
            let start = active.clone();
            let focused = scope.is_focused(w);
            let release = panel.clone();
            let listener = canvas(
                |bounds, w, _| w.insert_hitbox(bounds, gpui::HitboxBehavior::Normal),
                move |_, hit, w, _| {
                    let direct = active.clone();
                    let sheet = release.clone();
                    let stops = values.clone();
                    w.on_mouse_event(move |e: &TouchDragEvent, phase, w, cx| {
                        if !phase.bubble() {
                            return;
                        }
                        let y = e.position.y;
                        let owner = DragSource::Direct;
                        match e.phase {
                            TouchPhase::Started => {
                                if !hit.is_hovered_at(e.start_position, w) || w.default_prevented()
                                {
                                    return;
                                }
                                // This dedicated handle has no tap or scroll child.
                                // Reserve down before a pan becomes a wheel step.
                                // A second, directional offer alone predates this handle.
                                w.prevent_default();
                                if e.position == e.start_position && w.is_window_active() {
                                    direct.begin(owner, y, w, cx);
                                }
                            }
                            TouchPhase::Ended => {
                                let Some(next) =
                                    direct.release(owner, y, &stops, sheet.selected(), available)
                                else {
                                    return;
                                };
                                sheet.select(next, w, cx);
                            }
                            TouchPhase::Moved | TouchPhase::Cancelled => {
                                if !direct
                                    .track(owner, matches!(e.phase, TouchPhase::Moved).then_some(y))
                                {
                                    return;
                                }
                                w.refresh();
                            }
                        }
                        cx.stop_propagation();
                    });
                    let drag = active.clone();
                    w.on_mouse_event(move |e: &MouseMoveEvent, phase, w, cx| {
                        let y =
                            (e.pressed_button == Some(MouseButton::Left)).then_some(e.position.y);
                        if phase.capture() && drag.track(DragSource::Mouse, y) {
                            cx.stop_propagation();
                            w.refresh();
                        }
                    });
                    w.on_mouse_event(move |e: &MouseUpEvent, phase, w, cx| {
                        if phase.capture()
                            && e.button == MouseButton::Left
                            && let Some(next) = active.release(
                                DragSource::Mouse,
                                e.position.y,
                                &values,
                                release.selected(),
                                available,
                            )
                        {
                            release.select(next, w, cx);
                            cx.stop_propagation();
                        }
                    });
                },
            )
            .absolute()
            .inset_0()
            .size_full();
            face = face.child(
                div()
                    .absolute()
                    .top_0()
                    .w_full()
                    .h(grip)
                    .flex()
                    .items_center()
                    .justify_center()
                    .child(div().w(px(60.)).h(px(4.)).rounded_full().bg(if focused {
                        rgba(0x187efaff)
                    } else {
                        rgba(0x808080b0)
                    }))
                    .child(listener)
                    .on_mouse_down(MouseButton::Left, move |e, w, cx| {
                        if !w.is_touch_tap() {
                            start.begin(DragSource::Mouse, e.position.y, w, cx);
                        }
                        w.prevent_default();
                        cx.stop_propagation();
                    }),
            );
        }
        let wheel = panel.clone();
        let scroll = move |e: &Wheel, w: &mut Window, cx: &mut App| {
            let d = e.delta.pixel_delta(w.line_height());
            if !full && d.y.abs() > d.x.abs() && wheel_session.accepts_input() {
                let step = if d.y < px(0.) { Step::Up } else { Step::Down };
                wheel.step(step, available, w, cx);
            }
            cx.stop_propagation();
        };
        #[cfg(gpui_accesskit)]
        let face = face.on_scroll(scroll);
        #[cfg(not(gpui_accesskit))]
        let face = face.on_scroll_wheel(scroll);
        let tap = panel.clone();
        let outside = panel.clone();
        let root = div()
            .id(id)
            .relative()
            .size_full()
            .occlude()
            .track_focus(&scope)
            .when(!full, |el| el.overflow_hidden())
            .child(
                div()
                    .absolute()
                    .inset_0()
                    .bg(rgba(0x18243500 | (102. * frame.backdrop).round() as u32))
                    .child(
                        backdrop.taps(!full && panel.interactive, move |w, cx| tap.cancel(w, cx)),
                    )
                    .on_mouse_down(MouseButton::Left, move |_, w, cx| {
                        w.prevent_default();
                        cx.stop_propagation();
                        if !w.is_touch_tap()
                            && !full
                            && outside.interactive
                            && outside_session.accepts_input()
                        {
                            outside.cancel(w, cx);
                        }
                    }),
            );
        #[cfg(gpui_accesskit)]
        let root = root
            .role(gpui::Role::Dialog)
            .aria_label(panel.label.clone());
        #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
        let root = {
            use crate::windows_access::*;
            let mut node = Node::new(Role::Dialog);
            node.set_modal();
            node.set_label(panel.label.to_string());
            root.child(control(
                Some(dialog_id),
                None,
                node,
                Some(scope.clone()),
                |_, _, _| {},
            ))
        };
        // Paint the dialog before its body so a nested modal wins.
        let root = root.child(face).when(closing, |root| {
            root.child(div().absolute().inset_0().occlude())
        });
        let _ = &panel.label;
        root.on_key_down(move |event: &KeyDownEvent, w, cx| {
            if !keys.accepts_input() {
                cx.stop_propagation();
                return;
            }
            let key = &event.keystroke;
            let mut mods = key.modifiers;
            if key.key == "tab" {
                mods.shift = false;
            }
            if mods != Default::default() {
                return;
            }
            match key.key.as_str() {
                "escape" => {
                    if !event.is_held {
                        if matches!(keys.travel.get(), Travel::Drag { .. }) {
                            keys.settle();
                            w.refresh();
                        } else if panel.interactive {
                            panel.cancel(w, cx);
                        }
                    }
                }
                "tab" => {
                    if let Some(current) = w.focused(cx) {
                        let order = snapshot(&current, w);
                        let mut inside = order
                            .iter()
                            .filter_map(|h| h.upgrade())
                            .filter(|h| scope.contains(h, w) || (*h == scope && !full));
                        let next = if key.modifiers.shift {
                            inside.next_back()
                        } else {
                            inside.next()
                        };
                        if let Some(next) = next {
                            focus(&next, w, cx);
                        }
                    }
                }
                key if !full && scope.is_focused(w) => {
                    let step = match key {
                        "up" => Step::Up,
                        "down" => Step::Down,
                        "home" => Step::Minimum,
                        "end" => Step::Maximum,
                        _ => return,
                    };
                    panel.step(step, available, w, cx)
                }
                _ => return,
            }
            w.prevent_default();
            cx.stop_propagation();
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use GlassPresentationDetent::*;
    use std::time::Duration;

    #[test]
    fn release_keeps_the_committed_id_during_entry_or_after_resize() {
        for source in [DragSource::Mouse, DragSource::Direct] {
            let saved = Height(px(456.));
            let offered = [Height(px(176.)), Large, saved];
            let drag = |start| Travel::Drag {
                source,
                down: px(400.),
                start: px(start),
                y: px(400.),
            };
            let tall = stops(&offered, px(512.));
            assert_eq!(
                drag(126.).released(source, px(400.), &tall, saved, px(512.)),
                Some((px(126.), saved))
            );
            assert_eq!(
                drag(126.).released(source, px(350.), &tall, saved, px(512.)),
                Some((px(176.), offered[0]))
            );
            let short = stops(&offered, px(320.));
            assert_eq!(
                drag(320.).released(source, px(420.), &short, saved, px(320.)),
                Some((px(300.), saved))
            );
        }
    }

    #[test]
    fn cancel_only_plays_after_a_visible_sheet_frame() {
        let start = Instant::now();
        let values = stops(&[Height(px(176.)), Large], px(512.));
        let mut sheet = Transition::new(true, start);
        assert!(!sheet.cancel(start));
        for ms in [0, 10, 20, 21] {
            let now = start + Duration::from_millis(ms);
            sheet.sample(now, false, Travel::Rest, px(176.), &values);
            assert!(!sheet.cancel(now));
        }
        let now = start + Duration::from_millis(60);
        sheet.sample(now, false, Travel::Rest, px(176.), &values);
        assert!(sheet.cancel(now));
        let mut cover = Transition::new(false, start);
        cover.sample(now, false, Travel::Rest, px(512.), &values);
        assert!(!cover.cancel(now));
    }

    #[test]
    fn a_grab_during_entry_keeps_the_grip_even_below_the_first_stop() {
        let t = Instant::now();
        let at = |ms| t + Duration::from_millis(ms);
        let low = px(176.);
        let stops = stops(&[Height(low), Height(px(350.)), Large], px(512.));
        for source in [DragSource::Mouse, DragSource::Direct] {
            for ms in [105, 165, 220] {
                let mut sheet = Transition::new(true, t);
                let opening = sheet.sample(at(ms), false, Travel::Rest, low, &stops);
                let start = opening.visible_height();
                assert!(start > px(GRIP) && start < low);
                let down = px(526.) - start;
                let hold = Travel::Drag {
                    source,
                    down,
                    start,
                    y: down,
                };
                let caught = sheet.sample(at(ms + 5), false, hold, low, &stops);
                assert_eq!(caught.height, low);
                assert!((caught.visible_height() - start).abs() < px(0.001));
                assert!(caught.frame.backdrop >= opening.frame.backdrop);
                let still = sheet.sample(at(410), false, hold, low, &stops);
                assert!(!still.moving);
                assert_eq!(still.visible_height(), caught.visible_height());
                assert_eq!(still.frame.backdrop, 1.);
                let held = hold.moved(source, Some(px(250.))).unwrap();
                let pulled = sheet.sample(at(425), false, held, low, &stops);
                assert!((pulled.visible_height() - px(276.)).abs() < px(0.001));
                assert_eq!(nearest(&stops, pulled.visible_height()), Height(px(350.)));
            }
        }
    }

    #[test]
    fn interrupt_from_displayed_edge_retains_geometry_and_delivers_once() {
        let t = Instant::now();
        let at = |ms| t + Duration::from_millis(ms);
        let low = px(176.);
        let stops = stops(&[Height(low), Large], px(512.));
        let mut sheet = Transition::new(true, t);
        let early = sheet.sample(at(115), false, Travel::Rest, low, &stops);
        assert!(sheet.cancel(at(170)));
        let reverse = sheet.sample(at(170), false, Travel::Rest, px(512.), &stops);
        assert_eq!(early.visible_height(), reverse.visible_height());
        assert_eq!(early.frame.backdrop, reverse.frame.backdrop);
        assert!(sheet.cancel(at(215)));
        let finish = sheet.sample(at(430), false, Travel::Rest, low, &stops);
        assert!(finish.finished && !finish.moving);
        assert_eq!(finish.visible_height(), px(0.));
        assert!(
            !sheet
                .sample(at(500), false, Travel::Rest, low, &stops)
                .finished
        );
    }

    #[test]
    fn stationary_pickup_keeps_the_opening_body_and_does_no_idle_work() {
        let t = Instant::now();
        let at = |ms| t + Duration::from_millis(ms);
        let high = px(456.);
        let values = stops(&[Height(px(176.)), Height(high)], px(512.));
        let mut sheet = Transition::new(true, t);
        for ms in [0, 16] {
            let travel = sheet.settle(px(0.), at(ms));
            assert!(matches!(travel, Travel::Rest));
            let initial = sheet.sample(at(ms), false, travel, high, &values);
            assert_eq!(initial.visible_height(), px(0.));
        }
        let start = sheet
            .sample(at(100), false, Travel::Rest, high, &values)
            .visible_height();
        assert!(start > px(GRIP) && start < px(176.));
        let drag = Travel::Drag {
            source: DragSource::Mouse,
            down: px(400.),
            start,
            y: px(400.),
        };
        let held = sheet.sample(at(420), false, drag, high, &values);
        assert_eq!(held.height, high);
        let travel = sheet.settle(start, at(420));
        for ms in [420, 510, 600] {
            let f = sheet.sample(at(ms), false, travel, high, &values);
            assert!((f.height - high).abs() < px(0.001));
            assert_eq!(f.moving, ms < 600);
        }
        let idle = sheet.settle(high, at(610));
        assert!(!sheet.sample(at(610), false, idle, high, &values).moving);
    }

    #[test]
    fn releasing_below_the_first_stop_returns_without_a_jump() {
        let t = Instant::now();
        let low = px(176.);
        let stops = stops(&[Height(low), Large], px(512.));
        let mut sheet = Transition::new(true, t);
        let settle = Travel::Settle {
            start: px(64.),
            hidden: low - px(64.),
            since: t,
        };
        let first = sheet.sample(t, false, settle, low, &stops);
        assert_eq!(first.height, low);
        assert!((first.visible_height() - px(64.)).abs() < px(0.001));
        let mid = sheet.sample(t + Duration::from_millis(90), false, settle, low, &stops);
        assert_eq!(mid.visible_height(), px(162.));
        let reduced = sheet.sample(t + Duration::from_millis(91), true, settle, low, &stops);
        assert_eq!(reduced.visible_height(), low);
        assert!(!reduced.moving);
        assert!(sheet.cancel(t + Duration::from_millis(92)));
        assert!(
            sheet
                .sample(
                    t + Duration::from_millis(93),
                    true,
                    Travel::Rest,
                    low,
                    &stops
                )
                .finished
        );
    }

    #[test]
    fn resize_merges_and_restores_stops_in_height_order() {
        let values = [
            Large,
            Fraction(0.75),
            Height(px(300.)),
            Medium,
            Fraction(0.5),
        ];
        let compact = stops(&values, px(400.));
        assert_eq!(
            compact,
            [
                (Medium, px(200.)),
                (Fraction(0.75), px(300.)),
                (Large, px(400.))
            ]
        );
        let wide = stops(&values, px(800.));
        assert_eq!(wide[0], (Height(px(300.)), px(300.)));
        assert_eq!(nearest(&wide, px(350.)), Height(px(300.)));
        assert_eq!(nearest(&wide, px(350.25)), Medium);
        assert_eq!(stops(&values, px(20.)).len(), 1);
    }

    #[test]
    fn mounted_stops_reuse_the_list_only_while_the_host_size_matches() {
        let cache = StopCache::default();
        let detents = [Large, Height(px(300.)), Medium];
        let first = cache.resolve(&detents, px(300.));
        assert_eq!(first.len(), 2);
        assert!(Rc::ptr_eq(&first, &cache.resolve(&detents, px(300.))));
        let expanded = cache.resolve(&detents, px(800.));
        assert_eq!(expanded.len(), 3);
        assert_eq!(expanded[0], (Height(px(300.)), px(300.)));
        assert_eq!(first[0], (Medium, px(150.)));
        assert_eq!(cache.resolve(&detents, px(300.)), first);
    }

    #[test]
    fn focused_grip_steps_and_endpoints_preserve_resized_aliases() {
        let height = px(400.);
        let tall = Height(px(456.));
        let values = stops(&[Large, tall, Medium, Height(px(176.))], height);
        assert_eq!(Step::Maximum.next(&values, tall, height), Some(tall));
        assert_eq!(
            Step::Minimum.next(&values, tall, height),
            Some(Height(px(176.)))
        );
        assert_eq!(Step::Down.next(&values, tall, height), Some(Medium));
        assert_eq!(Step::Up.next(&values, Medium, height), Some(Large));
        assert_eq!(Step::Up.next(&values, tall, height), None);
    }

    #[test]
    fn a_drag_keeps_its_source_and_cannot_resume_after_cancellation() {
        let values = stops(
            &[Height(px(120.)), Height(px(240.)), Height(px(360.))],
            px(420.),
        );
        for (source, other) in [
            (DragSource::Direct, DragSource::Mouse),
            (DragSource::Mouse, DragSource::Direct),
        ] {
            let drag = Travel::Drag {
                source,
                down: px(194.),
                start: px(240.),
                y: px(194.),
            };
            let held = drag.moved(source, Some(px(162.))).unwrap();
            let height = |travel: Travel| travel.sample(px(240.), &values, Instant::now(), true).0;
            assert_eq!(height(held), px(272.));
            assert!(held.moved(other, None).is_none());
            assert!(held.moved(other, Some(px(102.))).is_none());
            let finish = held.moved(source, Some(px(102.))).unwrap();
            assert_eq!(nearest(&values, height(finish)), Height(px(360.)));
            let cancel = held.moved(source, None).unwrap();
            assert_eq!(height(cancel), px(240.));
            assert!(cancel.moved(source, Some(px(102.))).is_none());
        }
    }

    #[test]
    fn grabbing_mid_settle_uses_the_painted_height_and_respects_limits() {
        let values = stops(&[Height(px(120.)), Large], px(520.));
        let since = Instant::now();
        let travel = Travel::Settle {
            start: px(120.),
            hidden: px(0.),
            since,
        };
        let sample = |ms, reduced| {
            travel.sample(
                px(520.),
                &values,
                since + Duration::from_millis(ms),
                reduced,
            )
        };
        let (start, moving) = sample(90, false);
        assert!(moving);
        assert_eq!(start, px(470.));
        let grab = |y| {
            Travel::Drag {
                source: DragSource::Direct,
                down: px(50.),
                start,
                y: px(y),
            }
            .sample(px(520.), &values, since, false)
        };
        assert_eq!(grab(50.), (start, false));
        assert_eq!(grab(495.), (px(120.), false));
        assert_eq!(grab(-24.), (px(520.), false));
        assert_eq!(sample(180, false), (px(520.), false));
        assert_eq!(sample(0, true), (px(520.), false));
    }
}

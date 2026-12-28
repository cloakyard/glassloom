//! Date-only selection with one glass backplate, independent paging and
//! one tab stop for the entire grid. Store the selected value in the host.
mod date;
use crate::{GlassButton, GlassLayoutDirection, GlassSurface, focus};
pub use date::{GlassDate, GlassDateRange};
use gpui::{
    App, Axis, Bounds, ElementId, Entity, FocusHandle, HitboxBehavior, KeyDownEvent, Pixels,
    Window, canvas, div, prelude::*, px, rgb,
};
use std::{collections::BTreeSet, rc::Rc};

/// All sizes share the same cursor, selection and keyboard handling.
/// Desktop follows the spacing of a macOS graphical DatePicker.
#[derive(Clone, Copy, Debug, Default, Eq, PartialEq)]
pub enum GlassCalendarSize {
    /// A 308 × 328 pt surface with 30 pt day buttons.
    #[default]
    Large,
    /// A 138 × 148 pt surface for dense desktop panels.
    Desktop,
    /// A 336 × 366 pt surface with 44 pt day and paging targets.
    Touch,
}

struct Layout {
    width: f32,
    height: f32,
    inset: f32,
    top: f32,
    radius: f32,
    heading: f32,
    weekday: f32,
    column: f32,
    row: f32,
    day_button: f32,
    arrow: f32,
    heading_font: f32,
    day_font: f32,
    weekday_font: f32,
}

impl Layout {
    // Linux GPUI snaps each absolute length before flex layout. Seven
    // identical 18.5 pt cells would lose 3.5 pt at 1×. Snap shared edges
    // instead, including the direct-touch area owned by each cell.
    #[cfg(any(target_os = "linux", test))]
    fn desktop_columns(&self, scale: f32, rtl: bool) -> [f32; 7] {
        if (self.column * scale).fract() == 0. {
            return [self.column; 7];
        }
        // The Linux port rounds half-device-pixel ties toward zero.
        let snap = |points: f32| (points * scale - 0.5).ceil();
        let available = snap(self.width) - 2. * snap(self.inset);
        let edge = |i: usize| (available * i as f32 / 7.).round();
        std::array::from_fn(|i| {
            let column = if rtl { 6 - i } else { i };
            (edge(column + 1) - edge(column)) / scale
        })
    }
}

impl GlassCalendarSize {
    /// Space to reserve for this picker, in logical points.
    pub fn extent(self) -> gpui::Size<Pixels> {
        let layout = self.layout();
        gpui::size(px(layout.width), px(layout.height))
    }

    fn layout(self) -> Layout {
        match self {
            Self::Large => Layout {
                width: 308.,
                height: 328.,
                inset: 14.,
                top: 14.,
                radius: 22.,
                heading: 42.,
                weekday: 30.,
                column: 40.,
                row: 38.,
                day_button: 30.,
                arrow: 32.,
                heading_font: 17.,
                day_font: 14.,
                weekday_font: 12.,
            },
            Self::Touch => Layout {
                width: 336.,
                height: 366.,
                heading: 44.,
                column: 44.,
                row: 44.,
                ..Self::Large.layout()
            },
            Self::Desktop => Layout {
                width: 138.,
                height: 148.,
                inset: 4.25,
                top: 2.,
                radius: 6.,
                heading: 18.,
                weekday: 18.,
                column: 18.5,
                row: 18.,
                day_button: 16.,
                arrow: 17.,
                heading_font: 13.,
                day_font: 10.,
                weekday_font: 10.,
            },
        }
    }
}

/// Supply translated labels in Gregorian order. Weekdays begin with Sunday
/// even when the first displayed column is another day.
#[derive(Clone, Copy)]
pub struct GlassCalendarLabels {
    pub months: [&'static str; 12],
    pub short_months: [&'static str; 12],
    pub today: &'static str,
    pub weekdays: [&'static str; 7],
    pub previous: &'static str,
    pub next: &'static str,
}

impl Default for GlassCalendarLabels {
    fn default() -> Self {
        Self {
            months: [
                "January",
                "February",
                "March",
                "April",
                "May",
                "June",
                "July",
                "August",
                "September",
                "October",
                "November",
                "December",
            ],
            short_months: [
                "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
            ],
            today: "Go to today",
            weekdays: ["Su", "Mo", "Tu", "We", "Th", "Fr", "Sa"],
            previous: "Previous month",
            next: "Next month",
        }
    }
}

struct Swipe {
    focus: Option<gpui::WeakFocusHandle>,
    origin: Pixels,
    bounds: Bounds<Pixels>,
    rtl: bool,
    first: u8,
    range: Rc<GlassDateRange>,
}

impl Swipe {
    fn still_focused(&self, w: &Window, cx: &App) -> bool {
        w.is_window_active() && self.focus == w.focused(cx).map(|h| h.downgrade())
    }
}

struct State {
    pending: Option<Swipe>,
    swipe: Option<Swipe>,
    // Preserve the preferred day across Jan 31 → Feb 28 → Mar 31.
    preferred: u8,
    date: GlassDate,
    seed: GlassDate,
    handles: [FocusHandle; 31],
}

impl State {
    fn contact(&self) -> Option<&Swipe> {
        self.swipe.as_ref().or(self.pending.as_ref())
    }

    fn cancel_swipe(&mut self) {
        self.pending = None;
        self.swipe = None;
    }

    fn handle(&self, d: GlassDate) -> &FocusHandle {
        &self.handles[d.day() as usize - 1]
    }
    fn focused(&self, w: &Window) -> Option<GlassDate> {
        self.handles
            .iter()
            .position(|h| h.is_focused(w))
            .map(|i| self.date.at(i as u8 + 1))
            .filter(|d| d.day() <= d.days_in_month())
    }
}

fn navigate(state: &Entity<State>, to: GlassDate, paging: bool, w: &mut Window, cx: &mut App) {
    let handle = state.update(cx, |s, cx| {
        s.cancel_swipe();
        s.date = to;
        if !paging {
            s.preferred = to.day();
        }
        cx.notify();
        s.handle(to).clone()
    });
    focus::focus(&handle, w, cx);
}

// Only the day grid claims horizontal motion. A tap still reaches its day
// button and a vertical swipe still belongs to the enclosing scroll view.
fn month_gesture(
    state: Entity<State>,
    range: Rc<GlassDateRange>,
    rtl: bool,
    first: u8,
) -> impl IntoElement {
    use crate::touch::{self, Capture, Drag};
    canvas(
        |bounds, w, _| w.insert_hitbox(bounds, HitboxBehavior::Normal),
        move |bounds, hit, w, cx| {
            if state.read(cx).contact().is_some_and(|swipe| {
                !swipe.still_focused(w, cx)
                    || swipe.bounds != bounds
                    || swipe.rtl != rtl
                    || swipe.first != first
                    || swipe.range != range
            }) {
                state.update(cx, |s, _| s.cancel_swipe());
            }
            let targets = [hit];
            let initial = range.clone();
            touch::watch_drag(
                w,
                &targets,
                &state,
                |s| &mut s.pending,
                move |at, w, cx| Swipe {
                    focus: w.focused(cx).map(|h| h.downgrade()),
                    origin: at.x,
                    bounds,
                    rtl,
                    first,
                    range: initial.clone(),
                },
            );
            touch::on_drag(
                w,
                Axis::Horizontal,
                targets,
                state,
                |s| {
                    if s.swipe.is_some() {
                        Capture::Tracking
                    } else if s.pending.is_some() {
                        Capture::Available
                    } else {
                        Capture::Blocked
                    }
                },
                move |target, drag, w, cx| match drag {
                    Drag::Start { .. } => target.update(cx, |s, cx| {
                        s.swipe = s.pending.take().filter(|swipe| swipe.still_focused(w, cx));
                    }),
                    Drag::Move(_) => {}
                    Drag::Cancel => target.update(cx, |s, _| s.cancel_swipe()),
                    Drag::End(at) => {
                        let next = target.update(cx, |s, cx| {
                            let swipe = s.swipe.take()?;
                            if !swipe.still_focused(w, cx) {
                                return None;
                            }
                            let dx = at - swipe.origin;
                            // Match the Web grid at both calendar sizes. Decide
                            // on release so a reversal can abandon the page.
                            if dx.abs() < px(32.).max(bounds.size.width * 0.18) {
                                return None;
                            }
                            let forward = (dx < px(0.)) != rtl;
                            range.page(s.date, s.preferred, if forward { 1 } else { -1 })
                        });
                        if let Some(to) = next {
                            navigate(target, to, true, w, cx);
                        }
                    }
                },
            );
        },
    )
    .absolute()
    .size_full()
}

type Choose = Rc<dyn Fn(GlassDate, &mut Window, &mut App)>;

/// A graphical date grid. Use [GlassDatePicker] for a required date
/// or [GlassMultiDatePicker] for a set. Keep the ID stable across renders.
#[derive(IntoElement)]
pub struct GlassCalendarPicker<S: 'static> {
    id: ElementId,
    seed: GlassDate,
    selection: Rc<S>,
    selected: fn(&S, GlassDate) -> bool,
    choose: Choose,
    range: GlassDateRange,
    first: u8,
    swipe: bool,
    direction: GlassLayoutDirection,
    labels: GlassCalendarLabels,
    size: GlassCalendarSize,
    strength: f32,
    opaque: bool,
    disabled: bool,
    today: Option<GlassDate>,
}

/// Selecting another day replaces the date. Paging alone never commits.
pub type GlassDatePicker = GlassCalendarPicker<GlassDate>;
/// Selecting a day toggles its membership, including across month boundaries.
pub type GlassMultiDatePicker = GlassCalendarPicker<BTreeSet<GlassDate>>;

impl GlassDatePicker {
    pub fn new(
        id: impl Into<ElementId>,
        selection: GlassDate,
        change: impl Fn(GlassDate, &mut Window, &mut App) + 'static,
    ) -> Self {
        Self::build(
            id,
            selection,
            Rc::new(selection),
            |v, d| *v == d,
            Rc::new(move |d, w, cx| {
                if d != selection {
                    change(d, w, cx)
                }
            }),
        )
    }
}

impl GlassMultiDatePicker {
    /// A change to `initial` reveals that day. Keep it fixed to retain
    /// the current page while the selection changes.
    pub fn new(
        id: impl Into<ElementId>,
        initial: GlassDate,
        dates: BTreeSet<GlassDate>,
        change: impl Fn(BTreeSet<GlassDate>, &mut Window, &mut App) + 'static,
    ) -> Self {
        let dates = Rc::new(dates);
        Self::build(
            id,
            initial,
            dates.clone(),
            |v, d| v.contains(&d),
            Rc::new(move |d, w, cx| {
                let mut next = (*dates).clone();
                if !next.remove(&d) {
                    next.insert(d);
                }
                change(next, w, cx)
            }),
        )
    }
}

impl<S> GlassCalendarPicker<S> {
    fn build(
        id: impl Into<ElementId>,
        seed: GlassDate,
        selection: Rc<S>,
        selected: fn(&S, GlassDate) -> bool,
        choose: Choose,
    ) -> Self {
        Self {
            id: id.into(),
            seed,
            selection,
            selected,
            choose,
            range: Default::default(),
            first: 0,
            swipe: true,
            direction: Default::default(),
            labels: Default::default(),
            size: GlassCalendarSize::Large,
            strength: 0.5,
            opaque: false,
            disabled: false,
            today: None,
        }
    }
    /// Resize in place without changing focus, the displayed month or selection.
    pub fn size(mut self, size: GlassCalendarSize) -> Self {
        self.size = size;
        self
    }
    pub fn range(mut self, value: GlassDateRange) -> Self {
        self.range = value;
        self
    }
    /// Enable horizontal month swipes on the day grid (on by default).
    /// Disable this inside a horizontally scrolling or paged container.
    /// Paging moves focus and never changes the selected dates.
    pub fn swipe_to_page(mut self, enabled: bool) -> Self {
        self.swipe = enabled;
        self
    }

    /// The first logical weekday, with 0 for Sunday and 1 for Monday.
    pub fn first_weekday(mut self, value: u8) -> Self {
        self.first = value % 7;
        self
    }
    pub fn labels(mut self, labels: GlassCalendarLabels) -> Self {
        self.labels = labels;
        self
    }
    pub fn layout_direction(mut self, direction: GlassLayoutDirection) -> Self {
        self.direction = direction;
        self
    }
    /// The host chooses the local day. No implicit time zone conversion.
    /// In Desktop size, the header dot moves focus to this day without selecting it.
    pub fn today(mut self, date: GlassDate) -> Self {
        self.today = Some(date);
        self
    }
    pub fn strength(mut self, strength: f32) -> Self {
        self.strength = strength;
        self
    }
    pub fn opaque(mut self, opaque: bool) -> Self {
        self.opaque = opaque;
        self
    }
    pub fn disabled(mut self, disabled: bool) -> Self {
        self.disabled = disabled;
        self
    }
}

impl<S> RenderOnce for GlassCalendarPicker<S> {
    fn render(self, w: &mut Window, cx: &mut App) -> impl IntoElement {
        let state = w.use_keyed_state(self.id.clone(), cx, |_, cx| State {
            date: self.seed,
            pending: None,
            swipe: None,
            seed: self.seed,
            preferred: self.seed.day(),
            handles: std::array::from_fn(|_| cx.focus_handle()),
        });
        let range = Rc::new(self.range);
        let seed_changed = state.read(cx).seed != self.seed;
        let wanted = if seed_changed {
            self.seed
        } else {
            state.read(cx).date
        };
        let active = range.initial(wanted);
        let date = active.unwrap_or(wanted);
        let disabled = self.disabled || active.is_none();
        let prior = state
            .read(cx)
            .handles
            .iter()
            .find(|h| h.is_focused(w))
            .cloned();
        if (seed_changed || disabled || !self.swipe) && state.read(cx).contact().is_some() {
            state.update(cx, |s, _| s.cancel_swipe());
        }
        if seed_changed || date != state.read(cx).date {
            state.update(cx, |s, _| {
                s.seed = self.seed;
                s.date = date;
                s.preferred = date.day();
            });
            if !disabled && prior.is_some() {
                let active = state.read(cx).handle(date).clone();
                focus::focus(&active, w, cx);
            }
        }
        if disabled && let Some(f) = prior {
            focus::leave_disabled(&f, w, cx);
        }
        let rtl = self.direction.is_rtl();
        let small = self.size == GlassCalendarSize::Desktop;
        let layout = self.size.layout();
        let columns = [layout.column; 7];
        #[cfg(target_os = "linux")]
        let columns = if small {
            layout.desktop_columns(w.scale_factor(), rtl)
        } else {
            columns
        };
        let (glass, ink) = GlassSurface::at_strength(self.strength, px(layout.radius))
            .opaque(self.opaque)
            .with_adaptive_foreground(w);
        let month = self.labels.months[date.month() as usize - 1];
        let heading = if small {
            self.labels.short_months[date.month() as usize - 1]
        } else {
            month
        };
        let nav_button = |id: &'static str,
                          description: &'static str,
                          glyph: &'static str,
                          target: Option<GlassDate>,
                          paging| {
            let state = state.clone();
            let button = GlassButton::new(id, description, move |w, cx| {
                if let Some(to) = target {
                    navigate(&state, to, paging, w, cx);
                }
            })
            .disabled(target.is_none())
            .on_shared_circle(px(layout.arrow))
            .content(
                div()
                    .text_size(px(if small { 12. } else { 23. }))
                    .text_color(ink)
                    .when(target.is_none(), |d| d.opacity(0.3))
                    .child(glyph),
            );
            if self.size == GlassCalendarSize::Touch {
                button
                    .in_touch_target(gpui::size(px(44.), px(44.)))
                    .into_any_element()
            } else {
                button.into_any_element()
            }
        };
        let arrow = |forward: bool| {
            let target = if disabled {
                None
            } else {
                range.page(date, state.read(cx).preferred, if forward { 1 } else { -1 })
            };
            let (id, description) = if forward {
                ("next", self.labels.next)
            } else {
                ("previous", self.labels.previous)
            };
            nav_button(
                id,
                description,
                if forward != rtl { "›" } else { "‹" },
                target,
                true,
            )
        };
        let row = || {
            div()
                .flex_none()
                .w_full()
                .flex()
                .items_center()
                .when(rtl, |d| d.flex_row_reverse())
        };
        let mut face = div()
            .id(self.id)
            .relative()
            .flex_none()
            .w(px(layout.width))
            .h(px(layout.height))
            .flex()
            .flex_col()
            .px(px(layout.inset))
            .py(px(layout.top))
            .text_color(ink)
            .child(glass)
            .child(
                row()
                    .h(px(layout.heading))
                    .child(
                        div()
                            .when(!small, |d| d.px(px(6.)))
                            .flex_1()
                            .min_w_0()
                            .truncate()
                            .text_size(px(layout.heading_font))
                            .font_weight(gpui::FontWeight::SEMIBOLD)
                            .when(rtl, |d| d.text_right())
                            .child(format!("{heading} {}", date.year())),
                    )
                    .child(arrow(false))
                    .when_some(self.today.filter(|_| small), |d, today| {
                        let target = (!disabled && range.contains(today)).then_some(today);
                        d.child(nav_button("today", self.labels.today, "•", target, false))
                    })
                    .child(arrow(true)),
            )
            .child(
                row()
                    .h(px(layout.weekday))
                    .text_size(px(layout.weekday_font))
                    .opacity(0.72)
                    .children((0..7).map(|i| {
                        div()
                            .w(px(columns[i]))
                            .text_center()
                            .child(self.labels.weekdays[(self.first as usize + i) % 7])
                    })),
            );
        let offset = (7 + date.at(1).weekday() - self.first) % 7;
        let choose = self.choose;
        let mut grid = div().flex().flex_col();
        for week in 0..6 {
            let mut line = row().h(px(layout.row));
            for i in 0..7 {
                let width = px(columns[i as usize]);
                let mut cell = div().w(width).flex_none().flex().justify_center();
                let n = week * 7 + i + 1;
                if n > offset && n - offset <= date.days_in_month() {
                    let d = date.at(n - offset);
                    let selected = (self.selected)(&self.selection, d);
                    let available = !disabled && range.contains(d);
                    let handle = state.read(cx).handle(d).clone();
                    let s = state.clone();
                    let act = choose.clone();
                    let label = format!("{month} {}, {}", d.day(), d.year());
                    let text = div()
                        .text_size(px(layout.day_font))
                        .text_color(if selected { rgb(0xffffff) } else { ink })
                        .when(!available, |v| v.opacity(0.4))
                        .child(d.day().to_string());
                    cell = cell.child(
                        GlassButton::toggle(
                            ("day", d.cell_id()),
                            label,
                            selected,
                            move |_, w, cx| {
                                navigate(&s, d, false, w, cx);
                                act(d, w, cx)
                            },
                        )
                        .track_focus(&handle)
                        .grid_stop(d == date)
                        .when(small, |button| {
                            button.compact().on_shared_surface(gpui::size(
                                px(layout.day_button),
                                px(layout.day_button),
                            ))
                        })
                        .when(!small, |button| {
                            button.on_shared_circle(px(layout.day_button))
                        })
                        .disabled(!available)
                        .content(
                            div()
                                .size(px(layout.day_button))
                                .flex()
                                .items_center()
                                .justify_center()
                                .rounded_full()
                                .when(self.today == Some(d), |v| {
                                    v.border_1().border_color(if selected {
                                        rgb(0xffffff)
                                    } else {
                                        ink
                                    })
                                })
                                .child(text),
                        )
                        .in_touch_target(gpui::size(width, px(layout.row))),
                    );
                } else if small {
                    // Show neighboring dates as context only. They cannot
                    // receive input and never appear as additional day buttons.
                    let shift = i32::from(n) - i32::from(offset) - 1;
                    if let Some(nearby) = date.at(1).checked_add_days(shift) {
                        cell = cell
                            .opacity(0.25)
                            .text_size(px(layout.day_font))
                            .child(nearby.day().to_string());
                    }
                }
                line = line.child(cell);
            }
            grid = grid.child(line);
        }
        if !disabled {
            if self.swipe {
                grid = grid.relative().child(month_gesture(
                    state.clone(),
                    range.clone(),
                    rtl,
                    self.first,
                ));
            }
            grid = grid.on_key_down(move |e: &KeyDownEvent, w, cx| {
                let key = &e.keystroke;
                if key.key == "escape" {
                    // An unclaimed offer does not own the key.
                    let claimed = state.read(cx).swipe.is_some();
                    state.update(cx, |s, _| s.cancel_swipe());
                    if claimed {
                        w.prevent_default();
                        cx.stop_propagation();
                    }
                    return;
                }
                let mut mods = key.modifiers;
                let shift = mods.shift;
                mods.shift = false;
                let paging = matches!(key.key.as_str(), "pageup" | "pagedown");
                if mods != Default::default() || shift && !paging {
                    return;
                }
                let Some(from) = state.read(cx).focused(w) else {
                    return;
                };
                let offset = if rtl { -1 } else { 1 };
                let step = |by| from.checked_add_days(by).and_then(|d| range.next(d, by));
                let next = match key.key.as_str() {
                    "left" => step(-offset),
                    "right" => step(offset),
                    "up" => step(-7),
                    "down" => step(7),
                    "home" => range.month_edge(from, false),
                    "end" => range.month_edge(from, true),
                    "pageup" | "pagedown" => {
                        let delta = if key.key == "pageup" { -1 } else { 1 };
                        range.page(
                            from,
                            state.read(cx).preferred,
                            if shift { 12 * delta } else { delta },
                        )
                    }
                    "enter" => {
                        if !e.is_held && range.contains(from) {
                            navigate(&state, from, false, w, cx);
                            choose(from, w, cx);
                        }
                        None
                    }
                    _ => return,
                };
                if let Some(to) = next {
                    navigate(&state, to, paging, w, cx);
                }
                w.prevent_default();
                cx.stop_propagation();
            });
        }
        face = face.child(grid);
        face
    }
}

#[cfg(test)]
mod tests {
    use super::GlassCalendarSize;

    #[test]
    fn linux_desktop_cells_share_boundaries_in_both_directions() {
        let layout = GlassCalendarSize::Desktop.layout();
        assert_eq!(
            layout.desktop_columns(1., false),
            [19., 18., 19., 18., 19., 18., 19.]
        );
        assert_eq!(layout.desktop_columns(2., false), [18.5; 7]);
        for (scale, inner) in [(1., 130.), (1.25, 162.), (1.5, 195.), (1.75, 227.)] {
            let columns = layout.desktop_columns(scale, false);
            let mut mirrored = layout.desktop_columns(scale, true);
            mirrored.reverse();
            assert_eq!(columns, mirrored);
            let mut x = 0.;
            for (i, width) in columns.into_iter().enumerate() {
                let physical = width * scale;
                assert!((physical - physical.round()).abs() < 0.001);
                x += physical.round();
                assert!((x - (i + 1) as f32 * inner / 7.).abs() <= 0.5);
            }
            assert_eq!(x, inner);
        }
    }
}

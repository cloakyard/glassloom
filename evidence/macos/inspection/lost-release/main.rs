//! Exercise GPUI capture and bubble delivery without a frame between inputs.
use glassloom::{
    GlassLayoutDirection, GlassSplitView, GlassTable, GlassTableColumn, GlassTableData,
    GlassTableRow, GlassTableState,
};
use gpui::{
    AnyWindowHandle, App, Application, Bounds, Context, MouseButton, MouseDownEvent,
    MouseMoveEvent, MouseUpEvent, PlatformInput, Render, Window, WindowBounds, WindowOptions, div,
    point, prelude::*, px, size,
};
use std::{cell::RefCell, rc::Rc};

#[derive(Clone, Copy, Debug)]
enum Trial {
    Horizontal,
    Mirrored,
    Vertical,
    Row,
}

#[derive(Debug, PartialEq)]
enum Commit {
    Resize(f32),
    Move(usize, Option<usize>),
}

#[derive(Default)]
struct Events {
    selected: Option<usize>,
    commits: Vec<Commit>,
}

struct View {
    trial: Trial,
    events: Rc<RefCell<Events>>,
}

impl Render for View {
    fn render(&mut self, _: &mut Window, _: &mut Context<Self>) -> impl IntoElement {
        let log = self.events.clone();
        let split = match self.trial {
            Trial::Horizontal => GlassSplitView::horizontal("split", div(), div()),
            Trial::Mirrored => GlassSplitView::horizontal("split", div(), div())
                .layout_direction(GlassLayoutDirection::RightToLeft),
            Trial::Vertical => GlassSplitView::vertical("split", div(), div()),
            Trial::Row => {
                let data = GlassTableData::new(
                    [GlassTableColumn::new("t", "Title", px(240.))],
                    (1..=12).map(GlassTableRow::new),
                );
                let selection = log.clone();
                return GlassTable::new(
                    "table",
                    "Songs",
                    &data,
                    &GlassTableState::default(),
                    move |s, _, _| selection.borrow_mut().selected = s.current(),
                )
                .on_move(move |op, _, _| {
                    log.borrow_mut()
                        .commits
                        .push(Commit::Move(op.row, op.before));
                })
                .into_any_element();
            }
        };
        split
            .on_resize(move |p, _, _| {
                log.borrow_mut().commits.push(Commit::Resize(f32::from(p)));
            })
            .into_any_element()
    }
}

fn exercise(trial: Trial, cx: &mut App) -> bool {
    let p = |x, y| point(px(x), px(y));
    let (start, end, expected) = match trial {
        Trial::Horizontal => (p(300., 50.), p(360., 50.), Commit::Resize(359.5)),
        Trial::Mirrored => (p(300., 50.), p(360., 50.), Commit::Resize(239.5)),
        Trial::Vertical => (p(90., 150.), p(90., 210.), Commit::Resize(209.5)),
        Trial::Row => (p(70., 45.), p(70., 139.), Commit::Move(1, Some(5))),
    };
    let events = Rc::new(RefCell::new(Events::default()));
    let log = events.clone();
    let bounds = Bounds::new(p(32., 32.), size(px(600.), px(300.)));
    let handle = cx
        .open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                show: false,
                focus: false,
                titlebar: None,
                ..Default::default()
            },
            move |_, cx| cx.new(|_| View { trial, events: log }),
        )
        .unwrap();

    AnyWindowHandle::from(handle)
        .update(cx, |_, w, cx| {
            w.draw(cx).clear();
            let down = |position| {
                PlatformInput::MouseDown(MouseDownEvent {
                    button: MouseButton::Left,
                    position,
                    click_count: 1,
                    ..Default::default()
                })
            };
            let drag = |position| {
                PlatformInput::MouseMove(MouseMoveEvent {
                    pressed_button: Some(MouseButton::Left),
                    position,
                    ..Default::default()
                })
            };
            let up = |position| {
                PlatformInput::MouseUp(MouseUpEvent {
                    button: MouseButton::Left,
                    position,
                    click_count: 1,
                    ..Default::default()
                })
            };
            let selected = matches!(trial, Trial::Row).then_some(1);
            let first = !w.dispatch_event(down(start), cx).propagate;
            w.dispatch_event(drag(end), cx);
            let preview = events.borrow().commits.is_empty();
            // No button-up or unpressed movement. The new press hits blank space
            // while its release happens to be at a valid drop location.
            let missed = w.dispatch_event(down(p(580., 280.)), cx).propagate;
            w.dispatch_event(up(end), cx);
            let cancelled =
                events.borrow().commits.is_empty() && events.borrow().selected == selected;
            let retry = !w.dispatch_event(down(start), cx).propagate;
            w.dispatch_event(drag(end), cx);
            w.dispatch_event(up(end), cx);
            w.dispatch_event(up(end), cx);
            let log = events.borrow();
            println!(
                "{trial:?}: cancelled={cancelled}, selection={:?}, commits={:?}",
                log.selected, log.commits
            );
            first
                && preview
                && missed
                && cancelled
                && retry
                && log.selected == selected
                && log.commits == [expected]
        })
        .unwrap()
}

fn main() {
    Application::new().run(|cx: &mut App| {
        let mut passed = true;
        for trial in [
            Trial::Horizontal,
            Trial::Mirrored,
            Trial::Vertical,
            Trial::Row,
        ] {
            passed &= exercise(trial, cx);
        }
        if !passed {
            std::process::exit(1);
        }
        cx.quit();
    });
}

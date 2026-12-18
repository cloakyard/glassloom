//! Request the next client size only after the preceding toolbar was painted.
use super::*;
use std::{cell::RefCell, rc::Rc};

#[derive(Clone)]
pub(super) struct Sweep {
    root: FocusHandle,
    next: FocusHandle,
    share: FocusHandle,
    pub(super) more: FocusHandle,
    state: Rc<RefCell<Recording>>,
    observe_only: bool,
}

#[derive(Default)]
struct Recording {
    index: usize,
    pending: bool,
    painted: Vec<(&'static str, f32)>,
}

const HIGH: usize = 552;
const LOW: usize = 350;
const LENGTH: usize = (HIGH - LOW) * 2 + 1;

const HOST: usize = LENGTH * 2;
// Repeat the native AX experiment with a persistent window root as the fallback.
const WINDOW_WIDTHS: [usize; 8] = [640, 360, 520, 640, 640, 520, 360, 640];

fn width(i: usize) -> usize {
    if i >= HOST {
        WINDOW_WIDTHS[i - HOST]
    } else {
        LOW + (i % LENGTH).abs_diff(HIGH - LOW)
    }
}

impl Places {
    pub fn resize_study(w: &mut Window, cx: &mut Context<Self>, observe_only: bool) -> Self {
        let mut view = Self::focus_study(w, cx);
        let handles = view.study.as_ref().unwrap();
        view.pane = None;
        view.sweep = Some(Sweep {
            root: view.root.clone(),
            next: handles.next.clone(),
            share: handles.share.clone(),
            more: cx.focus_handle(),
            state: Default::default(),
            observe_only,
        });
        if observe_only {
            // External input owns the window size. Never request another
            // frame to help the compositor finish a resize.
            focus(&handles.share, w, cx);
        } else {
            w.on_next_frame(|w, _| w.resize(size(px(HIGH as f32), px(280.))));
        }
        view
    }
}

impl Sweep {
    pub(super) fn use_window_root(&self) -> bool {
        self.state.borrow().index >= HOST
    }

    pub(super) fn icon(&self, label: &'static str, x: f32) {
        self.state.borrow_mut().painted.push((label, x));
    }

    pub(super) fn finish_frame(self) -> impl IntoElement {
        canvas(
            |_, _, _| (),
            move |_, _, w, _| {
                let mut state = self.state.borrow_mut();
                let icons = std::mem::take(&mut state.painted);
                let i = state.index;
                let actual = f32::from(w.viewport_size().width);
                if !self.observe_only && (state.pending || actual != width(i) as f32) {
                    return;
                }
                let focused = [
                    ("Next", &self.next),
                    ("Share", &self.share),
                    ("More", &self.more),
                    ("Window", &self.root),
                ]
                .into_iter()
                .find(|(_, h)| h.is_focused(w))
                .map_or("none", |(name, _)| name);
                if self.observe_only {
                    use std::io::Write;
                    let mut line = format!("edge {actual} {focused}");
                    for (label, x) in icons {
                        line.push_str(&format!(" {label}={x}"));
                    }
                    println!("{line}");
                    // A focus handle can be set before the native window
                    // becomes key. The ring is painted only in an active window.
                    #[cfg(target_os = "macos")]
                    if w.is_window_active() && actual == 640. && focused == "Share" {
                        println!("edge-active 640 Share");
                    }
                    let _ = std::io::stdout().flush();
                    return;
                }
                let target = if i >= HOST {
                    "Host"
                } else if i < LENGTH {
                    "Next"
                } else {
                    "Share"
                };
                print!("frame {i} {actual} {target} {focused}");
                for (label, x) in icons {
                    print!(" {label}={x}");
                }
                println!();
                state.pending = true;
                drop(state);
                w.on_next_frame(move |w, cx| {
                    let mut state = self.state.borrow_mut();
                    // A compositor can request another paint while the app
                    // shuts down. Keep the last sample marked as recorded.
                    if state.index + 1 == HOST + WINDOW_WIDTHS.len() {
                        drop(state);
                        cx.quit();
                        return;
                    }
                    state.pending = false;
                    state.index += 1;
                    let i = state.index;
                    drop(state);
                    if i == HOST {
                        focus(&self.next, w, cx);
                    } else if i == LENGTH || i == HOST + 4 {
                        focus(&self.share, w, cx);
                    }
                    if width(i) == width(i - 1) {
                        w.refresh();
                    } else {
                        w.resize(size(px(width(i) as f32), px(280.)));
                    }
                });
            },
        )
        .absolute()
        .size_0()
    }
}

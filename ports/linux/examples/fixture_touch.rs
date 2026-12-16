//! Drive the actual GPUI recognizer and GlassSplitView in a Wayland window.
//! Only the compositor's contact stream is simulated.
#[path = "../renderer/wayland_touch.rs"]
mod wayland_touch;

use glassloom::{GlassSplitView, gpui::*};
use std::{
    cell::{Cell, RefCell},
    rc::Rc,
};
use wayland_touch::Contacts;

#[derive(Clone, Default)]
struct Record {
    sizes: Rc<Cell<[i32; 2]>>,
    commits: Rc<RefCell<Vec<(usize, i32)>>>,
}

struct Scene(Record);

impl Render for Scene {
    fn render(&mut self, _: &mut Window, _: &mut Context<Self>) -> impl IntoElement {
        let pane = |axis: usize| {
            let sizes = self.0.sizes.clone();
            canvas(
                |_, _, _| (),
                move |bounds, _, _, _| {
                    let mut next = sizes.get();
                    let size = if axis == 0 {
                        bounds.size.width
                    } else {
                        bounds.size.height
                    };
                    next[axis] = f32::from(size).round() as i32;
                    sizes.set(next);
                },
            )
            .size_full()
        };
        let observe = |axis| {
            let commits = self.0.commits.clone();
            move |value: Pixels, _: &mut Window, _: &mut App| {
                commits
                    .borrow_mut()
                    .push((axis, f32::from(value).round() as i32));
            }
        };
        let detail = GlassSplitView::vertical("preview", pane(1), div())
            .minimums(px(48.), px(64.))
            .initial_size(px(96.))
            .on_resize(observe(1));
        div().w(px(400.)).h(px(208.)).child(
            GlassSplitView::horizontal("list", pane(0), detail)
                .minimums(px(88.), px(112.))
                .initial_size(px(160.))
                .on_resize(observe(0)),
        )
    }
}

fn replay(w: &mut Window, record: Record, mut contacts: Contacts<u8>, step: usize) {
    w.on_next_frame(move |w, cx| {
        let mut send = |input: Option<(u8, TouchEvent)>| {
            let (surface, event) = input.expect("missing contact");
            assert_eq!(surface, 1);
            w.dispatch_event(PlatformInput::Touch(event), cx);
        };
        let sizes = record.sizes.get();
        eprintln!(
            "step {step} painted {sizes:?} committed {:?}",
            record.commits.borrow()
        );
        match step {
            0 => {
                assert_eq!(sizes, [160, 96]);
                // Start inside the extended grip, reverse from the trailing limit.
                send(contacts.down(3, 1, 179., 104.));
                send(contacts.motion(3, 350., 104.));
            }
            1 => {
                assert_eq!(sizes, [287, 96]);
                assert!(record.commits.borrow().is_empty());
                send(contacts.motion(3, 209., 104.));
            }
            2 => {
                assert_eq!(sizes, [190, 96]);
                send(contacts.down(8, 2, 12., 12.));
                assert!(contacts.up(3).is_none());
                assert!(contacts.up(8).is_none());
            }
            3 => {
                assert_eq!(sizes, [160, 96]);
                assert!(record.commits.borrow().is_empty());
                send(contacts.down(3, 1, 160., 104.));
                send(contacts.motion(3, 200., 104.));
                send(contacts.up(3));
            }
            4 => {
                assert_eq!(sizes, [200, 96]);
                assert_eq!(*record.commits.borrow(), [(0, 200)]);
                send(contacts.down(1, 1, 300., 114.));
                send(contacts.motion(1, 300., 150.));
            }
            5 => {
                assert_eq!(sizes, [200, 132]);
                send(contacts.cancel());
                assert!(contacts.up(1).is_none());
            }
            6 => {
                assert_eq!(sizes, [200, 96]);
                send(contacts.down(1, 1, 300., 96.));
                send(contacts.motion(1, 300., 78.));
                send(contacts.up(1));
            }
            7 => {
                assert_eq!(sizes, [200, 78]);
                // The adjacent pane outside the grip must not start a resize.
                send(contacts.down(1, 1, 228., 104.));
                send(contacts.motion(1, 251., 104.));
                send(contacts.up(1));
            }
            _ => {
                assert_eq!(sizes, [200, 78]);
                assert_eq!(*record.commits.borrow(), [(0, 200), (1, 78)]);
                println!(
                    "{}",
                    serde_json::json!({"scale":w.scale_factor(),"sizes":sizes,
                    "commits":*record.commits.borrow(),"frames":step+1})
                );
                cx.quit();
                return;
            }
        }
        w.refresh();
        // Wait through a draw before reading the new pane bounds.
        w.on_next_frame(move |w, _| replay(w, record, contacts, step + 1));
    });
}

fn main() {
    Application::with_platform(gpui_linux::current_platform(false)).run(|cx| {
        cx.open_window(WindowOptions::default(), |w, cx| {
            w.set_window_title("Glassloom contact replay");
            let record = Record::default();
            let observations = record.clone();
            w.on_next_frame(move |w, _| replay(w, observations, Contacts::new(), 0));
            cx.new(|_| Scene(record))
        })
        .detach_and_log_err(cx);
        cx.activate(true);
    });
}

//! Drive the public sidebar and the six-level SwiftUI outline fixture.
mod control_replay;
mod scene {
    include!("sidebar/scene.rs");

    impl Library {
        pub fn report(&self) -> serde_json::Value {
            serde_json::json!({"selection":self.state.selection,"favorites":self.favorites,
                "inbox":self.inbox, "expanded":([3,6,7].map(|id|self.state.is_expanded(id)))})
        }
    }

    // Same six levels, one leaf and a root sibling as SidebarReference.swift.
    pub struct Deep(pub GlassListState);
    impl Deep {
        pub fn report(&self) -> serde_json::Value {
            serde_json::json!({"selection":self.0.selection,
                "expanded":([1,2,3,4,5,6].map(|id|self.0.is_expanded(id)))})
        }
    }
    impl Render for Deep {
        fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
            let item = |id: usize, name: String| {
                GlassListRow::new(id, name).marker(rgb(0xf22900 + id as u32 * 23))
            };
            let mut child = item(7, "Leaf".into());
            for id in (1..=6).rev() {
                child = item(id, format!("Level {id}")).children([child]);
            }
            let owner = cx.weak_entity();
            let folders = GlassList::new("folders", &self.0, move |next, _, cx| {
                let _ = owner.update(cx, |view, cx| {
                    view.0 = next;
                    cx.notify();
                });
            })
            .size(px(248.), px(192.))
            .section(GlassListSection::new("Library").rows([child, item(8, "Notes".into())]));
            div().size_full().bg(rgb(0x1a3852)).child(folders)
        }
    }
}

fn main() {
    let height: f32 = std::env::args().nth(3).unwrap().parse().unwrap();
    if height == 192. {
        control_replay::replay(
            520.,
            height,
            |_, _| scene::Deep(glassloom::GlassListState::new(Some(1))),
            scene::Deep::report,
        );
    } else {
        control_replay::replay(
            520.,
            height,
            |w, cx| scene::Library::new(true, w, cx),
            scene::Library::report,
        );
    }
}

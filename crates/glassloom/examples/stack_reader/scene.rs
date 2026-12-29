// The hidden Mac replay and both guest desktops use this same view.
type Trace = Rc<RefCell<Vec<(usize, f64, f32)>>>;

#[derive(Default)]
struct Scene {
    origin: [f32; 2],
    dark: bool,
    horizontal: bool,
    lanes: usize,
    rtl: bool,
    pinned: bool,
    readers: [GlassScrollReader; 2],
    hits: Rc<RefCell<Vec<String>>>,
    offsets: Rc<Cell<[f32; 2]>>,
    trace: Option<(std::time::Instant, Trace)>,
    fields: Option<[Entity<GlassTextField>; 2]>,
}

impl Scene {
    fn strip(&self, horizontal: bool) -> impl IntoElement {
        let grid = self.lanes != 1;
        let length = match (grid, self.fields.is_some()) {
            (true, true) => 200.,
            (true, false) => 408.,
            _ => 240.,
        };
        let reader = &self.readers[horizontal as usize];
        let view = if horizontal {
            GlassScrollView::horizontal("horizontal", reader, px(length))
        } else {
            GlassScrollView::vertical("vertical", reader, px(length))
        };
        let view = view
            .lanes(self.lanes)
            .gap(px(8.))
            .layout_direction(if self.rtl {
                GlassLayoutDirection::RightToLeft
            } else {
                GlassLayoutDirection::LeftToRight
            });
        let pinned = self.pinned;
        let mirrored = horizontal && self.rtl;
        let bar = |length| {
            GlassSafeAreaBar::new(px(length), div()).edge_style(GlassScrollEdgeStyle::Hidden)
        };
        let view = if pinned {
            view.start_bar(bar(32.)).end_bar(bar(44.))
        } else {
            view
        };
        let count: usize = if grid { 15 } else { 16 };
        let lengths = GlassTrackSizes::new((0..count.div_ceil(self.lanes)).map(|i| {
            px(if grid {
                44.
            } else {
                [48., 72., 56., 80.][i % 4]
            })
        }));
        let offsets = self.offsets.clone();
        let trace = self.trace.clone();
        let fields = self.fields.clone();
        let two = fields.is_none();
        let hits = self.hits.clone();
        let [left, top] = self.origin;
        view.variable_items(
            count,
            px(if grid { 88. } else { 96. }),
            lengths,
            move |i, _, _| {
                let first = if grid { 12 } else { 1 };
                if let Some(fields) = &fields
                    && (first..first + 2).contains(&i)
                {
                    return div()
                        .size_full()
                        .flex()
                        .items_center()
                        .child(fields[i - first].clone())
                        .into_any_element();
                }
                let id = format!("{} {i}", if horizontal { "h" } else { "v" });
                let target = hits.clone();
                let offsets = offsets.clone();
                let trace = trace.clone();
                let red = if grid { 30 } else { 32 };
                div()
                    .size_full()
                    .id("cell")
                    .bg(rgb(
                        (((red + 12 * i) << 16) | (120 << 8) | (220 - 11 * i)) as u32
                    ))
                    .when(!grid, |row| {
                        row.child(
                            canvas(
                                move |r, _, _| {
                                    let start =
                                        (i / 4) as f32 * 288. + [0., 56., 136., 200.][i % 4];
                                    let pos = if horizontal {
                                        let x = left + if two { 104. } else { 0. };
                                        if mirrored {
                                            x + 240. - f32::from(r.right())
                                        } else {
                                            f32::from(r.left()) - x
                                        }
                                    } else {
                                        f32::from(r.top()) - top
                                    };
                                    let mut pair = offsets.get();
                                    pair[horizontal as usize] =
                                        start - pos + if pinned { 32. } else { 0. };
                                    if let Some((start, samples)) = &trace {
                                        let axis = horizontal as usize;
                                        if pair[axis] != offsets.get()[axis] {
                                            samples.borrow_mut().push((
                                                axis,
                                                start.elapsed().as_secs_f64() * 1000.,
                                                pair[axis],
                                            ));
                                        }
                                    }
                                    offsets.set(pair);
                                },
                                |_, _, _, _| (),
                            )
                            .size_full(),
                        )
                    })
                    .on_click(move |_, _, _| target.borrow_mut().push(id.clone()))
                    .into_any_element()
            },
        )
    }
}
impl Render for Scene {
    fn render(&mut self, _: &mut Window, _: &mut Context<Self>) -> impl IntoElement {
        let grid = self.lanes > 1;
        let color = if self.dark {
            0x1e1e1e
        } else if grid {
            0xffffff
        } else {
            0xf2f2f2
        };
        let row = div()
            .flex()
            .flex_row()
            .gap(px(8.))
            .size_full()
            .bg(rgb(color));
        if !grid && self.fields.is_none() {
            row.child(self.strip(false)).child(self.strip(true))
        } else {
            row.when(grid && !self.horizontal && self.rtl, |d| {
                d.w(px(376.)).justify_end()
            })
            .child(self.strip(self.horizontal))
        }
    }
}

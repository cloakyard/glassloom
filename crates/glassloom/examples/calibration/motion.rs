//! Three lanes share one transport. Only the last lane uses the app's profile.
use super::{
    Action, Workbench,
    atlas::{Atlas, Section},
    stripes,
    timeline::{Clock, Replay, SwitchPosition},
    tracks::{Frame, Track},
};
use glassloom::{
    GlassButton, GlassButtonSize, GlassCalibration, GlassImage, GlassMenu, GlassSegmentedPicker,
    GlassSlider, GlassSliderThumbFrame, GlassSurface,
    gpui::{
        App, Bounds, Context, Div, FontWeight, Pixels, Task, Window, canvas, div, fill, point,
        prelude::*, px, rgb, rgba, size,
    },
};
use std::time::Instant;

// Keep just the current two crops on the GPU. GlassImage releases its old
// atlas entry when the view stops referencing it.
#[derive(Clone)]
struct Picture {
    index: usize,
    image: GlassImage,
    section: Option<Section>,
}

impl Picture {
    fn get(slot: &mut Option<Self>, atlas: &Atlas, index: usize, cx: &mut App) -> Self {
        if let Some(picture) = slot
            && atlas.slot(picture.index) == atlas.slot(index)
        {
            picture.index = index;
            return picture.clone();
        }
        let tile = atlas.tile(index);
        let section = atlas.section(&tile);
        let rgba = image::DynamicImage::ImageRgb8(tile).into_rgba8();
        let image =
            GlassImage::from_rgba8(rgba.width(), rgba.height(), 2., rgba.into_raw(), cx).unwrap();
        let picture = Self {
            index,
            image,
            section,
        };
        *slot = Some(picture.clone());
        picture
    }
}

struct Study {
    replay: Replay,
    native: Atlas,
    recorded: Atlas,
}

impl Study {
    fn load(dark: bool, track: Track) -> Result<Self, String> {
        let root = track.root(dark);
        let mut replay = Replay::load(&root, dark, track)?;
        let (native, recorded) = replay.counts();
        std::thread::scope(|scope| {
            let native = scope.spawn(|| Atlas::load(&root.join("swiftui"), native, track));
            let recorded = Atlas::load(&root.join("gpui"), recorded, track)?;
            let native = native
                .join()
                .map_err(|_| "Failed to decode the SwiftUI recording")??;
            if track == Track::Stripes {
                replay.register_stripes(&native, &recorded)?;
            }
            Ok(Self {
                native,
                recorded,
                replay,
            })
        })
    }
}

#[derive(Clone, Copy)]
pub(super) enum Transport {
    Toggle,
    Step(bool),
    Seek(f64),
    Speed(usize),
}

#[derive(Default)]
pub(super) struct Motion {
    source: Option<(bool, Track)>,
    study: Option<Result<Study, String>>,
    loader: Option<Task<()>>,
    position: Option<SwitchPosition>,
    pictures: [Option<Picture>; 2],
    clock: Clock,
}

impl Motion {
    pub fn pause(&mut self) {
        self.clock.seek(self.clock.ms);
    }

    pub fn control(&mut self, action: Transport) {
        let Some(Ok(study)) = &self.study else { return };
        let replay = &study.replay;
        let now = Instant::now();
        match action {
            Transport::Toggle => self.clock.toggle(now, replay.duration()),
            Transport::Step(forward) => self.clock.seek(replay.adjacent(self.clock.ms, forward)),
            Transport::Seek(ms) => self.clock.seek(ms.clamp(0., replay.duration())),
            Transport::Speed(index) => {
                self.clock.tick(now, replay.duration());
                self.clock.speed = index;
            }
        }
    }

    fn load(&mut self, dark: bool, track: Track, cx: &mut Context<Workbench>) {
        if !track.is_switch() || self.source.is_some_and(|(_, t)| !t.is_switch()) {
            self.position = None;
        } else if let Some(Ok(study)) = &self.study {
            self.position = Some(study.replay.switch_position(self.clock.ms));
        }
        self.source = Some((dark, track));
        self.study = None;
        self.pictures = Default::default();
        self.clock.seek(0.);
        let task = cx
            .background_executor()
            .spawn(async move { Study::load(dark, track) });
        // Replacing the task cancels the previous receiver, including A → B → A changes.
        self.loader = Some(cx.spawn(async move |view, cx| {
            let result = task.await;
            let _ = view.update(cx, |view, cx| {
                if let (Ok(study), Some(position)) = (&result, &view.motion.position) {
                    view.motion.clock.seek(study.replay.switch_time(position));
                }
                view.motion.study = Some(result);
                cx.notify();
            });
        }));
    }

    pub fn render(
        &mut self,
        mut column: Div,
        dark: bool,
        track: Track,
        baseline: bool,
        window: &mut Window,
        cx: &mut Context<Workbench>,
    ) -> Div {
        if self.source != Some((dark, track)) {
            self.load(dark, track, cx);
        }
        if !window.is_window_active() {
            self.pause();
        }
        let Some(study) = &self.study else {
            return column.child(
                div()
                    .flex_1()
                    .flex()
                    .flex_col()
                    .justify_center()
                    .gap(px(8.))
                    .child(title("Loading motion"))
                    .child("Decoding the two macOS recordings…"),
            );
        };
        let study = match study {
            Ok(study) => study,
            Err(error) => return column.child(format!("Recordings unavailable · {error}")),
        };
        let replay = &study.replay;
        let end = replay.duration();
        self.clock.tick(Instant::now(), end);
        if self.clock.playing() {
            window.request_animation_frame();
        }
        let ms = self.clock.ms;
        let sample = replay.sample(ms);
        let native = Picture::get(&mut self.pictures[0], &study.native, sample.native, cx);
        let recorded = Picture::get(&mut self.pictures[1], &study.recorded, sample.recorded, cx);
        let profile = *GlassCalibration::for_window(window, cx);
        let (live, width, center, detail) = match sample.frame {
            Frame::Slider(frame, offset) => (
                live_thumb(frame, offset, dark, profile),
                box_label(frame.size(&profile)),
                format!("Center  {offset:+.2} pt"),
                "Simulated input",
            ),
            Frame::Stripes(step) => (
                stripes::specimen(step),
                format!("Shift  {} pt", stripes::offset(step)),
                format!("Step  {step} / 128"),
                "Regular  ·  44 pt pair",
            ),
            Frame::Switch(frame, checked) => (
                div()
                    .w(px(80.))
                    .h(px(52.))
                    .flex_none()
                    .overflow_hidden()
                    // Match the Metal recording's color-managed paper in the 2× capture.
                    .bg(rgb(study.recorded.backdrop()))
                    .child(
                        canvas(
                            |_, _, _| (),
                            move |bounds, _, w, _| {
                                frame.paint(bounds.center(), w, &profile);
                            },
                        )
                        .size_full(),
                    ),
                box_label(frame.size(&profile)),
                format!("Center  {:+.2} pt", f32::from(frame.offset())),
                if checked {
                    "Simulated input  ·  Value on"
                } else {
                    "Simulated input  ·  Value off"
                },
            ),
        };
        let difference = match (native.section, recorded.section) {
            _ if track == Track::Stripes => "Matched by visible stripe position".into(),
            (Some(a), Some(b)) if a.feature == b.feature => format!(
                "{} {:+.2} pt     Center {:+.2} pt",
                a.feature.name(),
                b.width - a.width,
                b.center - a.center
            ),
            (Some(_), Some(_)) => "Waiting for matching features".into(),
            _ => "No measurable section".into(),
        };

        let speed = GlassSegmentedPicker::new(
            "speed",
            "Playback speed",
            ["¼×", "½×", "1×"],
            self.clock.speed,
            {
                let view = cx.weak_entity();
                move |index, _, cx| {
                    let _ = view.update(cx, |view, cx| {
                        view.perform(Action::Playback(Transport::Speed(index)), cx)
                    });
                }
            },
        )
        .strength(0.5);
        // The long switch menu opens over the specimens. Keep its labels legible.
        let mut phases = GlassMenu::new("phases", sample.phase).opaque(track != Track::Slider);
        for (name, start) in replay.phases() {
            let view = cx.weak_entity();
            phases = phases.item(name, move |_, cx| {
                let _ = view.update(cx, |view, cx| {
                    view.perform(Action::Playback(Transport::Seek(start)), cx)
                });
            });
        }
        let scrub = GlassSlider::new("timeline", "Playback in milliseconds", 0.0..=end, ms, {
            let view = cx.weak_entity();
            move |value, _, cx| {
                let _ = view.update(cx, |view, cx| {
                    view.perform(Action::Playback(Transport::Seek(value)), cx)
                });
            }
        })
        .step(1.)
        .reduce_motion(true);
        let button = |id: &'static str, title: &'static str, transport| {
            let view = cx.weak_entity();
            GlassButton::new(id, title, move |_, cx| {
                let _ = view.update(cx, |view, cx| view.perform(Action::Playback(transport), cx));
            })
            .control_size(GlassButtonSize::Regular)
        };
        let play = if self.clock.playing() {
            "Pause"
        } else if ms >= end {
            "Replay"
        } else {
            "Play"
        };
        let (native_count, recorded_count) = replay.counts();
        column = column
            .child(row().child(title("Playback speed")).child(speed))
            .child(recording("SwiftUI", native, native_count, sample.frame))
            .child(recording(
                "Glassloom · Metal",
                recorded,
                recorded_count,
                sample.frame,
            ))
            .child(
                row()
                    .text_size(px(13.))
                    .child(if track == Track::Stripes {
                        "SwiftUI and Metal"
                    } else {
                        "Metal − SwiftUI"
                    })
                    .child(difference),
            )
            .child(lane(
                if baseline {
                    "Glassloom · Defaults"
                } else {
                    "Glassloom · Live profile"
                },
                detail.to_owned(),
                live,
                width,
                center,
            ))
            .child(
                div()
                    .flex()
                    .flex_col()
                    .gap(px(4.))
                    .child(row().child(phases).child(format!("{ms:.0} / {end:.0} ms")))
                    .child(scrub),
            )
            .child(
                row()
                    .child(button("previous", "Previous frame", Transport::Step(false)))
                    .child(button("play", play, Transport::Toggle))
                    .child(button("next", "Next frame", Transport::Step(true))),
            )
            .child(div().text_size(px(13.)).child(if track == Track::Stripes {
                "P  Play or pause     [  ]  Step     T  Sweep     B  Compare defaults"
            } else if track == Track::Slider {
                "P  Play or pause     [  ]  Step frames     B  Compare defaults"
            } else {
                "P  Play or pause     [  ]  Step     T  Motion     B  Compare defaults"
            }));
        column
    }
}

fn box_label(size: glassloom::gpui::Size<Pixels>) -> String {
    format!(
        "Box  {:.1}×{:.1} pt",
        f32::from(size.width),
        f32::from(size.height)
    )
}

fn title(label: &'static str) -> Div {
    div()
        .font_weight(FontWeight::SEMIBOLD)
        .text_size(px(16.))
        .child(label)
}

fn row() -> Div {
    div().flex().items_center().justify_between()
}

fn lane(
    label: &'static str,
    detail: String,
    image: impl IntoElement,
    width: String,
    center: String,
) -> Div {
    div()
        .flex()
        .flex_col()
        .gap(px(8.))
        .child(
            row()
                .child(title(label))
                .child(div().text_size(px(12.)).child(detail)),
        )
        .child(
            row()
                .child(image)
                .child(div().w(px(142.)).text_size(px(13.)).child(width))
                .child(div().w(px(130.)).text_size(px(13.)).child(center)),
        )
}

fn recording(label: &'static str, picture: Picture, count: usize, frame: Frame) -> Div {
    if let Frame::Stripes(step) = frame {
        return lane(
            label,
            format!("Mac 2×   ·   Frame {} / {count}", picture.index + 1),
            picture.image,
            format!("Shift  {} pt", stripes::offset(step)),
            format!("Step  {step} / 128"),
        );
    }
    let (width, center) = match picture.section {
        Some(s) => (
            format!("{}  {:.1} pt", s.feature.name(), s.width),
            format!("Center  {:+.2} pt", s.center),
        ),
        None => ("Width unavailable".into(), "Center unavailable".into()),
    };
    lane(
        label,
        format!("Mac 2×   ·   Frame {} / {count}", picture.index + 1),
        picture.image,
        width,
        center,
    )
}

fn live_thumb(
    frame: GlassSliderThumbFrame,
    offset: f32,
    dark: bool,
    profile: GlassCalibration,
) -> Div {
    // Same 200 × 40 pt crop of the 252 pt Distance fixture as the two atlases.
    div()
        .w(px(200.))
        .h(px(40.))
        .flex_none()
        .overflow_hidden()
        .bg(rgb(0x388fa3))
        .child(
            canvas(
                |_, _, _| (),
                move |bounds: Bounds<Pixels>, _, w, _| {
                    let center = bounds.center();
                    let origin = center - point(px(111.), px(3.));
                    let track = rgba(if dark { 0xffffff38 } else { 0x00000024 });
                    let accent = rgb(if dark { 0x0a84ff } else { 0x007aff });
                    for (length, color) in [(222., track), (111. + offset, accent)] {
                        w.paint_quad(
                            fill(Bounds::new(origin, size(px(length), px(6.))), color)
                                .corner_radii(px(3.)),
                        );
                    }
                    frame.paint(
                        center + point(px(offset), px(0.)),
                        rgb(0xffffff).into(),
                        GlassSurface::at_strength(0., px(16.)),
                        w,
                        &profile,
                    );
                },
            )
            .size_full(),
        )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn align_every_stripe_presentation_in_both_directions() {
        for dark in [false, true] {
            let study = Study::load(dark, Track::Stripes).unwrap();
            let replay = &study.replay;
            assert_eq!(replay.phases().count(), 4);
            let mut ms = 0.;
            for step in 0..=128 {
                let next = replay.adjacent(ms, true);
                for time in [ms, next.next_down().max(ms)] {
                    let pair = replay.sample(time);
                    assert_eq!(pair.frame, Frame::Stripes(step));
                    let native = study.native.tile(pair.native);
                    let recorded = study.recorded.tile(pair.recorded);
                    assert!(stripes::matches_position(&native, step));
                    assert!(stripes::matches_position(&recorded, step));
                    for x in [0, 32] {
                        assert_eq!(native.get_pixel(x, 4), recorded.get_pixel(x, 4));
                    }
                }
                if step < 128 {
                    assert!(next > ms);
                    assert_eq!(replay.adjacent(next, false), ms);
                }
                ms = next;
            }
            assert_eq!(ms, replay.duration());
            assert_eq!(replay.sample(ms).frame, Frame::Stripes(128));
        }
    }

    #[test]
    fn slider_atlases_and_live_stretch_match_the_swiftui_replay() {
        for dark in [false, true] {
            let study = Study::load(dark, Track::Slider).unwrap();
            let (native, recorded) = study.replay.counts();
            for (capture, count) in [(&study.native, native), (&study.recorded, recorded)] {
                for i in 0..count {
                    let section = capture.section(&capture.tile(i)).expect("missing thumb");
                    if i == 0 || i + 1 == count {
                        assert_eq!((section.width, section.center), (19., 0.));
                    }
                }
            }
            // Compare changes in width at SwiftUI presentation times. The
            // cut 4 pt above center is narrower than a logical bounding box.
            let profile = GlassCalibration::default();
            let replay = &study.replay;
            let difference = |sample: crate::timeline::Sample| {
                let Frame::Slider(thumb, _) = sample.frame else {
                    panic!()
                };
                let tile = study.native.tile(sample.native);
                let visible = study.native.section(&tile).unwrap().width;
                f32::from(thumb.size(&profile).width) - visible
            };
            let legs = ["Slow drag", "Fast drag", "Outward", "Reversal", "Return"];
            let start = |name| replay.phases().find(|p| p.0 == name).unwrap().1;
            let held = difference(replay.sample(start(legs[0]).next_down()));
            let mut total = 0.;
            for leg in legs {
                let mut ms = replay.adjacent(start(leg).next_down(), true);
                let mut error = 0.;
                let mut count = 0;
                while ms < replay.duration() {
                    let sample = replay.sample(ms);
                    if sample.phase != leg {
                        break;
                    }
                    error += (difference(sample) - held).abs();
                    count += 1;
                    ms = replay.adjacent(ms, true);
                }
                let mean = error / count as f32;
                assert!(mean < 0.5, "{leg}, dark={dark}: {mean} pt");
                total += mean;
            }
            // Weight each leg equally so a long hold cannot hide a bad turn.
            let mean = total / legs.len() as f32;
            assert!(mean < 0.30, "mean stretch error, dark={dark}: {mean} pt");
        }
    }

    #[test]
    fn indexed_switch_presentations_reach_the_correct_core_and_rim() {
        use crate::atlas::Feature;
        for dark in [false, true] {
            for track in [Track::Switch, Track::ReducedSwitch] {
                let study = Study::load(dark, track).unwrap();
                let (native, recorded) = study.replay.counts();
                for (capture, count) in [(&study.native, native), (&study.recorded, recorded)] {
                    let mut rims = 0;
                    for i in 0..count {
                        let section = capture.section(&capture.tile(i));
                        if track == Track::ReducedSwitch || i == 0 || i + 1 == count {
                            let s = section.expect("missing white thumb");
                            assert!(s.feature == Feature::Core && (31. ..=33.).contains(&s.width));
                            if i == 0 || i + 1 == count {
                                assert!((s.center + 9.).abs() <= 1.);
                            }
                        }
                        if section.is_some_and(|s| s.feature == Feature::Rim) {
                            rims += 1;
                        }
                    }
                    if track == Track::Switch {
                        assert!(rims > count / 2);
                    }
                }
            }
        }
    }
}

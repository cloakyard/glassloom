//! Three lanes share one transport. Only the last lane uses the app's profile.
use super::{
    Action, ROOT, Workbench,
    timeline::{Clock, Replay},
};
use glassloom::{
    GlassButton, GlassButtonSize, GlassCalibration, GlassImage, GlassMenu, GlassSegmentedPicker,
    GlassSlider, GlassSliderThumbFrame, GlassSurface,
    gpui::{
        App, Bounds, Context, Div, FontWeight, Pixels, Window, canvas, div, fill, point,
        prelude::*, px, rgb, rgba, size,
    },
};
use image::{RgbImage, imageops};
use std::{path::Path, time::Instant};

const WIDTH: u32 = 400;
const HEIGHT: u32 = 80;
const COLUMNS: u32 = 10;

struct Atlas(RgbImage);

#[derive(Clone, Copy)]
struct Section {
    width: f32,
    center: f32,
}

impl Atlas {
    fn load(dir: &Path, count: usize) -> Result<Self, String> {
        let path = dir.join("frames.webp");
        let image = image::open(&path).map_err(|e| format!("{}: {e}", path.display()))?;
        let rows = count.div_ceil(COLUMNS as usize) as u32;
        if (image.width(), image.height()) != (COLUMNS * WIDTH, rows * HEIGHT) {
            return Err(format!("Wrong atlas dimensions in {}", path.display()));
        }
        Ok(Self(image.into_rgb8()))
    }

    fn tile(&self, index: usize) -> RgbImage {
        let i = index as u32;
        imageops::crop_imm(
            &self.0,
            i % COLUMNS * WIDTH,
            i / COLUMNS * HEIGHT,
            WIDTH,
            HEIGHT,
        )
        .to_image()
    }
}

impl Section {
    // Match scripts/verify-slider-motion.py at four points above the track.
    fn measure(tile: &RgbImage) -> Option<Self> {
        let mut paper = [0.; 3];
        for (channel, value) in paper.iter_mut().enumerate() {
            let mut samples: [u8; 16] =
                std::array::from_fn(|x| tile.get_pixel(x as u32, 32)[channel]);
            samples.sort_unstable();
            *value = (samples[7] as f32 + samples[8] as f32) / 2.;
        }
        let mut xs = (0..WIDTH).filter(|&x| {
            let pixel = tile.get_pixel(x, 32);
            (0..3).any(|c| (pixel[c] as f32 - paper[c]).abs() > 15.)
        });
        let left = xs.next()?;
        let right = xs.next_back()? + 1;
        let width = (right - left) as f32 / 2.;
        (left > 0 && right < WIDTH && (15. ..=35.).contains(&width)).then_some(Self {
            width,
            center: (left + right) as f32 / 4. - 100.,
        })
    }
}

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
            && picture.index == index
        {
            return picture.clone();
        }
        let tile = atlas.tile(index);
        let section = Section::measure(&tile);
        let rgba = image::DynamicImage::ImageRgb8(tile).into_rgba8();
        let image = GlassImage::from_rgba8(WIDTH, HEIGHT, 2., rgba.into_raw(), cx).unwrap();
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
    fn load(dark: bool) -> Result<Self, String> {
        let root = Path::new(ROOT)
            .join("evidence/interaction/slider/motion")
            .join(if dark { "dark" } else { "light" });
        let replay = Replay::load(&root, dark)?;
        let (native, recorded) = replay.counts();
        std::thread::scope(|scope| {
            let native = scope.spawn(|| Atlas::load(&root.join("swiftui"), native));
            let recorded = Atlas::load(&root.join("gpui"), recorded)?;
            let native = native
                .join()
                .map_err(|_| "Failed to decode the SwiftUI recording")??;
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
    appearance: Option<bool>,
    study: Option<Result<Study, String>>,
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

    fn load(&mut self, dark: bool, cx: &mut Context<Workbench>) {
        self.appearance = Some(dark);
        self.study = None;
        self.pictures = Default::default();
        self.clock.seek(0.);
        let task = cx
            .background_executor()
            .spawn(async move { Study::load(dark) });
        cx.spawn(async move |view, cx| {
            let result = task.await;
            let _ = view.update(cx, |view, cx| {
                if view.motion.appearance == Some(dark) {
                    view.motion.study = Some(result);
                    cx.notify();
                }
            });
        })
        .detach();
    }

    pub fn render(
        &mut self,
        mut column: Div,
        dark: bool,
        baseline: bool,
        window: &mut Window,
        cx: &mut Context<Workbench>,
    ) -> Div {
        if self.appearance != Some(dark) {
            self.load(dark, cx);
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
                    .child(title("Loading slider motion"))
                    .child("Decoding the two macOS recordings…"),
            );
        };
        let study = match study {
            Ok(study) => study,
            Err(error) => return column.child(format!("Slider recordings unavailable · {error}")),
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
        let profile = *GlassCalibration::current(cx);
        let bounds = sample.frame.size(&profile);
        let difference = match (native.section, recorded.section) {
            (Some(a), Some(b)) => format!(
                "Width {:+.2} pt     Center {:+.2} pt",
                b.width - a.width,
                b.center - a.center
            ),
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
        let mut phases = GlassMenu::new("phases", sample.phase);
        for (name, start) in replay.phases() {
            let view = cx.weak_entity();
            phases = phases.item(name, move |_, cx| {
                let _ = view.update(cx, |view, cx| {
                    view.perform(Action::Playback(Transport::Seek(start)), cx)
                });
            });
        }
        let scrub = GlassSlider::new(
            "timeline",
            "Slider playback in milliseconds",
            0.0..=end,
            ms,
            {
                let view = cx.weak_entity();
                move |value, _, cx| {
                    let _ = view.update(cx, |view, cx| {
                        view.perform(Action::Playback(Transport::Seek(value)), cx)
                    });
                }
            },
        )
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
            .child(recording("SwiftUI", native, native_count))
            .child(recording("Glassloom · Metal", recorded, recorded_count))
            .child(
                row()
                    .text_size(px(13.))
                    .child("Metal − SwiftUI")
                    .child(difference),
            )
            .child(lane(
                if baseline {
                    "Glassloom · Defaults"
                } else {
                    "Glassloom · Live profile"
                },
                "Simulated input".to_owned(),
                live_thumb(sample.frame, sample.offset, dark, profile),
                format!(
                    "Box  {:.1}×{:.1} pt",
                    f32::from(bounds.width),
                    f32::from(bounds.height)
                ),
                format!("Center  {:+.2} pt", sample.offset),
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
            .child(
                div()
                    .text_size(px(13.))
                    .child("P  Play or pause     [  ]  Step frames     B  Compare defaults"),
            );
        column
    }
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

fn recording(label: &'static str, picture: Picture, count: usize) -> Div {
    let (width, center) = match picture.section {
        Some(s) => (
            format!("Width  {:.1} pt", s.width),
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
    fn both_atlases_cover_every_frame_and_match_the_recorded_extents() {
        for dark in [false, true] {
            let study = Study::load(dark).unwrap();
            let (native, recorded) = study.replay.counts();
            for (capture, count) in [(&study.native, native), (&study.recorded, recorded)] {
                for i in 0..count {
                    let section = Section::measure(&capture.tile(i)).expect("missing thumb");
                    if i == 0 || i + 1 == count {
                        assert_eq!((section.width, section.center), (19., 0.));
                    }
                }
            }
        }
    }
}

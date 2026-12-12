//! Show both paint orders beside their isolated controls. A native sweep
//! can supply additional SwiftUI positions, including the actual return trip.
use super::{Action, ROOT, Workbench, layer_pair, stripes, timeline::Clock};
use glassloom::{
    GlassButton, GlassButtonSize, GlassImage, GlassSegmentedPicker, GlassSlider,
    gpui::{App, Context, Div, Task, Window, div, prelude::*, px},
};
use image::RgbaImage;
use std::{path::Path, time::Instant};

const PHOTOS: [&str; 3] = ["coffee", "chelsea", "rocket"];
const TEXT: usize = PHOTOS.len();
const STEPS: usize = 128;
const STEP_MS: f64 = 10.; // Clock defaults to quarter speed, i.e. 40 ms per point.
const END: f64 = STEPS as f64 * STEP_MS;

#[derive(Clone, Copy)]
pub(super) enum Command {
    Play,
    Seek(usize),
    Step(isize),
    Next,
    Scene(usize),
    NextScene,
    ToggleGap,
    Gap(i32),
}

#[derive(Clone, Copy, Debug, PartialEq)]
enum Gap {
    Fixed(i32),
    Sweep,
}

impl Default for Gap {
    fn default() -> Self {
        Self::Fixed(8)
    }
}

impl Gap {
    fn at(self, offset: usize) -> f32 {
        match self {
            Self::Fixed(pt) => pt as f32,
            // Sample the same geometry in both directions. Cross contact and
            // the end of the 32 pt joining range with the layout and lens locked.
            Self::Sweep => {
                let points = [8., -8., 8., 32., 8.];
                let i = (offset / 16).min(3);
                points[i] + (points[i + 1] - points[i]) * (offset - i * 16) as f32 / 16.
            }
        }
    }
}

const STOPS: usize = STEPS / 16 + 1;

#[derive(Clone, Copy, PartialEq)]
enum Source {
    Photos,
    Sweep,
}

fn reference(source: Source, scene: usize, step: usize, gap: f32) -> Option<usize> {
    let offset = stripes::offset(step);
    if source == Source::Sweep {
        return (step.is_multiple_of(16) && Gap::Sweep.at(offset) == gap)
            .then_some(scene * STOPS + step / 16);
    }
    (scene < TEXT && gap == 8. && matches!(offset, 0 | 32 | 64)).then_some(scene * 3 + offset / 32)
}

// The older "live" Mac frames use typeset text. Only the new sweep uses the
// same raster text as the workbench. Never substitute one for the other.
struct Assets<T> {
    source: Source,
    paper: Vec<T>,
    pairs: Vec<[T; 2]>,
}

fn load(dark: bool, sweep: Option<&Path>) -> Result<Assets<RgbaImage>, String> {
    let root = Path::new(ROOT);
    let theme = if dark { "dark" } else { "light" };
    let read = |path: &Path| image::open(path).map_err(|e| format!("{} · {e}", path.display()));
    let mut paper = Vec::new();
    for name in PHOTOS
        .into_iter()
        .chain([if dark { "page-dark" } else { "page-light" }])
    {
        let path = root.join(format!("reference/groups/{name}.png"));
        paper.push(read(&path)?.into_rgba8());
    }
    // Both verifiers export sRGB crops in scene, step and paint order.
    let (source, path, rows) = if let Some(dir) = sweep {
        (
            Source::Sweep,
            dir.join(format!("layer-sweep-{theme}-srgb.webp")),
            (TEXT + 1) * STOPS,
        )
    } else {
        (
            Source::Photos,
            root.join(format!("reference/groups/field-{theme}-srgb.webp")),
            TEXT * 3,
        )
    };
    let atlas = read(&path)?;
    let rows = rows as u32;
    if (atlas.width(), atlas.height()) != (800, 168 * rows) {
        return Err(format!(
            "Unexpected SwiftUI layer atlas size in {}",
            path.display()
        ));
    }
    let pairs = (0..rows)
        .map(|row| [0, 400].map(|x| atlas.crop_imm(x, row * 168, 400, 168).into_rgba8()))
        .collect();
    Ok(Assets {
        source,
        paper,
        pairs,
    })
}

impl Assets<RgbaImage> {
    fn upload(self, cx: &mut App) -> Assets<GlassImage> {
        let mut upload = |image: RgbaImage| {
            GlassImage::from_rgba8(image.width(), image.height(), 2., image.into_raw(), cx).unwrap()
        };
        Assets {
            source: self.source,
            paper: self.paper.into_iter().map(&mut upload).collect(),
            pairs: self
                .pairs
                .into_iter()
                .map(|tiles| tiles.map(&mut upload))
                .collect(),
        }
    }
}

#[derive(Default)]
pub(super) struct Layers {
    dark: Option<bool>,
    assets: Option<Result<Assets<GlassImage>, String>>,
    loader: Option<Task<()>>,
    clock: Clock,
    scene: usize,
    gap: Gap,
}

impl Layers {
    pub fn pause(&mut self) {
        self.clock.seek(self.clock.ms);
    }

    fn step(&self) -> usize {
        (self.clock.ms / STEP_MS).floor() as usize
    }

    pub fn control(&mut self, cmd: Command) {
        match cmd {
            Command::Play => self.clock.toggle(Instant::now(), END),
            Command::Seek(step) => self.clock.seek(step.min(STEPS) as f64 * STEP_MS),
            Command::Step(delta) => {
                self.control(Command::Seek(self.step().saturating_add_signed(delta)))
            }
            Command::Next => self.control(Command::Seek(if self.step() == STEPS {
                0
            } else {
                (self.step() / 16 + 1) * 16
            })),
            Command::NextScene => self.control(Command::Scene((self.scene + 1) % (TEXT + 1))),
            Command::Scene(i) => self.scene = i.min(TEXT),
            Command::ToggleGap => {
                self.gap = if self.gap == Gap::Sweep {
                    Gap::default()
                } else {
                    Gap::Sweep
                }
            }
            Command::Gap(pt) => self.gap = Gap::Fixed(pt.clamp(-12, 32)),
        }
    }

    pub fn render(
        &mut self,
        column: Div,
        dark: bool,
        baseline: bool,
        window: &mut Window,
        cx: &mut Context<Workbench>,
    ) -> Div {
        if self.dark != Some(dark) {
            self.pause();
            self.dark = Some(dark);
            self.assets = None;
            let task = cx.background_executor().spawn(async move {
                let dir = std::env::var_os("GLASSLOOM_LAYER_REFERENCE");
                load(dark, dir.as_deref().map(Path::new))
            });
            self.loader = Some(cx.spawn(async move |view, cx| {
                let result = task.await;
                let _ = view.update(cx, |view, cx| {
                    view.layers.assets = Some(result.map(|data| data.upload(cx)));
                    cx.notify();
                });
            }));
        }
        if !window.is_window_active() {
            self.pause();
        }
        let data = match &self.assets {
            Some(Ok(data)) => data,
            Some(Err(e)) => return column.child(format!("Layers unavailable · {e}")),
            None => return column.child("Loading artwork and SwiftUI frames…"),
        };
        self.clock.tick(Instant::now(), END);
        if self.clock.playing() {
            window.request_animation_frame();
        }
        let step = self.step();
        let shift = stripes::offset(step);
        let gap = self.gap.at(shift);
        let action = |command: Command| {
            let view = cx.weak_entity();
            move |_: &mut Window, cx: &mut App| {
                let _ = view.update(cx, |view, cx| view.perform(Action::Layers(command), cx));
            }
        };
        let button = |id: &'static str, label: &'static str, command| {
            GlassButton::new(id, label, action(command)).control_size(GlassButtonSize::Regular)
        };
        let scene = GlassSegmentedPicker::new(
            "artwork",
            "Artwork",
            ["Coffee", "Cat", "Rocket", "Text"],
            self.scene,
            {
                let view = cx.weak_entity();
                move |i, _, cx| {
                    let _ = view.update(cx, |view, cx| {
                        view.perform(Action::Layers(Command::Scene(i)), cx)
                    });
                }
            },
        )
        .strength(0.5);
        let scrub = GlassSlider::new("shift", "Scroll step", 0.0..=STEPS as f64, step as f64, {
            let view = cx.weak_entity();
            move |value, _, cx| {
                let _ = view.update(cx, |view, cx| {
                    view.perform(Action::Layers(Command::Seek(value as usize)), cx)
                });
            }
        })
        .step(1.)
        .reduce_motion(true);
        let row = || div().flex().items_center().justify_between().flex_none();
        let titles = |l: &'static str, r: &'static str| {
            row().children([l, r].map(|s| div().w(px(240.)).child(s)))
        };
        let lane = |index, order: &'static [i32]| {
            specimen(index, &data.paper[self.scene], shift, gap, order, cx)
        };
        let reference = match reference(data.source, self.scene, step, gap) {
            Some(index) => div()
                .h(px(112.))
                .flex_none()
                .flex()
                .flex_col()
                .gap(px(4.))
                .child(titles(
                    "SwiftUI  ·  Right pair in front",
                    "SwiftUI  ·  Left pair in front",
                ))
                .child(
                    row().children(
                        data.pairs[index]
                            .iter()
                            .cloned()
                            .map(|tile| div().w(px(240.)).flex().justify_center().child(tile)),
                    ),
                ),
            None => div()
                .h(px(112.))
                .flex_none()
                .flex()
                .flex_col()
                .items_center()
                .justify_center()
                .child("Live only at this position")
                .child(match data.source {
                    Source::Photos => {
                        "SwiftUI photos use an 8 pt gap at shifts of 0, 32 and 64 pt."
                    }
                    Source::Sweep => "Use Sweep gaps and Next stop for the recorded positions.",
                }),
        };
        let play = if self.clock.playing() {
            "Pause"
        } else if step == STEPS {
            "Replay"
        } else {
            "Play"
        };
        column
            .child(
                row()
                    .child(scene)
                    .child(if baseline { "Defaults" } else { "Live profile" }),
            )
            .child(titles("Left pair alone", "Right pair alone"))
            .child(row().child(lane(0, &[-1])).child(lane(1, &[1])))
            .child(titles("Right pair in front", "Left pair in front"))
            .child(row().child(lane(2, &[-1, 1])).child(lane(3, &[1, -1])))
            .child(reference)
            .child(
                row()
                    .child(format!("Gap  {gap} pt"))
                    .child(button(
                        "gap",
                        if self.gap == Gap::Sweep {
                            "Fix at 8 pt"
                        } else {
                            "Sweep gaps"
                        },
                        Command::ToggleGap,
                    ))
                    .child(format!("Shift  {shift} pt     Step  {step} / 128")),
            )
            .child(scrub)
            .child(
                row()
                    .child(button("prev", "Previous", Command::Step(-1)))
                    .child(button("play", play, Command::Play))
                    .child(button("next", "Next", Command::Step(1)))
                    .child(button("jump", "Next stop", Command::Next)),
            )
            .child(
                div()
                    .text_size(px(13.))
                    .child("T  Gaps     D  Artwork     P  Play     [  ]  Step     B  Compare"),
            )
    }
}

// Crop the Mac probe around (160, 200). Preserve pixel registration of odd
// sized photographs by rounding the origin down before applying the shift.
fn specimen(
    index: usize,
    image: &GlassImage,
    shift: usize,
    gap: f32,
    order: &[i32],
    cx: &Context<Workbench>,
) -> impl IntoElement {
    let size = image.intrinsic_size();
    let mut cell = div()
        .id(("order", index))
        .relative()
        .overflow_hidden()
        .flex_none()
        .w(px(240.))
        .h(px(112.))
        .child(
            div()
                .absolute()
                .left(px((120. - f32::from(size.width) * 0.5).floor()))
                .top(px(
                    (88. - f32::from(size.height) * 0.5).floor() - shift as f32
                ))
                .child(image.clone()),
        );
    let center = (120., 56.);
    for &side in order {
        let view = cx.weak_entity();
        cell = cell.child(layer_pair::group(center, side, gap, move |i, _, cx| {
            let _ = view.update(cx, |view, cx| {
                let pt = gap.round() as i32 + if i == 0 { -1 } else { 1 };
                view.perform(Action::Layers(Command::Gap(pt)), cx);
            });
        }));
    }
    cell.child(layer_pair::marker(center))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn anchors_require_the_recorded_gap_scene_and_position() {
        for dark in [false, true] {
            let assets = load(dark, None).unwrap();
            assert_eq!(assets.paper.len(), 4);
            assert_eq!(assets.pairs.len(), 9);
            for (i, [right, left]) in assets.pairs.iter().enumerate() {
                assert_eq!(reference(Source::Photos, i / 3, 32 * (i % 3), 8.), Some(i));
                assert_ne!(right, left);
                assert_eq!(right.get_pixel(200, 84), left.get_pixel(200, 84));
            }
        }
        assert_eq!(reference(Source::Photos, TEXT, 32, 8.), None);
        assert_eq!(reference(Source::Photos, 0, 33, 8.), None);
        assert_eq!(reference(Source::Photos, 2, 64, 7.5), None);
    }

    #[test]
    fn native_sweep_matches_the_workbench_including_return_stops() {
        let path = Path::new(ROOT).join("reference/groups/layer-sweep.csv");
        let plan = std::fs::read_to_string(path).unwrap();
        let mut rows = plan.lines().skip(1);
        for (index, scene) in PHOTOS.into_iter().chain(["text"]).enumerate() {
            for step in (0..=STEPS).step_by(16) {
                let shift = stripes::offset(step);
                let gap = Gap::Sweep.at(shift);
                for view in ["bare", "left", "right", "left-right", "right-left"] {
                    assert_eq!(
                        rows.next().unwrap(),
                        format!("{scene}-{step:03}-{view},{shift},{gap}")
                    );
                }
                assert_eq!(
                    reference(Source::Sweep, index, step, gap),
                    Some(index * STOPS + step / 16)
                );
                assert_eq!(reference(Source::Sweep, index, step, gap + 1.), None);
            }
        }
        assert_eq!(reference(Source::Sweep, TEXT, 65, Gap::Sweep.at(63)), None);
        assert_eq!(rows.next(), None);
    }

    #[test]
    fn gaps_retrace_and_controls_keep_the_current_position() {
        let mut state = Layers::default();
        state.control(Command::ToggleGap);
        for gap in [8., -8., 8., 32., 8., 32., 8., -8., 8.] {
            assert_eq!(state.gap.at(stripes::offset(state.step())), gap);
            state.control(Command::Next);
        }
        assert_eq!(state.step(), 0);
        state.control(Command::Step(-1));
        assert_eq!(state.step(), 0);
        state.control(Command::Seek(53));
        state.control(Command::NextScene);
        state.control(Command::Gap(-15));
        assert_eq!(state.gap, Gap::Fixed(-12));
        assert_eq!(state.step(), 53);
        state.control(Command::Step(100));
        assert_eq!(state.step(), STEPS);
    }
}

//! Register the recorded toolbar by the paper visible above it. A repeated
//! stripe phase identifies a position only when its direction is known.
use super::{
    atlas::Atlas,
    pair,
    tracks::{Checkpoint, Commands, Phase},
};
use glassloom::gpui::{Axis, Bounds, Div, canvas, div, fill, point, prelude::*, px, rgb, size};
use serde::Deserialize;

const STEPS: usize = 128;

pub(super) fn offset(step: usize) -> usize {
    step.min(STEPS - step)
}

#[derive(Deserialize)]
pub(super) struct Shift {
    ms: f64,
    offset: usize,
}

pub(super) fn commands(
    events: Vec<Shift>,
    frames: &[f64],
) -> Result<(Vec<Phase>, Commands), String> {
    let end = *frames.last().ok_or("Empty stripe recording")?;
    if events.len() != STEPS
        || end > 10_000.
        || events[0].ms < 0.
        || events.last().unwrap().ms > end
        || events.windows(2).any(|p| p[1].ms <= p[0].ms)
        || events
            .iter()
            .enumerate()
            .any(|(i, e)| e.offset != offset(i + 1))
    {
        return Err("Invalid forward and reverse stripe commands".into());
    }
    let times: Vec<_> = std::iter::once(0.)
        .chain(events.iter().map(|e| e.ms))
        .collect();
    let phases = ["Forward", "Second period", "Reverse", "Return"]
        .into_iter()
        .enumerate()
        .map(|(i, label)| {
            let start = i * 32;
            let stop = if i == 3 { times.len() } else { start + 32 };
            Phase {
                label,
                times: times[start..stop].to_vec(),
                end: times.get(stop).copied().unwrap_or(end),
            }
        })
        .collect();
    let commands = times
        .into_iter()
        .enumerate()
        .map(|(i, ms)| (ms, Checkpoint::Stripes(i)))
        .collect();
    Ok((phases, commands))
}

pub(super) fn matches_position(tile: &image::RgbImage, step: usize) -> bool {
    let phase = 2 * (offset(step) % 32) as u32;
    (0..320).all(|x| (tile.get_pixel(x, 4)[0] > 150) == ((x + 96 - phase) % 64 < 32))
}

/// Only use a complete sweep for playback. Never synthesize a missing position
/// or use an input timestamp as if the window had already presented it.
pub(super) fn presentations(
    atlas: &Atlas,
    frames: &[f64],
    commands: impl Iterator<Item = f64>,
) -> Result<Vec<f64>, String> {
    let mut visible = vec![0.];
    for (i, &ms) in frames.iter().enumerate() {
        let tile = atlas.tile(i);
        let step = visible.len() - 1;
        if matches_position(&tile, step) {
            continue;
        }
        if i == 0 || step == STEPS || !matches_position(&tile, step + 1) {
            return Err(format!("Unexpected stripe phase on frame {}", i + 1));
        }
        visible.push(ms);
    }
    if visible.len() != STEPS + 1
        || visible
            .iter()
            .zip(commands)
            .any(|(ms, input)| !(0. ..140.).contains(&(ms - input)))
    {
        return Err("Missing or mistimed stripe presentation".into());
    }
    Ok(visible)
}

/// Use the same GlassToolbarGroup and foreground symbols as the Mac probe.
pub(super) fn specimen(step: usize) -> Div {
    let shift = (offset(step) % 32) as f32;
    div()
        .relative()
        .w(px(160.))
        .h(px(64.))
        .flex_none()
        .overflow_hidden()
        .flex()
        .items_center()
        .justify_center()
        // Bare RGB values in both 2× Mac recordings, after display conversion.
        .bg(rgb(0x375388))
        .child(
            canvas(
                |_, _, _| (),
                move |bounds, _, window, _| {
                    for i in -1..5 {
                        let x = 16. + 32. * i as f32 + shift;
                        let stripe = Bounds::new(
                            bounds.origin + point(px(x), px(0.)),
                            size(px(16.), bounds.size.height),
                        );
                        window.paint_quad(fill(stripe, rgb(0xe6a244)));
                    }
                },
            )
            .absolute()
            .inset_0()
            .size_full(),
        )
        .child(pair::toolbar(
            Axis::Horizontal,
            &[44.; 2],
            [8.; 2],
            32.,
            |_, _, _| {},
        ))
}

/// Pack one full cycle and its return in the workbench. Each cell has its
/// own GPUI element scope so hover, state and paint order stay local.
pub(super) fn sweep(column: Div, baseline: bool, scale: f32) -> Div {
    let mut grid = div().flex().flex_col().gap(px(8.)).flex_none();
    for row in 0..6 {
        let mut line = div().flex().gap(px(10.));
        for col in 0..3 {
            let i = row * 3 + col;
            line = line.child(if i == 17 {
                div()
                    .w(px(160.))
                    .h(px(64.))
                    .text_size(px(13.))
                    .flex()
                    .flex_col()
                    .items_center()
                    .justify_center()
                    .child("←  Return to 0 pt")
                    .child("17 samples at 2 pt")
                    .into_any_element()
            } else {
                div()
                    .id(("stripe", i))
                    .child(specimen(i * 2))
                    .into_any_element()
            });
        }
        grid = grid.child(line);
    }
    column
        .child(
            div()
                .flex()
                .justify_between()
                .text_size(px(16.))
                .child("Refraction sweep")
                .child(if baseline { "Defaults" } else { "Live profile" }),
        )
        .child(grid)
        .child(div().text_size(px(13.)).child(if scale == 2. {
            "Save the 2× window to measure both edges against SwiftUI."
        } else {
            "Use a 2× window for pixel measurements."
        }))
        .child(
            div()
                .text_size(px(13.))
                .child("T  Playback     B  Compare defaults     S  Save profile"),
        )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reject_misordered_or_incomplete_sweeps() {
        let shifts = || {
            (1..=STEPS)
                .map(|i| Shift {
                    ms: i as f64,
                    offset: offset(i),
                })
                .collect::<Vec<_>>()
        };
        let frames = [0., 150.];
        let mut events = shifts();
        events[64].offset = 65;
        assert!(commands(events, &frames).is_err());
        let mut events = shifts();
        events[12].ms = events[11].ms;
        assert!(commands(events, &frames).is_err());
        let mut events = shifts();
        events.pop();
        assert!(commands(events, &frames).is_err());
        assert!(commands(shifts(), &[0., 50.]).is_err());
    }
}

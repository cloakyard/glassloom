//! Decode linear slider and stripe atlases and indexed switch recordings.
//! The index maps presentations to unique crops, without discarding timestamps.
use super::tracks::Track;
use image::{RgbImage, imageops};
use std::{fs, path::Path};

const COLUMNS: u32 = 10;

pub(super) struct Atlas {
    image: RgbImage,
    indices: Option<Vec<u16>>,
    track: Track,
    width: u32,
    height: u32,
}

impl Atlas {
    pub fn load(dir: &Path, count: usize, track: Track) -> Result<Self, String> {
        let (width, height, indices) = match track {
            Track::Slider => (400, 80, None),
            Track::Stripes => (320, 128, None),
            Track::Switch | Track::ReducedSwitch => {
                let path = dir.join("frame-index.bin");
                let raw = fs::read(&path).map_err(|e| format!("{}: {e}", path.display()))?;
                let indices = Self::indices(&raw, count)?;
                (160, 104, Some(indices))
            }
        };
        let tiles = indices.as_ref().map_or(count, |ids| {
            ids.iter().copied().max().map_or(0, |id| id as usize + 1)
        });
        let path = dir.join("frames.webp");
        let image = image::open(&path).map_err(|e| format!("{}: {e}", path.display()))?;
        let rows = tiles.div_ceil(COLUMNS as usize) as u32;
        if (image.width(), image.height()) != (COLUMNS * width, rows * height) {
            return Err(format!("Wrong atlas dimensions in {}", path.display()));
        }
        Ok(Self {
            image: image.into_rgb8(),
            indices,
            track,
            width,
            height,
        })
    }

    fn indices(raw: &[u8], count: usize) -> Result<Vec<u16>, String> {
        if raw.len() != 2 * count {
            return Err("Expected a 16-bit tile index per presentation".into());
        }
        // The capture packer assigns consecutive IDs in order of first use.
        // This also rejects indices into unused padding on the last row.
        let mut next = 0;
        raw.as_chunks::<2>()
            .0
            .iter()
            .map(|&pair| {
                let index = u16::from_le_bytes(pair);
                if index as usize > next {
                    return Err("Invalid switch tile index".into());
                }
                next = next.max(index as usize + 1);
                Ok(index)
            })
            .collect()
    }

    pub fn backdrop(&self) -> u32 {
        let [r, g, b] = self.image.get_pixel(0, 0).0;
        u32::from_be_bytes([0, r, g, b])
    }

    pub fn slot(&self, index: usize) -> u32 {
        self.indices
            .as_ref()
            .map_or(index as u32, |ids| ids[index] as u32)
    }

    pub fn tile(&self, index: usize) -> RgbImage {
        let i = self.slot(index);
        imageops::crop_imm(
            &self.image,
            i % COLUMNS * self.width,
            i / COLUMNS * self.height,
            self.width,
            self.height,
        )
        .to_image()
    }

    pub fn section(&self, tile: &RgbImage) -> Option<Section> {
        match self.track {
            Track::Slider => Section::slider(tile),
            Track::Switch | Track::ReducedSwitch => Section::switch(tile),
            Track::Stripes => None,
        }
    }
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub(super) enum Feature {
    Width,
    Core,
    Rim,
}

impl Feature {
    pub fn name(self) -> &'static str {
        match self {
            Self::Width => "Width",
            Self::Core => "White",
            Self::Rim => "Rim",
        }
    }
}

#[derive(Clone, Copy)]
pub(super) struct Section {
    pub feature: Feature,
    pub width: f32,
    pub center: f32,
}

impl Section {
    // Use the white midline core or the lifted rim from switch_recording.py.
    // Some intermediate frames have neither a clear core nor two visible flanks.
    fn switch(tile: &RgbImage) -> Option<Self> {
        let white = (0..160).filter(|&x| tile.get_pixel(x, 52).0.into_iter().all(|v| v > 235));
        let mut first = None;
        let mut last = 0;
        let mut count = 0;
        for x in white {
            first.get_or_insert(x);
            last = x;
            count += 1;
        }
        if let Some(first) = first {
            return (60..=68).contains(&count).then_some(Self {
                feature: Feature::Core,
                width: count as f32 / 2.,
                center: (first as f32 + last as f32 + 1. - 160.) / 4.,
            });
        }
        let darkness = |&x: &u32| {
            (50..54)
                .map(|y| {
                    tile.get_pixel(x, y)
                        .0
                        .into_iter()
                        .map(u32::from)
                        .sum::<u32>()
                })
                .sum::<u32>()
        };
        let left = (0..80).min_by_key(darkness)?;
        let right = (80..160).min_by_key(darkness)?;
        let span = (right - left) as f32 / 2.;
        ((4..=52).contains(&left) && (108..=155).contains(&right) && (47. ..=56.).contains(&span))
            .then_some(Self {
                feature: Feature::Rim,
                width: span,
                center: (left as f32 + right as f32 + 1. - 160.) / 4.,
            })
    }

    // Match scripts/verify-slider-motion.py at four points above the track.
    fn slider(tile: &RgbImage) -> Option<Self> {
        let mut paper = [0.; 3];
        for (channel, value) in paper.iter_mut().enumerate() {
            let mut samples: [u8; 16] =
                std::array::from_fn(|x| tile.get_pixel(x as u32, 32)[channel]);
            samples.sort_unstable();
            *value = (samples[7] as f32 + samples[8] as f32) / 2.;
        }
        let mut xs = (0..400).filter(|&x| {
            let pixel = tile.get_pixel(x, 32);
            (0..3).any(|c| (pixel[c] as f32 - paper[c]).abs() > 15.)
        });
        let left = xs.next()?;
        let right = xs.next_back()? + 1;
        let width = (right - left) as f32 / 2.;
        (left > 0 && right < 400 && (15. ..=35.).contains(&width)).then_some(Self {
            feature: Feature::Width,
            width,
            center: (left + right) as f32 / 4. - 100.,
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn compact_index_preserves_repeats_but_rejects_truncated_or_skipped_tiles() {
        assert_eq!(
            Atlas::indices(&[0, 0, 1, 0, 0, 0, 1, 0], 4).unwrap(),
            vec![0, 1, 0, 1]
        );
        assert!(Atlas::indices(&[0, 0, 1], 2).is_err());
        assert!(Atlas::indices(&[0, 0, 2, 0], 2).is_err());
        assert!(Atlas::indices(&[0, 0, 0, 1], 2).is_err());
    }
}

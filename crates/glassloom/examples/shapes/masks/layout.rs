//! The point layouts from reference/interaction/GlassShapeMasks.swift.
//! Rendering and hit testing share the resulting physical bounds and corners.

use glassloom::{
    GlassContainerShape, GlassGeometry, GlassShape,
    gpui::{Bounds, Pixels, point, px, size},
};

pub fn row(index: usize, y: f32) -> [(GlassShape, Bounds<Pixels>); 3] {
    // Corner order is top leading clockwise. Margins are top, leading, bottom, trailing.
    let (w, h, corners, continuous, margins, parent, minimum, rtl) = match index {
        0 | 15 => (
            128.,
            64.,
            [30., 4., 14., 0.],
            false,
            [8.; 4],
            38.,
            0.,
            false,
        ),
        1 | 2 => (
            64.,
            88.,
            [30., 4., 14., 0.],
            false,
            [8., 22., 18., 5.],
            38.,
            0.,
            index == 1,
        ),
        3 => (
            144.,
            12.,
            [4., 2., 6., 0.],
            false,
            [22.; 4],
            18.,
            12.,
            false,
        ),
        4 => (12., 144., [2., 6., 3., 5.], true, [14.; 4], 14., 0., false),
        5 => (
            120.,
            120.,
            [90., 4., 65., 3.],
            false,
            [10., 20., 4., 24.],
            48.,
            32.,
            false,
        ),
        6 => (
            80.,
            80.,
            [64., 40., 28., 56.],
            false,
            [4., 18., 10., 24.],
            48.,
            0.,
            false,
        ),
        7 => (
            104.,
            72.,
            [28., 14., 36., 12.],
            true,
            [20., 12., 20., 12.],
            32.,
            20.,
            true,
        ),
        8..=14 => {
            let d = (index - 8) as f32 * 4.;
            (
                96. + d,
                128. - d,
                [6. + d, 36. - d, 44. - d, d],
                true,
                [10. + d; 4],
                44.,
                16.,
                false,
            )
        }
        _ => panic!("unknown shape layout {index}"),
    };
    let centered = |x| Bounds::centered_at(point(px(x), px(y + 80.)), size(px(w), px(h)));
    let [top_left, top_right, bottom_right, bottom_left] = corners.map(px);
    let uneven = if continuous {
        GlassShape::ContinuousRoundedRectangle(corners.map(px))
    } else {
        GlassShape::UnevenRoundedRectangle {
            top_left,
            top_right,
            bottom_right,
            bottom_left,
        }
    };
    let [top, leading, bottom, trailing] = margins;
    let left = if rtl { trailing } else { leading };
    let child = Bounds::new(
        point(px(320. + left), px(y + top)),
        size(px(160. - leading - trailing), px(160. - top - bottom)),
    );
    let geometry = GlassGeometry {
        frame: Bounds::new(point(px(320.), px(y)), size(px(160.), px(160.))),
        scale_factor: 1.,
    };
    let container = GlassContainerShape::new(geometry, px(parent));
    // SwiftUI shifts the child using physical insets but resolves its corner
    // radii from logical leading and trailing distances in both directions.
    let (container, uneven) = if rtl {
        (container.mirrored(), uneven.mirrored())
    } else {
        (container, uneven)
    };
    [
        (GlassShape::Ellipse, centered(80.)),
        (uneven, centered(240.)),
        (container.concentric_shape(child, px(minimum)), child),
    ]
}

#[test]
fn dump_shape_containment() {
    let rows: [_; 16] = std::array::from_fn(|index| row(index, index as f32 * 160.));
    assert_eq!(row(0, 0.), row(15, 0.));
    assert_eq!(rows[1][1].0, rows[2][1].0.mirrored());
    assert_eq!(rows[1][2].0, rows[2][2].0);
    assert_ne!(rows[1][2].1.left(), rows[2][2].1.left());
    for (shape, bounds) in rows.iter().flatten() {
        assert!(shape.contains(*bounds, bounds.center()));
        assert!(!shape.contains(*bounds, point(bounds.left() - px(1.), bounds.center().y)));
    }

    // The same probes as the Web replay, including the clipped corners.
    for (x, y, hit) in [
        (19, 51, false),
        (23, 80, true),
        (179, 51, false),
        (301, 51, true),
        (179, 109, true),
        (301, 109, false),
        (330, 10, false),
        (400, 80, true),
    ] {
        let (shape, bounds) = rows[0][x / 160];
        assert_eq!(
            shape.contains(bounds, point(px(x as f32), px(y as f32))),
            hit
        );
    }

    let Some(output) = std::env::var_os("GLASS_SHAPE_HITS") else {
        return;
    };
    let folder = std::path::Path::new(&output);
    std::fs::create_dir_all(folder).unwrap();
    for scale in [1, 2] {
        let masks = image::GrayImage::from_fn(480 * scale, 2560 * scale, |x, y| {
            let tile = 160 * scale;
            let (shape, bounds) = rows[(y / tile) as usize][(x / tile) as usize];
            let center = |v| px((v as f32 + 0.5) / scale as f32);
            let active = shape.contains(bounds, point(center(x), center(y)));
            image::Luma([if active { 255 } else { 0 }])
        });
        masks
            .save(folder.join(format!("contains-{scale}.png")))
            .unwrap();
    }
}

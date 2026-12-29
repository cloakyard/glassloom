// Compiled only inside the temporary GPUI checkout. The generator inserts
// the two actual Glassloom shape builders and substitutes this window.
use super::*;
use crate::{PathBuilder, px, rgb, size};
use std::hint::black_box;

struct Probe {
    scene: Scene,
    mask: ContentMask<Pixels>,
    scale: f32,
}

fn rect(x: f32, y: f32, w: f32, h: f32) -> Bounds<Pixels> {
    Bounds::new(point(px(x), px(y)), size(px(w), px(h)))
}

impl Probe {
    fn new(scale: f32) -> Self {
        Self {
            scene: Scene::default(),
            mask: ContentMask {
                bounds: rect(0., 0., 960., 640.),
            },
            scale,
        }
    }

    fn paint_path(&mut self, mut path: Path<Pixels>, color: impl Into<Background>) {
        path.content_mask = self.mask.clone();
        path.color = color.into().opacity(1.);
        self.scene.insert_primitive(path.SUBMIT(self.scale));
    }

    fn with_content_mask(&mut self, mask: Option<ContentMask<Pixels>>, f: impl FnOnce(&mut Self)) {
        let previous = self.mask.clone();
        self.mask.bounds = self.mask.bounds.intersect(&mask.unwrap().bounds);
        f(self);
        self.mask = previous;
    }

    fn frame(&mut self, kind: &str, step: usize) {
        self.scene.clear();
        // The second contour overlaps the first, the next one is disjoint.
        // This forces the draw-order sort to differ from the operation order.
        for i in 0..12 {
            let x = [4., 42., 216., 430.][i % 4];
            let y = (i / 4) as f32 * 90. + 0.25;
            let delta = ((step + i) % 24) as f32 * 0.5;
            let bounds = rect(x, y, 146. + delta, 56.);
            let r = px(16. + delta);
            match kind {
                "fill" => self.paint_path(
                    continuous_fill(bounds, [r, px(0.), px(14.), r]),
                    rgb(0x003344 + i as u32),
                ),
                "rim" => assert!(paint_continuous(
                    bounds,
                    r,
                    rgb(0xbacada),
                    Some((px(1.25), rgb(0xffffff))),
                    self,
                )),
                "stroke" => {
                    let path = rounded_path(bounds, [r; 4], true, Some(px(1.5)))
                        .build()
                        .unwrap();
                    self.paint_path(path, rgb(0x244886));
                }
                _ => unreachable!(),
            }
        }
        self.scene.finish();
        black_box(&self.scene);
    }
}

fn dump(scene: &Scene) {
    println!("{} {}", scene.len(), scene.paths.len());
    for path in &scene.paths {
        println!(
            "{:?} {:?} {:?} {:?}",
            path.order, path.bounds, path.content_mask, path.color
        );
        for v in &path.vertices {
            println!(
                "{:08x}{:08x}{:08x}{:08x}",
                v.xy_position.x.0.to_bits(),
                v.xy_position.y.0.to_bits(),
                v.st_position.x.to_bits(),
                v.st_position.y.to_bits()
            );
        }
    }
}

pub fn validate() {
    for scale in [1., 1.25, 1.5, 2.] {
        let mut view = Probe::new(scale);
        for kind in ["fill", "stroke", "rim"] {
            for step in [0, 11, 23] {
                view.frame(kind, step);
                let a = &view.scene;
                assert_eq!(a.paths.len(), if kind == "rim" { 36 } else { 12 });
                dump(a);
                let mut b = Scene::default();
                for n in 0..a.len() {
                    b.clear();
                    b.replay(n..n + 1, a);
                    b.finish();
                    assert_eq!(b.paths.len(), 1);
                    dump(&b);
                }
                b.clear();
                b.replay(0..a.len(), a);
                b.finish();
                dump(&b);
                let mut c = Scene::default();
                c.replay(1..b.len() - 1, &b);
                c.finish();
                dump(&c);
            }
        }
        view.scene.clear();
        view.scene.push_layer(view.mask.bounds.scale(scale));
        for x in [-300., -15., 25.] {
            let b = rect(x, 2., 100., 56.);
            view.paint_path(continuous_fill(b, [px(16.); 4]), rgb(0xeeddcc));
        }
        view.paint_path(Path::new(point(px(1.), px(1.))), rgb(0));
        view.scene.pop_layer();
        view.scene.finish();
        assert_eq!(view.scene.paths.len(), 2);
        assert_eq!(view.scene.len(), 4);
        let mut b = Scene::default();
        b.replay(0..view.scene.len(), &view.scene);
        b.finish();
        dump(&b);
    }
}

pub fn run(kind: &str, iterations: usize, start: impl FnOnce()) {
    let mut view = Probe::new(2.);
    let mut next = Scene::default();
    for step in 0..24 {
        view.frame(if kind == "replay" { "fill" } else { kind }, step);
        next.clear();
        next.replay(0..view.scene.len(), &view.scene);
        next.finish();
    }
    start();
    if kind == "replay" {
        for _ in 0..iterations {
            next.clear();
            next.replay(0..view.scene.len(), &view.scene);
            next.finish();
            black_box(&next);
            std::mem::swap(&mut view.scene, &mut next);
        }
    } else {
        for step in 0..iterations {
            view.frame(kind, step);
        }
    }
    black_box(view);
    black_box(next);
}

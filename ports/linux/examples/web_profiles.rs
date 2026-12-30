// Compare the browser's actual uniforms with the native resolver, without
// adding a test surface to the public Rust API or opening a display.
#[cfg(not(test))]
#[allow(dead_code)]
#[path = "../../../crates/glassloom/src/calibration.rs"]
mod calibration;

#[cfg(not(test))]
#[allow(dead_code)]
#[path = "../../../patches/glass_sampling.rs"]
mod sampling;

#[cfg(not(test))]
fn main() {
    use calibration::{Environment, GlassProfiles, Lens};
    use serde_json::json;
    use std::io;

    let inputs: Vec<String> = serde_json::from_reader(io::stdin().lock()).unwrap();
    let mut results = Vec::new();
    for file in inputs {
        let pair = file.parse::<GlassProfiles>().unwrap();
        let mut cases = Vec::new();
        for dark in [false, true] {
            let profile = if dark { &pair.dark } else { &pair.light };
            for active in [false, true] {
                for refracts in [true, false] {
                    for (role, lens) in [
                        ("surface", Lens::Surface),
                        ("pull-sheet", Lens::PullSheet { width: 126. }),
                        ("group", Lens::Group),
                        ("menu", Lens::Menu { backdrop: None }),
                        ("slider", Lens::Slider { lift: 0.75 }),
                        ("switch", Lens::Switch { lift: 0.75 }),
                        (
                            "button",
                            Lens::Button {
                                pressed: true,
                                adjust_inactive: true,
                                mac26_regular: false,
                                exposure: None,
                            },
                        ),
                    ] {
                        let strengths = [0., 0.15, 0.5, 0.85, 1., profile.button_strength(dark)];
                        let strengths = if matches!(lens, Lens::PullSheet { .. }) {
                            &strengths[..1]
                        } else {
                            &strengths[..]
                        };
                        for &strength in strengths {
                            let params = profile.resolve(
                                strength,
                                lens,
                                Environment {
                                    active,
                                    dark,
                                    refracts,
                                    short_side: 42.,
                                },
                            );
                            let edge = params.group_edge;
                            let finish = params.finish;
                            let mut packed = [0.; 28];
                            packed[8] = strength;
                            packed[10] = if active { 0. } else { 1. };
                            packed[15] = if role == "group" { 2. } else { 1. };
                            packed[19] = if params.button_rim { 2. } else { 0. };
                            let depths = [0.25, 1., 1.25, 2.].map(|scale| {
                                packed[5] = scale;
                                packed[7] = params.frost * scale;
                                packed[16] = params.dispersion * scale;
                                packed[18] = -params.sheet_depth * scale;
                                [0., 1.].map(|contrast| {
                                    packed[11] = contrast;
                                    sampling::Lens::from(&packed).sampled_mip()
                                })
                            });
                            cases.push(json!({
                                "depths": depths,
                                "role": role, "active": active, "refracts": refracts, "dark": dark,
                                "strength": strength, "bend": params.bend, "frost": params.frost,
                                "dispersion": params.dispersion,
                                "sheetDepth": params.sheet_depth, "menuDiffusion": params.menu_diffusion,
                                "brightness": params.brightness, "button": params.button_rim,
                                "finish": [finish.rim_width, finish.highlight, finish.halo, finish.saturation],
                                "edge": [edge.diffusion, edge.falloff, edge.filtering, edge.shadow],
                            }));
                        }
                    }
                }
            }
        }
        results.push(json!({"saved": pair.to_string(), "cases": cases}));
    }
    serde_json::to_writer(io::stdout().lock(), &results).unwrap();
}

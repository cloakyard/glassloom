//! Compare solid menus against macOS 26 or tune live glass over textured hosts.
use super::*;
use glassloom::{GlassMenuSurface, gpui::Rgba};

const SAMPLES: [(&str, u32, usize); 6] = [
    ("Teal", 0x388fa3, 14),
    ("Slate", 0x252830, 9),
    ("Ivory", 0xeee7d6, 10),
    ("Plum", 0xa3617a, 11),
    ("Gold", 0xd59f36, 12),
    ("Blue", 0x4261c7, 13),
];

struct Reference {
    image: GlassImage,
    colors: [Rgba; 4],
}

#[derive(Default)]
pub(super) struct Menus {
    pub(super) live: bool,
    textures: menu_texture::Textures,
    scene: usize,
    sample: usize,
    last: Option<&'static str>,
    // Decode only the chosen pair. Changing the profile never changes the reference.
    loaded: Option<(bool, usize, Result<Reference, String>)>,
}

fn frame(dark: bool, sample: usize, open: bool) -> Result<image::RgbaImage, String> {
    let state = if open { "open" } else { "closed" };
    let theme = if dark { "dark" } else { "light" };
    let (_, color, index) = SAMPLES[sample];
    let path = Path::new(ROOT)
        .join("evidence/interaction/menu/tones/macos/after/tones")
        .join(theme)
        .join(format!("swiftui/{state}-{index:02}-{color:06x}.png"));
    let image = image::open(path).map_err(|_| "SwiftUI capture unavailable")?;
    if (image.width(), image.height()) != (640, 340) {
        return Err("Expected a 1× menu capture".into());
    }
    Ok(image.crop_imm(52, 38, 240, 240).into_rgba8())
}

fn readings(open: &image::RgbaImage, closed: &image::RgbaImage) -> [Rgba; 4] {
    // Use the bare left inset of the trigger, clear of the text and arrow.
    [
        (open, 122, 139),
        (open, 122, 67),
        (closed, 52, 48),
        (open, 52, 48),
    ]
    .map(|(frame, x, y)| {
        let [r, g, b, _] = frame.get_pixel(x, y).0;
        rgb(u32::from_be_bytes([0, r, g, b]))
    })
}

fn profile_readings(
    profile: &GlassProfiles,
    appearance: WindowAppearance,
    backdrop: Rgba,
) -> [Rgba; 4] {
    let [face, rim] = profile.opaque_menu_colors(appearance, Some(backdrop));
    let fill = |open| profile.opaque_menu_trigger_colors(appearance, Some(backdrop), open)[0];
    [face, rim, fill(false), fill(true)]
}

fn load(dark: bool, sample: usize, cx: &mut App) -> Result<Reference, String> {
    let crop = frame(dark, sample, true)?;
    let colors = readings(&crop, &frame(dark, sample, false)?);
    let image =
        GlassImage::from_rgba8(240, 240, 1., crop.into_raw(), cx).ok_or("Invalid menu capture")?;
    Ok(Reference { image, colors })
}

fn reading(title: &'static str, colors: [Rgba; 4]) -> Div {
    div()
        .w(px(240.))
        .flex()
        .flex_col()
        .gap(px(3.))
        .child(title)
        .children(
            ["Face", "Rim", "Closed", "Open"]
                .into_iter()
                .zip(colors)
                .map(|(name, color)| {
                    div()
                        .flex()
                        .items_center()
                        .gap(px(10.))
                        .child(
                            div()
                                .w(px(52.))
                                .h(px(18.))
                                .rounded(px(5.))
                                .bg(color)
                                .border_1()
                                .border_color(glassloom::gpui::rgba(0x88888866)),
                        )
                        .child(format!("{name}   #{:06X}", u32::from(color) >> 8))
                }),
        )
}

impl Menus {
    pub(super) fn next(&mut self) {
        if self.live {
            self.scene = (self.scene + 1) % menu_texture::NAMES.len();
        } else {
            self.sample = (self.sample + 1) % SAMPLES.len();
        }
    }

    pub(super) fn controls(&self, dark: bool) -> (&'static str, &'static [GlassParameter]) {
        use GlassParameter::*;
        if self.live {
            const fn optics(brightness: GlassParameter) -> [GlassParameter; 6] {
                [
                    MenuFrostScale,
                    MenuRefractionScale,
                    MenuSaturationScale,
                    brightness,
                    MenuShadowOpacity,
                    MenuPanelRadius,
                ]
            }
            const LIGHT: [GlassParameter; 6] = optics(MenuLightBrightness);
            const DARK: [GlassParameter; 6] = optics(MenuDarkBrightness);
            ("menu-optics", if dark { &DARK } else { &LIGHT })
        } else {
            (
                "menu-parameters",
                &[
                    MenuOpaqueTint,
                    MenuOpaqueRim,
                    MenuOpaqueClosed,
                    MenuOpaqueOpen,
                    MenuPanelRadius,
                    MenuShadowOpacity,
                ],
            )
        }
    }

    pub(super) fn render(
        &mut self,
        column: Div,
        dark: bool,
        baseline: bool,
        window: &Window,
        cx: &mut Context<Workbench>,
    ) -> Div {
        let choose = |name| {
            let view = cx.weak_entity();
            move |_: &mut Window, cx: &mut App| {
                let _ = view.update(cx, |this, cx| {
                    this.menus.last = Some(name);
                    cx.notify();
                });
            }
        };
        let backdrop = rgb(SAMPLES[self.sample].1);
        let live = GlassMenu::new("layers", "Layers")
            .item("Depth contours", choose("Depth contours"))
            .disabled_item("Currents")
            .submenu("Style", |m| {
                m.disabled_item("No fill")
                    .item("Ink", choose("Ink"))
                    .separator()
                    .submenu("Weight", |m| {
                        m.item("Fine", choose("Fine"))
                            .disabled_item("Medium")
                            .item("Heavy", choose("Heavy"))
                    })
            })
            .submenu("Unavailable", |m| m)
            .item("Soundings", choose("Soundings"))
            .separator()
            .item("Reset view", choose("Reset view"));
        let view = cx.weak_entity();
        let mode = GlassSegmentedPicker::new(
            "menu-mode",
            "Menu study",
            ["Solid", "Textures"],
            usize::from(self.live),
            move |i, _, cx| {
                let _ = view.update(cx, |this, cx| {
                    this.menus.live = i == 1;
                    cx.notify();
                });
            },
        );
        let column = column.child(mode);
        let row = || div().flex().justify_between().items_center().flex_none();
        let view = cx.weak_entity();
        if self.live {
            let palette = GlassSegmentedPicker::new(
                "menu-texture",
                "Backdrop",
                menu_texture::NAMES,
                self.scene,
                move |i, _, cx| {
                    let _ = view.update(cx, |this, cx| {
                        this.menus.scene = i;
                        cx.notify();
                    });
                },
            );
            // Match the 240 × 240 pt crop at (52,43) in the Mac fixture.
            // The left panel stays visible and has no rows to obscure its optics.
            let card = match self.textures.card(Path::new(ROOT), self.scene, dark, cx) {
                Ok(card) => card,
                Err(reason) => return column.child(palette).child(reason),
            };
            let surface = GlassMenuSurface::default();
            let surface = if surface.is_opaque(window) {
                surface.opaque_backdrop(self.textures.panel_color(&card))
            } else {
                surface
            };
            let live = live.surface(surface).opaque_trigger_backdrop(rgb(0x388fa3));
            let host = |image| {
                div()
                    .relative()
                    .w(px(240.))
                    .h(px(240.))
                    .bg(rgb(0x388fa3))
                    .child(div().absolute().left_0().top(px(60.)).child(image))
            };
            let lens = surface
                .element(window, cx)
                .absolute()
                .left(px(41.))
                .top(px(62.))
                .w(px(157.))
                .h(px(165.));
            let trigger = div().absolute().left(px(46.)).top(px(35.)).child(live);
            let material = if surface.is_opaque(window) {
                "Solid fallback   ·   Reduce Transparency"
            } else if baseline {
                "Regular glass   ·   Defaults"
            } else {
                "Regular glass   ·   Live profile"
            };
            return column
                .child(palette)
                .child(material)
                .child(
                    row()
                        .child(div().w(px(240.)).child("Panel only"))
                        .child(div().w(px(240.)).child("Interactive menu")),
                )
                .child(
                    row()
                        .child(host(card.clone().element()).child(lens))
                        .child(host(card.element()).child(trigger)),
                )
                .child(self.last.map_or_else(
                    || "Open Layers to compare the panel under real commands.".to_owned(),
                    |item| format!("Last command   ·   {item}"),
                ))
                .child("T  Backdrop     B  Compare defaults     V  Solid menus");
        }
        let view = cx.weak_entity();
        let live = live.opaque(true).opaque_backdrop(backdrop);
        let palette = GlassSegmentedPicker::new(
            "menu-host",
            "Menu background",
            SAMPLES.map(|(name, _, _)| name),
            self.sample,
            move |i, _, cx| {
                let _ = view.update(cx, |this, cx| {
                    this.menus.sample = i;
                    cx.notify();
                });
            },
        );
        if !matches!(self.loaded, Some((night, i, _)) if night == dark && i == self.sample) {
            self.loaded = Some((dark, self.sample, load(dark, self.sample, cx)));
        }
        let reference = match &self.loaded.as_ref().unwrap().2 {
            Ok(capture) => capture,
            Err(reason) => return column.child(reason.clone()),
        };
        let colors = profile_readings(GlassProfiles::current(cx), window.appearance(), backdrop);
        column
            .child(palette)
            .child(
                row()
                    .child(reading("SwiftUI   ·   1×", reference.colors))
                    .child(reading(
                        if baseline {
                            "Glassloom   ·   Defaults"
                        } else {
                            "Glassloom   ·   Live profile"
                        },
                        colors,
                    )),
            )
            .child(
                row().child(reference.image.clone()).child(
                    div()
                        .w(px(240.))
                        .h(px(240.))
                        .pt(px(40.))
                        .pl(px(46.))
                        .bg(backdrop)
                        .child(live),
                ),
            )
            .child(self.last.map_or_else(
                || "Open Layers to compare the live panel.".to_owned(),
                |item| format!("Last command   ·   {item}"),
            ))
            .child("T  Background     B  Compare defaults     V  Textures")
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reference_frames_match_the_selected_backdrops_and_menu_profile() {
        for (index, (_, host, _)) in SAMPLES.iter().enumerate() {
            for (dark, appearance) in [
                (false, WindowAppearance::Light),
                (true, WindowAppearance::Dark),
            ] {
                let open = frame(dark, index, true).unwrap();
                let closed = frame(dark, index, false).unwrap();
                let [_, r, g, b] = host.to_be_bytes();
                for image in [&open, &closed] {
                    assert_eq!(image.get_pixel(5, 5).0, [r, g, b, 255]);
                }
                let expected = profile_readings(&GlassProfiles::default(), appearance, rgb(*host));
                for ((actual, expected), tolerance) in readings(&open, &closed)
                    .into_iter()
                    .zip(expected)
                    .zip([2, 4, 2, 2])
                {
                    for (a, b) in u32::from(actual)
                        .to_be_bytes()
                        .into_iter()
                        .zip(u32::from(expected).to_be_bytes())
                    {
                        assert!(a.abs_diff(b) <= tolerance, "{host:06x} {dark} {a} {b}");
                    }
                }
            }
        }
    }
}

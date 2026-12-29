# Share review on iPhone, iPad and Web

SwiftUI chose the **icon** when the same item supplied both an image and an icon. Both occupied a square 64 pt on each side. The Web preview previously used the image first, with a 68 px image and a 40 px icon. It now uses a single 64 px slot and falls back from a failed icon to the image, then to the appropriate text or URL symbol. The dark reference showed white plates 64 pt across for text and 58 pt across for a URL. The [Postcard example](../../../site/src/pages/showcase/postcard.astro) supplies both assets in Icon mode.

## System reference

On December 30, 2026, XCTest tapped five SwiftUI ShareLink controls in the [catalog](../../../reference/catalog/AdaptivePage.swift) and dismissed each sheet outside the popover. The test checks that the original launcher is hittable again. It never selects a service. Each link uses the same text except for the reserved URL `https://lagoon.invalid/trips`. The screenshots are crops of the system navigation bar using its reported bounds. The image is blue and the icon is red.

| Simulator | Appearance | Image | Icon | Both | Text | URL |
| --- | --- | --- | --- | --- | --- | --- |
| iPhone 17, iOS 27.3 at 3× | [Light](iPhone/light/capture.json) | [Blue](iPhone/light/image.png) | [Red](iPhone/light/icon.png) | [Red](iPhone/light/both.png) | [Lagoon](iPhone/light/text.png) | [Host](iPhone/light/url.png) |
| iPhone 17, iOS 27.3 at 3× | [Dark](iPhone/dark/capture.json) | [Blue](iPhone/dark/image.png) | [Red](iPhone/dark/icon.png) | [Red](iPhone/dark/both.png) | [Lagoon](iPhone/dark/text.png) | [Host](iPhone/dark/url.png) |
| iPad A16, iPadOS 27.3 at 2× | [Light](iPad/light/capture.json) | [Blue](iPad/light/image.png) | [Red](iPad/light/icon.png) | [Red](iPad/light/both.png) | [Lagoon](iPad/light/text.png) | [Host](iPad/light/url.png) |
| iPad A16, iPadOS 27.3 at 2× | [Dark](iPad/dark/capture.json) | [Blue](iPad/dark/image.png) | [Red](iPad/dark/icon.png) | [Red](iPad/dark/both.png) | [Lagoon](iPad/dark/text.png) | [Host](iPad/dark/url.png) |

In the first light iPhone run the URL header settled at a grayscale span of 125. A shared visibility check expected at least 128 for primary ink. The screenshot showed the secondary URL and compass. The new test requires visible ink in both the symbol and text regions after a stable frame for untitled previews. The original threshold still applies to titled headers. All 20 headers passed a fresh run.

## Browser replay

On macOS 27.3.1, [24 profiles](web.jsonl) ran the same five cases in Chromium, Firefox and WebKit using the reference screen dimensions and scale. Standard motion used emulated taps and Escape. Reduced motion used Return. The browser and native checks both measure the white fallback plates from dark screenshots. The [browser test](../../../site/scripts/test-share-preview.mjs) checks visible artwork pixels, type, dimensions, gap, header text, button targets, motion preference, accessible name, initial and restored focus, dismissal, the exact approved payload and the outcome. The Web review keeps the complete selectable text or URL visible alongside any title. It does not copy the system destination list.

All 120 comparisons and 168 additional checks passed. Additional cases cover failed artwork decoding, unsupported adapters, a declined capability check, failed sharing followed by retry and a right-to-left multiline draft at 200% text size. Disabled actions remain visible. The review releases its text and artwork on dismissal. The [separate Postcard replay](../../web/postcard.json) covers 29 steps in each engine and theme, including keyboard navigation, outside dismissal and touch return.

The [Web controller](../../../ports/web/share.mjs) uses Glassloom button feedback for the three actions. Local adapters record calls without touching the clipboard or sending a message. An installed destination, permission prompts, spoken feedback, physical input and native share-sheet presentation timing remain unverified. ShareLink stays open.

## Repeat

Use the [catalog prerequisites](../../../reference/catalog/README.md), close the VMs and run each family separately. Pass each printed run directory to the extractor. Set `PACKAGE_DIR` to the extracted glassloom-web directory or the output of `node ports/web/build.mjs`.

```sh
./scripts/compare-catalog iPhone --interactions --screenshots --test testSharePreview
python3 scripts/verify-share-preview.py --capture iPhone "$PHONE_RUN"
./scripts/compare-catalog iPad --interactions --screenshots --test testSharePreview
python3 scripts/verify-share-preview.py --capture iPad "$TABLET_RUN"
node site/scripts/test-share-preview.mjs "$PACKAGE_DIR" > /tmp/glassloom-share.jsonl
python3 scripts/verify-share-preview.py --web /tmp/glassloom-share.jsonl
python3 scripts/verify-share-preview.py
```

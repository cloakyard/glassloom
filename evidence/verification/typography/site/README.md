# Website typography

The website and guides use the system font with natural tracking. Body copy uses 1.0625 rem, or 17 CSS px at a 16 px root and 34 at 200%. This is a web reading size informed by [Apple’s typography guidance](https://developer.apple.com/design/human-interface-guidelines/typography). CSS pixels and native points can differ. Titles respond to available space, and compact labels, code and captions retain separate roles.

## What changed

Measurements from the Chromium docs landing page, in CSS pixels with a 32 px root.

| Layout | Before | After |
| --- | ---: | ---: |
| Page width in an 820 px viewport | 1122 | 820 |
| Reading column in an 820 px viewport | 156 | 510 |
| Reading column in a 1440 px viewport | 144 | 624 |
| Usable search input width in a 320 px viewport | 0 | 191 |

Slimmer sidebars and wrapping headers keep the site title and controls available. When space runs out, Cancel moves above search. The full text of long queries can still scroll inside the input. Code and wide tables retain their own horizontal scrolling.

## Checks

On macOS 27.3.1 (26C91), Apple silicon, the [Playwright check](../../../../site/scripts/test-site-typography.mjs) passed on the production build with Chromium 161.0.8219.4, WebKit 27.2 and Firefox 162.0.1. It exercised 432 layouts across six pages, widths of 320, 390, 800, 820, 1152 and 1440 CSS px, light and dark appearance, and 16 and 32 px roots. Each engine checked the reading size, line height, system font stack, title hierarchy and tracking, page width, navigation hit testing and a 4.5∶1 contrast floor for sampled prose against its solid page background.

At 320 px and 200% text, emulated touch opened the guide menu and search. Escape dismissed the menu. The check entered a query, measured its typing area and results, and tapped Cancel in each appearance. A separate Chromium sweep checked all 65 documentation pages for overflow of the page, headings and top-level paragraphs at 200% across four widths.

Run against a production build because the development server omits the search index. From the repository root, install the site dependencies and Playwright browsers, then start a local server.

```sh
npm --prefix site run build
python3 -m http.server 4321 --directory site/dist --bind 127.0.0.1
```

In a second terminal, run `node site/scripts/test-site-typography.mjs`. Set `SITE_URL` to test another local preview.

This covers browser layout with reduced motion and simulated text scaling. Native Dynamic Type, physical touch and trackpad use, localized text, fallback glyphs and text over live glass need separate checks. No native visual parity or new component verification follows from this test.

# Glassloom showcase

The showcase adopts Cloakyard Air 1.11.4 for its public pages. The complete family contract and the unmodified production stylesheet live in this checkout. The asset manifest records the source paths, revision and SHA-256 digests. The build checks the family assets and shared social-card template before compiling Astro. [Family contract](design/contract.md) · [Asset manifest](design/bundle.json) · [Upstream revision](https://github.com/cloakyard/cloakyard/tree/5e11b15243e332696faa7cc5f0e900ab2bea05da/design/air)

## Product mark and link previews

The [circle](../artwork/contour-circle.png) and [rounded rectangle](../artwork/contour.png) adapt the polished tile, teal contours and gold trail from the [hero artwork](src/assets/glass-study.webp). Each shape was generated with its own glass edge using OpenAI image generation. Both WebP exports are 512 × 512. The site displays the circle at 36 × 36 CSS pixels. Documentation, browser tabs, offline demos and link previews use the same circle. Home-screen bookmarks use the rounded rectangle.

Run the following with the pinned site dependencies installed. The social command exports all three sizes before it renders the card. The separate [Icon Composer project](../artwork/Glassloom.icon) remains available for native work. Its Mac exporter writes to `target/native-brand`.

```sh
npm --prefix site exec -- playwright install chromium
npm --prefix site run render:social
npm --prefix site run build
```

The [1200 × 630 social card](public/og.png) pairs the mark with the same contour-map still as the landing page. Edit [the card copy](design/social.json) to change its text. CloakPDF and CloakTools use the same [Air template](design/social.html). The site embeds the image URL and description in every page’s HTML, with a revision derived from the PNG. The build checks the dimensions, file size, published bytes and Open Graph and Twitter Card tags for each route.

## Public surfaces

| Surface | Product-specific behavior |
| --- | --- |
| Landing | The contour map sits beside the introduction. The film plays inline at `/#film` with native controls, captions and a transcript. First Light, Clear and Frosted hold stills. Play transition runs once from Clear to Frosted. The homepage defers the movie until requested. The previous preview URL takes existing readers to the same section. The primary action opens the interactive glass study. The release badge sits beside the source link near the bottom of the page. Local links jump to the SwiftUI comparison, measured GPU timings and platform captures. |
| Motion | Merge lets the visitor adjust the distance between the sun and moon using 35 frames of the shared glass shader. The atlas loads near the viewport. Stretch and Refract reuse the switch and scroll recordings from the showcase. |
| Performance | The homepage has one selector for eight pairs of recorded Metal traces. The two lines show submissions by update after warm-up. A dashed stroke and a solid stroke distinguish layouts without relying on color. Build-time checks match submission counts and p95 to the saved report. |
| Platform support | Regular glass appears over the same tonal steps on Metal, D3D11 WARP, Wayland and WebGPU. The comparison appearance picker and the Dark captures button change all four captures together. Each platform links to its setup or working example. |
| Glass calibration | A live browser rendering and a SwiftUI capture share a fixed 2× crop. A channel difference view isolates the rim and interior. Edits follow the selected appearance and export to the native workbench. |
| Comparison | Presets select paired window captures. The slider and percentage field share 21 GPUI strength stops. Intermediate stops show GPUI alone. Frosted pairs with the documented SwiftUI thick-material composition. The Light and Dark controls choose the capture appearance. |
| Showcase | Four paired Mac recordings show merging controls, switch stretch, refraction and keyboard focus. Each example links to its evidence. Light and Dark select the recordings. Playback is explicit, with native controls available during playback and without JavaScript. |
| Test recordings | The archive groups the original measurements and captures by subject, with direct links from the guide and roadmap. Every study has a heading and an addressable section. The scroll study shows the first eight positions after idle, with separate rows for window recordings and Metal presentation. The single-event study plots first-position times against actual input intervals. The display comparison switches between the original before and after crops from a paired recording. The redraw comparison switches launch order, counts submissions for each resting position and reports missed motion separately. The paired wheel study separates view updates, window frames and filtered display positions over the same outward steps. It reports actual input spacing, agreement by position and the size of each timing comparison against SwiftUI. The rate, redraw and input controls work without JavaScript. |
| Platforms | Each desktop capture links to its source setup. The Web preview links to Settings. The caption links to the browser GPU check and Linux measurements for the selected appearance. |
| Component inventory | Search SwiftUI and Rust names in the Air reading layout. Filter measured, planned, verified and reference entries. The full inventory and evidence links work without JavaScript. |
| Integration, roadmap, source and privacy | Use the shared reading layout, native contents disclosure, focusable headings and a 65ch prose measure. Guide and roadmap sections come directly from the project Markdown. The roadmap builds linked progress bars from the five milestone checklists, with a segment for each milestone and a count in text. Wide code samples and tables scroll inside the reading column. |
| Missing page | The recovery page uses the public shell and links directly to the showcase and guide. Configure a static host to serve `404.html` with HTTP 404 for unknown URLs. |

The system appearance drives the page and its family mark. The recorded image pixels and decorative map retain their own colors. Product composition belongs in `src/styles/site.css`. The frame, buttons, segments and reading pages consume the shared classes in `src/styles/air.css`.

The header and footer link to [Glassloom on GitHub](https://github.com/cloakyard/glassloom) and its MIT license. The showcase also serves a local source reader at `/source/`. Set `PUBLIC_REPOSITORY_URL` at build time to point a fork at its own repository.

## Verify a visual change

Use the Node version in [.node-version](.node-version) and the npm version in [package.json](package.json) when refreshing the lockfile. SVGO 4.1 and css-select 6 still request css-what 7. The override keeps SVG optimization on a parser with the [selector escaping fix](https://github.com/advisories/GHSA-4x64-245j-54h4) and limits for nested selectors. Remove the override once both dependencies accept a fixed release. Check the resolved version with `npm --prefix site why css-what` and run `npm --prefix site audit`.

From the repository root, build the site and start a static preview.

```sh
npm --prefix site ci
npm --prefix site run build
npm --prefix site run preview -- --host 127.0.0.1 --port 4357
```

Install the test browsers once. Run the checks against the preview.

```sh
npm --prefix site exec -- playwright install chromium webkit firefox
SITE_URL=http://127.0.0.1:4357 npm --prefix site run test:showcase
```

The browser checks cover both appearances, desktop and compact navigation, enlarged text, keyboard entry, saved strength, preset comparisons and operation without JavaScript. Inspect the resting hero and actual captures visually in both appearances after changing the artwork or crop. Refresh family assets together from one source revision, update the manifest, and rerun the checks.

The December 5, 2026 review exercised the built site in Chromium, WebKit and Firefox. The upstream link audit covered the five public destinations and the missing-page response at 11 viewport sizes, with both appearances, keyboard focus, open menus and enlarged text. It recorded 664 layout and link-state checks, 236 keyboard checks and zero page errors. [Upstream link audit](https://github.com/cloakyard/cloakyard/blob/bf99d8e5f3b8dfd72c61abe72327926348cf5ae3/scripts/test-air-links.mjs)

## Documentation

The documentation at `/docs/` uses Astro Starlight for navigation, typography, code examples and keyboard search. Pagefind indexes the rendered content during the static build. The Rust ecosystem’s mdBook also supports a searchable book, and Docusaurus provides a separate documentation site generator. Starlight fits the existing Astro app and Cloudflare build. [Starlight on an existing site](https://starlight.astro.build/manual-setup/) · [Starlight search](https://starlight.astro.build/guides/site-search/) · [mdBook](https://rust-lang.github.io/mdBook/) · [Docusaurus search](https://docusaurus.io/docs/search)

Use a first-app tutorial for onboarding, task-based guides for controls, reference pages for supported platforms and APIs, and studies for explanations of the optics. This follows the four reader needs described by [Diátaxis](https://diataxis.fr/).

Edit the walkthroughs in [the integration guide](../docs/integration.md). Each second-level heading supplies one topic at `/docs/<heading-id>/` and retains its anchor in `/guide/`. Add its slug and link label to [the sidebar](src/docs/sidebar.mjs). The build checks that each topic appears once. Add standalone documentation pages as Markdown in `src/content/docs/docs/`. Run `SITE_URL=http://127.0.0.1:4357 npm --prefix site run test:docs` against the production preview to exercise the real search index, mobile navigation and links with JavaScript disabled.

## Production domain

The production hostname is [glassloom.cloakyard.com](https://glassloom.cloakyard.com). Astro generates canonical links for the public pages. The 404 page is excluded from indexing. Cloudflare Workers serves the static build and uses the custom domain in [wrangler.jsonc](wrangler.jsonc).

Workers Builds uses `/site` as its root directory. Leave automatic dependency installation enabled so Cloudflare reads the committed npm lockfile. Set the build command to `npm run build`. It checks the Cloakyard Air assets and renders the Astro site. To reproduce the build locally from `site/` and check the deployment bundle, run the following commands.

```sh
npm ci
npm run build
npm run check:worker
```

The production deploy command is `npx wrangler deploy`. For a pull request, Workers Builds runs `npx wrangler preview`. Wrangler serves the Astro build from `dist/`. The current and archived film URLs use a Worker that serves byte ranges from the `ASSETS` binding. The Wrangler build reads each film’s size from the built assets. Run `npm run test:film-delivery` from `site/` against a local Wrangler server to verify downloads and seeking. [Production notes and captions](../artwork/film/README.md) [Cloudflare static asset range requests](https://developers.cloudflare.com/workers/static-assets/billing-and-limitations/#range-requests) An authorized production deployment replaces the starter Worker at the configured hostname. Verify the homepage, `/docs/`, `/guide/`, `/source/registry-slider.rs.txt` and an unknown path returning HTTP 404 over HTTPS. [Cloudflare Workers Builds](https://developers.cloudflare.com/workers/ci-cd/builds/configuration/) · [Custom domains](https://developers.cloudflare.com/workers/configuration/routing/custom-domains/)

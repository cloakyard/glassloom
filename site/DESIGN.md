# Glassloom showcase

Use only [SwiftUI Liquid Glass, iOS 27 and iPadOS 27](design/contract.md) as design references. Check materials and motion against matched SwiftUI recordings. Keep the example controls interactive and label captures, simulations and measured results separately.

## Product mark and link previews

The [Icon Composer project](../artwork/Glassloom.icon) bends red, green and blue strands through a circular glass lens. Its 1024 px exports provide [light](../artwork/Glassloom-circle.png) and [dark](../artwork/Glassloom-circle-dark.png) circles for headers and tabs, a [rounded square](../artwork/Glassloom-square.png) for downloads and an [opaque tile](../artwork/Glassloom-tile.png) for the home screen. Keep the tile square so the OS can apply its own mask.

Open `artwork/Glassloom.icon` in Icon Composer to edit the individual strands, glass or rim. Save the project, then run `python3 scripts/export-brand.py` on macOS with Xcode 27 and Pillow installed. The [exporter](../scripts/export-brand.py) refreshes all four PNGs and checks six macOS appearances. With the PNGs in place, any platform with the pinned site dependencies can [resize the marks](scripts/render-brand.mjs) and regenerate the link preview.

```sh
npm --prefix site exec -- playwright install chromium
npm --prefix site run render:social
npm --prefix site run build
```

Check the 16, 32 and 64 px tab icons and the 36 px header at 100% zoom in both appearances. The [showcase tests](scripts/test-showcase.mjs) check the selected resolution, the background and all three strands at small sizes. The header provides 1×, 2× and 3× PNGs. The docs header and offline demos use the light and dark 72 px versions. The two 512 px downloads use WebP.

Run `SITE_URL=http://127.0.0.1:4357 npm --prefix site run test:showcase -- --brand-only` against the [local preview](#verify-a-visual-change) for a focused Chromium, WebKit and Firefox check.

The [1200 × 630 social card](public/og.png) pairs the mark with the [contour-map still](src/assets/glass-study.webp) from the landing page. Edit [the card copy](design/social.json) to change its text. The [card template](design/social.html) uses local assets. The site derives each icon and preview URL from its PNG so browsers can refresh a cached image. The build checks dimensions, published bytes, icon links and Open Graph and Twitter Card tags for every route.

## Public surfaces

| Surface | Product-specific behavior |
| --- | --- |
| Landing | The contour map sits beside the introduction. The film plays inline at `/#film` with native controls, captions and a transcript. First Light, Clear and Frosted hold stills. Play transition runs once from Clear to Frosted. The homepage defers the movie until requested. The previous preview URL takes existing readers to the same section. The primary action opens the interactive glass study. The release badge sits beside the source link near the bottom of the page. Local links jump to the SwiftUI comparison, measured GPU timings and platform captures. |
| Motion | Merge lets the visitor adjust the distance between the sun and moon using 35 frames of the shared glass shader. The atlas loads near the viewport. Stretch and Refract reuse the switch and scroll recordings from the showcase. |
| Performance | Three selectors compare eight recorded Metal workloads. The bars show p95 GPU time on the same scale. Time to screen stays visible. The build checks counts and p95 against the traces. Details and replay commands live in the frame time guide. |
| Platform support | Regular glass appears over the same tonal steps on Metal, D3D11 WARP, Wayland and WebGPU. Both appearance controls change all four captures together. Desktop links open setup instructions. The Web links open Settings and the GPU check. |
| Glass calibration | A live browser rendering and a SwiftUI capture share a fixed 2× crop. A channel difference view isolates the rim and interior. Edits follow the selected appearance and export to the native workbench. |
| Comparison | Presets pair SwiftUI and GPUI captures. Intermediate strengths show GPUI alone. Frosted uses thick material over Regular in SwiftUI. Clear and Regular scores appear in the accuracy disclosure. The comparison and platform captures load near the viewport when scripting is enabled. |
| Showcase | Four paired Mac recordings show merging controls, switch stretch, refraction and keyboard focus. Each example links to its evidence. Light and Dark select the recordings. Playback is explicit, with native controls available during playback and without JavaScript. |
| Test recordings | The archive groups the original measurements and captures by subject, with direct links from the guide and roadmap. Every study has a heading and an addressable section. The scroll study shows the first eight positions after idle, with separate rows for window recordings and Metal presentation. The single-event study plots first-position times against actual input intervals. The display comparison switches between the original before and after crops from a paired recording. The redraw comparison switches launch order, counts submissions for each resting position and reports missed motion separately. The paired wheel study separates view updates, window frames and filtered display positions over the same outward steps. It reports actual input spacing, agreement by position and the size of each timing comparison against SwiftUI. The rate, redraw and input controls work without JavaScript. |
| Component inventory | Search by SwiftUI or Rust name. Filter measured, planned, verified and reference entries. The full inventory and evidence links work without JavaScript. |
| Integration, roadmap, source and privacy | Use the shared reading layout, native contents disclosure, focusable headings and a 65ch prose measure. Guide and roadmap sections come directly from the project Markdown. The roadmap builds linked progress bars from the five milestone checklists, with a segment for each milestone and a count in text. Wide code samples and tables scroll inside the reading column. |
| Missing page | The recovery page uses the public shell and links directly to the showcase and guide. Configure a static host to serve `404.html` with HTTP 404 for unknown URLs. |

The system appearance drives the page. Recordings and artwork retain their own colors. [Showcase controls](src/styles/showcase.css) serve both the website and offline examples. [Page layout](src/styles/site.css) and the [social card](design/social.html) belong to Glassloom. The [asset manifest](design/bundle.json) covers only the two Cloakyard marks.

The header and footer link to [Glassloom on GitHub](https://github.com/cloakyard/glassloom) and its MIT license. The showcase also serves a local source reader at `/source/`. Set `PUBLIC_REPOSITORY_URL` at build time to point a fork at its own repository.

## Verify a visual change

Run `python3 scripts/check-versions.py` from the repository root to compare direct dependencies, Rust stable, the image digests and the Vulkan study packages with upstream releases. To spot a stale local installation, [prepare the contributor toolchain](../docs/integration.md#check-the-contributor-toolchain) and run `python3 scripts/check-installed.py` offline. The [dependency workflow](../.github/workflows/dependencies.yml) also checks the three development Cargo locks and both npm locks, audits npm advisories and builds the generated React starter outside the checkout with a fresh install. [Patched GPUI](../.github/workflows/upstream-gpui.yml) has a separate compatibility run.

Use the Node version in [.node-version](.node-version) and the npm version in [package.json](package.json) when refreshing the lockfile. The SVGO overrides select css-select 7 and css-what 8 for the [DOM traversal fix](https://github.com/advisories/GHSA-42h4-gpjh-8xhf) and [selector escaping fix](https://github.com/advisories/GHSA-4x64-245j-54h4). Remove them once SVGO resolves fixed versions on its own. Verify with `npm --prefix site ls css-select css-what domutils`, `npm --prefix site audit` and a site build.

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

## Documentation

The documentation at `/docs/` uses Astro Starlight for navigation, typography, code examples and keyboard search. Pagefind indexes the rendered content during the static build. The Rust ecosystem’s mdBook also supports a searchable book, and Docusaurus provides a separate documentation site generator. Starlight fits the existing Astro app and Cloudflare build. [Starlight on an existing site](https://starlight.astro.build/manual-setup/) · [Starlight search](https://starlight.astro.build/guides/site-search/) · [mdBook](https://rust-lang.github.io/mdBook/) · [Docusaurus search](https://docusaurus.io/docs/search)

Use a first-app tutorial for onboarding, task-based guides for controls, reference pages for supported platforms and APIs, and studies for explanations of the optics. This follows the four reader needs described by [Diátaxis](https://diataxis.fr/).

Edit the walkthroughs in [the integration guide](../docs/integration.md). Each second-level heading supplies one topic at `/docs/<heading-id>/` and retains its anchor in `/guide/`. Add its slug and link label to [the sidebar](src/docs/sidebar.mjs). The build checks that each topic appears once. Add standalone documentation pages as Markdown in `src/content/docs/docs/`. Run `SITE_URL=http://127.0.0.1:4357 npm --prefix site run test:docs` against the production preview to exercise the real search index, mobile navigation and links with JavaScript disabled.

## Production domain

The production hostname is [glassloom.cloakyard.com](https://glassloom.cloakyard.com). Astro generates canonical links for the public pages. The 404 page is excluded from indexing. Cloudflare Workers serves the static build and uses the custom domain in [wrangler.jsonc](wrangler.jsonc).

Workers Builds uses `/site` as its root directory. Leave automatic dependency installation enabled so Cloudflare reads the committed npm lockfile. Set the build command to `npm run build`. It checks the bundled assets and renders the Astro site. To reproduce the build locally from `site/` and check the deployment bundle, run the following commands.

```sh
npm ci
npm run build
npm run check:worker
```

The production deploy command is `npx wrangler deploy`. For a pull request, Workers Builds runs `npx wrangler preview`. Wrangler serves the Astro build from `dist/`. The current and archived film URLs use a Worker that serves byte ranges from the `ASSETS` binding. The Wrangler build reads each film’s size from the built assets. Run `npm run test:film-delivery` from `site/` against a local Wrangler server to verify downloads and seeking. [Production notes and captions](../artwork/film/README.md) [Cloudflare static asset range requests](https://developers.cloudflare.com/workers/static-assets/billing-and-limitations/#range-requests) An authorized production deployment replaces the starter Worker at the configured hostname. Verify the homepage, `/docs/`, `/guide/`, `/source/registry-slider.rs.txt` and an unknown path returning HTTP 404 over HTTPS. [Cloudflare Workers Builds](https://developers.cloudflare.com/workers/ci-cd/builds/configuration/) · [Custom domains](https://developers.cloudflare.com/workers/configuration/routing/custom-domains/)

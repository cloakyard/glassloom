# Three landing pages with Glassloom Web

Switch between three interactive mockups in one small Vite app. The examples use the public `@cloakyard/glassloom` package. They reuse photos from this checkout and process the samples in the browser. They have no file upload, account or server API.

| Open | Try it | What should happen |
| --- | --- | --- |
| `/#cloakpdf` | Hold Cover, drag across to Map, then release. Rotate the map and move it to the front. | The page changes on release. Print preview starts with the rotated map and includes all three pages. |
| `/#cloakimg` | Choose Portrait. Drag Brightness, turn on Mono and save the PNG. | The crop stays centered. The downloaded image is 753 × 941 pixels with the chosen settings. |
| `/#cloakresume` | Select Studio, enter your name, switch apps and return. | The name survives the round trip. Print preview contains only the résumé. Reset restores the sample without changing the other pages. |

## Run from this checkout

Use the [Web prerequisites](../../release/README.md#rehearse-the-npm-package). Start in the repository root with a fresh output directory. Until publication, install the candidate tarball through npm.

```sh
python3 scripts/package-web --npm target/launch-package
npm --prefix examples/web-launch install --no-save --no-package-lock --ignore-scripts "$PWD/target/launch-package/cloakyard-glassloom-0.3.0.tgz"
npm --prefix examples/web-launch run build
npm --prefix examples/web-launch run preview -- --host 127.0.0.1 --port 5173 --strictPort
```

Open [the sample](http://127.0.0.1:5173/#cloakpdf). Use `/?renderer=webgl#cloakimg` for WebGL 2 or `/?renderer=opaque#cloakresume` for the fallback. The default tries WebGPU first. Read `document.body.dataset.renderer` to see what actually started.

## Check interaction

With the [site test dependencies](../../release/README.md#rehearse-the-npm-package) and all three Playwright browsers installed, run this in another terminal at the repository root.

```sh
node site/scripts/test-launchers.mjs
```

The test routes touch gestures through Chromium. WebKit and Firefox use browser taps and mouse drags. It checks cancellation, release outside a button, selection on release, keyboard changes, composition during reset, switching apps, enlarged text, zoom, right-to-left layout and reduced motion. It also checks that tab labels stay visible during increased-contrast drags and that every photo caption has at least 4.5∶1 contrast in four viewport sizes. Check print preview and PNG content separately.

The [app](main.js) uses the same dock geometry for navigation and value pickers. Only the photo and shading enter the shared glass backdrop. The samples, editable text and exported pixels stay on the content side. The CSS includes safe areas for an edge-to-edge WebView.

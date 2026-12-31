# Glassloom

Liquid Glass controls for browser apps. Start with a native range input, then add a glass surface above your own artwork. Glassloom uses WebGPU, falls back to WebGL 2 and keeps controls usable without either renderer.

```sh
npm install @cloakyard/glassloom
```

## Try a slider

In a browser project with a bundler such as Vite, add a labeled control to the page.

```html
<label>Volume <input id="volume" type="range" value="50"></label>
```

Import the control in your client entry. Drag the thumb, or focus the slider and press Right to move from 50 to 51.

```js
import "@cloakyard/glassloom/layout.css";
import {mountTouchSlider} from "@cloakyard/glassloom/slider";

const slider = mountTouchSlider(document.querySelector("#volume"));
// Call slider.destroy() when removing the view.
```

## Draw glass

Use HTTPS or localhost. Size an artwork canvas and an output canvas to the same CSS box. Only paint artwork you have permission to show. The renderer never captures the page.

```html
<div style="position:relative;isolation:isolate;display:grid;place-items:center;height:20rem">
  <canvas id="art" aria-hidden="true" style="position:absolute;inset:0;width:100%;height:100%;z-index:-2"></canvas>
  <canvas id="glass" aria-hidden="true" style="position:absolute;inset:0;width:100%;height:100%;z-index:-1" hidden></canvas>
  <button id="play" type="button"><span>Play</span></button>
</div>
```

```js
import "@cloakyard/glassloom/layout.css";
import {loadShader, mountGlassButton, mountSurface} from "@cloakyard/glassloom";

const button = document.querySelector("#play");
let surface;
const press = mountGlassButton(button, {invalidate: () => surface?.invalidateLayout()});
surface = mountSurface({
  art: document.querySelector("#art"),
  canvas: document.querySelector("#glass"),
  layers: [press.layer],
  shader: loadShader,
  paintBackdrop(canvas) {
    const ctx = canvas.getContext("2d");
    const fill = ctx.createLinearGradient(0, 0, canvas.width, canvas.height);
    fill.addColorStop(0, "#66bde2");
    fill.addColorStop(1, "#fed39a");
    ctx.fillStyle = fill;
    ctx.fillRect(0, 0, canvas.width, canvas.height);
  },
});
// After changing the artwork or layout, call surface.invalidate().
// When removing the view, call press.destroy() and surface.destroy().
```

## React 19

Install React and React DOM in your app. Import `IconRail`, `PrecisionField` and `useEditorLayout` from `@cloakyard/glassloom/react`. For approved artwork, import `useEditorGlass` from `@cloakyard/glassloom/react-glass`. These entries ship TypeScript declarations. Load `@cloakyard/glassloom/editor.css` for the editor controls. A plain JavaScript app needs neither React package.

[Web guide](https://glassloom.cloakyard.com/docs/run-the-web-preview/) · [GPU check](https://glassloom.cloakyard.com/check-gpu/) · [Source](https://github.com/cloakyard/glassloom)

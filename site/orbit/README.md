# Orbit

Try the music player from the [Glassloom film](../../artwork/film/README.md) in a single offline page. The [SwiftUI project](../../reference/Orbit) gives you Apple's rendering of the same scene for comparison.

## Run the player

From a full checkout, use Node 24, npm and FFmpeg with WebP and MP3 encoding. Choose a new output name.

```sh
npm ci --prefix site
node site/orbit/build.mjs Orbit.html
```

Open **Orbit.html** in a browser that runs local JavaScript. You can also copy just that file to a phone. If a file viewer blocks scripts, serve the file over HTTPS. The local player sends no network requests.

1. Tap **Play**. Scrub the timeline, play the next track and tap the heart. Open **Favorites** to return to it. Favorites and playback history last until you reload.
2. Open the finish menu at the top. Check the active renderer, then switch between **Clear**, **Regular** and **Frosted**. Use the sun or moon to change appearance without changing the photo. **Solid** keeps the controls usable without refraction.
3. Drag the record sleeve. Watch a bright edge of the landscape pass under the player. Let go, then catch it on the return. Reduce Motion keeps the player still.
4. Slide from **Playing** toward **Queue**. The selection should follow your finger while the player stays visible. Release on Queue to switch, or release outside the bar to cancel. Try an immediate tap back. With a keyboard, use the arrow keys on the tabs and scrubber.

The player uses the [Web renderer](../../ports/web/README.md), the shared shader, one cached backdrop and the same tab dock and touch slider as other Glassloom apps. Only the supplied landscape feeds refraction. The cover, text and audio stay separate. WebGL 2 can take over when WebGPU offers no adapter. Reduced transparency, increased contrast and graphics failures can also select solid controls.

## Compare with SwiftUI

```sh
node site/orbit/native.mjs Orbit
open Orbit/Orbit.xcodeproj
```

On a Mac with Xcode 26 or newer, select the Orbit scheme and a Mac, iPhone or iPad destination, then press **⌘R**. For a physical iPhone or iPad, choose your signing team under **Signing & Capabilities** and use an available bundle identifier. The project includes the media and requires no package downloads.

Use the same track, appearance, display scale and input. Start with **First Light** paused. Compare the player rim and center separately before judging a gesture. The native player uses SwiftUI's Clear and Regular glass. Frosted combines Regular with a thick material, as in the [native reference](../../reference/SwiftUIGlass.swift). The system owns native tab placement and slider behavior. The finish setting affects the native player panel. The Web version also applies it to the toolbar and tab bar.

For a device comparison, record the OS build, browser, viewport, scale, refresh rate, accessibility settings and input. Match the panel size before measuring. Simulator and software-renderer checks cannot establish physical-device parity.

## Verify the offline file

The [Orbit workflow](../../.github/workflows/orbit.yml) runs the full check on the first relevant `dev` push at least seven days after the last passing build. It watches the player, media, Web renderer, shared shader, calibration and build dependencies. A skipped check links to the previous build and leaves its date unchanged.

For an immediate check after a risky change, include `[orbit]` in the last commit message of a push that touches a watched file. Once the workflow is on the default branch, you can also use **Actions → Orbit reference → Run workflow** and select `dev`. To test an existing HTML file locally, run the following from the repository root.

```sh
cd site
npx playwright install chromium firefox webkit
node orbit/test.mjs ../Orbit.html
```

The test runs with networking disabled. Chromium checks WebGPU and WebGL 2 separately, including a simulated missing adapter, touch cancellation, catching the sleeve mid-return, changed panel pixels and idle GPU submissions during playback. Firefox and WebKit check solid controls, keyboard selection and small layouts.

The workflow also compiles unsigned arm64 builds for macOS, the iOS simulator and iPhone and iPad devices. It checks that every build contains both images and all three tracks. A device comparison still requires running the app.

# Cancelling a Web image request

The [controller](../../../ports/web/async-image.mjs) used to leave the caller waiting when an image producer ignored cancellation. We reproduced the same symptom with a direct PNG request in Chromium. Removing the image source left the decoder promise pending while the server held the response open.

`load` and `refresh` now settle with `false` on cancellation, even if the producer or decoder has yet to finish. The controller still passes an abort signal to the producer and ignores late results. A producer must honor that signal to stop its own work. A cancelled refresh retains the last decoded image. Calling `clear()` drops the old file immediately.

| Cancelled request | [Before](before.json) settled | [After](after.json) settled |
| --- | ---: | ---: |
| Producer ignored cancel, replacement, clear or destruction | 0 of 24 | 24 of 24 |
| Direct PNG request stalled after the first eight bytes | 4 of 6 | 6 of 6 |

The [browser test](../../../site/scripts/test-async-image.mjs) checks producer settlement before a zero-delay timer, then forces a late success or rejection. It gives the interrupted network decode 100 ms. In the reports, `false` records the expected result and `"pending"` identifies a missed deadline. Both missed decodes were in Chromium. Three captures during each stalled download and one after cancellation kept every pixel of the earlier image. A broken connection, an empty 404 response and an invalid PNG all produced a recoverable failure. A cacheable image required one HTTP request per browser context across repeated loads. Fetch reuse depends on the browser and server policy.

## Comparing arrival and replacement

On December 29, 2026, [SwiftUI](../../../reference/interaction/AsyncImageReference.swift) loaded two 320 × 160 PNGs with opposite black and white halves. An accessibility press on Next image advanced each step in an inactive offscreen window on macOS 27.3.1 (26C91), Apple M2 Max, Xcode 27.3. The [native trees](swiftui/states.json) preserve both appearances with system contrast, transparency and motion at their defaults.

Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 ran the same 208 × 164 pt scene at 2×. Each repeated seven states using Space and Enter, then browser-routed taps. Light used standard motion. Dark used reduced motion. Neither fixture adds an animated transition. The Web test checked the host's role and label for each image, the placeholder and error text, and the absence of an animated effect on the output. After programmatic focus, all 36 keyboard actions kept focus on the same button. All 84 observations matched the reference content. All 36 displayed image crops matched the SwiftUI pixels and bounds exactly.

| State | SwiftUI | Web |
| --- | --- | --- |
| Empty or cleared | A new view with no URL shows Waiting for content | The host shows the same placeholder before the first load and after `clear()` |
| Invalid PNG | The failure branch shows Image unavailable | The host displays that message. After a failed replacement, the controller still exposes the previous image and key for recovery |
| [First](swiftui/light-first.png) and [second](swiftui/light-second.png) | The labeled image replaces the previous content | The first load uses a URL and the second uses an asynchronous Blob producer |
| [No new image](swiftui/light-nil.png) | Setting the URL to nil on the same view kept the second image in this run | Cancelling a pending replacement kept the second image |

This checks the default immediate replacement, decoded content and a representative accessible host. The Web controller supplies state and an image. The app provides the label, recovery action and presentation. The native nil-URL step measures the displayed result only. The transport and cancellation tests run on Web. Native network timing, custom animated transitions, spoken announcements, hardware touch and color-managed photography remain unverified.

## Repeat

From the repository root, install the [browser test dependencies](../../../docs/agent-inspection.md#first-replay) and run the current controller against the archived native captures. To test the packaged controller, pass the extracted module directory containing `async-image.mjs` as the first argument.

```sh
node site/scripts/test-async-image.mjs
```

For a new reference, use an unused directory in a logged-in 2× Mac session. The native fixture never orders the window onscreen.

```sh
mkdir -p target/arrival
swiftc -parse-as-library reference/interaction/AsyncImageReference.swift -o target/arrival/reference
target/arrival/reference target/arrival/native
node site/scripts/test-async-image.mjs ports/web target/arrival/native
```

To replay the earlier behavior, put `ports/web/async-image.mjs` from commit `3258bd479` in a separate directory. Pass that directory and `--baseline` to record the cancelled promises without requiring immediate settlement.

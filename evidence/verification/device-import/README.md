# Device import commands on the Web

The latest [browser comparison](commands/README.md) covers the three SwiftUI command labels, selection appearance, motion, focus, file transfers and interruptions while the app changes devices. The [focus replay](reconnect/README.md) covers device changes during dismissal. These checks exercise the public command group. Pairing, permissions and transfer ownership belong to the application.

## Earlier camera replay

In 13 [command checkpoints](results.json), the Web application imported two photographs from generated video. The keyboard and pointer each committed exactly one photograph. Both imports contained the expected four gray levels. After cancellation, permission loss, retry and unmount, all eight acquired video tracks had ended.

On December 30, 2026, Playwright drove full Chromium 161.0.8219.4 in headless mode on macOS 27.3.1 (26C91). The current Web build was `glassloom-67ec106dc39ec3c7`. The earlier extracted preview `glassloom-0739c9e97c467abf` produced the same report apart from its package identifier.

## How the application handles a camera

The [fixture](../../../site/scripts/device-import-fixture.mjs) supplies three actions to the packaged [command menu](../../../ports/web/commands.mjs). The browser provider belongs to the application, as in [Lightbox](../../../site/src/lightbox.ts). Glassloom handles keyboard navigation, availability, dismissal and focus restoration.

| State | Enabled actions | Result |
| --- | --- | --- |
| No camera or permission denied | None | Down selected no action. Escape restored Capture. |
| Connected and permitted | Take Photo | Removing the source on focus return prevented dispatch. |
| Waiting for the stream | Cancel | A delayed result was stopped on arrival, including after a retry or unmount. |
| Live preview | Use Photo and Cancel | The image changed only on Use Photo. A pointer cancellation kept the previous photograph. |
| Permission revoked or source removed | None | The open menu closed, preview detached and Capture regained focus. |

The [runner](../../../site/scripts/test-device-import.mjs) launches separate browsers for zero devices and a generated Y4M stream. It checks the synthetic device launch options before opening the fixture. The media request names the synthetic source by its exact identifier and disables audio. The source delivered 160 × 120 video at 15 frames per second. A moving marker verified that frames advanced. Four sample columns in each imported canvas measured 0, 75, 168 and 255.

The runner changed camera permission through Chromium's DevTools protocol in the isolated browser context. Two direct requests while denied raised `NotAllowedError`. The menu kept Take Photo disabled in that state. No system permission changes, real cameras or microphones were involved.

One race deliberately holds a successful browser result outside the application. At the cancellation checkpoint the runner still owns one live track. On delivery the application stops that stale track and retains the newer one. Other trials disconnect the provider during acquisition and destroy the application before delivery. No late result committed an image.

## Repeat

The [extended replay](reconnect/README.md) now checks 17 states, including immediate reconnection and navigation during capture. The original 13 states are preserved above.

Set `GLASSLOOM_WEB_PACKAGE` to an extracted glassloom-web directory and install Playwright's full Chromium browser. The headless shell alone did not provide camera capture in this environment.

```sh
node site/scripts/test-device-import.mjs > target/device-import.json
diff -u evidence/verification/device-import/reconnect/camera.json target/device-import.json
```

For another package or browser build, compare the action records separately from the version identifiers. This fixture tests application-level source removal and simulated camera permission changes. Physical disconnection, OS prompt interaction, paired scanner and tablet transfers and spoken announcements remain open.

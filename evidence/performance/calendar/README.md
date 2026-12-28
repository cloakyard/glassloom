# Moving within a Web calendar

Both [calendar controls](../../../ports/web/calendar.mjs) now keep the month heading and unaffected day buttons in place while the cursor moves. Each move changes the previous and next tab stop. The arrow buttons’ destination dates update only when necessary. Committing a date changes the selected button or buttons. A host update or month change still runs the full rendering path.

## Work per interaction

The [replay](../../../site/scripts/test-calendar-work.mjs) starts on March 1, 2024. It sends 30 repeated arrow keydowns forward and 30 back, then clicks the focused March 1 button 30 times. The single picker uses large French labels. The multiple picker uses compact Arabic labels and mirrored navigation. A DOM MutationObserver counted these changes in each of Chromium, Firefox and WebKit.

| Operation | Before | After |
| --- | ---: | ---: |
| Single picker, 60 moves | 2,880 | 234 |
| Multiple picker, 60 moves | 2,820 | 234 |
| Tab index writes during 60 moves | 1,860 | 120 |
| Child list changes during 60 moves | 240 | 0 |
| Single picker, 30 clicks on the selected date | 1,440 | 0 |
| Multiple picker, 30 toggles | 1,440 | 30 |

The last 30 changes are all updates to aria-pressed. The check also verifies a single tab stop, focus and selection on every move, callback counts, clearing the previous selection after cursor travel, retaining March 31 across leap February, explicitly choosing February 29 to change the preferred day and skipping an excluded date after a host update. The [960 localized layouts](../../verification/typography/calendar/README.md) passed again on this source, including emulated touch and mouse input.

## Synchronous time for 60 arrow moves

Playwright ran headless on an Apple M2 Max with macOS 27.3.1 (26C91). The [measurements](measured.csv) compare `bcc9ab6a3` to the updated source in four paired runs. Each run used one untimed pass followed by seven timed passes without observers or assertions. The values below are the median of the four run medians, in milliseconds. Run order alternated by pair in an ABBA sequence for the first build in each pair. Other development work was running on the host.

| Engine | Single before | Single after | Multiple before | Multiple after |
| --- | ---: | ---: | ---: | ---: |
| Chromium 161 | 7.75 | 1.30 | 29.95 | 1.30 |
| Firefox 162 | 7 | 5 | 7 | 4 |
| WebKit 27.2 | 5 | 4 | 7 | 5 |

These timings cover synchronous event dispatch, handler work and browser focus changes. The test relies on mutation counts for regression checks because browser clock precision and host load vary. It leaves screen presentation, held-key cadence, physical touch, assistive technology speech and performance across month boundaries open.

## Repeat

From the repository root with the site dependencies and Playwright browsers installed, run the following commands. The optional first argument points to the folder containing the calendar module and layout stylesheet.

```sh
previous=$(mktemp -d)
git archive bcc9ab6a3 ports/web | tar -xf - -C "$previous"
node site/scripts/test-calendar-work.mjs "$previous/ports/web" --baseline
node site/scripts/test-calendar-work.mjs
node site/scripts/test-calendar-type.mjs
```

## Linux font check

The [Ubuntu CI failure](https://github.com/cloakyard/glassloom/actions/runs/52314475292/job/161793065071) reproduced in Firefox 162.0.1 on Debian 12.15 ARM64 with Playwright 1.66.1 and its standard browser fonts. At a 16 px root with Thai localization, the desktop marker for day 1 had a 21 px text range and 19 px scroll height in a 16 px box. The compact Thai date numbers now prefer Liberation Sans on Linux where installed. With fonts-liberation 1.07.4 the text range measured 15 px and the scroll height matched the 16 px box. The heading, spoken dates, grid pitch and font size are unchanged.

The unmodified [calendar typography test](../../../site/scripts/test-calendar-type.mjs) passed 960 layouts each on this Linux environment and macOS 27.3.1. Chromium 161, Firefox 162 and WebKit 27.2 exercised mouse and emulated touch. The six Linux navigation and click checks matched the updated mutation counts above. Linux environments without the fallback font and native Thai numeral variants still need coverage.

## Packaged controls

The [standalone preview](../../../evidence/web/consumer.json) `glassloom-701296aa32c85c62` passed the calendar work and typography tests after extraction on macOS. Both builds produced the same ZIP and all 84 checksums matched. The same module passed [the UIKit comparison](../../../scripts/check-webkit-type) with `--dense` at five text sizes each on the iPhone 17 and iPad A16 simulators running 27.3. The ten sets of metrics matched the [recorded calendar and table values](../../verification/typography/dense.csv) to three decimals. Chromium and WebKit also passed 1,000 desktop graphics recovery checks apiece. These were functional checks. Mobile GPU timing and physical touch remain open.

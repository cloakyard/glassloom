# Calendar typography

The Web date and multiple-date pickers keep their calibrated geometry at the default size. The larger day grid uses a 14 CSS px date, 12 px weekday and 17 px heading at a 16 px root. The compact desktop grid uses 10, 10 and 13 px respectively. In browsers with iOS text styles, the calendar reads Body and Headline through the system font shorthand. The title can wrap above the arrows. The seven fixed columns limit how far numbers can grow, so two digits and the selected marker still fit. These choices follow [Apple’s typography guidance](https://developer.apple.com/design/human-interface-guidelines/typography).

The label for each button retains the full localized Gregorian date. The visible marker uses a localized number without a date suffix. Short or narrow weekday names come from the locale, with the existing two-letter English labels retained. Weekday elements survive month paging. Selected white text on the default blue measures 5.26∶1, up from 4.02∶1.

## Browser checks

On macOS 27.3.1 (26C91), Apple silicon, the [calendar check](../../../../site/scripts/test-calendar-type.mjs) passed on the packaged Web modules in Chromium 161.0.8219.4, WebKit 27.2 and Firefox 162.0.1. The 960 layouts cover a September 2024 page in 20 locales, both densities, 16, 20, 24 and 32 px root sizes, and two input configurations per engine. The light configuration used a 520 px viewport and mouse. The dark configuration used 320 px and emulated touch.

At 16 px root, the measured English grids retained these CSS dimensions.

| Layout | Calendar | Cell | Marker |
| --- | ---: | ---: | ---: |
| Large, mouse | 308 × 328 | 40 × 38 | 30 × 30 |
| Large, 320 px touch viewport | 320 × 366 | 44 × 44 | 30 × 30 |
| Desktop | 138 × 148 | 18.5 × 18 | 16 × 16 |

The check also exercises RTL day navigation with an excluded day, paging without selection, Space, a corner tap, and Go to today inside a floating host. The [existing calendar consumer](../../../../site/scripts/test-calendar-consumer.mjs) passed separately in the same engines under both input configurations after a sizing fix. A percentage preferred width had collapsed a floating RTL host to 8.5 px, moving the Today button offscreen. The calendar now supplies its intrinsic width and constrains it to the space available.

From the repository root with site dependencies and Playwright browsers installed, run the following commands. The package builder expects a new directory.

```sh
version=$(node ports/web/build.mjs target/calendar-type)
node site/scripts/test-calendar-type.mjs "target/calendar-type/$version"
```

Omit the module directory to check the working source. These browser measurements cover opaque layouts and input. The [iPhone and iPad simulator sweep](../dense.csv) checks Dynamic Type separately. Physical touch, live glass contrast, screen reader pronunciation and a new native visual comparison require separate evidence. The compact desktop style is for pointer input. Use the large style with at least 308 CSS px of interior grid space for seven 44 px touch targets.

// Modal focus arrives immediately. Wait for the presenting element itself
// only when a hit or a measurement needs its resting screen coordinates.
// Descendant animations can be continuous (for example, progress spinners).
export async function waitForPresentation(locator) {
  await locator.evaluate(async element => {
    await Promise.all(element.getAnimations().map(animation => animation.finished));
  });
}

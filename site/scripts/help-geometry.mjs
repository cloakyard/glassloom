import assert from "node:assert/strict";

// Playwright's Firefox boundingBox can subtract fractional page coordinates
// (27.99999237060547 for 28 CSS pixels). Check the element's layout exactly
// and independently reject transforms that resize the visible hit target.
export async function helpSize(locator, diameter) {
  const size = await locator.evaluate(el => ({width:el.offsetWidth, height:el.offsetHeight}));
  assert.deepEqual(size, {width:diameter, height:diameter});
  const box = await locator.boundingBox();
  assert.ok(box, "Help target is not visible");
  for (const axis of ["width", "height"]) {
    assert.ok(Math.abs(box[axis] - diameter) <= 0.0001,
      `Expected Help ${axis} of ${diameter} CSS pixels, measured ${box[axis]}`);
  }
  return size;
}

// macOS WebKit can reserve plain Tab for text fields. Probe a separate
// page once per browser so keyboard navigation also works when enabled
// globally, without changing the user's preference or moving test focus.
const bindings = new WeakMap();
export async function tabKey(page) {
  const browser = page.context().browser();
  if (process.platform !== "darwin" || browser.browserType().name() !== "webkit") return "Tab";
  if (!bindings.has(browser)) {
    const probe = await browser.newPage();
    try {
      await probe.setContent('<input><button>Next</button><input>');
      await probe.locator("input").first().press("Tab");
      const includesButtons = await probe.locator("button").evaluate(el => document.activeElement === el);
      bindings.set(browser, includesButtons ? "Tab" : "Alt+Tab");
    } finally {
      await probe.close();
    }
  }
  return bindings.get(browser);
}

// The host chooses whether a layout is durable. Never serialize a controller
// or a document. Only validated size fields cross this boundary.
export const dimension = (min: number, max = Number.MAX_SAFE_INTEGER) =>
  (n: unknown): n is number => typeof n === "number" && n >= min && n <= max;

type Dimensions = Record<string, number | null>;
type Checks<T> = {[K in keyof T]: (n: unknown) => n is T[K]};

export function panePreferences<T extends Dimensions>(name: string, checks: Checks<T>) {
  const key = "glassloom." + name + ".layout";
  const fields = Object.keys(checks);
  let previous: string | null = null;
  let initial: T | null = null;
  const valid = (sizes: Record<string, unknown>) =>
    fields.every(field => Object.hasOwn(sizes, field) && checks[field](sizes[field]));

  // A downloaded file may have an opaque origin or share a storage area
  // with unrelated local files. Keep those layouts in the open page.
  let available = location.protocol === "https:" || location.protocol === "http:";
  if (available) {
    try {
      previous = localStorage.getItem(key);
      if (previous !== null) {
        const record = JSON.parse(previous);
        if (record?.version === 1 && Object.keys(record).length === fields.length + 1 && valid(record)) {
          initial = Object.fromEntries(fields.map(field => [field, record[field]])) as T;
        } else available = false;
      }
    } catch { available = false; }
  }

  function write(sizes: T | null) {
    if (!available || (sizes && !valid(sizes))) return false;
    try {
      // A stale tab should not bring back a layout forgotten elsewhere.
      if (localStorage.getItem(key) !== previous) return false;
      const next = sizes === null ? null : JSON.stringify({
        version: 1, ...Object.fromEntries(fields.map(field => [field, sizes[field]])),
      });
      if (next === previous) return true;
      if (next === null) localStorage.removeItem(key);
      else localStorage.setItem(key, next);
      previous = next;
      return true;
    } catch { return false; }
  }
  return {initial, write};
}

// The checkbox opts in to updates on future commits. A failed write must
// leave the controls usable and make clear which settings survived.
export function rememberPanes<T extends Dimensions>(
  store: ReturnType<typeof panePreferences<T>>, read: () => T,
) {
  const toggle = document.querySelector<HTMLInputElement>("#remember")!;
  const feedback = document.getElementById("memory")!;
  toggle.checked = store.initial !== null;
  function apply() {
    if (store.write(toggle.checked ? read() : null)) {
      feedback.textContent = "";
    } else {
      toggle.checked = false;
      feedback.textContent = "Could not change saved sizes. Edits stay in this page.";
    }
  }
  toggle.addEventListener("change", apply);
  return () => { if (toggle.checked) apply(); };
}

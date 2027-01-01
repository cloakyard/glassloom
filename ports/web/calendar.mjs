import {bindContact, changedAttribute, choiceAt, disabledRegion, sameBox} from "./contact.mjs";
import {shapeLayer} from "./surface.mjs";

// Compare civil days as canonical ISO strings. All arithmetic uses UTC,
// including formatting and years 1–99 (Date.UTC would treat them as 1901–99).
const asDate = iso => new Date(iso + "T00:00:00Z");
const dayOf = iso => Number(iso.slice(-2));
const monthOf = iso => iso.slice(0, 7);
const dayIn = (month, n) => month + "-" + String(n).padStart(2, "0");
function validate(iso) {
  if (typeof iso !== "string" || !/^\d{4}-\d\d-\d\d$/.test(iso) || iso.startsWith("0000") ||
      !Number.isFinite(+asDate(iso)) || asDate(iso).toISOString().slice(0, 10) !== iso) {
    throw new RangeError("Expected a Gregorian day in YYYY-MM-DD format");
  }
  return iso;
}
function civil(date) {
  const year = date.getUTCFullYear();
  return year > 0 && year <= 9999 ? date.toISOString().slice(0, 10) : null;
}
function shift(iso, days) {
  const date = asDate(iso);
  date.setUTCDate(date.getUTCDate() + days);
  return civil(date);
}
function endOf(month) {
  const date = asDate(dayIn(month, 1));
  date.setUTCMonth(date.getUTCMonth() + 1, 0);
  return civil(date);
}

function availability({min, max, excluded}) {
  const within = iso => iso && iso >= min && iso <= max;
  const allowed = iso => !!within(iso) && !excluded.has(iso);
  function next(iso, step) {
    while (within(iso) && excluded.has(iso)) iso = shift(iso, step);
    return within(iso) ? iso : null;
  }
  function initial(iso) {
    const start = iso < min ? min : iso > max ? max : iso;
    return next(start, 1) ?? next(start, -1);
  }
  function edge(iso, last) {
    const month = monthOf(iso);
    const first = dayIn(month, 1), end = endOf(month);
    const target = last ? next(end > max ? max : end, -1) : next(first < min ? min : first, 1);
    return target && monthOf(target) === month ? target : null;
  }
  // Keep the preferred day across shorter months. Search within the target
  // month first, then skip any completely unavailable months in travel order.
  function page(iso, preferred, delta) {
    const date = asDate(iso);
    date.setUTCMonth(date.getUTCMonth() + delta, 1);
    for (let first = civil(date); first; first = civil(date)) {
      const month = monthOf(first), last = endOf(month);
      if (first > max || last < min) break;
      const start = first < min ? min : first, end = last > max ? max : last;
      const day = Math.max(dayOf(start), Math.min(dayOf(end), preferred));
      for (let n = day; n <= dayOf(end); n++) if (allowed(dayIn(month, n))) return dayIn(month, n);
      for (let n = day - 1; n >= dayOf(start); n--) if (allowed(dayIn(month, n))) return dayIn(month, n);
      date.setUTCMonth(date.getUTCMonth() + Math.sign(delta));
    }
    return null;
  }
  return {allowed, next, initial, edge, page};
}

function dateSet(values) {
  if (!Array.isArray(values) && !(values instanceof Set)) throw new TypeError("Expected an array or Set of dates");
  return new Set(Array.from(values, validate));
}

function formats(locale) {
  const formatter = options => new Intl.DateTimeFormat(locale, {calendar: "gregory", timeZone: "UTC", ...options});
  return {large: formatter({month: "long", year: "numeric"}), desktop: formatter({month: "short", year: "numeric"}),
    label: formatter({month: "long", day: "numeric", year: "numeric"}),
    // Day-only dates can include a suffix such as 日. Keep it in the spoken
    // date, while each marker contains only the localized day number.
    number: new Intl.NumberFormat(locale, {useGrouping: false}),
    weekday: formatter({weekday: "short"}), narrow: formatter({weekday: "narrow"})};
}

function weekdayLabels(format, firstWeekday, make) {
  const english = format.weekday.resolvedOptions().locale.startsWith("en");
  const days = Array.from({length: 7}, (_, i) => asDate(dayIn("2024-01", 7 + (firstWeekday + i) % 7)));
  const labels = days.map(date => format.weekday.format(date));
  // Some locales use full weekday names even for "short". Use Intl's narrow
  // form for the whole row instead of slicing a localized word or grapheme.
  const long = labels.some(label => label.length > 4);
  return labels.map((label, i) => {
    const node = make("span", "weekday");
    if (english) node.textContent = label.slice(0, 2);
    else if (long) node.textContent = format.narrow.format(days[i]);
    else {
      const short = make("span", "short"), narrow = make("span", "narrow");
      short.textContent = label;
      narrow.textContent = format.narrow.format(days[i]);
      node.append(short, narrow);
    }
    return node;
  });
}

function mountCalendar(host, options, multiple) {
  if (host.childElementCount) throw new TypeError("Expected an empty calendar host");
  const doc = host.ownerDocument;
  const make = (tag, name) => {
    const node = doc.createElement(tag);
    node.className = "gl-calendar-" + name;
    if (tag === "button") node.type = "button";
    return node;
  };
  const element = make("div", "picker"), header = make("div", "header"), heading = make("span", "heading");
  const back = make("button", "back"), today = make("button", "today"), forward = make("button", "forward");
  const weekdays = make("div", "weekdays"), grid = make("div", "days");
  element.setAttribute("role", "group");
  element.tabIndex = -1;
  weekdays.setAttribute("aria-hidden", "true");
  header.append(heading, back, today, forward);
  element.append(header, weekdays, grid);
  const events = new AbortController();
  const {signal} = events;
  let state = {min: "0001-01-01", max: "9999-12-31", firstWeekday: 0, size: "large",
    locale: "en-US", dir: "ltr", excluded: new Set(), value: multiple ? new Set() : undefined};
  let cursor, preferred, range, format, rendered, weekdayKey;
  const buttons = new Map();
  const active = () => element.getRootNode().activeElement;
  const selected = iso => multiple ? state.value.has(iso) : state.value === iso;
  const value = () => multiple ? [...state.value].sort() : state.value;
  const blocked = () => state.disabled || !range.allowed(cursor);
  function syncPressed(iso, button = buttons.get(iso)) {
    if (!button) return; // A single selection can be on another page.
    const pressed = String(selected(iso));
    if (button.getAttribute("aria-pressed") !== pressed) button.setAttribute("aria-pressed", pressed);
  }
  function target(button, date) {
    if (button.disabled !== !date) button.disabled = !date;
    const next = date || "";
    if (button.dataset.target !== next) button.dataset.target = next;
  }
  function syncPages(disabled) {
    target(back, !disabled && range.page(cursor, preferred, -1));
    target(forward, !disabled && range.page(cursor, preferred, 1));
  }
  function paint() {
    const month = monthOf(cursor), first = dayIn(month, 1);
    const desktop = state.size === "desktop", rtl = state.dir === "rtl";
    const disabled = blocked();
    const labels = state.labels ?? {};
    grid.style.touchAction = disabled || state.swipe === false ? "" : "pan-y pinch-zoom";
    element.dir = state.dir;
    element.lang = state.locale;
    element.dataset.size = state.size;
    element.setAttribute("aria-label", state.label);
    element.setAttribute("aria-disabled", String(disabled));
    heading.textContent = format[state.size].format(asDate(first));
    function navigation(button, label, text) {
      button.setAttribute("aria-label", label);
      button.textContent = text;
    }
    navigation(back, labels.previous ?? "Previous month", rtl ? "›" : "‹");
    navigation(forward, labels.next ?? "Next month", rtl ? "‹" : "›");
    syncPages(disabled);
    today.hidden = !desktop || !state.today;
    navigation(today, labels.today ?? "Go to today", "•");
    target(today, !disabled && range.allowed(state.today) && state.today);

    // Keep real day buttons stable while moving or toggling within a page.
    const week = [state.locale, state.firstWeekday].join("/");
    if (weekdayKey !== week) {
      weekdayKey = week;
      weekdays.replaceChildren(...weekdayLabels(format, state.firstWeekday, make));
    }
    const key = [month, state.size, week].join("/");
    if (rendered !== key) {
      rendered = key;
      buttons.clear();
      const offset = (asDate(first).getUTCDay() + 7 - state.firstWeekday) % 7;
      const cells = Array.from({length: 42}, (_, i) => {
        const iso = shift(first, i - offset);
        if (!iso || monthOf(iso) !== month) {
          const spacer = make("span", "context");
          spacer.setAttribute("aria-hidden", "true");
          if (desktop && iso) spacer.textContent = format.number.format(dayOf(iso));
          return spacer;
        }
        const button = make("button", "day");
        button.dataset.date = iso;
        button.setAttribute("aria-label", format.label.format(asDate(iso)));
        const marker = make("span", "marker");
        marker.textContent = format.number.format(dayOf(iso));
        button.append(marker);
        buttons.set(iso, button);
        return button;
      });
      grid.replaceChildren(...cells);
    }
    for (const [iso, button] of buttons) {
      button.disabled = disabled || !range.allowed(iso);
      button.tabIndex = !button.disabled && iso === cursor ? 0 : -1;
      syncPressed(iso, button);
      if (iso === state.today) button.setAttribute("aria-current", "date");
      else button.removeAttribute("aria-current");
    }
  }

  function update(patch, {resetPage = false} = {}) {
    if (signal.aborted) return;
    const next = {...state, ...patch};
    if (!next.label || !["large", "desktop"].includes(next.size) || !["ltr", "rtl"].includes(next.dir) ||
        !Number.isInteger(next.firstWeekday) || next.firstWeekday < 0 || next.firstWeekday > 6) {
      throw new RangeError("Expected a calendar label, valid size, direction and first weekday");
    }
    validate(next.min);
    validate(next.max);
    if (next.today != null) validate(next.today);
    if ("excluded" in patch) next.excluded = dateSet(next.excluded);
    if (multiple && "value" in patch) next.value = dateSet(next.value);
    const seed = validate(multiple ? next.anchor : next.value);
    const reanchor = resetPage || seed !== (multiple ? state.anchor : state.value);
    const nextFormat = format && next.locale === state.locale ? format : formats(next.locale);
    const nextRange = availability(next);
    const wanted = reanchor ? seed : cursor;
    const date = nextRange.initial(wanted) ?? wanted;
    cancelPress();
    const focused = element.contains(active());
    if (reanchor || cursor !== date) preferred = dayOf(date);
    cursor = date;
    state = next;
    range = nextRange;
    format = nextFormat;
    paint();
    // A host refresh between Tab and Enter must not turn a month
    // command into a day selection. Retire unavailable commands only.
    if (focused) {
      const current = active();
      if (!header.contains(current) || current.hidden || unavailable(current))
        (blocked() ? element : buttons.get(cursor)).focus({preventScroll: true});
    }
  }
  function navigate(iso, paging = false) {
    if (signal.aborted || blocked() || !range.allowed(iso)) return false;
    // A host reveal or key can take over without replacing the grid.
    if (press) cancelPress();
    const previous = cursor, oldPreferred = preferred;
    if (!paging) preferred = dayOf(iso);
    cursor = iso;
    let button = buttons.get(iso);
    if (!button) {
      paint();
      button = buttons.get(iso);
    } else {
      // Host updates and month changes still repaint. Within the same
      // month, only the tab stop and preferred paging day can move.
      if (previous !== iso) {
        buttons.get(previous).tabIndex = -1;
        button.tabIndex = 0;
      }
      if (oldPreferred !== preferred) syncPages(false);
    }
    button.focus({preventScroll: true});
    return true;
  }
  function choose(iso) {
    if (blocked() || !range.allowed(iso)) return;
    const binding = state, previous = state.value;
    const changed = multiple || previous !== iso;
    if (multiple) {
      if (!state.value.delete(iso)) state.value.add(iso);
    } else if (changed) {
      state.value = iso;
      syncPressed(previous);
    }
    if (changed) syncPressed(iso);
    navigate(iso);
    // Moving focus can synchronously load another calendar or unmount it.
    if (changed && !signal.aborted && state===binding) state.onChange?.(value());
  }
  header.addEventListener("click", event => {
    const button = event.target.closest("button");
    if (button?.dataset.target && button.matches(":enabled") && !disabledRegion(button))
      navigate(button.dataset.target, button !== today);
  }, {signal});
  function unavailable(button) {
    return button && (button.matches(":disabled") || disabledRegion(button));
  }
  grid.addEventListener("click", event => {
    const day = event.target.closest("button:enabled");
    if (day?.dataset.date && !disabledRegion(day)) choose(day.dataset.date);
  }, {signal});
  grid.addEventListener("keydown", event => {
    const {key, shiftKey} = event;
    if (event.altKey || event.ctrlKey || event.metaKey || event.isComposing || blocked() || disabledRegion(event.target)) return;
    const paging = key === "PageDown" || key === "PageUp";
    if (shiftKey && !paging) return;
    const right = state.dir === "rtl" ? -1 : 1;
    const steps = {ArrowLeft: -right, ArrowRight: right, ArrowUp: -7, ArrowDown: 7};
    let target;
    if (Object.hasOwn(steps, key)) {
      const by = steps[key];
      target = range.next(shift(cursor, by), by);
    } else if (key === "Home" || key === "End") target = range.edge(cursor, key === "End");
    else if (paging) target = range.page(cursor, preferred, (shiftKey ? 12 : 1) * (key === "PageDown" ? 1 : -1));
    else if (key === "Enter" || key === " ") {
      if (press) cancelPress();
      if (event.repeat) event.preventDefault();
      return; // Let the native button dispatch one click.
    } else return;
    event.preventDefault();
    if (press) cancelPress();
    if (target) navigate(target, paging);
  }, {signal});
  // Paging never commits a day. Share the keyboard paging path, including
  // preferred dates, skipped months, limits and mirrored navigation.
  let press;
  const win = doc.defaultView;
  const gridDirection = () => win.getComputedStyle(grid).direction;
  const cancelPress = bindContact(element, {
    signal, capture:false, coalesced:true,
    begin(event,lifetime) {
      const button = event.target.closest("button");
      const inGrid = grid.contains(event.target);
      const swipe = inGrid && event.pointerType === "touch";
      const disabled = unavailable(button);
      // A swipe can start on an excluded date. A tap there cannot select it.
      if (blocked() || (!swipe && (!button || disabled))) return disabled ? "disabled" : false;
      if (event.pointerType === "touch") event.preventDefault();
      const group = inGrid ? grid : header;
      const anchor = swipe ? grid : button;
      const box = anchor.getBoundingClientRect(), dir = gridDirection();
      const moved = () => !sameBox(box,anchor.getBoundingClientRect()) || gridDirection()!==dir;
      const layout = () => { if (moved()) cancelPress(); };
      const size = new win.ResizeObserver(layout);
      size.observe(anchor);
      // Watch the original cell and grid, not unrelated day labels. A
      // transient disable, remount or mirror must also retire the grip.
      const changed = records => records.some(r=>r.type==="childList" || changedAttribute(r));
      const edits = new win.MutationObserver(records=>{
        if (changed(records)) cancelPress();
      });
      const mirror = {attributeOldValue:true,attributeFilter:["dir"]};
      edits.observe(element,mirror);
      edits.observe(group,{childList:true,attributeOldValue:true,attributeFilter:["dir","aria-disabled","inert","hidden"]});
      if (button) edits.observe(button,{attributeOldValue:true,
        attributeFilter:["disabled","aria-disabled","inert","hidden","data-date","data-target"]});
      const options = {signal:lifetime,capture:true};
      // On mouse down WebKit may focus the calendar group instead of a
      // header button. Other focus transfers retire the pending click.
      const focus = e => {
        const node = e.composedPath()[0];
        if (swipe || (node!==button && node!==element)) cancelPress();
      };
      const scope = element.getRootNode();
      for (const root of scope===doc ? [doc] : [doc,scope]) {
        root.addEventListener("scroll",layout,options);
        root.addEventListener("focusin",focus,options);
      }
      lifetime.addEventListener("abort",()=>{
        size.disconnect();
        edits.disconnect();
      },{once:true});
      const valid = () => !changed(edits.takeRecords()) && !moved();
      if (!swipe) {
        press = {button,valid};
        return "native";
      }
      const {clientX:x,clientY:y} = event;
      const pan = point => {
        const dy = Math.abs(point.clientY-y);
        return dy>=6 && dy>=Math.abs(point.clientX-x);
      };
      press = {day:disabled ? null : button,pan,valid,width:box.width,dir};
    },
    move({axis},event,history) {
      // A turn into vertical scrolling wins even if a later sample in
      // the same packet comes back across the horizontal page threshold.
      if (axis==="y" || (axis==="x" && (press.pan(event) || history?.some(press.pan)))) return cancelPress();
      // Drain mutations before bindContact disconnects the observers.
      if (event.type==="pointerup" && !press.valid()) cancelPress();
    },
    end({axis,dx,dy},event) {
      const {day,button,width,dir} = press;
      press = null;
      if (button) return choiceAt(element,event.clientX,event.clientY)===button;
      // A browser can omit the compatibility click on the first tap after
      // a swipe. Accept release in the original cell and consume that click.
      if (!axis) {
        if (day?.matches(":enabled") && !disabledRegion(day) &&
            choiceAt(grid,event.clientX,event.clientY) === day) {
          choose(day.dataset.date);
        }
        return false;
      }
      if (state.swipe === false || axis !== "x" || Math.abs(dx) < Math.max(32, width*.18) ||
          Math.abs(dx) <= Math.abs(dy)) return;
      const direction = (dx < 0) !== (dir === "rtl") ? 1 : -1;
      const target = range.page(cursor, preferred, direction);
      if (target) navigate(target,true);
    },
    cancel() { press = null; },
  });
  update(options);
  host.append(element);
  return {element, update, get value() { return value(); }, get cursor() { return cursor; },
    reveal: iso => navigate(validate(iso)),
    layer(profile) {
      return {...shapeLayer(element, profile), present({live}) { element.toggleAttribute("data-live", live); }};
    },
    destroy() { events.abort(); element.remove(); }};
}

export function mountDatePicker(host, options) { return mountCalendar(host, options, false); }
export function mountMultiDatePicker(host, options) { return mountCalendar(host, options, true); }

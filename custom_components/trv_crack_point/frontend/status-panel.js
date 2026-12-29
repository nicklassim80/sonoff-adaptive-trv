// Status page of Sonoff Adaptive TRV: every TRV by room. View only, no build step, no outside files.

const STATUS_EVERY_MS = 10_000;
const HISTORY_EVERY_MS = 60_000;
const HOURS = 4;

const TEXT = {
  en: {
    title: "TRV status", menu: "Open menu", loading: "Loading…", failed: "Could not get the status. Trying again.",
    empty: "No rooms yet. Add one under Settings → Devices & services → Sonoff Adaptive TRV.",
    trvs: (n) => (n === 1 ? "1 TRV" : `${n} TRVs`), measuring: (n) => `${n} measuring`, limited: (n) => `${n} held back by the limit`,
    attention: (n) => `${n} need${n === 1 ? "s" : ""} attention`, fine: "nothing needs attention",
    target: "target", demand: "demand", off: "off", window: "open window", preheat: "preheating", no_sensor: "room sensor missing",
    comfort: "Comfort", eco: "Eco", away: "Away",
    valve: "Valve", onboard: "Onboard temperature", battery: "Battery",
    crack: (c) => `crack point ${c} %`, guess: (c) => `crack point ${c} %, not measured`, band: (a, b) => `works from ${a} to ${b} %`,
    since: (t) => `since ${t}`, limit: (t) => `max ${t}`,
    observing: "Regulating", limiting: "Held back by the limit", idle: "Learning off", gated: "Regulating, learning paused", bound: "Crack point has moved",
    cooling: "Cooling", testing: (o) => `Testing ${o} %`, waiting: (o) => `Waiting for the valve to report ${o} %`,
    cooling_until: (t) => `Valve closed. Opens to ${t.start} % when the radiator is cold, by ${t.at} at the latest.`,
    next: (t) => `Next step ${t.next} % at ${t.at}, in ${t.min} min. Goes on to ${t.max} % at most.`,
    last_step: (t) => `Last step, ends at ${t.at}.`, rising: "The temperature is rising: this step goes on a little longer.",
    unavailable: "Not responding", low_battery: "Low battery", external: "Uses an external sensor", no_flow: "No water flow found",
    steps: (h) => `Openings in the last ${h} hours`, opening: "Valve", from: "From", change: "Before → after", no_history: "No temperature history yet",
    log: "Latest log lines", no_log: "Nothing logged in the last 4 hours.", hours_ago: (h) => `${h} h ago`, now: "now",
    curve: (n, a, b) => `Onboard temperature of ${n}, last ${HOURS} hours, between ${a} and ${b}`,
    reasons: {
      "thermostat not heating": "room switched off or window open", "room or target temperature unavailable": "room temperature missing",
      "onboard temperature unavailable": "onboard temperature missing", "heat source off": "heat source off",
      "valve recalibration running": "valve recalibration", recalibrating: "valve recalibration", "exercise running": "valve exercise",
      "waiting for crack point calibration": "waits to be measured", "TRV uses an external temperature sensor": "external sensor",
    },
  },
  da: {
    title: "TRV-status", menu: "Åbn menu", loading: "Henter…", failed: "Kunne ikke hente status. Prøver igen.",
    empty: "Ingen rum endnu. Tilføj et under Indstillinger → Enheder og tjenester → Sonoff Adaptive TRV.",
    trvs: (n) => (n === 1 ? "1 TRV" : `${n} TRV'er`), measuring: (n) => `${n} måler`, limited: (n) => `${n} holdt nede af grænsen`,
    attention: (n) => `${n} kræver opmærksomhed`, fine: "intet kræver opmærksomhed",
    target: "mål", demand: "varmebehov", off: "slukket", window: "åbent vindue", preheat: "forvarmer", no_sensor: "rumføler mangler",
    comfort: "Komfort", eco: "Eco", away: "Ude",
    valve: "Ventil", onboard: "Temperatur ved TRV", battery: "Batteri",
    crack: (c) => `crack point ${c} %`, guess: (c) => `crack point ${c} %, ikke målt`, band: (a, b) => `arbejder fra ${a} til ${b} %`,
    since: (t) => `siden ${t}`, limit: (t) => `maks. ${t}`,
    observing: "Regulerer", limiting: "Holdt nede af grænsen", idle: "Læring slået fra", gated: "Regulerer, læring på pause", bound: "Crack point har flyttet sig",
    cooling: "Køler af", testing: (o) => `Prøver ${o} %`, waiting: (o) => `Venter på, at ventilen melder ${o} %`,
    cooling_until: (t) => `Ventilen er lukket. Åbner til ${t.start} %, når radiatoren er kold, senest kl. ${t.at}.`,
    next: (t) => `Næste trin er ${t.next} % kl. ${t.at}, om ${t.min} min. Går højst til ${t.max} %.`,
    last_step: (t) => `Sidste trin, slutter kl. ${t.at}.`, rising: "Temperaturen stiger, så trinnet får lidt ekstra tid.",
    unavailable: "Svarer ikke", low_battery: "Lavt batteri", external: "Bruger en ekstern føler", no_flow: "Fandt ingen vandgennemstrømning",
    steps: (h) => `Ventilens trin de sidste ${h} timer`, opening: "Ventil", from: "Fra kl.", change: "Før → efter", no_history: "Ingen temperaturhistorik endnu",
    log: "Seneste loglinjer", no_log: "Intet i loggen de sidste 4 timer.", hours_ago: (h) => `${h} t siden`, now: "nu",
    curve: (n, a, b) => `Temperatur ved ${n} de sidste ${HOURS} timer, mellem ${a} og ${b}`,
    reasons: {
      "thermostat not heating": "rummet er slukket, eller et vindue er åbent", "room or target temperature unavailable": "rumtemperatur mangler",
      "onboard temperature unavailable": "temperatur ved TRV mangler", "heat source off": "varmekilden er slukket",
      "valve recalibration running": "ventilen kalibreres", recalibrating: "ventilen kalibreres", "exercise running": "ventilen motioneres",
      "waiting for crack point calibration": "venter på at blive målt", "TRV uses an external temperature sensor": "ekstern føler",
    },
  },
};

const STYLE = `
:host { display: block; min-height: 100%; background: var(--primary-background-color, #fafafa); color: var(--primary-text-color, #212121);
  font-family: var(--ha-font-family-body, var(--paper-font-body1_-_font-family, Roboto, sans-serif)); font-size: 16px; line-height: 1.4; }
* { box-sizing: border-box; }
.bar { position: sticky; top: 0; z-index: 2; display: flex; align-items: center; gap: 8px; height: var(--header-height, 56px); padding: 0 16px;
  background: var(--app-header-background-color, var(--primary-color, #03a9f4)); color: var(--app-header-text-color, #fff); }
.bar svg { width: 24px; height: 24px; fill: currentColor; }
.bar h1 { margin: 0; font-size: 20px; font-weight: 400; }
.bar button { width: 48px; height: 48px; margin-left: -12px; padding: 12px; border: 0; background: none; color: inherit; cursor: pointer; }
main { max-width: 1160px; margin: 0 auto; padding: 16px 16px 48px; }
.summary { margin: 4px 0 20px; color: var(--secondary-text-color, #727272); }
.summary b { color: var(--primary-text-color, #212121); font-weight: 500; }
.room { margin: 0 0 20px; background: var(--ha-card-background, var(--card-background-color, #fff)); border-radius: var(--ha-card-border-radius, 12px);
  border: 1px solid var(--divider-color, #e0e0e0); overflow: hidden; }
.room > header { display: flex; flex-wrap: wrap; align-items: baseline; gap: 2px 16px; padding: 14px 20px; }
h2 { margin: 0; font-size: 20px; font-weight: 500; }
h3 { margin: 0; font-size: 16px; font-weight: 500; }
.muted, .sub { color: var(--secondary-text-color, #727272); }
.sub { font-size: 14px; }
.num { font-variant-numeric: tabular-nums; }
.trv { padding: 14px 20px; border-top: 1px solid var(--divider-color, #e0e0e0); }
.grid { display: grid; grid-template-columns: minmax(180px, 1.3fr) minmax(160px, 1fr) minmax(170px, 1fr) minmax(200px, 1.5fr) 64px; gap: 8px 24px; align-items: start; }
.name button { padding: 0; border: 0; background: none; font: inherit; color: inherit; text-align: left; cursor: pointer; }
.name button:hover { text-decoration: underline; }
button:focus-visible, summary:focus-visible { outline: 2px solid var(--primary-color, #03a9f4); outline-offset: 2px; border-radius: 4px; }
.state { display: flex; align-items: flex-start; gap: 6px; margin-top: 2px; font-size: 14px; }
.state svg { flex: none; width: 18px; height: 18px; margin-top: 1px; fill: currentColor; }
.state.busy svg { color: var(--primary-color, #03a9f4); }
.state.warn svg { color: var(--warning-color, #ffa600); }
.state.bad svg { color: var(--error-color, #db4437); }
.state.ok svg { color: var(--secondary-text-color, #727272); }
.big { font-size: 20px; }
.big .before { color: var(--secondary-text-color, #727272); }
.curve { position: relative; touch-action: pan-y; }
.curve svg { display: block; width: 100%; overflow: visible; }
.curve .line { fill: none; stroke: var(--primary-color, #03a9f4); stroke-width: 2; stroke-linejoin: round; stroke-linecap: round; vector-effect: non-scaling-stroke; }
.curve .steps { fill: var(--secondary-text-color, #727272); opacity: .35; }
.axis { display: flex; justify-content: space-between; font-size: 12px; color: var(--secondary-text-color, #727272); }
.hair { position: absolute; top: 0; bottom: 18px; width: 1px; background: var(--secondary-text-color, #727272); pointer-events: none; }
.tip { position: absolute; bottom: 100%; padding: 4px 8px; white-space: nowrap; font-size: 13px; pointer-events: none; z-index: 1; border-radius: 6px;
  background: var(--card-background-color, #fff); border: 1px solid var(--divider-color, #e0e0e0); box-shadow: 0 2px 6px rgb(0 0 0 / .2); }
.tip b { font-weight: 500; }
.run { margin-top: 12px; }
.track { height: 6px; margin-bottom: 6px; border-radius: 3px; background: var(--divider-color, #e0e0e0); overflow: hidden; }
.track i { display: block; height: 100%; border-radius: 3px; background: var(--primary-color, #03a9f4); }
details { margin-top: 8px; font-size: 14px; }
summary { width: fit-content; padding: 4px 0; color: var(--secondary-text-color, #727272); cursor: pointer; }
table { margin-top: 4px; border-collapse: collapse; }
th, td { padding: 4px 24px 4px 0; text-align: left; font-weight: 400; }
th { color: var(--secondary-text-color, #727272); }
.log { padding: 14px 20px; }
.log ol { list-style: none; margin: 8px 0 0; padding: 0; font-size: 14px; }
.log li { display: grid; grid-template-columns: minmax(52px, max-content) 1fr; gap: 12px; padding: 6px 0; border-top: 1px solid var(--divider-color, #e0e0e0); overflow-wrap: anywhere; }
.log li:first-child { border-top: 0; }
@media (max-width: 1000px) {
  .grid { grid-template-columns: 1fr 1fr; }
  .name, .plot { grid-column: 1 / -1; }
  .name { display: grid; grid-template-columns: 1fr auto; column-gap: 12px; }
  .bat { grid-column: 1 / -1; display: flex; gap: 8px; }
}
@media (max-width: 600px) { main { padding: 12px 8px 40px; } .summary { margin: 4px 8px 16px; } .room > header, .trv, .log { padding-left: 16px; padding-right: 16px; } }
`;

const ICONS = {
  menu: "M3 6h18v2H3V6m0 5h18v2H3v-2m0 5h18v2H3v-2z",
  ok: "M21 7 9 19l-5.5-5.5 1.41-1.41L9 16.17 19.59 5.59 21 7z",
  busy: "M12 20a8 8 0 0 0 8-8 8 8 0 0 0-8-8 8 8 0 0 0-8 8 8 8 0 0 0 8 8m0-18a10 10 0 1 1 0 20 10 10 0 0 1 0-20m.5 5v5.25l4.5 2.67-.75 1.23L11 13V7h1.5z",
  warn: "M13 14h-2V9h2m0 9h-2v-2h2M1 21h22L12 2 1 21z",
};
ICONS.bad = ICONS.warn;

const SVG = "http://www.w3.org/2000/svg";

/** Build an element. Texts are always set as text, never as markup. */
function h(tag, props = {}, ...children) {
  const svg = ["svg", "path", "rect", "polyline"].includes(tag);
  const el = svg ? document.createElementNS(SVG, tag) : document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else if (value !== null && value !== undefined && value !== false) el.setAttribute(key, value === true ? "" : value);
  }
  el.append(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
  return el;
}

const icon = (name) => h("svg", { viewBox: "0 0 24 24", "aria-hidden": "true" }, h("path", { d: ICONS[name] }));

/** Recorded states as [{t, v}]; v is null where the value was missing. */
export function points(states) {
  return (states || []).map((s) => {
    const v = Number.parseFloat(s.s);
    return { t: s.lc ?? s.lu, v: Number.isFinite(v) ? v : null };
  });
}

export function valueAt(list, t) {
  let found = null;
  for (const p of list) {
    if (p.t > t) break;
    found = p.v;
  }
  return found;
}

/** Each opening the valve held for at least a minute, with the temperature at its start and end; newest first. */
export function openingSteps(openings, temps, now) {
  const merged = [];
  for (const p of openings) {
    if (p.v === null || p.v === merged.at(-1)?.v) continue;
    if (merged.length && p.t - merged.at(-1).t < 60) merged.pop();
    if (p.v !== merged.at(-1)?.v) merged.push({ ...p });
  }
  return merged
    .map((p, i) => ({ opening: p.v, from: p.t, before: valueAt(temps, p.t), after: valueAt(temps, merged[i + 1]?.t ?? now) }))
    .reverse();
}

class StatusPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._history = {};
    this._open = new Set();
    this._timers = [];
  }

  set hass(hass) {
    const first = !this._hass;
    const changed = this._hass?.language !== hass.language;
    this._hass = hass;
    if (first && this.isConnected) this._start();
    else if (changed) this._render();
  }

  set narrow(narrow) {
    if (this._narrow === narrow) return;
    this._narrow = narrow;
    this._render();
  }

  connectedCallback() {
    this._seen = () => document.visibilityState === "visible" && this._refresh();
    document.addEventListener("visibilitychange", this._seen);
    this._start();
  }

  disconnectedCallback() {
    document.removeEventListener("visibilitychange", this._seen);
    this._timers.forEach(clearInterval);
    this._timers = [];
  }

  _start() {
    if (!this._hass || this._timers.length) return;
    this._render();
    this._refresh();
    this._timers = [setInterval(() => this._refresh(), STATUS_EVERY_MS)];
  }

  async _refresh() {
    if (document.visibilityState === "hidden" || this._busy) return;
    this._busy = true;
    try {
      this._data = await this._hass.callWS({ type: "trv_crack_point/status" });
      this._failed = false;
      if (!this._historyAt || Date.now() - this._historyAt >= HISTORY_EVERY_MS) await this._loadHistory();
    } catch (err) {
      this._failed = true;
      console.warn("TRV status:", err);
    } finally {
      this._busy = false;
    }
    this._render();
  }

  async _loadHistory() {
    this._historyAt = Date.now();
    const ids = this._data.rooms.flatMap((r) => r.trvs.flatMap((t) => [t.temperature_entity, t.opening_entity])).filter(Boolean);
    if (!ids.length) return;
    try {
      const raw = await this._hass.callWS({
        type: "history/history_during_period", entity_ids: ids, minimal_response: true, no_attributes: true,
        significant_changes_only: false, start_time: new Date(Date.now() - HOURS * 3600e3).toISOString(),
      });
      this._history = Object.fromEntries(Object.entries(raw).map(([id, states]) => [id, points(states)]));
    } catch (err) {
      console.warn("TRV status, history:", err); // the page works without curves
    }
  }

  get _t() {
    return TEXT[(this._hass?.language || "en").split("-")[0]] || TEXT.en;
  }

  _num(v, digits = 1) {
    return v === null || v === undefined ? "–" : v.toLocaleString(this._hass.language, { minimumFractionDigits: digits, maximumFractionDigits: digits });
  }

  _deg(v) {
    return v === null || v === undefined ? "–" : `${this._num(v)}\u00a0°C`;
  }

  _time(t) {
    return new Date(t * 1000).toLocaleTimeString(this._hass.language, { hour: "2-digit", minute: "2-digit" });
  }

  _render() {
    if (!this._hass) return;
    if (this.shadowRoot.querySelector(".hair")) return; // somebody is reading a curve
    const focus = this.shadowRoot.activeElement?.dataset.focus;
    const t = this._t;
    const data = this._data;
    const menu = this._narrow &&
      h("button", { "aria-label": t.menu, "data-focus": "menu", onclick: () => this._fire("hass-toggle-menu") }, icon("menu"));
    const body = !data
      ? [h("p", { class: "summary", role: "status" }, this._failed ? t.failed : t.loading)]
      : [
          this._failed && h("p", { class: "summary", role: "status" }, t.failed),
          data.rooms.length ? this._summary(data) : h("p", {}, t.empty),
          ...data.rooms.map((room) => this._room(room)),
          data.rooms.length > 0 && this._log(data.log),
        ];
    this.shadowRoot.replaceChildren(
      h("style", {}, STYLE), h("div", { class: "bar" }, menu, h("h1", {}, t.title)), h("main", {}, body),
    );
    if (focus) this.shadowRoot.querySelector(`[data-focus="${CSS.escape(focus)}"]`)?.focus({ preventScroll: true });
  }

  _fire(type, detail = {}) {
    this.dispatchEvent(new CustomEvent(type, { bubbles: true, composed: true, detail }));
  }

  _summary(data) {
    const t = this._t;
    const trvs = data.rooms.flatMap((r) => r.trvs);
    const measuring = trvs.filter((x) => x.calibration).length;
    const limited = trvs.filter((x) => x.status === "limiting").length;
    const problems = trvs.filter((x) => x.problems.length).length + data.rooms.filter((r) => r.sensor_missing).length;
    const parts = [t.trvs(trvs.length), measuring && t.measuring(measuring), limited && t.limited(limited)].filter(Boolean);
    return h("p", { class: "summary" }, `${parts.join(" · ")} · `, problems ? h("b", {}, t.attention(problems)) : t.fine);
  }

  _room(room) {
    const t = this._t;
    const off = room.mode === "off";
    const facts = [
      room.sensor_missing ? t.no_sensor : this._deg(room.temperature),
      off ? t.off : `${t.target} ${this._deg(room.target)}${t[room.preset] ? ` (${t[room.preset]})` : ""}`,
      !off && room.demand !== null && `${t.demand} ${room.demand} %`,
      room.window && t.window,
      room.preheat && t.preheat,
    ].filter(Boolean);
    return h("section", { class: "room" },
      h("header", {}, h("h2", {}, room.name), h("span", { class: "muted num" }, facts.join(" · "))),
      room.trvs.map((trv) => this._trv(trv)));
  }

  _state(trv) {
    const t = this._t;
    const p = trv.problems;
    const cal = trv.calibration;
    if (p.includes("unavailable")) return ["bad", t.unavailable];
    if (cal) return ["busy", cal.waiting ? t.waiting(cal.opening) : cal.phase === "settling" ? t.cooling : t.testing(cal.opening)];
    if (p.includes("external")) return ["warn", t.external];
    if (p.includes("no_flow")) return ["warn", t.no_flow];
    if (p.includes("bound")) return ["warn", t.bound];
    if (trv.status === "limiting") return ["warn", t.limiting];
    if (trv.status === "gated") {
      const why = t.reasons[trv.reason];
      return ["ok", why ? why[0].toUpperCase() + why.slice(1) : t.gated];
    }
    return ["ok", t[trv.status] || trv.status];
  }

  _trv(trv) {
    const t = this._t;
    const [kind, text] = this._state(trv);
    const low = trv.problems.includes("battery");
    const same = trv.before === null || trv.before === undefined || trv.now === null;
    return h("div", { class: "trv" },
      h("div", { class: "grid" },
        h("div", { class: "name" },
          h("h3", {}, h("button", { "data-focus": trv.id, onclick: () => this._fire("hass-more-info", { entityId: trv.entity }) }, trv.name)),
          h("div", { class: `state ${kind}` }, icon(kind), h("span", {}, text))),
        h("div", {},
          h("div", { class: "sub" }, t.valve),
          h("div", { class: "big num" }, trv.opening === null ? "–" : `${trv.opening} %`),
          h("div", { class: "sub num" }, trv.calibrated ? t.crack(trv.crack) : t.guess(trv.crack)),
          !trv.calibration && h("div", { class: "sub num" }, t.band(trv.closed, trv.full))),
        h("div", {},
          h("div", { class: "sub" }, t.onboard),
          h("div", { class: "big num" }, !same && h("span", { class: "before" }, `${this._num(trv.before)} → `), this._deg(trv.now)),
          h("div", { class: "sub num" }, [trv.since && t.since(this._time(trv.since)), t.limit(this._deg(trv.limit))].filter(Boolean).join(" · "))),
        h("div", { class: "plot" }, this._curve(trv)),
        h("div", { class: "bat" },
          h("div", { class: "sub" }, t.battery),
          h("div", { class: `state ${low ? "bad" : "ok"}`, title: low ? t.low_battery : t.battery, "aria-label": low ? t.low_battery : t.battery, role: "group" },
            low && icon("bad"), h("span", { class: "num" }, trv.battery === null ? "–" : `${trv.battery} %`)))),
      trv.calibration && this._progress(trv.calibration),
      this._steps(trv));
  }

  _progress(cal) {
    const t = this._t;
    if (cal.waiting) return null;
    const now = Date.now() / 1000;
    const at = this._time(cal.step_end);
    const share = Math.min(1, Math.max(0, (now - cal.step_start) / (cal.step_end - cal.step_start)));
    let text;
    if (cal.phase === "settling") text = t.cooling_until({ start: cal.start, at });
    else if (now > cal.step_end) text = t.rising;
    else if (cal.opening >= cal.max) text = t.last_step({ at });
    else text = t.next({ next: cal.opening + 1, at, min: Math.max(1, Math.ceil((cal.step_end - now) / 60)), max: cal.max });
    return h("div", { class: "run" },
      h("div", { class: "track", "aria-hidden": "true" }, h("i", { style: `width:${(share * 100).toFixed(1)}%` })),
      h("div", { class: "sub num" }, text));
  }

  _curve(trv) {
    const t = this._t;
    const temps = this._history[trv.temperature_entity] || [];
    const openings = this._history[trv.opening_entity] || [];
    const values = temps.filter((p) => p.v !== null).map((p) => p.v);
    if (!values.length) return h("div", { class: "sub" }, t.no_history);
    const end = Date.now() / 1000;
    const start = end - HOURS * 3600;
    const [W, H, B] = [240, 44, 12]; // the temperature line, and the valve opening below it
    const x = (s) => ((Math.max(s, start) - start) / (end - start)) * W;
    let [lo, hi] = [Math.min(...values), Math.max(...values)];
    const label = [lo, hi];
    if (hi - lo < 2) [lo, hi] = [(lo + hi) / 2 - 1, (lo + hi) / 2 + 1]; // sensor noise is not a mountain
    const y = (v) => 2 + (1 - (v - lo) / (hi - lo)) * (H - 4);
    const lines = [[]];
    for (const p of temps) {
      if (p.v === null) lines.push([]);
      else lines.at(-1).push(`${x(p.t).toFixed(1)},${y(p.v).toFixed(1)}`);
    }
    if (temps.at(-1).v !== null) lines.at(-1).push(`${W},${y(temps.at(-1).v).toFixed(1)}`);
    const top = Math.max(1, ...openings.map((p) => p.v ?? 0));
    const bars = openings.flatMap((p, i) => {
      const width = x(openings[i + 1]?.t ?? end) - x(p.t);
      const height = ((p.v ?? 0) / top) * B;
      return width > 0 && height > 0 ? [h("rect", { x: x(p.t).toFixed(1), y: (H + 4 + B - height).toFixed(1), width: width.toFixed(1), height: height.toFixed(1) })] : [];
    });
    const svg = h("svg", { viewBox: `0 0 ${W} ${H + 4 + B}`, height: H + 4 + B, preserveAspectRatio: "none", role: "img",
      "aria-label": t.curve(trv.name, this._deg(label[0]), this._deg(label[1])) });
    for (const bar of bars) bar.setAttribute("class", "steps");
    svg.append(...bars, ...lines.filter((l) => l.length > 1).map((l) => h("polyline", { class: "line", points: l.join(" ") })));
    const box = h("div", { class: "curve" }, svg,
      h("div", { class: "axis num" }, h("span", {}, t.hours_ago(HOURS)), h("span", {}, `${this._num(label[0])}–${this._deg(label[1])}`), h("span", {}, t.now)));
    const clear = () => box.querySelectorAll(".hair, .tip").forEach((el) => el.remove());
    box.addEventListener("pointermove", (ev) => {
      const area = box.getBoundingClientRect();
      const share = Math.min(1, Math.max(0, (ev.clientX - area.left) / area.width));
      const at = start + share * (end - start);
      const temp = valueAt(temps, at);
      clear();
      if (temp === null) return;
      const opening = valueAt(openings, at);
      box.append(h("div", { class: "hair", style: `left:${share * 100}%` }),
        h("div", { class: "tip num", style: share > 0.5 ? `right:${(1 - share) * 100}%` : `left:${share * 100}%` },
          h("b", {}, this._deg(temp)), ` · ${opening === null ? "" : `${t.valve.toLowerCase()} ${opening} % · `}${this._time(at)}`));
    });
    box.addEventListener("pointerleave", clear);
    box.addEventListener("pointercancel", clear);
    return box;
  }

  _steps(trv) {
    const t = this._t;
    const steps = openingSteps(this._history[trv.opening_entity] || [], this._history[trv.temperature_entity] || [], Date.now() / 1000);
    if (!steps.length) return null;
    const key = `steps-${trv.id}`;
    return h("details", { open: this._open.has(trv.id), ontoggle: (ev) => (ev.target.open ? this._open.add(trv.id) : this._open.delete(trv.id)) },
      h("summary", { "data-focus": key }, t.steps(HOURS)),
      h("table", { class: "num" },
        h("thead", {}, h("tr", {}, [t.from, t.opening, t.change].map((c) => h("th", { scope: "col" }, c)))),
        h("tbody", {}, steps.map((s) => h("tr", {}, h("td", {}, this._time(s.from)), h("td", {}, `${s.opening} %`),
          h("td", {}, `${this._num(s.before)} → ${this._deg(s.after)}`))))));
  }

  _log(lines) {
    const t = this._t;
    return h("section", { class: "room log" }, h("h2", {}, t.log),
      lines.length
        ? h("ol", {}, lines.map((l) => h("li", {}, h("span", { class: "muted num" }, this._time(l.at)),
            h("span", {}, h("span", { class: "muted" }, `${l.source || l.room}: `), l.message))))
        : h("p", { class: "muted" }, t.no_log));
  }
}

if (!customElements.get("sonoff-adaptive-trv-panel")) customElements.define("sonoff-adaptive-trv-panel", StatusPanel);

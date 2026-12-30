// Page of Sonoff Adaptive TRV: every TRV by room, away for the whole home, and the rooms' schedules.
// No build step, no outside files.

const STATUS_EVERY_MS = 10_000;
const HISTORY_EVERY_MS = 15_000; // for every hour shown: a day is fetched every 6 minutes
const RANGES = [4, 12, 24]; // hours
const RANGE_KEY = "sonoff-adaptive-trv-hours";
const BRIDGE_S = 900; // a restart is not a gap in the curve
const DOMAIN_URL = "/config/integrations/integration/trv_crack_point";

const TEXT = {
  en: {
    title: "TRV status", menu: "Open menu", loading: "Loading…", failed: "Could not get the status. Trying again.",
    empty: "No rooms yet. Add one under Settings → Devices & services → Sonoff Adaptive TRV.",
    trvs: (n) => (n === 1 ? "1 TRV" : `${n} TRVs`), measuring: (n) => `${n} measuring`, limited: (n) => `${n} held back by the limit`,
    attention: (n) => `${n} need${n === 1 ? "s" : ""} attention`, fine: "nothing needs attention",
    target: "target", demand: "demand", off: "off", window: "open window", preheat: "preheating", sun: "less heat, sun expected", no_sensor: "room sensor missing",
    comfort: "Comfort", eco: "Eco", away: "Away", boost: "Boost", until: (time) => `until ${time} at the latest`,
    valve: "Valve", onboard: "Onboard temperature", battery: "Battery",
    crack: (c) => `crack point ${c} %`, guess: (c) => `crack point ${c} %, not measured`, band: (a, b) => `works from ${a} to ${b} %`,
    since: (t) => `since ${t}`, limit: (t) => `max ${t}`,
    observing: "Regulating", limiting: "Held back by the limit", idle: "Learning off", gated: "Regulating, learning paused", bound: "Crack point has moved",
    cooling: "Cooling", testing: (o) => `Testing ${o} %`, waiting: (o) => `Waiting for the valve to report ${o} %`,
    cooling_until: (t) => `Valve closed. Opens to ${t.start} % when the radiator is cold, by ${t.at} at the latest.`,
    next: (t) => `Next step ${t.next} % at ${t.at}, in ${t.min} min. Goes on to ${t.max} % at most.`,
    last_step: (t) => `Last step, ends at ${t.at}.`, rising: "The temperature is rising: this step goes on a little longer.",
    unavailable: "Not responding", manual: "Manual: set on the TRV itself", hand_off: "Switched off on the TRV", low_battery: "Low battery", external: "Uses an external sensor", no_flow: "No water flow found",
    steps: (h) => `Openings in the last ${h} hours`, opening: "Valve", from: "From", change: "Before → after", no_history: "No temperature history yet",
    log: "Latest log lines", no_log: "Nothing logged lately.", now: "now",
    curve: (n, h, a, b) => `Temperature, ${n}, last ${h} hours, between ${a} and ${b}`, temperature: "Temperature", range: "Curves", hours: (h) => `${h} hours`, max: "max",
    heating: "Heating", warm: "Warm enough", rooms: "Rooms", about_room: "Curve, explanation and schedule", details: "Details",
    room_temp: "Room temperature", outdoor: (a) => `Outside ${a}`, later: (h, a) => `in ${h} hours ${a}`,
    l_device: "Settings and values", l_trv: "The TRV itself", l_room: "Room device", l_basic: "Room settings", l_global: "All settings", change_it: "change",
    why: "Why this much heat", w_p: "room now", w_i: "room over time", w_outdoor: "outside", w_sun: "sun", w_sum: (d) => `= ${d}\u00a0%`,
    pre_next: (time) => `Preheating starts ${time}`, pre_off: "Preheating is off", pre_learned: (k, d, n) => `Has learned: ${k} an hour after ${d} min (${n} times)`,
    pre_default: (k, d) => `Not learned yet, assumes ${k} an hour after ${d} min`,
    wear: (a, b) => `Valve moved ${a} times today, ${b} yesterday`, stroke: (time) => `last full exercise ${time}`, no_stroke: "no full exercise yet",
    away_title: "Away", away_on: "Away", away_start: "Set to away", away_off: "End away", away_change: "Change return time",
    away_about: "All rooms go to their away temperature. Changing a room's thermostat ends away in the whole home.",
    away_back: (time) => `Back ${time}. The rooms start heating before that.`, away_open: "Until you end it.",
    return_time: "Home again (optional)", return_help: "With a time, the rooms are warm when you get back. Without one, away lasts until you end it.",
    return_passed: "Choose a time later than now.", save: "Save", cancel: "Cancel", save_failed: "Could not save. Try again.",
    schedule: "Schedule", schedule_of: (room) => `Schedule for ${room}`, edit: "Edit schedule", make: "Make a schedule",
    schedule_on: "Follow the schedule", schedule_off: "Schedule is off", schedule_ha: "Follows a schedule in Home Assistant", next_change: (what, time) => `next: ${what} at ${time}`,
    days: ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"], short: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
    add: "Add a time", remove: "Remove", time: "Time", preset: "Temperature", no_points: "No times this day. The room goes on from the day before.",
    copy_day: (day) => `Copy ${day} to`, workdays: "Mon–Fri", weekend: "Sat–Sun", all_days: "All days", copied: "Copied",
    also: "Use the same schedule in", also_help: "Replaces the schedule those rooms have now.", same_time: (day) => `${day} has the same time twice.`, no_time: (day) => `${day} has a time that is not filled in.`,
    discard: "Close without saving your changes?", full: "A day can have 12 times.",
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
    target: "mål", demand: "varmebehov", off: "slukket", window: "åbent vindue", preheat: "forvarmer", sun: "mindre varme, sol på vej", no_sensor: "rumføler mangler",
    comfort: "Komfort", eco: "Eco", away: "Ude", boost: "Boost", until: (time) => `senest til ${time}`,
    valve: "Ventil", onboard: "Temperatur ved TRV", battery: "Batteri",
    crack: (c) => `crack point ${c} %`, guess: (c) => `crack point ${c} %, ikke målt`, band: (a, b) => `arbejder fra ${a} til ${b} %`,
    since: (t) => `siden ${t}`, limit: (t) => `maks. ${t}`,
    observing: "Regulerer", limiting: "Holdt nede af grænsen", idle: "Læring slået fra", gated: "Regulerer, læring på pause", bound: "Crack point har flyttet sig",
    cooling: "Køler af", testing: (o) => `Prøver ${o} %`, waiting: (o) => `Venter på, at ventilen melder ${o} %`,
    cooling_until: (t) => `Ventilen er lukket. Åbner til ${t.start} %, når radiatoren er kold, senest kl. ${t.at}.`,
    next: (t) => `Næste trin er ${t.next} % kl. ${t.at}, om ${t.min} min. Går højst til ${t.max} %.`,
    last_step: (t) => `Sidste trin, slutter kl. ${t.at}.`, rising: "Temperaturen stiger, så trinnet får lidt ekstra tid.",
    unavailable: "Svarer ikke", manual: "Manuel: styres på TRV'en selv", hand_off: "Slukket på TRV'en", low_battery: "Lavt batteri", external: "Bruger en ekstern føler", no_flow: "Fandt ingen vandgennemstrømning",
    steps: (h) => `Ventilens trin de sidste ${h} timer`, opening: "Ventil", from: "Fra kl.", change: "Før → efter", no_history: "Ingen temperaturhistorik endnu",
    log: "Seneste loglinjer", no_log: "Intet i loggen for nylig.", now: "nu",
    curve: (n, h, a, b) => `Temperatur, ${n}, de sidste ${h} timer, mellem ${a} og ${b}`, temperature: "Temperatur", range: "Kurver", hours: (h) => `${h} timer`, max: "maks.",
    heating: "Varmer", warm: "Varmt nok", rooms: "Rum", about_room: "Kurve, forklaring og tidsplan", details: "Detaljer",
    room_temp: "Rummets temperatur", outdoor: (a) => `Ude ${a}`, later: (h, a) => `om ${h} timer ${a}`,
    l_device: "Indstillinger og værdier", l_trv: "Selve TRV'en", l_room: "Rummets enhed", l_basic: "Rummets indstillinger", l_global: "Alle indstillinger", change_it: "ret",
    why: "Derfor varmes der så meget", w_p: "rummet nu", w_i: "rummet over tid", w_outdoor: "udetemperatur", w_sun: "sol", w_sum: (d) => `= ${d}\u00a0%`,
    pre_next: (time) => `Forvarmer fra kl. ${time}`, pre_off: "Forvarmning er slået fra", pre_learned: (k, d, n) => `Har lært: ${k} i timen efter ${d} min (${n} gange)`,
    pre_default: (k, d) => `Ikke lært endnu, regner med ${k} i timen efter ${d} min`,
    wear: (a, b) => `Ventilen er flyttet ${a} gange i dag, ${b} i går`, stroke: (time) => `sidst motioneret helt ${time}`, no_stroke: "ikke motioneret helt endnu",
    away_title: "Ude", away_on: "Ude", away_start: "Slå ude til", away_off: "Afslut ude", away_change: "Ret hjemkomst",
    away_about: "Alle rum går til deres ude-temperatur. Ændrer nogen et rums termostat, slutter ude i hele hjemmet.",
    away_back: (time) => `Hjemme igen ${time}. Rummene varmer op inden da.`, away_open: "Indtil du afslutter det.",
    return_time: "Hjemme igen (valgfrit)", return_help: "Med et tidspunkt er rummene varme, når I kommer hjem. Uden varer ude, til du afslutter det.",
    return_passed: "Vælg et tidspunkt senere end nu.", save: "Gem", cancel: "Annuller", save_failed: "Kunne ikke gemme. Prøv igen.",
    schedule: "Tidsplan", schedule_of: (room) => `Tidsplan for ${room}`, edit: "Ret tidsplan", make: "Lav tidsplan",
    schedule_on: "Følg tidsplanen", schedule_off: "Tidsplanen er slået fra", schedule_ha: "Følger en tidsplan i Home Assistant", next_change: (what, time) => `næste: ${what} kl. ${time}`,
    days: ["Mandag", "Tirsdag", "Onsdag", "Torsdag", "Fredag", "Lørdag", "Søndag"], short: ["Man", "Tir", "Ons", "Tor", "Fre", "Lør", "Søn"],
    add: "Tilføj tidspunkt", remove: "Fjern", time: "Tidspunkt", preset: "Temperatur", no_points: "Ingen tidspunkter denne dag. Rummet fortsætter fra dagen før.",
    copy_day: (day) => `Kopiér ${day.toLowerCase()} til`, workdays: "Man–fre", weekend: "Lør–søn", all_days: "Alle dage", copied: "Kopieret",
    also: "Brug samme tidsplan i", also_help: "Erstatter den tidsplan, de rum har nu.", same_time: (day) => `${day} har det samme tidspunkt to gange.`, no_time: (day) => `${day} har et tidspunkt, der ikke er udfyldt.`,
    discard: "Luk uden at gemme dine ændringer?", full: "En dag kan have 12 tidspunkter.",
    reasons: {
      "thermostat not heating": "rummet er slukket, eller et vindue er åbent", "room or target temperature unavailable": "rumtemperatur mangler",
      "onboard temperature unavailable": "temperatur ved TRV mangler", "heat source off": "varmekilden er slukket",
      "valve recalibration running": "ventilen kalibreres", recalibrating: "ventilen kalibreres", "exercise running": "ventilen motioneres",
      "waiting for crack point calibration": "venter på at blive målt", "TRV uses an external temperature sensor": "ekstern føler",
    },
  },
};

const STYLE = `
/* The look: dark in every Home Assistant theme. Only this block holds colours. */
:host {
  --bg: #10100f; --up: #2a2a27; --heat: #f39a5f; --heat-bg: #35221a; --lamp: #f6d88f; --on-lamp: #29210d; --radius: 14px;
  --primary-background-color: var(--bg); --card-background-color: #1c1c1a; --ha-card-background: #1c1c1a; --secondary-background-color: var(--up);
  --primary-text-color: #f5f3ed; --secondary-text-color: #a8a59c; --divider-color: #3a3a36; --primary-color: var(--lamp); --text-primary-color: var(--on-lamp);
  --warning-color: #f39a5f; --error-color: #ff8a7a; --ha-card-border-radius: var(--radius); --temp: #5b98de; --valve: #d97b40;
  --mdc-icon-size: 22px; color-scheme: dark; }
:host { display: block; min-height: 100%; background: var(--primary-background-color, #fafafa); color: var(--primary-text-color, #212121);
  font-family: "Hanken Grotesk", system-ui, sans-serif; font-size: 16px; line-height: 1.4; }
* { box-sizing: border-box; }
.bar { padding: 8px 8px 0; }
.bar button { width: 48px; height: 48px; padding: 12px; border: 0; background: none; color: inherit; cursor: pointer; }
.bar svg { width: 24px; height: 24px; fill: currentColor; }
h1 { margin: 0; font-size: 28px; font-weight: 700; line-height: 1.1; letter-spacing: -.02em; }
main { max-width: 1240px; margin: 0 auto; padding: 28px 24px 56px; }
.summary { margin: 4px 0 20px; color: var(--secondary-text-color, #727272); }
.summary b { color: var(--primary-text-color, #212121); font-weight: 500; }
.rooms { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 9px; margin: 0 0 14px; }
.tile { display: grid; gap: 14px; padding: 13px; border: 0; border-radius: var(--radius); background: var(--ha-card-background); color: inherit; font: inherit; text-align: left; cursor: pointer; }
.tile.heat { background: var(--heat-bg); }
.tile .top { display: flex; align-items: center; gap: 10px; font-weight: 600; }
.tile .top span { min-width: 0; overflow-wrap: anywhere; }
.tile .temp { font-size: 30px; font-weight: 600; line-height: 1.1; letter-spacing: -.03em; }
.tile.heat .sub { color: #e2c3ad; }
.tile.heat ha-icon { color: var(--heat); }
ha-icon { display: inline-flex; flex: none; }
.room { margin: 40px 0 0; scroll-margin-top: 16px; }
.room > header { display: flex; align-items: center; gap: 14px; margin-bottom: 14px; }
.room > header .what { flex: 1; min-width: 0; }
.room > header .temp { font-size: 36px; font-weight: 600; line-height: 1.1; letter-spacing: -.03em; white-space: nowrap; }
.badge { display: grid; flex: none; place-items: center; width: 48px; height: 48px; border-radius: 50%; background: var(--up); --mdc-icon-size: 26px; }
.badge.heat { background: var(--heat-bg); color: var(--heat); }
.trvs { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 350px), 1fr)); gap: 12px; align-items: start; }
main { container-type: inline-size; }
@container (min-width: 760px) { .beside { grid-column: 2 / -1; } }
.card { padding: 16px; border-radius: var(--radius); background: var(--ha-card-background); }
.fold { margin: 12px 0 0; padding: 4px 16px; border-radius: var(--radius); background: var(--ha-card-background); }
.fold[open] { padding-bottom: 16px; }
h2 { margin: 0; font-size: 22px; font-weight: 600; letter-spacing: -.01em; }
h3 { margin: 0; font-size: 17px; font-weight: 600; }
.muted, .sub { color: var(--secondary-text-color, #727272); }
.sub { font-size: 14px; }
.num { font-variant-numeric: tabular-nums; }
.trv > header { display: flex; justify-content: space-between; gap: 12px; }
.values { display: grid; grid-template-columns: 1fr 1fr; gap: 4px 16px; margin: 14px 0 16px; }
.name button { padding: 0; border: 0; background: none; font: inherit; color: inherit; text-align: left; cursor: pointer; }
.name button:hover { text-decoration: underline; }
button:focus-visible, summary:focus-visible { outline: 2px solid var(--primary-color, #03a9f4); outline-offset: 2px; border-radius: 4px; }
.state { display: flex; align-items: flex-start; gap: 6px; margin-top: 2px; font-size: 14px; }
.state svg { flex: none; width: 18px; height: 18px; margin-top: 1px; fill: currentColor; }
.state.busy svg { color: var(--primary-color, #03a9f4); }
.state.warn svg { color: var(--warning-color, #ffa600); }
.state.bad svg { color: var(--error-color, #db4437); }
.state.ok svg { color: var(--secondary-text-color, #727272); }
.big { font-size: 26px; font-weight: 600; letter-spacing: -.02em; line-height: 1.2; }
.big .before { font-size: 18px; font-weight: 400; color: var(--secondary-text-color, #727272); }
.curve { position: relative; touch-action: pan-y; }
.curve .plot-area { position: relative; }
.curve svg { display: block; width: 100%; overflow: visible; }
.curve polyline { fill: none; stroke-linejoin: round; stroke-linecap: round; vector-effect: non-scaling-stroke; }
.curve .line { stroke: var(--temp); stroke-width: 2; }
.curve .step { stroke: var(--valve); stroke-width: 2.5; stroke-linejoin: miter; stroke-linecap: butt; }
.curve .limit { stroke: var(--secondary-text-color, #727272); stroke-width: 1; stroke-dasharray: 4 4; }
.curve .tag { position: absolute; padding: 0 3px; font-size: 12px; line-height: 14px; border-radius: 3px; white-space: nowrap; pointer-events: none; }
.curve .tag.step-tag { transform: translate(-50%, calc(-100% - 3px)); font-weight: 500; }
.curve .tag.limit-tag { right: 0; transform: translateY(-50%); background: var(--ha-card-background, var(--card-background-color, #fff)); color: var(--secondary-text-color, #727272); }
.legend { display: flex; flex-wrap: wrap; gap: 2px 16px; margin-bottom: 14px; font-size: 13px; color: var(--secondary-text-color, #727272); }
.legend i { display: inline-block; width: 14px; height: 0; margin-right: 6px; vertical-align: 4px; border-top: 3px solid var(--temp); }
.legend .v i { border-color: var(--valve); }
a, .link { color: var(--primary-text-color, #212121); text-decoration: underline; text-decoration-color: var(--secondary-text-color, #727272); text-underline-offset: 3px; }
.link { padding: 0; border: 0; background: none; font: inherit; cursor: pointer; }
a:hover, .link:hover { text-decoration-color: currentColor; text-decoration-thickness: 2px; }
a:focus-visible { outline: 2px solid var(--primary-color, #03a9f4); outline-offset: 2px; border-radius: 4px; }
.links { display: flex; flex-wrap: wrap; gap: 4px 16px; font-size: 14px; }
.head { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px 24px; margin: 4px 0 20px; }
.head .summary { margin: 0; }
.about { display: grid; grid-template-columns: 1fr minmax(260px, 1fr); gap: 16px 32px; padding: 8px 0 16px; }
.about .facts { display: grid; align-content: start; gap: 6px; font-size: 14px; }
.about .links { margin-top: 4px; }
.axis { display: flex; justify-content: space-between; font-size: 12px; color: var(--secondary-text-color, #727272); }
.hair { position: absolute; top: 0; bottom: 0; width: 1px; background: var(--secondary-text-color, #727272); pointer-events: none; }
.tip { position: absolute; bottom: 100%; padding: 4px 8px; white-space: nowrap; font-size: 13px; pointer-events: none; z-index: 1; border-radius: 6px;
  background: var(--card-background-color, #fff); border: 1px solid var(--divider-color, #e0e0e0); box-shadow: 0 2px 6px rgb(0 0 0 / .2); }
.tip b { font-weight: 500; }
.run { margin: 0 0 14px; }
.track { height: 6px; margin-bottom: 6px; border-radius: 3px; background: var(--divider-color, #e0e0e0); overflow: hidden; }
.track i { display: block; height: 100%; border-radius: 3px; background: var(--primary-color, #03a9f4); }
details { margin-top: 12px; font-size: 14px; }
summary { min-height: 44px; padding: 11px 0; color: var(--secondary-text-color, #727272); cursor: pointer; }
caption { padding-bottom: 4px; text-align: left; color: var(--secondary-text-color); }
table { margin-top: 4px; border-collapse: collapse; }
th, td { padding: 4px 24px 4px 0; text-align: left; font-weight: 400; }
th { color: var(--secondary-text-color, #727272); }
.log { padding: 16px; }
.log ol { list-style: none; margin: 8px 0 0; padding: 0; font-size: 14px; }
.log li { display: grid; grid-template-columns: minmax(52px, max-content) 1fr; gap: 12px; padding: 6px 0; border-top: 1px solid var(--divider-color, #e0e0e0); overflow-wrap: anywhere; }
.log li:first-child { border-top: 0; }
.btn { min-height: 44px; padding: 8px 16px; border: 1px solid transparent; border-radius: 22px; background: var(--up); font-weight: 600; color: var(--primary-text-color, #212121); font-family: inherit; font-size: 15px; cursor: pointer; }
.btn:hover { background: #383834; }
.btn.main:hover { background: #ffe7a8; }
.btn.main { border-color: var(--primary-color, #03a9f4); background: var(--primary-color, #03a9f4); color: var(--text-primary-color, #fff); }
.btn[aria-pressed="true"] { background: var(--primary-text-color); color: var(--bg); }
.btn:disabled { opacity: .5; cursor: default; }
.row { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 12px; }
.away { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px 24px; }
.away.on { background: var(--heat-bg); }
.plan { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px 16px; }
dialog { width: min(640px, calc(100vw - 16px)); max-height: calc(100dvh - 32px); padding: 0; border: 0; border-radius: var(--ha-card-border-radius, 12px);
  background: var(--card-background-color, #fff); color: var(--primary-text-color, #212121); overflow: auto; }
dialog::backdrop { background: rgb(0 0 0 / .5); }
dialog form { display: grid; gap: 16px; padding: 20px; }
dialog p { margin: 0; }
dialog .end { position: sticky; bottom: 0; display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 8px; margin: 0 -20px -20px; padding: 12px 20px; background: inherit; background-color: var(--card-background-color, #fff); border-top: 1px solid var(--divider-color, #e0e0e0); }
label.field { display: grid; gap: 4px; font-size: 14px; }
input[type="time"], input[type="datetime-local"], select { min-height: 40px; padding: 6px 10px; border: 1px solid var(--divider-color, #e0e0e0); border-radius: 8px; background: var(--card-background-color, #fff); color: inherit; font: inherit; font-size: 16px; color-scheme: light dark; }
input:focus-visible, select:focus-visible { outline: 2px solid var(--primary-color, #03a9f4); outline-offset: 1px; }
input[type="checkbox"] { width: 20px; height: 20px; margin: 0; accent-color: var(--primary-color, #03a9f4); }
.check { display: flex; align-items: center; gap: 8px; min-height: 40px; }
.week { display: grid; gap: 2px; }
.week button { display: grid; grid-template-columns: 40px 1fr; align-items: center; gap: 12px; width: 100%; min-height: 36px; padding: 4px 8px; border: 0; border-radius: 8px; background: none; color: inherit; font: inherit; font-size: 14px; text-align: left; cursor: pointer; }
.week button[aria-pressed="true"] { background: var(--secondary-background-color, #f5f5f5); font-weight: 500; }
.strip { position: relative; height: 12px; border-radius: 3px; background: var(--divider-color, #e0e0e0); overflow: hidden; }
.strip i { position: absolute; top: 0; bottom: 0; background: var(--primary-color, #03a9f4); }
.scale { display: flex; justify-content: space-between; padding: 0 8px 0 60px; font-size: 12px; color: var(--secondary-text-color, #727272); }
.key { display: flex; gap: 16px; font-size: 13px; color: var(--secondary-text-color, #727272); }
.key span::before { content: ""; display: inline-block; width: 12px; height: 12px; margin-right: 6px; border-radius: 3px; vertical-align: -1px; background: var(--divider-color, #e0e0e0); }
.key .warm::before { background: var(--primary-color, #03a9f4); }
fieldset { display: grid; gap: 8px; min-width: 0; margin: 0; padding: 0; border: 0; }
legend { margin-bottom: 8px; padding: 0; font-weight: 500; }
.error { color: var(--error-color, #db4437); font-size: 14px; }
.error:empty { display: none; }
@container (max-width: 1000px) { .about { grid-template-columns: 1fr; } }
@media (max-width: 600px) { main { padding: 12px 12px 40px; } .rooms { grid-template-columns: 1fr 1fr; } .room > header .temp { font-size: 30px; } }
@media (prefers-reduced-motion: no-preference) { :host { scroll-behavior: smooth; } }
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

/** Without the short gaps a restart leaves. */
export function bridged(list, seconds = BRIDGE_S) {
  return list.filter((p, i) => p.v !== null || i === 0 || !(list[i + 1] && list[i + 1].v !== null && list[i + 1].t - p.t <= seconds));
}

/** The valve as level pieces [{from, to, v}]; a piece ends where the opening changes or is unknown. */
export function levels(openings, start, end) {
  const pieces = [];
  for (const [i, p] of openings.entries()) {
    const from = Math.max(p.t, start);
    const to = Math.max(openings[i + 1]?.t ?? end, start);
    if (p.v === null || to <= from) continue;
    const last = pieces.at(-1);
    if (last && last.v === p.v && last.to === from) last.to = to;
    else pieces.push({ from, to, v: p.v });
  }
  return pieces;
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

/** The comfort hours of every day as [[from, to], …] in minutes; a day goes on from the day before. */
export function comfortBlocks(days) {
  const minutes = (at) => Number(at.slice(0, 2)) * 60 + Number(at.slice(3, 5));
  const sorted = days.map((day) => day.filter(([at]) => at).sort((a, b) => a[0].localeCompare(b[0])));
  let preset = sorted.flat().at(-1)?.[1];
  return sorted.map((day) => {
    const blocks = [];
    let from = 0;
    for (const [at, next] of [...day, ["24:00", null]]) {
      if (preset === "comfort" && minutes(at) > from) blocks.push([from, minutes(at)]);
      from = minutes(at);
      if (next) preset = next;
    }
    return blocks;
  });
}

/** What is wrong with a week, as [key of the text, day], or null. */
export function weekProblem(days) {
  for (const [i, day] of days.entries()) {
    if (day.some(([at]) => !at)) return ["no_time", i];
    if (new Set(day.map(([at]) => at)).size < day.length) return ["same_time", i];
  }
  return null;
}

class StatusPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._history = {};
    this._open = new Set();
    this._timers = [];
    let hours;
    try { hours = Number(window.localStorage.getItem(RANGE_KEY)); } catch { /* no storage: start with the first */ }
    this._hours = RANGES.includes(hours) ? hours : RANGES[0];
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
      if (!this._historyAt || Date.now() - this._historyAt >= HISTORY_EVERY_MS * this._hours) await this._loadHistory();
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
    const hours = this._hours;
    const ids = this._data.rooms.flatMap((r) => [r.sensor, ...r.trvs.flatMap((t) => [t.temperature_entity, t.opening_entity])]).filter(Boolean);
    if (!ids.length) return;
    try {
      const raw = await this._hass.callWS({
        type: "history/history_during_period", entity_ids: ids, minimal_response: true, no_attributes: true,
        significant_changes_only: false, start_time: new Date(Date.now() - hours * 3600e3).toISOString(),
      });
      if (hours !== this._hours) return; // another range was chosen meanwhile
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
    if (this.shadowRoot.querySelector(".hair, dialog[open]")) return; // somebody is reading a curve or filling in a form
    const focus = this.shadowRoot.activeElement?.dataset.focus;
    const t = this._t;
    const data = this._data;
    const menu = this._narrow &&
      h("button", { "aria-label": t.menu, "data-focus": "menu", onclick: () => this._fire("hass-toggle-menu") }, icon("menu"));
    const body = !data
      ? [h("p", { class: "summary", role: "status" }, this._failed ? t.failed : t.loading)]
      : [
          this._failed && h("p", { class: "summary", role: "status" }, t.failed),
          data.rooms.length ? h("div", { class: "head" }, h("div", {}, h("h1", {}, t.title), this._summary(data)),
            h("div", { class: "row" }, this._hass.user?.is_admin && h("span", { class: "sub" }, this._go(DOMAIN_URL, t.l_global)), this._ranges())) : h("p", {}, t.empty),
          data.rooms.length > 0 && h("nav", { class: "rooms", "aria-label": t.rooms }, data.rooms.map((room) => this._tile(room))),
          data.rooms.length > 0 && data.home && this._away(data.home),
          ...data.rooms.map((room) => this._room(room)),
          data.rooms.length > 0 && this._log(data.log),
        ];
    this.shadowRoot.replaceChildren(...[
      h("style", {}, STYLE), menu && h("div", { class: "bar" }, menu), h("main", {}, body),
    ].filter(Boolean));
    if (focus) this.shadowRoot.querySelector(`[data-focus="${CSS.escape(focus)}"]`)?.focus({ preventScroll: true });
  }

  _fire(type, detail = {}) {
    this.dispatchEvent(new CustomEvent(type, { bubbles: true, composed: true, detail }));
  }

  _go(path, text, key) {
    return h("a", { href: path, "data-focus": key || path, onclick: (ev) => {
      if (ev.button || ev.ctrlKey || ev.metaKey || ev.shiftKey || ev.altKey) return; // a new tab or window
      ev.preventDefault();
      window.history.pushState(null, "", path);
      window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
    } }, text);
  }

  /** A value that opens its own dialog in Home Assistant, where it can be changed. */
  _value(entity, text, label) {
    if (!entity) return text;
    return h("button", { class: "link num", "data-focus": entity, title: label, onclick: () => this._fire("hass-more-info", { entityId: entity }) }, text);
  }

  _ranges() {
    const t = this._t;
    const choose = async (hours) => {
      this._hours = hours;
      try { window.localStorage.setItem(RANGE_KEY, String(hours)); } catch { /* only for this visit */ }
      this._render();
      await this._loadHistory();
      this._render();
    };
    return h("div", { class: "row", role: "group", "aria-label": t.range }, h("span", { class: "sub" }, t.range),
      RANGES.map((n) => h("button", { class: "btn", "aria-pressed": String(n === this._hours), "data-focus": `range-${n}`, onclick: () => choose(n) }, t.hours(n))));
  }

  _summary(data) {
    const t = this._t;
    const trvs = data.rooms.flatMap((r) => r.trvs);
    const measuring = trvs.filter((x) => x.calibration).length;
    const limited = trvs.filter((x) => x.status === "limiting").length;
    const problems = trvs.filter((x) => x.problems.length).length + data.rooms.filter((r) => r.sensor_missing).length;
    const out = data.home?.outdoor;
    const parts = [out && t.outdoor(this._deg(out.now)) + (out.later === null ? "" : ` (${t.later(out.hours, this._deg(out.later))})`), t.trvs(trvs.length), measuring && t.measuring(measuring), limited && t.limited(limited)].filter(Boolean);
    return h("p", { class: "summary" }, `${parts.join(" · ")} · `, problems ? h("b", {}, t.attention(problems)) : t.fine);
  }

  _when(at) {
    const date = new Date(at * 1000);
    const day = date.toDateString() === new Date().toDateString() ? {} : { weekday: "short", day: "numeric", month: "short" };
    return date.toLocaleString(this._hass.language, { ...day, hour: "2-digit", minute: "2-digit" });
  }

  _away(home) {
    const t = this._t;
    const open = () => this._awayDialog(home);
    return h("section", { class: `card away${home.away ? " on" : ""}` },
      h("div", {}, h("h2", {}, t.away_title),
        home.away && h("div", { class: "sub num" }, home.return_at ? t.away_back(this._when(home.return_at)) : t.away_open)),
      h("div", { class: "row" },
        home.away
          ? [h("button", { class: "btn", "data-focus": "away-time", onclick: open }, t.away_change),
             h("button", { class: "btn main", "data-focus": "away", onclick: () => this._send({ type: "trv_crack_point/away", away: false }) }, t.away_off)]
          : h("button", { class: "btn", "data-focus": "away", onclick: open }, t.away_start)));
  }

  /** Send a change; the answer is the new status. False if it was refused. */
  async _send(message) {
    try {
      this._data = await this._hass.callWS(message);
    } catch (err) {
      console.warn("TRV page:", err);
      this._render();
      const main = this.shadowRoot.querySelector("main");
      if (!this.shadowRoot.querySelector("dialog[open]")) main?.prepend(h("p", { class: "error", role: "alert" }, this._t.save_failed));
      return false;
    }
    this._render();
    return true;
  }

  /** Open a form in a dialog. `save` returns the text of what is wrong, or nothing when it is saved. */
  _dialog(title, content, button, save, changed = () => false) {
    const t = this._t;
    const error = h("p", { class: "error", role: "alert" });
    const done = () => { dialog.close(); dialog.remove(); this._render(); };
    const leave = () => { if (!changed() || window.confirm(t.discard)) done(); };
    const send = h("button", { class: "btn main", type: "submit" }, button);
    const dialog = h("dialog", { "aria-labelledby": "dialog-title", oncancel: (ev) => { ev.preventDefault(); leave(); } },
      h("form", { novalidate: true, onsubmit: async (ev) => {
        ev.preventDefault();
        send.disabled = true;
        error.textContent = (await save()) || "";
        send.disabled = false;
        if (!error.textContent) done();
      } },
        h("h2", { id: "dialog-title" }, title), content, error,
        h("div", { class: "end" }, h("button", { class: "btn", type: "button", onclick: leave }, t.cancel), send)));
    this.shadowRoot.append(dialog);
    dialog.showModal();
    return dialog;
  }

  _awayDialog(home) {
    const t = this._t;
    const local = (date) => new Date(date.getTime() - date.getTimezoneOffset() * 60e3).toISOString().slice(0, 16);
    const input = h("input", { type: "datetime-local", min: local(new Date()), "aria-describedby": "return-help" });
    if (home.return_at) input.value = local(new Date(home.return_at * 1000));
    this._dialog(t.away_title, [
      h("p", {}, t.away_about),
      h("label", { class: "field" }, t.return_time, input),
      h("p", { class: "sub", id: "return-help" }, t.return_help),
    ], home.away ? t.save : t.away_start, async () => {
      const at = input.value ? new Date(input.value).getTime() / 1000 : null;
      if (input.validity.badInput || (at !== null && at <= Date.now() / 1000)) return t.return_passed;
      return (await this._send({ type: "trv_crack_point/away", away: true, return_at: at })) ? "" : t.save_failed;
    });
  }

  _plan(room) {
    const t = this._t;
    const week = room.week;
    if (!week) return null;
    const made = week.days.some((day) => day.length);
    const next = room.next && !this._data.home.away && (t[room.next.preset] || this._deg(room.next.target));
    const facts = [
      week.from_ha ? t.schedule_ha : !made ? null : week.on ? t.schedule : t.schedule_off,
      next && t.next_change(next, this._when(room.next.at)),
    ].filter(Boolean);
    const admin = this._hass.user?.is_admin;
    if (!facts.length && !admin) return null;
    return h("div", { class: "plan" }, h("span", { class: "sub num" }, facts.join(" · ")),
      admin && h("div", { class: "row" },
        made && h("label", { class: "check sub" }, h("input", { type: "checkbox", checked: week.on, "data-focus": `on-${room.id}`,
          onchange: () => this._send({ type: "trv_crack_point/schedule", rooms: [room.id], on: !week.on }) }), t.schedule_on),
        h("button", { class: "btn", "data-focus": `plan-${room.id}`, onclick: () => this._weekDialog(room) }, made ? t.edit : t.make)));
  }

  _weekDialog(room) {
    const t = this._t;
    const made = room.week.days.some((day) => day.length);
    const days = structuredClone(room.week.days);
    const before = JSON.stringify(days);
    let day = (new Date().getDay() + 6) % 7;
    const others = this._data.rooms.filter((r) => r.id !== room.id).map((r) => ({ id: r.id, box: h("input", { type: "checkbox" }), name: r.name }));
    const week = h("div", { class: "week" });
    const editor = h("fieldset", {});

    const drawWeek = () => {
      const blocks = comfortBlocks(days);
      week.replaceChildren(...days.map((points, i) => h("button", { type: "button", "aria-pressed": String(i === day),
        "aria-label": `${t.days[i]}: ${points.map(([at, p]) => `${at} ${t[p]}`).join(", ") || t.no_points}`,
        onclick: () => { day = i; draw(); week.children[i].focus(); } },
        h("span", {}, t.short[i]),
        h("span", { class: "strip" }, blocks[i].map(([a, b]) => h("i", { style: `left:${a / 14.4}%;width:${(b - a) / 14.4}%` }))))));
    };
    const copy = (to) => {
      for (const i of to) if (i !== day) days[i] = structuredClone(days[day]);
      drawWeek();
      said.textContent = t.copied;
    };
    const said = h("span", { class: "sub", role: "status" });
    const drawDay = () => {
      const points = days[day];
      said.textContent = "";
      const add = () => {
        const last = points.at(-1);
        const hour = last?.[0] ? Math.min(23, Number(last[0].slice(0, 2)) + 1) : 6;
        points.push([points.length === 1 && hour < 22 ? "22:00" : `${String(hour).padStart(2, "0")}:00`, last?.[1] === "comfort" ? "eco" : "comfort"]);
        draw();
        editor.querySelectorAll("input[type=time]")[points.length - 1]?.focus();
      };
      editor.replaceChildren(
        h("legend", {}, t.days[day]),
        ...(points.length ? points.map((point, i) => {
          const time = h("input", { type: "time", "aria-label": t.time, onchange: (ev) => { point[0] = ev.target.value; drawWeek(); } });
          time.value = point[0];
          const preset = h("select", { "aria-label": t.preset, onchange: (ev) => { point[1] = ev.target.value; drawWeek(); } },
            ["comfort", "eco"].map((p) => h("option", { value: p, selected: p === point[1] }, t[p])));
          return h("div", { class: "row" }, time, preset,
            h("button", { class: "btn", type: "button", "aria-label": `${t.remove} ${point[0]}`, onclick: () => { points.splice(i, 1); draw(); } }, t.remove));
        }) : [h("p", { class: "sub" }, t.no_points)]),
        h("div", { class: "row" }, h("button", { class: "btn", type: "button", disabled: points.length >= 12, title: points.length >= 12 ? t.full : null, onclick: add }, t.add)),
        h("div", { class: "row" }, h("span", { class: "sub" }, t.copy_day(t.days[day])),
          [[t.workdays, [0, 1, 2, 3, 4]], [t.weekend, [5, 6]], [t.all_days, [0, 1, 2, 3, 4, 5, 6]]].map(([name, to]) =>
            h("button", { class: "btn", type: "button", onclick: () => copy(to) }, name)),
          t.short.map((name, i) => i !== day && h("button", { class: "btn", type: "button", "aria-label": t.days[i], onclick: () => copy([i]) }, name)), said));
    };
    const draw = () => { drawWeek(); drawDay(); };
    draw();

    this._dialog(t.schedule_of(room.name), [
      room.week.from_ha && h("p", { class: "sub" }, `${t.schedule_ha}.`),
      h("div", {}, week, h("div", { class: "scale num", "aria-hidden": "true" }, ["00", "06", "12", "18", "24"].map((x) => h("span", {}, x)))),
      h("div", { class: "key" }, h("span", { class: "warm" }, t.comfort), h("span", {}, t.eco)),
      editor,
      others.length > 0 && h("fieldset", {}, h("legend", {}, t.also),
        h("div", { class: "row" }, others.map((o) => h("label", { class: "check" }, o.box, o.name))), h("p", { class: "sub" }, t.also_help)),
    ].filter(Boolean), t.save, async () => {
      const wrong = weekProblem(days);
      if (wrong) {
        day = wrong[1];
        draw();
        return t[wrong[0]](t.days[day]);
      }
      const copies = others.filter((o) => o.box.checked).map((o) => o.id);
      const type = "trv_crack_point/schedule";
      const on = made ? {} : { on: true }; // a new schedule is followed; one that is off stays off
      if (!(await this._send({ type, rooms: [room.id], days, ...on }))) return t.save_failed;
      if (copies.length && !(await this._send({ type, rooms: copies, days, on: true }))) return t.save_failed;
      return "";
    }, () => JSON.stringify(days) !== before || others.some((o) => o.box.checked));
  }

  _room(room) {
    const t = this._t;
    const off = room.mode === "off";
    const facts = [
      room.sensor_missing && t.no_sensor,
      off ? t.off : `${t.target} ${this._deg(room.target)}${t[room.preset] ? ` (${t[room.preset]})` : ""}`,
      room.boost_until && t.until(this._time(room.boost_until)),
      !off && room.demand !== null && `${t.demand} ${room.demand} %`,
      room.window && t.window,
      room.preheat && t.preheat,
      room.sun && t.sun,
    ].filter(Boolean);
    const single = room.trvs.length === 1; // there is space beside it
    return h("section", { class: "room", id: `room-${room.id}` },
      h("header", {}, h("span", { class: `badge${this._heats(room) ? " heat" : ""}` }, this._roomIcon(room)),
        h("div", { class: "what" }, h("h2", {}, room.name), h("div", { class: "sub num" }, facts.join(" · "))),
        !room.sensor_missing && h("div", { class: "temp num" }, this._deg(room.temperature))),
      h("div", { class: "trvs" }, room.trvs.map((trv) => this._trv(trv)),
        single && h("div", { class: "card beside" }, this._about(room), this._plan(room))),
      !single && this._fold(`room-${room.id}`, "fold", t.about_room, this._about(room), this._plan(room)));
  }

  _heats(room) {
    return room.mode !== "off" && !room.window && room.demand > 0;
  }

  /** The icon of the room's thermostat, else of its area. */
  _roomIcon(room) {
    const entity = this._hass.entities?.[room.climate];
    const area = entity?.area_id || this._hass.devices?.[entity?.device_id]?.area_id;
    return h("ha-icon", { icon: entity?.icon || this._hass.areas?.[area]?.icon || "mdi:radiator", "aria-hidden": "true" });
  }

  /** A room at a glance; goes to the room below. */
  _tile(room) {
    const t = this._t;
    const heats = this._heats(room);
    const measuring = room.trvs.filter((x) => x.calibration).length;
    const problems = room.trvs.filter((x) => x.problems.length).length;
    const state = room.sensor_missing ? t.no_sensor : problems ? t.attention(problems) : measuring ? t.measuring(measuring)
      : room.mode === "off" ? t.off : room.window ? t.window : heats ? t.heating : t.warm;
    return h("button", { class: `tile${heats ? " heat" : ""}`, "data-focus": `tile-${room.id}`,
      onclick: () => this.shadowRoot.getElementById(`room-${room.id}`)?.scrollIntoView({ block: "start" }) },
      h("span", { class: "top" }, this._roomIcon(room), h("span", {}, room.name)),
      h("span", {}, h("span", { class: "temp num" }, this._deg(room.temperature)),
        h("div", { class: "sub num" }, room.mode === "off" ? state : `${state} · ${t.target} ${this._deg(room.target)}`)));
  }

  /** Something to open; stays open when the page is drawn again. */
  _fold(key, cls, title, ...content) {
    return h("details", { class: cls, open: this._open.has(key), ontoggle: (ev) => (ev.target.open ? this._open.add(key) : this._open.delete(key)) },
      h("summary", { "data-focus": `fold-${key}` }, title), content);
  }

  _about(room) {
    const t = this._t;
    const admin = this._hass.user?.is_admin;
    const p = room.parts;
    const signed = (v) => (v < 0 ? "−" : "+") + this._num(Math.abs(v), 0);
    const why = p && [["w_p", p.p], ["w_i", p.i], ["w_outdoor", p.outdoor], ["w_sun", p.sun]]
      .filter(([key, v]) => key === "w_p" || key === "w_i" || Math.abs(v) >= 0.5).map(([key, v]) => `${t[key]} ${signed(v)}`);
    const m = room.preheat_model;
    const slope = m && this._deg(m.slope);
    return h("div", { class: "about" },
      h("div", { class: "facts num" },
        why && h("div", {}, h("div", { class: "muted" }, t.why), `${why.join(", ")} ${t.w_sum(room.demand)}`),
        m && h("div", {}, h("div", {}, !room.preheating_on ? t.pre_off : room.preheat_start && !room.preheat ? t.pre_next(this._when(room.preheat_start)) : ""),
          room.preheating_on && h("div", { class: "muted" }, m.learned ? t.pre_learned(slope, m.dead, m.cycles) : t.pre_default(slope, m.dead))),
        h("div", { class: "links" },
          this._value(room.climate, t.target[0].toUpperCase() + t.target.slice(1) + ` ${this._deg(room.target)}`, t.change_it),
          admin && room.device && this._go(`/config/devices/device/${room.device}`, t.l_room),
          admin && this._go(`${DOMAIN_URL}#config_entry=${room.id}`, t.l_basic, `basic-${room.id}`))),
      this._chart({ name: room.name, title: t.room_temp, temps: this._history[room.sensor] }));
  }

  _state(trv) {
    const t = this._t;
    const p = trv.problems;
    const cal = trv.calibration;
    if (p.includes("unavailable")) return ["bad", t.unavailable];
    if (trv.hand) return ["warn", trv.hand === "off" ? t.hand_off : t.manual];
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
    const battery = low ? t.low_battery : t.battery;
    return h("article", { class: "card trv" },
      h("header", {},
        h("div", { class: "name" },
          h("h3", {}, h("button", { "data-focus": trv.id, onclick: () => this._fire("hass-more-info", { entityId: trv.entity }) }, trv.name)),
          h("div", { class: `state ${kind}` }, icon(kind), h("span", {}, text))),
        trv.battery !== null && h("div", { class: `state ${low ? "bad" : "ok"}`, title: battery, "aria-label": battery, role: "group" },
          low ? icon("bad") : h("ha-icon", { icon: "mdi:battery-outline", style: "--mdc-icon-size:18px", "aria-hidden": "true" }), h("span", { class: "num" }, `${trv.battery} %`))),
      h("div", { class: "values" },
        h("div", {},
          h("div", { class: "sub" }, t.valve),
          h("div", { class: "big num" }, trv.opening === null ? "–" : `${trv.opening} %`),
          h("div", { class: "sub num" }, this._value(trv.crack_entity, trv.calibrated ? t.crack(trv.crack) : t.guess(trv.crack), t.change_it))),
        h("div", {},
          h("div", { class: "sub" }, t.onboard),
          h("div", { class: "big num" }, !same && h("span", { class: "before" }, `${this._num(trv.before)} → `), this._deg(trv.now)),
          h("div", { class: "sub num" }, this._value(trv.limit_entity, t.limit(this._deg(trv.limit)), t.change_it), trv.since && ` · ${t.since(this._time(trv.since))}`))),
      trv.calibration && this._progress(trv.calibration),
      this._chart({ name: trv.name, title: t.temperature, temps: this._history[trv.temperature_entity],
        openings: this._history[trv.opening_entity] || [], limit: trv.limit, floor: Math.min(trv.closed, trv.opening ?? trv.closed) - 1 }),
      this._fold(trv.id, "", t.details,
        !trv.calibration && h("div", { class: "num" }, this._value(trv.range_entity, t.band(trv.closed, trv.full), t.change_it)),
        trv.moves && h("p", { class: "sub num" }, `${t.wear(trv.moves.today, trv.moves.yesterday)} · ${trv.last_stroke ? t.stroke(this._when(trv.last_stroke)) : t.no_stroke}`),
        this._steps(trv),
        this._hass.user?.is_admin && h("div", { class: "links", style: "margin-top:12px" },
          trv.device && this._go(`/config/devices/device/${trv.device}`, t.l_device),
          trv.trv_device && this._go(`/config/devices/device/${trv.trv_device}`, t.l_trv))));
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

  /** The temperature, and with `openings` the valve as steps with their number. Both have their own height, so both are named. */
  _chart({ name, title, temps: raw = [], openings: rawOpenings, limit, floor }) {
    const t = this._t;
    const temps = bridged(raw);
    const end = Date.now() / 1000;
    const start = end - this._hours * 3600;
    const values = temps.filter((p) => p.v !== null).map((p) => p.v);
    if (!values.length) return h("div", { class: "sub" }, t.no_history);
    const [W, H] = [240, rawOpenings ? 124 : 60];
    const x = (s) => ((Math.min(end, Math.max(s, start)) - start) / (end - start)) * W;
    const seen = [Math.min(...values), Math.max(...values)];
    let [lo, hi] = seen;
    const showLimit = limit !== undefined && limit !== null && limit <= hi + 3;
    if (showLimit) hi = Math.max(hi, limit);
    if (hi - lo < 2) [lo, hi] = [(lo + hi) / 2 - 1, (lo + hi) / 2 + 1]; // sensor noise is not a mountain
    const bottom = rawOpenings ? 58 : H - 4; // the valve and its numbers have the lower part
    const y = (v) => 4 + (1 - (v - lo) / (hi - lo)) * (bottom - 4);
    const line = (cls, pts) => h("polyline", { class: cls, points: pts.map(([a, b]) => `${a.toFixed(1)},${b.toFixed(1)}`).join(" ") });
    const lines = [[]];
    for (const p of temps) {
      if (p.v === null) lines.push([]);
      else lines.at(-1).push([x(p.t), y(p.v)]);
    }
    if (temps.at(-1).v !== null) lines.at(-1).push([W, y(temps.at(-1).v)]);
    const drawn = lines.filter((l) => l.length > 1).map((l) => line("line", l));
    const tags = [];
    if (showLimit) {
      drawn.unshift(line("limit", [[0, y(limit)], [W, y(limit)]]));
      tags.push(h("span", { class: "tag limit-tag num", style: `top:${y(limit)}px` }, `${t.max} ${this._num(limit, limit % 1 ? 1 : 0)}`));
    }
    const openings = bridged(rawOpenings || []);
    const pieces = levels(openings, start, end);
    if (pieces.length) {
      // Far below the band counts as one step down, so a closed valve does not flatten the steps in it.
      const level = (v) => Math.max(v, (floor ?? 0) - 1);
      const least = Math.min(...pieces.map((p) => level(p.v)));
      const most = Math.max(least + 3, ...pieces.map((p) => p.v));
      const up = (v) => H - 3 - ((level(v) - least) / (most - least)) * (H - 3 - 78);
      const runs = [];
      for (const [i, p] of pieces.entries()) {
        if (!i || pieces[i - 1].to !== p.from) runs.push([]);
        runs.at(-1).push([x(p.from), up(p.v)], [x(p.to), up(p.v)]);
        const share = (p.to - p.from) / (end - start);
        if (share >= 0.11) tags.push(h("span", { class: "tag step-tag num", style: `left:${((x(p.from) + x(p.to)) / 2 / W) * 100}%;top:${up(p.v)}px` }, `${p.v} %`));
      }
      drawn.push(...runs.map((r) => line("step", r)));
    }
    const svg = h("svg", { viewBox: `0 0 ${W} ${H}`, height: H, preserveAspectRatio: "none", role: "img",
      "aria-label": t.curve(name, this._hours, this._deg(seen[0]), this._deg(seen[1])) }, drawn);
    const area = h("div", { class: "plot-area" }, svg, tags);
    const range = pieces.map((p) => p.v);
    const box = h("div", { class: "curve" },
      h("div", { class: "legend num" }, h("span", {}, h("i", {}), `${title} ${this._num(seen[0])}–${this._deg(seen[1])}`),
        pieces.length > 0 && h("span", { class: "v" }, h("i", {}), `${t.valve} ${Math.min(...range)}–${Math.max(...range)} %`)),
      area, h("div", { class: "axis num", style: "margin-top:4px" }, [0, 1, 2, 3].map((i) => h("span", {}, this._time(start + (i * (end - start)) / 4))), h("span", {}, t.now)));
    const clear = () => box.querySelectorAll(".hair, .tip").forEach((el) => el.remove());
    area.addEventListener("pointermove", (ev) => {
      const place = area.getBoundingClientRect();
      const share = Math.min(1, Math.max(0, (ev.clientX - place.left) / place.width));
      const at = start + share * (end - start);
      const temp = valueAt(temps, at);
      const opening = valueAt(openings, at);
      clear();
      if (temp === null && opening === null) return;
      area.append(h("div", { class: "hair", style: `left:${share * 100}%` }),
        h("div", { class: "tip num", style: share > 0.5 ? `right:${(1 - share) * 100}%` : `left:${share * 100}%` },
          h("b", {}, this._deg(temp)), ` · ${opening === null ? "" : `${t.valve.toLowerCase()} ${opening} % · `}${this._when(at)}`));
    });
    area.addEventListener("pointerleave", clear);
    area.addEventListener("pointercancel", clear);
    return box;
  }

  _steps(trv) {
    const t = this._t;
    const steps = openingSteps(this._history[trv.opening_entity] || [], this._history[trv.temperature_entity] || [], Date.now() / 1000);
    if (!steps.length) return null;
    return h("table", { class: "num" },
      h("caption", {}, t.steps(this._hours)),
      h("thead", {}, h("tr", {}, [t.from, t.opening, t.change].map((c) => h("th", { scope: "col" }, c)))),
      h("tbody", {}, steps.map((s) => h("tr", {}, h("td", {}, this._time(s.from)), h("td", {}, `${s.opening} %`),
        h("td", {}, `${this._num(s.before)} → ${this._deg(s.after)}`)))));
  }

  _log(lines) {
    const t = this._t;
    return h("section", { class: "room" }, h("header", {}, h("h2", {}, t.log)), h("div", { class: "card log" },
      lines.length
        ? h("ol", {}, lines.map((l) => h("li", {}, h("span", { class: "muted num" }, this._time(l.at)),
            h("span", {}, h("span", { class: "muted" }, `${l.source || l.room}: `), l.message))))
        : h("p", { class: "muted" }, t.no_log)));
  }
}

if (!customElements.get("sonoff-adaptive-trv-panel")) customElements.define("sonoff-adaptive-trv-panel", StatusPanel);

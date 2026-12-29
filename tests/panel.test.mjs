// The status page's calculations: node --test tests/panel.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";

globalThis.HTMLElement = class {};
globalThis.customElements = { get: () => null, define() {} };
const { bridged, levels, openingSteps, points, valueAt } = await import("../custom_components/trv_crack_point/frontend/status-panel.js");

test("history states become points, gaps become null", () => {
  assert.deepEqual(points([{ s: "20.5", lu: 5 }, { s: "unavailable", lc: 6, lu: 7 }]), [{ t: 5, v: 20.5 }, { t: 6, v: null }]);
  assert.deepEqual(points(undefined), []);
});

test("value at a time", () => {
  const list = [{ t: 10, v: 1 }, { t: 20, v: 2 }];
  assert.deepEqual([5, 10, 19, 25].map((t) => valueAt(list, t)), [null, 1, 1, 2]);
});

test("steps show the temperature before and after, newest first, without short stops", () => {
  const temps = [{ t: 0, v: 20 }, { t: 1700, v: 19.8 }, { t: 3000, v: 21 }];
  const openings = [{ t: 0, v: 17 }, { t: 900, v: null }, { t: 950, v: 17 }, { t: 1800, v: 24 }, { t: 1805, v: 18 }];
  assert.deepEqual(openingSteps(openings, temps, 3600), [
    { opening: 18, from: 1805, before: 19.8, after: 21 },
    { opening: 17, from: 0, before: 20, after: 19.8 },
  ]);
});

test("a restart is bridged, a long gap stays", () => {
  const list = [{ t: 0, v: 20 }, { t: 100, v: null }, { t: 300, v: 21 }, { t: 400, v: null }, { t: 5000, v: 22 }, { t: 5100, v: null }];
  assert.deepEqual(bridged(list).map((p) => p.t), [0, 300, 400, 5000, 5100]);
});

test("the valve's levels: one piece for each opening, broken where it is unknown", () => {
  const list = [{ t: 0, v: 21 }, { t: 50, v: 21 }, { t: 100, v: 22 }, { t: 200, v: null }, { t: 300, v: 22 }];
  assert.deepEqual(levels(list, 20, 400), [{ from: 20, to: 100, v: 21 }, { from: 100, to: 200, v: 22 }, { from: 300, to: 400, v: 22 }]);
});

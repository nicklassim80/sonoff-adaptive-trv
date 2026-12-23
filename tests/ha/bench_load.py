"""Load of the integration over simulated hours: disk writes, state writes (recorder rows) and CPU.

Not a test (pytest doesn't collect it by name). Run it with:
    .venv-ha/Scripts/python -m pytest -q -s -p no:cacheprovider tests/ha/bench_load.py
"""

import cProfile
import json
import math
import pstats
from collections import Counter
from unittest.mock import patch

from homeassistant.const import EVENT_STATE_CHANGED, MATCH_ALL
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.json import JSONEncoder
from homeassistant.helpers.storage import Store

from .helpers import A, B, early_morning, follow_climate, follow_writes, set_onboard, set_outdoor, set_room, setup_room, tick

HOURS = 3


async def test_load(hass: HomeAssistant, freezer):
    early_morning(hass, freezer)
    entry = await setup_room(hass, (A, B), outdoor=5.0)
    follow_writes(hass)
    follow_climate(hass)
    ours = {s.entity_id for s in hass.states.async_all() if "crack_point" in s.entity_id}
    ours |= {e for e in hass.states.async_entity_ids() if e.split(".")[1].startswith("living_room") and e.split(".")[0] in ("climate", "sensor", "switch")}
    ours -= {"sensor.living_room_temperature", A.climate, B.climate}
    rows, attr_bytes, saves, save_bytes = Counter(), Counter(), Counter(), Counter()

    @callback
    def changed(event):
        entity = event.data["entity_id"]
        if entity in ours:
            old, new = event.data["old_state"], event.data["new_state"]
            rows[entity] += 1
            if old is None or old.attributes != new.attributes:
                skip = (new.state_info or {}).get("unrecorded_attributes", frozenset())
                recorded = {} if MATCH_ALL in skip else {k: v for k, v in new.attributes.items() if k not in skip}
                attr_bytes[entity] += len(json.dumps(recorded, default=str))

    hass.bus.async_listen(EVENT_STATE_CHANGED, changed)

    async def write(self, path, data):
        if "trv_crack_point" in self.key:
            if "data_func" in data:
                data["data"] = data.pop("data_func")()
            kind = "room" if ".room_" in self.key else "trv"
            saves[kind] += 1
            save_bytes[kind] += len(json.dumps(data, cls=JSONEncoder))

    profile = cProfile.Profile()

    with patch.object(Store, "_async_write_data", write):
        for m in range(HOURS * 60):
            wave = math.sin(m / 40)
            if m % 3 == 0:
                set_room(hass, round(20.7 + 0.4 * wave, 1))
            if m % 5 == 0:
                set_outdoor(hass, round(5 + wave, 1))
            for i, trv in enumerate((A, B)):
                if (m + i) % 2 == 0:
                    set_onboard(hass, round(28 + 3 * wave, 1), trv=trv)
            profile.enable()
            await tick(hass, freezer, 1)
            profile.disable()
    h = HOURS
    print(f"\nper hour, one room with 2 TRVs: files written {sum(saves.values()) / h:.0f} ({sum(save_bytes.values()) / h / 1024:.0f} kB) {dict(saves)}")
    print(f"state rows {sum(rows.values()) / h:.0f}, attribute bytes {sum(attr_bytes.values()) / h / 1024:.0f} kB")
    for e, n in rows.most_common(12):
        print(f"   {n / h:5.0f} rows {attr_bytes[e] / h / 1024:6.1f} kB  {e}")
    stats = pstats.Stats(profile)
    own = [(v[3], v[2], v[0], k) for k, v in stats.stats.items() if "trv_crack_point" in k[0]]
    print(f"minute tick incl. Home Assistant, with profiler: {max(o[0] for o in own if o[3][2] == '_on_tick') / h / 60 * 1000:.1f} ms/min")
    for cum, tot, n, k in sorted(own, reverse=True)[:14]:
        print(f"   cum {cum * 1000 / h / 60:6.2f} ms/min self {tot * 1000 / h / 60:6.2f} calls/min {n / h / 60:6.1f} {k[2]}")

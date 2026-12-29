# Design

## Context

Demand 0–100 % maps to the openings from the crack point to the top of the band. The onboard sensor sits by the radiator, so it shows whether a wider opening gives more heat.

## Goals / Non-Goals

**Goals:** a wide valve reaches full flow without settings; a narrow valve behaves as before; expected outdoor changes count 3 hours ahead.

**Non-Goals:** narrowing a range automatically; window directions per room; forecast horizons learned per room.

## Decisions

1. **Widen by trial at full demand, not in a separate calibration.** A sweep would take hours and overheat the room. A trial runs only when the demand is 100 %, the TRV is at the top of its range, unlimited, and its onboard temperature has levelled off. A room that never lacks heat never needs a wider range.
2. **Trial size is a third of the range (at least 1 %).** 2 → 3 → 4 → 5 → 6 → 8 → 10 → 13. The gain per percent shrinks as the range grows, so larger steps keep it measurable.
3. **A failed trial waits 7 days.** One extra move a week on a narrow valve. A trial that is cut short changes nothing unless the gain was already reached.
4. **The trial is not stored.** A restart goes back to the last confirmed range.
5. **Hysteresis is 10 % of demand plus half of what a step is narrower than a third; a move may cover a third of the range.** A wide valve then rests over the same demand span as a narrow one. With a fixed 10 % it moved more often in simulation. Exactly 100 % and 0 % demand always pass, or the ends would be unreachable with narrow steps.
6. **The forecast gives only the change.** Outdoor used = sensor now + mean over the next 3 h of (forecast then − forecast now). A forecast that is off for the address does no harm.
7. **Learned preheat cycles keep the measured outdoor temperature**, because it is what the room actually had.

## Risks / Trade-offs

- [A varying supply temperature looks like a gain] → the temperature must be level before a trial; a too wide range only makes regulation coarser.
- [A wide valve takes days to find in mild weather] → the range can be set by hand.
- [Heating cycles learned at a narrower range are too slow] → they count only until a cycle has been learned at the new range.
- [The forecast effect is small with the default outdoor gain, 1 % per K] → simulation shows no clear gain at 2 h, none at 3 h and a loss at 6 h (`sim/README.md`); 3 h is the choice of the owner; the horizon is an expert setting.

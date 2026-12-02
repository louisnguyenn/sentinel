# Phase 6 — Manufacturing Metrics & Logging

## Why logging is separate from control
Control and recording are different jobs. The controller has to react in
milliseconds and can never block; a log only has to be accurate afterward.
Think of the pilot (controller) versus the black box (logger): the black box
must never slow down the controls.

- The scan cycle should stay fast and deterministic: no file I/O, nothing
  that can block for an unpredictable time.
- So logging lives in its own Python process, `logger.py`, which is just
  another Modbus client. It polls the same register map on its own schedule.
- This mirrors real plants, where a separate data collector (a "historian")
  polls the PLC instead of the PLC writing its own history.

## Closing an old stub: `cycle_count`
`housekeeping()` had been an empty stub since Phase 2, so `cycle_count` was
exposed over Modbus and shown in the HMI but never actually incremented.

A cycle is complete on the transition DIVERT_ACCEPT/DIVERT_REJECT -> IDLE:
- remember the previous state in `m_previous_state`
- increment only when previous was a divert state AND current is IDLE
- update `m_previous_state = m_state` every tick, outside the `if`
  (same discipline as `m_photoeye_previous` in `inputScan()`)

## Log design

### Events, not ticks
One row per meaningful event instead of one row per scan cycle.
Per-tick logging is about 360,000 rows/hour, almost all "still IDLE, nothing
happened". Events are small, readable, and map directly onto the metrics.

### Schema
`timestamp, event_type, cycle_state, defective, fault_code, mode`

| event_type | cycle_state | defective | fault_code | mode |
|---|---|---|---|---|
| `cycle_complete` | filled (always 0 = IDLE) | filled | blank | filled |
| `fault` | blank | blank | filled | filled |
| `fault_cleared` | blank | blank | filled | filled |
| `session_start` / `session_end` | blank | blank | blank | blank |

### Design decisions
- **`fault_cleared` is its own event.** A lone `fault` row doesn't say how
  long the fault lasted, so "fault % of time" and uptime need the clear.
- **`cycle_state` is only filled for `cycle_complete`.** On a fault row it
  would always be 5 (FAULT) by definition, which adds nothing.
- **`fault_code` needed a new register.** `m_state` and `m_active_fault` are
  separate variables; MACHINE_STATE only says "FAULT", not which fault. Added
  `REG_ACTIVE_FAULT_CODE = 17` and `REG_COUNT = 18`, written in
  `writeOutputRegisters()`.
- **`session_start` / `session_end` markers** (end written on Ctrl+C) give the
  analysis a real observation window, so a still-open fault has an end time.

## Python-side shared register map
Every Python client had its own copy of register indices and a hardcoded
`read_holding_registers(0, 17)`. Replaced with one `shared_registers.py` at the
project root, imported with:
```python
sys.path.insert(0, str(Path(__file__).parent.parent))
from shared_registers import *
```
- Reads use `count=REG_COUNT`, never a literal number.
- No local redefinitions after the import (a later assignment silently wins).
- `shared_registers.py` and `modbus_registers.hpp` still have to be kept in
  sync by hand; there's no shared build step linking them.

## logger.py: polling + edge detection
Polling means repeatedly asking "what does this register say right now?".
A single glance can't tell "just changed" from "has been like this for ages",
so every event is detected the same way:
1. keep a variable with the previous poll's value
2. compare current against previous
3. act only on the specific transition that matters
4. always update the remembered value, every poll

- `CYCLE_COUNT` is an ever-increasing counter, so any change = a cycle completed.
- `MACHINE_STATE` is detected by direction: `!= 5 -> 5` is a fault,
  `5 -> != 5` is a clear.
- `previous_*` start as `None` and the first poll is skipped, so the logger
  never invents an event for something that happened before it connected.
- `newline=""` on every CSV `open()` so the csv module controls line endings.

## Metrics (computed in `scripts/analyze_metrics.py` with pandas)

| Metric | Definition |
|---|---|
| Reject % | mean of `defective` over `cycle_complete` rows |
| Fault % of cycles | fault events / completed cycles |
| Fault % of time | total fault duration / observed span |
| Uptime | 1 - fault % of time |
| Throughput | completed cycles / span in hours |
| Cycle time | `.diff()` of consecutive `cycle_complete` timestamps |
| MTBF | `.diff()` of consecutive `fault` timestamps |

Pairing faults with clears: because the FSM can only have one fault active at a
time, faults and clears can be paired by position (1st fault with 1st clear).
Any clear before the first fault is ignored. A trailing fault with no clear is
treated as still active.

### Conventions worth stating
- **MTBF** here is the gap between fault *starts*, so it includes repair time.
  Many plants use uptime / fault count instead; pick one and say which.
- **Cycle time** includes downtime between completions. It is "time between
  completed parts", not pure machine speed.
- **Throughput** is diluted by idle time (e.g. waiting for the first part), so
  it reads lower than 3600 / cycle time.
- **Undefined is not zero.** Mean fault duration with no completed faults, or
  MTBF with fewer than two faults, prints `n/a`, not `0`.

## Verifying the metrics
Checked against a small fixture (`logs/test_cycles.csv`) with answers worked
out by hand before running the script:

| Metric | Expected |
|---|---|
| Reject % | 40.0% |
| Fault % of cycles | 40.0% |
| Fault % of time | 21.4% |
| Throughput | about 257.1 cycles/hr |
| Mean cycle time | 17.5 s |
| MTBF | 30.0 s |
| Mean fault duration | 7.5 s |
| Total fault time | 15.0 s |

Real run (24 completed cycles): reject 50.0%, 1 fault (VISION_TIMEOUT, 6.96 s),
fault % of cycles 4.2%, fault % of time 3.1%, mean cycle time 5.7 s,
throughput about 389.7 cycles/hr, MTBF n/a.

## Charts
`analyze_metrics.py` saves `logs/metrics.png`: rolling reject rate on top, time
between completed cycles below, with fault periods shaded red on both.

## Known limitations
- **Two cycles between polls.** `CYCLE_COUNT` could in theory increase twice
  between two logger polls (0.2 s), losing one record. Not realistic at the
  current 3 s spawn interval, since one cycle takes seconds. Real lines pace
  the infeed to the slowest station, which is what prevents this. Revisit if
  the spawn interval is ever tightened.
- **Reject % reflects the simulation, not real quality.** `capture_current_part_image()`
  picks `ok` or `defective` at random (50/50) with no link to the simulated
  part in C++, so about 50% rejects is expected.
- **One session per log file.** The logger appends across runs; gaps between
  sessions would distort time-based metrics.
- **Division by zero** if a log has no completed cycles or a zero-length span.
- **Startup race.** The first part can reach the inspection zone before vision
  connects, causing a VISION_TIMEOUT fault at startup.
  
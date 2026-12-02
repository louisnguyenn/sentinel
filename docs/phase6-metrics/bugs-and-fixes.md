# Phase 6 — Bugs and Fixes

## `housekeeping()`: operator precedence and `==` vs `=`
**Symptom:** the first draft of the cycle-complete check was wrong in two ways.

- `a || b && c` parses as `a || (b && c)`, so the DIVERT_ACCEPT branch had no
  check on the current state and would fire on every tick after an accept.
  Fix: parenthesize `(prev == ACCEPT || prev == REJECT) && state == IDLE`.
- `m_previous_state == IDLE;` is a comparison whose result is thrown away, so
  the state was never updated. Fix: assign, and do it every tick
  (`m_previous_state = m_state;`), outside the `if`.

**Lesson:** the same two C++ traps came up in Phase 2 (`=` vs `==`) and Phase 3
(`&&` vs `||`). When mixing `&&` and `||`, always add explicit parentheses.

## `fault_code` had no register
**Symptom:** the logger schema wanted to record which fault occurred, but no
register carried it. `MACHINE_STATE` only says "FAULT".
**Cause:** `m_state` (CycleState) and `m_active_fault` (FaultCode) are separate
variables, and only the first was exposed.
**Fix:** added `REG_ACTIVE_FAULT_CODE = 17`, bumped `REG_COUNT` to 18, and wrote
it in `writeOutputRegisters()`.
**Lesson:** a client can only read what was written into a register. Check the
register map against the schema before writing the consumer.

## Python import errors: `shared_registers`
**Symptoms:** `ModuleNotFoundError: No module named 'shared_registers'`, then
`No module named 'vision'` after writing `from vision.shared_registers import *`.
**Cause:** Python only searches the script's own folder plus a few system
paths, not the whole project. `vision/` and `hmi/` are siblings, so neither can
import from the other by default. The dotted `vision.` form needs a package.
**Fix:** keep `shared_registers.py` at the project root and add
`sys.path.insert(0, str(Path(__file__).parent.parent))` before importing.
**Also fixed:** `inspector.py` redefined four `REG_*` constants right after the
import. A later assignment silently wins, which defeats a single source of truth.

## `IndexError` and Modbus exception code 2
**Symptom:** `registers[REG_TRIGGER_CAPTURE]` raised `IndexError`. Printing the
raw result showed `ExceptionResponse(... exception_code=2)` and an empty list.
**Cause:** exception code 2 is "Illegal Data Address": the client asked for
more registers than the server had allocated. The running server was still the
old build with the smaller `REG_COUNT`.
**Fix:** killed every old `sentinel_sim`, did a clean rebuild, restarted, and
added a startup print of `REG_COUNT` to confirm what the binary was using.
**Lessons:**
- A running process keeps its old compiled code; rebuilding does not update it.
- Modbus exception responses are real diagnostics, not noise.
- When a fix "should" work but doesn't, prove what the binary actually contains
  instead of assuming.

## Analysis script: typo and wrong denominator
- `df["events_type"]` vs the real column `event_type` raised `KeyError`.
- Reject % was first computed as `np.sum(rejects) / duration_sum`: it summed a
  whole DataFrame and divided by total fault time (an unrelated metric).
  Fix: filter to `cycle_complete` rows, take the `defective` column, `.mean()`.

## `fault cleared` vs `fault_cleared`
**Symptom:** the script reported `0 fault_cleared events` and "fault still
active", even though the log showed the fault had cleared.
**Cause:** the logger wrote `"fault cleared"` (with a space) but the analysis
filtered for `"fault_cleared"`. One character, no error, plausible-looking output.
**Fix:** use `fault_cleared` in the logger; `sed` the existing log.
**Lesson:** silent wrong answers are worse than crashes. A small fixture with
hand-computed expected values is what exposes this kind of bug.

## Stray `fault_cleared` at the start of the log
**Symptom:** the first row of a log was a clear with no fault before it. Paired
by position, it would match the real fault with an earlier clear and produce a
negative duration.
**Probable cause (not confirmed):** the logger connected while the controller
was already in FAULT, so it skipped the fault start but saw the clear.
**Fix:** the analysis ignores any clear that precedes the first fault.

## Empty data produced `nan`
**Symptom:** `RuntimeWarning: Mean of empty slice` and output like `nans`.
**Cause:** mean fault duration with no completed faults, and MTBF with fewer
than two faults, are undefined. `np.mean([])` returns `nan`.
**Fix:** a small formatter that prints `n/a` when there is nothing to average.
Undefined is not the same as zero.

## Throughput looked low
**Symptom:** 389.7 cycles/hr instead of about 3600 / cycle time.
**Cause:** the observation span includes about 90 seconds of startup before the
first completed cycle. Not a bug in the formula; a limitation of measuring from
the first log row. Documented, and `session_start` / `session_end` markers give
a cleaner window for future logs.

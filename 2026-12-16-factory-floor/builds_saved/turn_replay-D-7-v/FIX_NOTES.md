# FIX_NOTES: turn_replay.py

| # | Finding | Result | Why |
|---|---------|--------|-----|
| 1 | OverflowError on an int too large for a float (`t` or config value) | **fixed** | Contradicts "Logs are messy: never crash; record bad lines". `_num` now returns False when `math.isfinite` raises OverflowError, so the line is recorded as `bad_t` (for `t`) or `bad_config` (for a config value). |
| 2 | Second, long overlap in the same user turn never counted as an interrupt | **fixed** | Contradicts "If the user talks over the agent for long enough ... count an interrupt" (0.7 s overlap over playing audio gave no interrupt). An inactive overlap episode for the still-open turn is now reactivated when the user speaks over playing audio again; each overlap is timed on its own (`seg_start`). Still at most one interrupt per episode, as before. `"at"` for a duration-triggered interrupt is the start of the qualifying overlap (identical to before for the first overlap); text-triggered interrupts keep the episode start. Whether short overlaps should add up is not settled by the spec, so they are not summed. |
| 3 | Trailing partial after a finished final makes the reply wait `max_wait` | **fixed** | Contradicts "reply after a short silence if their last final transcript looks finished ... and if we only have a partial transcript, wait up to `max_wait`". With a final present we do not only have a partial, so `deadline_for` now uses the last final whenever the turn has one; `max_wait` only when there are no finals. |
| - | "Open questions (spec silent)" | **left as is** | Not contradictions; behaviour unchanged. |

## Checks run
- `python3 -m pytest -q tests`: 8 passed (5 original + 3 new regression tests for the findings above).
- Reproduced each finding before the fix; re-ran the review's inputs after (no crash with `bad_t`/`bad_config`; 1 interrupt; `reply_at` 2.5).
- Ad-hoc fuzz (20,000 random logs incl. huge ints, negative t, mixed events) through `replay` + `report`: no exceptions.

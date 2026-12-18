# FIX_NOTES: turn_replay review findings

| # | Finding | Verdict |
| --- | --- | --- |
| 1 | OverflowError on huge int `t` / config values | **fixed** |
| 2 | `report` raises on huge int times | **fixed** |
| 3 | Float rounding misses `<=` boundaries | **fixed** |
| 4 | G2 for a back-dated R3 reply | rejected (spec reading kept) |
| 5 | `after_end` vs `bad_config` for config after end | rejected |
| 6 | Newline inside turn text | rejected |
| 7 | Int times leak into result fields | rejected (compliant) |
| 8 | `str.strip()` strips non-JSON whitespace | rejected |

## Fixes (1, 2, 3: one root cause)

The module now does all time arithmetic and comparisons exactly, using `fractions.Fraction`.
Each accepted `t`, each config value and each function argument is converted by `exact()`:
ints exactly, floats from their shortest `repr` (so `0.1 + 0.2 == 0.3`, as the log's decimals
read). Huge ints no longer overflow, because Fractions have no size limit.

- 1: P3/C1 accept any finite number, so huge values are valid and must not raise (spec:
  "replay never raises"). They are kept, not reclassified as `bad_t`/`bad_config`.
- 2: `report` formats via `_f3`, which falls back to `Decimal` for ints too large for a float.
- 3: R2/R4/B1/T1 define due times mathematically (`vad_off + silence`), so the exact-decimal
  sum is the faithful reading. The reviewer's example now fires a reply at 0.3.
- Outputs: fields that are an event's own `t` (`first_audio`, `user_end`, R4/B2 times, `end`)
  return the original JSON value. Computed values (due-time `reply_at`/interrupt `at`,
  `latency`, `tool_time`) are floats. A computed value too large for a float becomes `inf`
  instead of raising. Latencies therefore come out as clean decimals, e.g. 2.0 - 1.1 gives 0.9
  rather than 0.8999999999999999.
- P5's order check also uses the exact values.

## Rejections

- 4: G2 says "while this is still the latest turn". A turn that does not yet exist when the
  playback event is processed was not the latest turn then. R4 explicitly anticipates R3
  replies with `reply_at < t` and adds no retroactive linking. The code's event-order reading
  is kept.
- 5: P7 and C1 say explicitly that the config check comes after P5, which comes after P6, so
  `after_end` is right.
- 6: U2/O4 define the text and the truncation exactly, with no newline rule. Following the
  letter of the spec.
- 7: The spec fixes a type only for `tool_time` (float), and that is still the case.
- 8: "Stripped of surrounding whitespace" is naturally Python's `str.strip()`.

## Checks run

- `pytest`: the 6 original tests and 4 new ones (huge numbers, exact decimal boundaries for
  reply and interrupt, exact latency/tool_time, and the spec's report example byte for byte)
  all pass. The original tests needed no changes.
- A random fuzz of 20,000 mixed logs (huge, NaN-like, bool and bad values; same-time events)
  through `replay` and `report`: no exceptions.

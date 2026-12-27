# Fix notes: call_flow.py vs REVIEW.md

Checked against SPEC.md. Tests: `python3 -m pytest -q` (15 pass: the 7 original tests, unchanged,
plus 8 regression tests `test_f*`). A 20,000-log random fuzz of `run_call` and `summary` ran with
no exceptions.

| # | Finding | Decision | Why / what changed |
|---|---|---|---|
| 1 | Huge int `t`/`conf` crashes | **Fixed** | `_num` now converts to float inside a `try`. An oversized value gives `bad_t` / `bad_field`. |
| 2 | "oh"/"o" read as 0 everywhere | **Fixed** | New `_digit_runs`: "oh"/"o" count as 0 only next to another digit token ("one oh two three"). "oh my pin is 1234" now verifies, and "oh I am not sure" in the menu is a no-match. |
| 3 | Any number in a verify sentence counts as a wrong PIN | **Fixed** | A spoken PIN attempt now needs a run of consecutive digits at least as long as the PIN. The last such run counts, which allows a self-correction. Fewer digits is a no-match re-prompt, not a wrong PIN. Homophones ("for") stay unmapped. |
| 4 | `end` at a timer deadline gives `incomplete` | **Fixed** | Timers due at or before an `end` event fire first. Other events still win a tie at a deadline. Docstring updated. |
| 5 | Silence after `hours` ends the call | **Fixed** (follows the brief) | The brief's silence rule has no exception, so silence in anything_else now re-prompts (`retry_menu`) and hands off to `front_desk` after `max_retries`. Saying "no"/"that's all" still gives `completed`. |
| 6 | No front_desk retry when front_desk fails | Rejected | The fallback means "reach front_desk". If front_desk itself failed, it has already been tried, and calling the same queue again is not a fallback. |
| 7 | `retries` can exceed `max_retries` | Rejected | `retries` counts every re-prompt said. The hand-off budget counts only silence and no-match, per step. They have to be separate: with `max_retries=2`, a shared budget would make "three wrong PINs" impossible to reach. |
| 8 | Low-confidence or filler speech ignored as input | Rejected | Speech that doesn't count can't interrupt, and treating it as a no-match during a prompt would amount to an interrupt. Ignoring it everywhere is the simplest consistent rule. "ok" is filler by the brief's own words. |
| 9 | Filler during detect makes a machine look human | **Fixed** | Detection now uses the same `counts_as_speech` test as the rest of the call. |
| 10 | Input that ends detect is discarded | **Fixed for keys**; speech rejected | A key pressed during detect can only be PIN entry, so its digit is kept. Speech before the greeting is treated as a hello, because the PIN has not been asked for yet. |
| 11 | Keyed and spoken PIN don't combine; a partial keyed PIN times out as silence | Rejected | The brief says "spoken or keyed", not mixed. An incomplete keyed entry is not a complete PIN, so the timeout re-prompts. |
| 12 | Machine hangup during voicemail is `abandoned` | Rejected | A `hangup` is "the caller hung up". The voicemail did not finish, and no other outcome fits better. |
| 13 | Error-code precedence | Rejected (documented) | Order: parse → `t` → type → fields → after_end → out_of_order → connect checks → stray_transfer. A line has to parse before anything else about it is known. |
| 14 | Field validation choices | Rejected | Strict validation (`A`-`D`, case) is acceptable for a test replayer. |
| 15 | Events after hangup are ignored silently | Rejected | There is no error code for this, and the brief's code list is closed. |
| 16 | Log without `end` | Rejected | `incomplete` at the last event time is reasonable. |
| 17 | `summary` layout and robustness | **Partly fixed** | `summary` no longer crashes on malformed results: it skips non-dict actions and falls back on bad times and errors. The column widening at t ≥ 100 s and the `errors: none` line are kept; the example layout is still matched byte for byte. |
| 18 | Parameters not validated | Rejected | "Never crash" in the brief is about logs, and bad arguments are caller errors. |
| 19 | Menu keyword matching | Rejected | The vocabulary is a reasonable choice, and the brief gives no list. |
| 20 | Steps re-added on re-entry | Rejected | `steps` is a visit sequence, and the example's order agrees with that. |

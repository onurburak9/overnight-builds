# Fix notes: call_flow.py vs REVIEW.md

Each finding was checked against SPEC.md. **Fixed** = changed in `call_flow.py`, with a regression
test in `test_call_flow.py` (`test_rN_*`). **Rejected** = behaviour kept, with the reason.

| # | Finding | Decision | Why / what changed |
|---|---|---|---|
| 1 | Filler before AMD marks a machine as human | **Fixed** | The code already ignored low-confidence speech in detect. Filler is now treated the same way: only confident, non-filler speech counts as "the person speaks first". One rule for "meaningful speech" applies everywhere. |
| 2 | Rejected lines move the clock | **Fixed** (real bug) | Lines rejected as `before_connect`, `dup_connect` or `stray_transfer` no longer set the ordering baseline or fire timers. A pending transfer can depend on timers up to t (transfer_notice ending places it), so the stray check runs on a copy of the call. One earlier test (`test_errors`) relied on the bug: a rejected dup_connect at 0.5 made a valid beep at 0.2 `out_of_order`. That test is corrected and still covers `out_of_order` against an accepted line. |
| 3 | Spoken / keyed PIN edge cases | **Fixed** | Brief: PIN "spoken or keyed". Spoken digits and keys now go into one buffer, so "1", "2" keyed plus "three four" spoken works. A full-length buffer is tried at once. A shorter one waits for more input and is tried on silence, the same as keys already were. "oh"/"o" reads as 0 after a digit. Low-confidence noise while digits are buffered no longer wipes them. Non-digit speech ("twelve") is still a no-match. |
| 4 | Silence after the hours prompt ends the call | **Fixed** | The brief's rule is general: "On silence (`no_input` after a prompt) ... re-prompt; after `max_retries` re-prompts, hand off". Silence after `hours` now goes back to the menu step with `retry_menu`, like an unmatched reply there already did. "no"/"thanks" still ends the call as `completed`. |
| 5 | Low-confidence in anything_else plays retry_menu without entering menu | **Fixed** | A single `retry()` helper is used for silence, low-confidence and no-match. It enters `menu` from `anything_else` before re-prompting, so every path behaves the same. |
| 6 | Wrong-PIN re-prompts not in `retries` | **Fixed** | `retries` now counts every re-prompt played (`retry_verify` / `retry_menu`). Wrong PINs still do not count toward `max_retries`: they have their own limit of three, so the hand-off rule is unchanged. |
| 7 | Failed `front_desk` transfer gets no second try | Rejected | The brief's fallback is "try `front_desk`" when another queue fails. If `front_desk` itself failed, the fallback is used up. The spec example (billing busy -> front_desk) fits this reading. |
| 8 | Hangup during voicemail is `abandoned` | Rejected | The brief is silent. The voicemail was cut short, not left, and `hangup` is defined as "the caller hung up". `abandoned` is the honest outcome. |
| 9 | Log ends during the final prompt: `incomplete` | Rejected | The log stops before the agent's hangup, so the call did not end within the log. `incomplete` means exactly that. A pending hangup is not invented past the end of the log. |
| 10 | Late transfer status credited to the fallback | Rejected | Unavoidable: transfer events carry no leg id. Kept and noted here. |
| 11 | Transfer events after the call is over | Rejected | Consistent under one rule: `stray_transfer` = no transfer is pending. After a caller hangup mid-transfer, a leg was pending, so its late status is not stray. It is ignored because the call is over. After `transfer_failed`, nothing is pending, so a status is stray. |
| 12 | Intent takes the first keyword, ignores negation | Rejected | The brief asks for keyword menus, not language understanding. Negation handling would guess wrong on cases like "no, billing". |
| 13 | Filler list misses backchannels | **Fixed (partly)** | Added huh, mhmm, mmhmm, mmm, hmmm, uhhuh, uhuh, ahh, oh, so "uh huh" no longer barges in. "yeah"/"sure"/"right" are kept as meaningful, because they answer "anything else?". |
| 14 | `ended_at` for `incomplete` from a rejected line | **Fixed** | Same fix as 2. |
| 15 | Validation edge cases | **Fixed (partly)** | A leading byte-order mark is stripped. A whole-number DTMF digit 0-9 (`"digit": 1`) is accepted as "1", while 12, booleans and other values stay `bad_field`. A plain string passed as `lines` is split into lines. Check order (json -> t -> type -> fields) is kept; the brief sets no order. |
| 16 | Summary misaligned at t >= 100 | **Fixed** | The time column widens to the longest time. For t < 100 the output is unchanged, so the spec example still matches character for character. |
| 17 | Bad parameter values crash | Rejected | "Never crash" in the brief is about messy logs, not caller-supplied arguments. |
| 18 | Informational decisions | No change | Recorded as the module's documented choices. The module docstring now also lists the new rules from 1-6. |

## Checks run
- `python3 -m pytest -q`: 17 passed (8 original, 1 of them corrected; 9 new regression tests).
- The spec's worked example still reproduces exactly: summary text and steps.
- 20,000-case random fuzz of messy logs (bad JSON, BOMs, wrong field types, out-of-order times,
  odd parameters): no crash, outcome always in the brief's list, action times never go backwards.
  The fuzz script was temporary and was removed.

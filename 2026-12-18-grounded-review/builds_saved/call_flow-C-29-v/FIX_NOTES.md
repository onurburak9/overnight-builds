# Fix notes: call_flow.py vs REVIEW.md

Each finding was judged against SPEC.md. Regression tests for every fix are in
`tests/test_fixes.py`. The module docstring lists the decisions as they now stand.

| # | Finding | Verdict | Why / what changed |
|---|---|---|---|
| 1 | Transfer status at the moment the transfer starts is `stray_transfer` | **Fixed** | A status at that time can only answer that transfer. A transfer event now fires a due `do_transfer` timer at the same t first. |
| 2 | front_desk dialled again after front_desk failed | **Fixed** | "try front_desk once before giving up": if front_desk was the transfer that failed, it has had its one try. Now it gives up with `transfer_failed`. The existing test `test_silence_retries_then_handoff` expected the double dial, so I corrected it (44.0 is now `transfer_failed`, hangup at 46.0). |
| 3 | Silence after the hours prompt ends the call | **Fixed** | The spec's silence rule has no exception. Silence there now re-prompts with `retry_menu` (counted), then hands off after `max_retries`. "no"/"that's all" still ends with `completed`. |
| 4 | `#` after a keyed PIN counts as a no-match | **Fixed** | `#` right after a keyed PIN (right or wrong) is treated as its terminator and ignored. |
| 5 | Filler or low-confidence noise before AMD marks the call human | **Fixed** | Speech in detect now goes through the same filler/`min_conf` filter. Keys still mark human. |
| 6 | "Oh, ..." and other numbers break a spoken PIN | **Fixed** | "oh" counts as 0 only next to another digit. If a run of consecutive digits has the PIN's length, the last such run is used. Homophones ("for", "to") stay unmapped, because mapping them would break more sentences than it fixes. |
| 7 | A stray_transfer line moves timers but not `last_t` | **Fixed** | `last_t` is set once timers have fired, before the stray check. A later, earlier-timed line is now `out_of_order`, and action times stay monotonic (fuzz-checked). |
| 8 | `conf` > 1 drops the utterance | Rejected | `min_conf=0.6` fixes a 0-1 scale. Rescaling would be a guess, and an out-of-range value is a bad field. |
| 9 | `after_end` checked before `out_of_order` | **Fixed** | The spec lists the codes in an order that is clearly precedence for the first four. Checks now follow that listing, so `out_of_order` comes before `after_end`. |
| 10 | Hangup during the voicemail is `abandoned` | Rejected | The voicemail was not fully left, so `voicemail_left` would be false. The spec only offers `abandoned` for a caller hangup. |
| 11 | A beep before the AMD result is ignored | **Fixed** | A beep heard in detect is remembered. A later `machine` result starts the voicemail at once. |
| 12 | Yes/no ignore negation | **Fixed** | A word right after "not"/"don't"/"dont"/"never" is ignored. "not done" and "not sure" now re-prompt. |
| 13 | Menu speech is narrow | Partly fixed | Negation as in #12 ("not billing, cancel" -> cancel). With no menu word, one spoken option number picks it ("option two please"); "oh" is excluded. Two real intents still re-prompt, because guessing between them is worse. |
| 14 | `voicemail_skipped` never enters step `vm` | Rejected | No voicemail step was carried out. The spec doesn't say, and `["detect"]` matches what happened. |
| 15 | `transferred_to` is None on `transfer_failed` | Rejected | The field says where the call went. It went nowhere. |
| 16 | Input during transfer_notice / goodbye / voicemail dropped | Rejected | These prompts ask nothing. Cancelling a transfer in progress would invent behaviour. Kept as documented. |
| 17 | Speech that detects a human is discarded | Rejected | The spec says greet and then ask for the PIN. Kept as documented. |
| 18 | Step retries not reset when hours is picked again | **Fixed** | A successful menu choice now resets the step's retry count. |
| 19 | `*` on an empty PIN entry counts as a retry | **Fixed** | Nothing to clear, so it is ignored. |
| 20 | Keys then speech for a PIN not supported | **Fixed** | Buffered keys plus spoken digits that together make the PIN length are one attempt. |
| 21 | Empty `pin` verifies any speech | **Fixed** | An empty pin can never verify. |
| 22 | No timers fire without an `end` line | Rejected | Without `end`, how long the log ran is unknown. `incomplete` is honest. Documented. |
| 23 | Duplicate `answered` after the call is `stray_transfer` | Rejected | It answers no transfer that is waiting, which is the definition of the code. |
| 24 | summary details (width >= 100 s, no `errors:` block, returns str, no trailing newline) | Rejected | The spec's sample layout matches exactly, and the signature is `-> str`. A wider t column for long calls doesn't change the layout. |

## What I ran

- `python -m pytest -q tests`: 23 passed (8 original, one of them corrected, plus 15 new).
- A 20,000-log random fuzz: no exception, outcomes always valid, action times always monotonic,
  `summary` always formats.

## Where the spec was unclear and how I decided

- #2 and #9 are readings of ambiguous text. I picked the plain-language reading for #2 and the
  listed order for #9.
- #3 follows the spec text, though ending politely on silence would also be a fair product
  choice.

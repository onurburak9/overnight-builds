# Fix notes: REVIEW.md findings

Ran: `python3 -m pytest -q` (10 original + 7 new regression tests, 17 pass), every review input
by hand, the spec summary example (still exact), and a 20,000-log random fuzz (no crash).

| # | Finding | Verdict | What / why |
|---|---|---|---|
| 1 | Huge int `t`/`conf` crashes | **Fixed** | `_finite_number` converts to float in a try. It now gives `bad_t` / `bad_field`. "Never crash" is explicit in the brief. |
| 2 | Failed `front_desk` transfer not retried | **Fixed** | The brief says "if a transfer fails, try front_desk once" and sets no limit by queue. Every first transfer that fails now gets one `front_desk` attempt. The second failure ends with `transfer_failed`. |
| 3 | Wrong PINs don't count toward hand-off; `retries` > `max_retries` | Rejected | The brief applies the hand-off only to silence and no-match. Wrong PINs have their own rule (three end the call). `retries` counts every retry prompt said. Both are now in the docstring. |
| 4 | Silence after `hours` says goodbye | **Fixed** | The brief says "on silence ... re-prompt" for any prompt. Silence in `anything_else` now re-prompts with `retry_menu`. After `max_retries` it hands off to `front_desk`. "No" or a caller hang-up there still gives `completed`. |
| 5 | Filler or low-conf speech during detection counts as human | **Fixed** | The same filter as barge-in now applies. Filler, empty text or speech under `min_conf` doesn't count as speaking first. |
| 6 | Key press during detection ignored | **Fixed** | A key press marks the caller human and starts `greet_verify`. The key itself is not used as a PIN digit. |
| 7 | Low-conf speech after a prompt is a no-match | Rejected | Spec gap. "Didn't catch that, re-prompt" is a reasonable choice and it is documented. |
| 8 | Only listening prompts can be interrupted | Rejected | Nothing is listening during transfer_notice, goodbye, transfer_failed or voicemail, so a barge-in there means nothing. DTMF counts as an interrupt on purpose. |
| 9 | Hang-up before AMD or on a machine leg gives `abandoned` | Rejected | `no_answer` means the call never connected. A voicemail cut short is not `voicemail_left`. |
| 10 | Spoken PIN gaps | **Partly fixed** | "oh"/"o" now reads as 0 when other digits are present; a lone "oh" is still filler. Keys pressed then spoken digits now join into one attempt. Kept as is: a spoken partial PIN is one complete wrong attempt, and number words like "twelve thirty-four" are not parsed. |
| 11 | Menu intent: first keyword, no negation | **Partly fixed** | Keywords after not/dont/never are skipped. Billing, cancel or hours beats an agent word. "press one" and "option 2" work. Kept: "open" still means hours, and there is no agent skip during verify (the brief doesn't ask for one). |
| 12 | "okay" after `hours` ignored | Rejected | Filler is ignored everywhere, as the brief asks. With fix 4, silence then gets a `retry_menu`, so the caller is asked again. |
| 13 | Error precedence, BOM, `conf: null` | **Partly fixed** | A leading BOM is now stripped. `"conf": null` is read as conf absent. Kept: a `bad_*` code comes before after_end, out_of_order and before_connect, because a malformed line is not an event. Dropping events after the call has finished stays as is. |
| 14 | Timer ties at `end` | Rejected | Documented choice: deadlines up to and including `end.t` fire. |
| 15 | Steps with skip; amd "unknown"; late answered | Rejected | With `leave_voicemail` off, no `vm` step happens. A timeout recording "unknown" is now documented. Transfer events carry no queue, so a late answer can't be attributed differently. |
| 16 | `summary` layout | Rejected | Matches the example exactly. Times of 100 s or more widen the column, which keeps the example's `%6.3f`. The errors section is left out when there are none. There is no trailing newline. |

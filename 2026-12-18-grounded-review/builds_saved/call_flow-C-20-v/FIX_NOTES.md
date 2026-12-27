# Fix notes for call_flow.py

Each review finding was checked against SPEC.md. Tests: `python3 -m pytest -q` gives 20 passed.
That is the 10 original tests, unchanged, plus 10 new ones that cover the fixes. A separate fuzz run
of 20 000 random logs (odd types, huge numbers, broken JSON, shuffled lines) also ran with no crash.
The brief's worked example still matches byte for byte.

| # | Finding | Verdict | What changed / why |
|---|---|---|---|
| 1 | Crashes on huge ints and deep nesting | **Fixed** | `_num` catches `OverflowError`. `json.loads` also catches `RecursionError`. A `parse_int` hook turns ints over Python's digit limit into NaN, so they become `bad_t` / `bad_field` instead of `bad_json`. The brief says "never crash". |
| 2 | "close my account" goes to hours | **Fixed** | When an account word (account, subscription, membership, plan, contract) is present, open/close don't count as hours words, and close/end/stop/terminate count as cancel. "What time do you close" is still hours. "Open a new account" is now a no match. |
| 3 | Spoken PIN number words | **Fixed** | Teens and tens are parsed ("twelve thirty four" = 1234). A spoken answer whose digit count doesn't match the PIN length is a no match (re-prompt, counted in `retries`), not a wrong PIN. A real 4-digit wrong PIN is still a strike. Homophones ("for", "to") are not guessed, because they are too ambiguous. |
| 4 | Trailing `#` after a keyed PIN | **Fixed** | The PIN is still checked on its 4th digit. A `#` that is the very next input is then ignored: no interrupt, no retry. `12#` still submits early. |
| 5 | Rejected lines move the clock | **Fixed (partly)** | A `before_connect` line is not part of the call, so it no longer moves the `out_of_order` clock. `dup_connect` and `stray_transfer` lines still do. They come after a real connect, and a transfer line has already run the timers to its time. |
| 6 | After hours, silence ends as `transfer_failed` | **Fixed** | In `anything_else`, three things now end as `completed`: silence through every re-prompt (goodbye, then agent hangup), "thank you"/"thanks" with no yes word, and a caller hangup. Speech that can't be matched still goes to `front_desk` after `max_retries`, as the brief says. The re-prompt is still `retry_menu`, and the docstring now says so. |
| 7 | No second try when front_desk was the first target | **Rejected** | The brief describes a fallback: "try front_desk once before giving up". Calling the same queue that just failed again is not a fallback, and the brief's example only shows billing then front_desk. The rule is now written in the docstring. |
| 8 | Wrong PINs not in `retries` | **Rejected** | The brief has two separate rules: three wrong PINs end the call, and silence or no match re-prompts up to `max_retries`. `retries` counts the second kind. Documented. |
| 9 | Beep before the AMD result is dropped | **Fixed** | A beep during `detect` is remembered. A later "machine" result starts the voicemail at once instead of waiting for `beep_timeout`. |
| 10 | Low-confidence speech with nothing playing uses a retry | **Rejected** | The brief only says low confidence shouldn't *interrupt*. When nothing is playing, speech the agent couldn't understand is a no match, and re-prompting is the usual "sorry, I didn't catch that". |
| 11 | Any speech during detect counts as human | **Fixed (partly)** | Speech below `min_conf` during detection no longer counts as a human. "Uh" and other fillers still do: the brief says a person who speaks first is human, and a filler is still a person speaking. |
| 12 | Hang-up outcomes the brief doesn't cover | **Rejected** (one case changed by #6) | A hang-up during the voicemail stays `abandoned`. Calling it `voicemail_left` would claim a voicemail that wasn't finished. A hang-up during detect stays `abandoned` with `amd: None`. A hang-up during a closing prompt keeps that prompt's outcome. A hang-up after hours is now `completed` (see #6). |
| 13 | Field validation too strict | **Fixed** | These are now accepted: `digit` as an int 0-9, DTMF keys A-D (they are a no match in the flow) and `"conf": null` (treated as absent). The precedence of errors (`bad_t` before `bad_type`) is kept and noted here. |
| 14 | Events after the call ended | **Rejected** | The brief's `after_end` code is for lines after the log's `end` event. User, DTMF and AMD lines after a hangup are ignored with no error. `stray_transfer` and `dup_connect` keep their own meanings. |
| 15 | `end` reaches deadlines at its own time | **Rejected** | This is a documented choice and the brief doesn't cover it. Kept as it was. |
| 16 | No `end` event: `ended_at` is the last valid time | **Rejected** | A log with no end was cut short, so `incomplete` at the last valid time is reasonable. After #5, a `before_connect` line no longer sets that time. |
| 17 | Summary layout | **Fixed (widths)** / **kept (no errors)** | With times of 100 s or more, the `t` column and its header now widen together. The brief's layout is unchanged below 100 s. With no errors, a bare `errors:` line is kept: it is the brief's literal layout, and nothing in the brief shows another form. |

Spec gaps decided here (all are also in the module docstring): what `out_of_order` is measured
against, how a spoken PIN of the wrong length is treated, how keyed PIN entry ends, how the
`anything_else` step ends, and the scope of the `front_desk` fallback.

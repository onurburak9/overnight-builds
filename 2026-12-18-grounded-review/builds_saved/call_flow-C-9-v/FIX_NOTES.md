# Fix notes: call_flow.py review

Each finding was judged against SPEC.md. The regression tests are in `test_fixes.py`, one or more per finding.
Result: 20 tests pass (the 6 original tests and 14 new ones). A 20,000-log random fuzz ran with no
exceptions, and action times never went backwards.

| # | Finding | Verdict | What changed / why |
|---|---|---|---|
| 1 | Partial keyed PIN survives a re-prompt | **Fixed** | `listen()` now clears the PIN buffer, so every prompt (retry_verify included) starts a fresh attempt. |
| 2 | Fillers and low-confidence speech in detect mean "human" | **Fixed** | In detect, fillers and speech below `min_conf` are ignored. The spec treats them as not real input. Ignoring them costs little: the AMD result or the timeout still decides. |
| 3 | Spoken PIN forms | **Fixed** | Hyphens split the words ("one-two-three-four"). "oh"/"o" means 0 only after another digit, so a leading "oh," is still an interjection. A spoken fragment shorter than the PIN is buffered like keyed digits and waits `no_input` for the rest. More digits than the PIN in one utterance ("12345", an account number plus a PIN) is a no match, not a wrong PIN. |
| 4a | Wrong PINs don't count toward `max_retries` | **Rejected** | The spec gives wrong PINs their own rule ("three wrong PINs end the call"). `max_retries` covers "silence or no match". If wrong PINs counted, `max_retries=0` (or 1) would make the three-strike rule impossible to reach. |
| 4b | Going through "hours" resets the menu retry counter | **Fixed** | Retry counters are now per step for the whole call, not reset on each step change. A hours, no-match, hours loop now hits the handoff after `max_retries`. |
| 5 | Menu intent misroutes | **Fixed** | Billing/cancel/agent words now beat the weak hours words ("times", "open"). Added stems and words: `charg*`, `pay*`, `refund`, `paid`, `statement`, `terminat*`, "close … account", `manager`, `supervisor`, "customer service". A word within 3 words after a negation is skipped ("I don't want to cancel" is a no match). A bare key number ("two", "option 1", "press zero") picks that key. Free text still contains no key numbers, so "charged three times" is not read as key 3. |
| 6 | A failed front_desk transfer isn't retried | **Fixed** | The spec says "If a transfer fails, try `front_desk` once before giving up", with no exception for front_desk. Now the first failure of any transfer, including the handoff after max retries, gets one more front_desk try. The original test `test_verify_failed_and_retries` assumed the old reading, so I updated it: the log now ends at 90 s and the test expects a second front_desk transfer. |
| 7a | Machine hangs up during the voicemail: `abandoned` | **Fixed** | Now `voicemail_left` (the message was cut short), with `hung_up_by: caller`. A hangup while waiting for the beep stays `abandoned` (nothing was left), and `amd: machine` tells the two apart. |
| 7b | Hangup at "anything else?" after hours: `abandoned` | **Fixed** | Now `completed`: the caller got what they asked for. |
| 7c | Hangup in detect: `abandoned`, amd None | **Rejected** | The line dropped before any detection. `abandoned` fits, and None is the honest amd value. |
| 8 | A late transfer result is applied to the fallback | **Rejected** | Transfer events carry no target. After `transfer_timeout` the agent has given up on the first queue, so the only consistent rule is that a result belongs to the latest open attempt. This is now written in the docstring. |
| 9 | DTMF during detect is dropped | **Fixed** | A digit keyed during detection makes the call human, cuts the greeting, and counts as the first PIN digit. It is not logged as an interrupt, because the agent hadn't spoken yet. |
| 10 | Fillers ignored even as answers | **Partly fixed** | "ok thanks" / "thank you" at anything_else now means no, and the agent says goodbye (before: a retry_menu). A bare "ok" stays ignored, as the spec asks for fillers. The silence timer then says goodbye with the same outcome. |
| 11a | Huge int `t`/`conf` gives `bad_json` | **Fixed** | Overflow in the finiteness check now gives `bad_t` / `bad_field`. |
| 11b | Bad line after `end` gives `bad_json` | **Fixed** | Any non-blank, non-comment line after `end` is `after_end`. Its content no longer matters because it is ignored either way. |
| 11c | Integer `digit` is `bad_field` | **Fixed** (lenient) | The spec says logs are messy, so the integers 0-9 are accepted as digit strings. Other values (`true`, 12) are still `bad_field`. |
| 11d | Fixed order when a line breaks two rules | **Rejected** | The spec gives no order. The order is deterministic and now written down in the docstring. |
| 11e | Events after the agent hung up are dropped silently | **Rejected** | None of the spec's error codes fits: the line is valid and the call just ended. A transfer event with nothing pending is correctly `stray_transfer`. |
| 12a | `errors: none` when there are no errors | **Rejected** | The spec doesn't show this case. The line is unambiguous, so I kept it. |
| 12b | Times of 100 s or more break the columns | **Fixed** | The time column width is now the widest time, at least 6, and the header uses the same width. The spec's sample output is unchanged (still byte-exact in `test_example`). |
| 12c | No trailing newline | **Rejected** | The sample doesn't settle it, so the behaviour stays as it was. |
| 13a | An unverified caller is handed to front_desk | **Rejected** | This is the spec's literal rule. A human agent can verify the caller. |
| 13b | PIN length comes from `pin` | **Rejected** | The default is the spec's 4 digits. A custom `pin` is the caller's choice. |
| 13c | Parameters aren't checked | **Fixed** (partly) | Negative durations are clamped to 0, so time can't run backwards, and negative `max_retries` becomes 0. A NaN duration raises ValueError, and non-numeric values still raise. These are programming errors, not messy logs. |
| 13d | `except: pass` while applying an event | **Rejected** | It is a last-resort guard for "never crash". Fuzzing found no path that reaches it, and no error code fits an internal fault. |
| 13e | A late amd result is ignored | **Rejected** | The spec waits "up to `amd_timeout`". After that the call has moved on. This is now in the docstring. |

## Spec ambiguities and how I decided
- **"try front_desk once"**: I read it literally, so it applies to every failed transfer (finding 6).
- **Wrong PIN vs `max_retries`**: these are two separate limits (finding 4a).
- **Outcome of a machine hanging up mid-voicemail**: I used `voicemail_left`, because a message was started after the beep (finding 7a).

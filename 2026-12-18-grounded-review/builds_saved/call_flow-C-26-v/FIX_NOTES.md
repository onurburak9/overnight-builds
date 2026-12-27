# Fix notes: call_flow.py

Each review finding was checked against SPEC.md. Fixes are in `call_flow.py`. New tests are in
`test_fixes.py`. The original `test_call_flow.py` is unchanged and still passes.

| # | Finding | Verdict | What and why |
|---|---|---|---|
| 1 | Huge int in `t` / `conf` crashes | **fixed** | The brief says "never crash". `_finite()` catches `OverflowError`, so these now give `bad_t` / `bad_field`. |
| 2 | Number words anywhere pick a menu key | **fixed** | Keywords (billing, cancel, hours, agent) now come first. A keyword is skipped when a negator ("not", "don't", "never", ...) appears in the 3 tokens before it. A spoken number counts as a key only when it is the whole answer apart from carrier words ("two", "press 1 please", "option two"). |
| 3 | Wrong PINs bypass `max_retries` | **rejected** | The brief gives wrong PINs their own limit ("three wrong PINs end the call"). `max_retries` covers "silence or no match". The code applies the two counters consistently. If wrong PINs counted toward `max_retries=2`, a caller could never reach a third wrong PIN after a silence. |
| 4 | Closing prompt finished after the log ends | **fixed** | When the log stops while anything is still under way, including a voicemail, goodbye or transfer_failed prompt, the outcome is now `incomplete` at the log's end time. No action is invented after the log ends. A prompt that finishes inside the log still ends normally. |
| 5 | Filler or low-confidence speech during detect counts as human | **fixed** | During detect, the same rule as for barge-in applies: fillers and speech under `min_conf` are ignored. Real speech or a key press still means a human. |
| 6 | No retry after a front_desk failure | **rejected** | "Try front_desk once before giving up" names front_desk as the fallback. When front_desk itself was the queue that failed, it has already been tried once. |
| 7 | Silence after the hours answer leads to a transfer | **rejected** | The brief's rule is general: silence leads to a re-prompt and then a front_desk hand-off. `anything_else` is listed as a step and isn't exempted. This is a product choice to confirm with the owner. |
| 8 | Machine hangs up during the voicemail: `abandoned` | **rejected** | The voicemail wasn't fully left, and the other side hung up, which matches `abandoned` with `by: caller`. This isn't specified, so it's left as is. |
| 9 | Speech is dropped during transfer_notice, goodbye and transfer_failed | **rejected** | These prompts come after a decision and take no input. Talking over them is allowed and has no effect. Recording an interrupt would mean the prompt stopped, and it doesn't. |
| 10 | Partial spoken PIN, `#`, number words | **partly fixed** | Spoken digits now share the keyed buffer, so "one two" followed by "three four" verifies. `#` submits a short entry as a PIN attempt. A partial entry followed by silence counts as a wrong PIN, not as silence. **Rejected:** compound numbers ("twelve thirty four") and "oh" as zero. "oh" is too often an interjection, and the brief asks for digits. |
| 11 | An int `pin` loses leading zeros | **fixed** | The brief says the PIN has 4 digits, so an int PIN is zero-padded to 4 (`123` becomes `"0123"`). |
| 12 | Validation choices | **partly fixed** | An int DTMF digit from 0 to 9 is now accepted, and A to D are valid DTMF tones (in the menu they count as a no-match). **Kept:** negative `t` gives `bad_t`; a malformed line keeps its own code after `end` because the format error is the more specific one; events after the call is over, other than transfers, are ignored, since the brief has no code for them; an out-of-order line is skipped and doesn't move the clock. |
| 13 | Late transfer answer credited to the fallback | **rejected** | This follows the timer model: once `transfer_timeout` fires, the call has moved on to front_desk. |
| 14 | Summary details | **partly fixed** | The time column stays 6 wide, as in the brief, and widens when a time is 100 s or more. **Kept:** `errors: none`, no trailing newline, and interrupts shown only as a count, as in the brief's layout. |
| 15 | `retries` also counts wrong-PIN re-prompts | **rejected** | `retries` is the total number of re-prompts the caller heard (`retry_verify` / `retry_menu`). That definition is consistent, and the brief doesn't define the field. |

## Checks run
- `python3 -m pytest -q`: 12 passed (5 original and 7 new).
- The brief's sample summary matches exactly.
- A random fuzz of 20,000 messy logs, with mixed parameters, produced no crash and only valid outcomes.

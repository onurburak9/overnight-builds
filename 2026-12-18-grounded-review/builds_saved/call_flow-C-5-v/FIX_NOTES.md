# Fix notes: call_flow.py vs REVIEW.md

Each finding was checked against SPEC.md and reproduced before any change. The earlier 6 tests
were correct and still pass unchanged. 15 regression tests (`test_f*`) were added to
`test_call_flow.py`: 21 pass. A 20,000-log random fuzz (bad JSON, bad fields, huge ints, NaN,
zero-length timers, `max_retries=inf`) ran with no crash or hang.

| # | Finding | Decision | Why / what changed |
|---|---|---|---|
| 1 | Huge int `t`/`conf` crashes | **Fixed** | Breaks "never crash". `_valid_number` catches `OverflowError`. JSON ints longer than 300 digits are read as infinity (`parse_int`), so they give `bad_t` / `bad_field`. |
| 2 | Wrong PINs don't count toward `max_retries` | **Fixed** | The spec says to hand off "after `max_retries` re-prompts". A wrong PIN plays `retry_verify`, so it is a re-prompt and now goes through the same counter. The third wrong PIN still ends with `verify_failed` (at the default of 2 re-prompts it is reached first). Silences still don't count as wrong PINs: they aren't PINs. |
| 3 | Partial/split PIN input scored as a wrong PIN | **Fixed** | Spoken and keyed digits now share one buffer and are scored once it holds `len(pin)` digits. So "one two" + "three four" verifies, and so do keys 1, 2 + "three four". A partial entry that times out, or is followed by speech with no digits, is a no-match (re-prompt), not a wrong PIN. Pressing `#` is still an explicit attempt. |
| 4 | `max_retries` per step, not per call | **Rejected** | Ambiguous. Per step is the plainer reading of "after a prompt … after `max_retries` re-prompts". `retries` in the result stays a call total, so it can exceed `max_retries`. |
| 5 | Agent hang-up completed after `end` | **Fixed** | `end` is the end of the log, and `incomplete` exists for logs that stop early. The code no longer fills in a hang-up after `end`. `C, machine@1, beep@2, end@3` is now `incomplete`, ended 3.0. If `end` falls exactly at the agent's hang-up, the hang-up still counts. |
| 6 | Caller hang-up during voicemail = `voicemail_left` | **Rejected** | The message was started, and machines keep partial messages. `hung_up_by: caller` and `ended_at` show it was cut short. The same rule covers `goodbye` and `transfer_failed`, where the result was already decided. |
| 7 | Beep before the AMD result is dropped | **Fixed** | A beep during detection is remembered. If AMD then says machine, the voicemail starts at once. |
| 8 | Transfer result at the instant the transfer starts = `stray_transfer` | **Fixed** | Before a `transfer` event, a `notice_done` timer due at that same time fires first, so the result belongs to the transfer. |
| 9 | Intent: first keyword wins, no negation, "option one" fails | **Fixed** | Intent words within 3 tokens after a negator ("don't", "not", "never", "without") are skipped. An agent word next to another intent defers to it ("a person for billing" goes to billing). Two other intents at once ("cancel my billing") are a no-match, and the caller is asked again rather than sent to the wrong queue. "option/press/number/key/choice + N" counts as a key. |
| 10 | "oh" for zero | **Fixed** | "oh" or "o" right after a digit is read as 0 ("one two three oh" = 1230). "oh" alone is still a filler. |
| 11 | What counts as "speaks first" during detection | **Rejected** | A filler is still a person speaking. Low-confidence speech may be noise. A key during detection means a human, and the digit isn't a PIN yet because no PIN was asked. AMD `unknown` or a timeout takes the human path, which is the safe default the spec leaves open. |
| 12 | Fillers / low-confidence speech ignored after the prompt | **Partly fixed** | Low-confidence speech after the prompt has finished is now a no-match (re-prompt). During the prompt it is still ignored, so it never interrupts. Fillers stay ignored: hesitation isn't an answer, and the no-input timer still covers it. |
| 13 | `end` at a timer deadline fires the timer | **Fixed** | At `end`, timers due strictly before it fire. Of timers due exactly at `end`, only the agent's hang-up fires. No new prompt starts at the instant the log ends: `C, H, end@7.5` no longer says `retry_verify`. |
| 14a | Hang-up after the hours were given = `abandoned` | **Fixed** | The caller was served, so it is now `completed`. |
| 14b | Hang-up while waiting for the beep, while a transfer rings, or during detection = `abandoned` | **Rejected** | The far side hung up before the agent finished. `amd` and `steps` show where. `no_answer` stays reserved for no `connect`. |
| 15 | Error-code choices | **Partly fixed** | Huge int `t` gives `bad_t` (see #1). DTMF `A`–`D` are real keys: now valid, and treated as a no-match. Kept: non-object JSON is `bad_json`; `conf: null` is `bad_field`; one code per line in a fixed order; events in the wrong phase are ignored without a code (none of the spec's codes fits them). |
| 16 | PIN length ≠ 4 can't be keyed | **Fixed** | Auto-submit happens at `len(pin)` digits. |
| 17 | Bad parameters can hang | **Fixed** | Timer firings are capped at 100,000 per call. The call is then left `incomplete`. |
| 18 | `summary` misaligns at t ≥ 100, crashes on bad results | **Fixed** | The `t` column widens to the widest time, header included, and stays at 6 for the spec example. Non-dict actions are skipped, short error items print as `line ?`, and a non-numeric `interrupts` counts as 0. |

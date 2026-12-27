# Review of call_flow.py against SPEC.md

Fresh read of SPEC.md and call_flow.py only. Every case below was run against the module as it
stands (python3, no code changed). Defaults are used unless stated: pin 1234, prompt_len 2,
no_input 5, max_retries 2, min_conf 0.6. "H" means the prefix
`{"t":0,"type":"connect"}` then `{"t":1,"type":"amd","result":"human"}`.

Most severe first.

## 1. Crash on a huge integer `t` or `conf` (spec: "Logs are messy: never crash")

`_is_num` calls `math.isfinite(v)` on a Python int. For an int too big for a float this raises
`OverflowError`, which nothing catches, so `run_call` raises.

- `{"t": 1000…0 (a 1 followed by 400 zeros), "type": "end"}` gives `OverflowError: int too large to convert to float`.
- H + `{"t": 2, "type": "user", "text": "hi", "conf": 1 followed by 400 zeros}` raises the same error.

Expected: `bad_t` for the first and `bad_field` for the second. (An int over 4300 digits is safe,
because `json.loads` raises ValueError and that is caught.)

## 2. A lone "oh" (or "o") is read as key 0 and transfers the caller to an agent

`DIGIT_WORDS` maps "oh" and "o" to "0", `_menu_intent` takes any single digit word as a menu key,
and "oh" is not in `FILLERS`. A caller who just says "Oh." at the menu barges in and gets
transferred:

- H + `{"t":1.5,"type":"user","text":"1234"}` + `{"t":4,"type":"user","text":"Oh."}` gives `transfer_notice`
  at 4.0, then `transfer front_desk` at 6.0.

The same thing happens at `anything_else`. In verify, "oh" counts as a one-digit PIN attempt, so
it uses up one of the three wrong PINs. The spec wants "uh"/"ok"-type sounds not to act. Treating
a bare "oh" as zero only makes sense inside a run of digits.

## 3. `max_retries` doesn't count wrong-PIN re-prompts, so a caller can get more than `max_retries` re-prompts (spec: "after `max_retries` re-prompts, hand off to `front_desk`")

A wrong PIN adds to `retries` and says `retry_verify`, but it doesn't add to `step_retries`, which
is the counter the hand-off checks.

- H + `{"t":1.5,"type":"user","text":"1111"}` + `{"t":2,"type":"user","text":"2222"}` + `{"t":60,"type":"end"}`
  gives 4 `retry_verify` prompts before the hand-off (`retries: 4`, with max_retries=2).

Also, `step_retries` goes back to 0 every time the step changes, including the
anything_else -> menu change in `no_match`. So the cap applies per step, not per call. The spec
can be read either way, but the reported `retries` and the cap disagree.

## 4. A spoken PIN split over two utterances counts as two wrong PINs

Any utterance that holds any digit is checked as a whole PIN straight away. Keyed digits, by
contrast, pile up until 4 are entered.

- H + `{"t":3.5,"text":"one two"}` + `{"t":4,"text":"three four"}` (both `user`) gives two wrong
  PINs, then retries. `verified` stays false.
- H + `{"t":3.5,"type":"user","text":"I have 2 accounts"}` counts as a wrong PIN attempt ("2").

The spec says "4-digit PIN (spoken or keyed)", so a partial spoken PIN should probably be
re-prompted or added to, not scored as wrong. That matters because three wrong PINs end the call.

## 5. In `anything_else`, "thanks" beats "yes"

The `NO_WORDS` check runs before `YES_WORDS`, and "thanks" is in `NO_WORDS`.

- After hours: `{"t":5,"type":"user","text":"yes thanks"}` gives `goodbye` and `completed`, but the
  caller said yes.

The reverse is inconsistent too: "thank you" isn't recognised, so it gives `retry_menu` and a retry
is counted, while "thanks" ends the call.

## 6. Silence after `hours` ends the call; it doesn't re-prompt (spec: "On silence ... re-prompt")

`silence()` in `anything_else` says `goodbye`, with outcome `completed` and retries 0.

- H + PIN + `{"t":2,"type":"user","text":"hours"}` + `{"t":40,"type":"end"}` gives `hours`, then
  `goodbye`, then hangup.

That may well be the intended design (no answer to "anything else?" means no), but it differs
from the spec's general silence rule. Note that "no match" at the same step does re-prompt
(`retry_menu`).

## 7. A `front_desk` transfer that fails is never retried (spec: "If a transfer fails, try `front_desk` once before giving up")

When the first target is already `front_desk` (the caller asked for an agent, or a max-retries
hand-off), `tried_fallback` is set on the first attempt, so a failure goes straight to
`transfer_failed`.

- H + PIN + `{"t":2,"type":"user","text":"agent"}` + `{"t":5,"type":"transfer","status":"busy"}`
  gives `transfer front_desk`, then `say transfer_failed`, then hangup.

One reading is "try front_desk once more", which would mean a second front_desk transfer. The
code's reading is "front_desk is the last resort". Ambiguous, but worth a decision.

## 8. Low-confidence speech after a prompt uses up a retry

During a prompt, low-confidence speech is ignored, as the spec says. After the prompt ends, it
counts as no match: it re-prompts and adds 1 to `retries`.

- H + `{"t":3.5,"type":"user","text":"1234","conf":0.3}` gives `retry_verify` at 3.5.

The spec only says that such speech "shouldn't interrupt". Ignoring it (and letting the no-input
timer run) is an equally valid reading. As coded, a cough near the end of a prompt can push the
caller toward the front_desk hand-off.

## 9. The outcome is set when a closing prompt starts, but voicemail's is set only when it finishes

`close()` sets the outcome before `goodbye` / `transfer_failed` plays. `voicemail_left` is set
only at `vm_done`.

- Three wrong PINs (at 1.5, 2, 2.5), then `{"t":3,"type":"end"}`: outcome `verify_failed`,
  `hung_up_by` none, `ended_at` 3.0, though the goodbye had not finished and nobody hung up.
- connect, amd machine at 1, beep at 2, `{"t":5,"type":"end"}`: outcome `incomplete`.
- The same, with `{"t":13,"type":"hangup"}`, 1 s before the voicemail would end: `abandoned` by
  caller. No partial voicemail outcome exists.

The spec doesn't define these edges. The two paths should at least be consistent.

## 10. Speech before AMD is used only to detect a human; its content is dropped

- connect + `{"t":0.5,"type":"user","text":"one two three four"}` gives `amd: human`, then
  `greet_verify`, and the PIN is lost (`verified` stays false).

Probably fine (the greeting hasn't been said yet), but a filler like "uh" during detect also
counts as "the person speaks first" and marks the call human, though the spec says fillers
shouldn't act.

## 11. Menu words only match as single tokens or keywords

"option two" and "press 1" don't match, because a digit word counts only when it is the whole
utterance.

- H + PIN + `{"t":4,"type":"user","text":"option two"}` gives `retry_menu` twice, then the
  front_desk hand-off.

The first keyword wins too: "speak to someone about my bill" goes to the agent, not billing.
The spec gives no grammar for this, so it is low severity.

## 12. Smaller or ambiguous parsing and reporting choices

- `dtmf` with an int digit (`{"digit": 1}`) is `bad_field`. Strict, but defensible.
- `end` before any `connect` is not an error. The result is outcome `no_answer` with no errors.
  The spec lists `before_connect` without saying whether `end` is exempt.
- Events that arrive after the call is done (a `user` or `hangup` after the agent hung up) are
  dropped silently, with no error code. The spec gives no code for them.
- `voicemail_skipped` records the step `vm`, though no voicemail step happens.
- A hangup during detect gives `abandoned` with `amd: null`. `no_answer` is used only when there
  is no connect at all. That reading is reasonable.
- A missing `t` is reported as `bad_t` even when `type` is also bad. The precedence is undefined.
- A line starting with a UTF-8 BOM is `bad_json` (`str.strip` doesn't remove `\ufeff`).
- `summary` always prints an `errors:` line, even when there are none. The spec example only
  shows the case with errors.
- `summary` left-pads times to 6 characters, so the columns shift once t >= 100 (for example
  `100.000  say ...`). The spec doesn't say what to do there.

## Matches the spec (checked)

- The spec's sample log runs as follows: connect 0, amd human 1, keys 1-2-3-4 at 1.5/2/2.2/2.5
  with a bad JSON line in between, "billing" at 3.5, transfer failed at 6, answered at 9. The
  `summary` output is identical to the spec's example, character for character, including 2
  interrupts and `line 4: bad_json`.
- Each event type and field is checked, and every error code is emitted as described.
- Blank lines and `#` lines are skipped, and line numbers count them.
- Queue mapping: billing goes to billing, cancel to retention, agent to front_desk.
- Keys 1, 2, 3 and 0 work, and three wrong PINs give `verify_failed`.
- Voicemail lasts `vm_len`. With leave_voicemail off, the outcome is `voicemail_skipped`.
- The beep timeout and the AMD timeout (treated as unknown, then human) work.
- Barge-in is ignored for fillers and low-confidence speech.

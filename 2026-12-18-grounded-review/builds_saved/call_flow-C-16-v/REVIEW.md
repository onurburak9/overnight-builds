# Review of call_flow.py against SPEC.md

Reviewer: fresh read of SPEC.md and call_flow.py only. No code changed. Every input below was run
against the module as it stands (defaults unless stated). `C` = `{"t":0,"type":"connect"}`,
`H` = `{"t":0.5,"type":"amd","result":"human"}`.

Severity: **High** = breaks a stated requirement on a realistic log; **Medium** = likely
divergence from the brief's intent or a gap the brief leaves open that the code fills in a
questionable way; **Low** = cosmetic, edge, or a judgment call worth confirming.

---

## High

### 1. "Never crash" is broken by a huge integer `t` or `conf`
Clause: *"Logs are messy: never crash."*
`_num()` calls `math.isfinite(x)` on a Python `int`; for an int too large for a float this raises
`OverflowError`, and `check()` calls `_num()` outside its `try`.
- `{"t": 1000…(400 zeros), "type": "connect"}` -> `OverflowError: int too large to convert to float`.
- Same for `C`, `H`, then `{"t":1,"type":"user","text":"1234","conf": 1000…(400 zeros)}`.
Expected: `bad_t` / `bad_field`, no exception.

### 2. "oh" / "o" are read as the digit 0 everywhere, including in sentences
Clause: *"ask for their 4-digit PIN (spoken or keyed)"*, menu *"keys 1, 2, 3, 0"*.
`DIGIT_WORDS` maps "oh" and "o" to "0", and both verify and menu scan every token.
- Verify: `C, H, {"t":3,"type":"user","text":"oh my pin is 1234"}` -> spoken PIN "01234" ->
  counted as a **wrong PIN** (`retry_verify`), not verified.
- Menu: after a correct PIN, `{"t":6,"type":"user","text":"oh I am not sure"}` -> single digit "0"
  -> **agent -> front_desk transfer**. That should be a no-match and a `retry_menu`.

### 3. Any number in a verify-step sentence counts as a wrong PIN
Clause: *"three wrong PINs end the call"*; *"no match, re-prompt"*.
Verify concatenates every digit or digit word in the utterance and checks it as a PIN.
- `{"t":3,"type":"user","text":"I have 2 questions"}` -> PIN "2" -> wrong PIN #1.
- `"one two three for"` (common ASR homophone) -> "123" -> wrong PIN.
- Three such off-topic remarks end the call as `verify_failed`. A non-PIN utterance (fewer than
  4 digits, or digits buried in words) arguably should be a no-match re-prompt, which does not
  move the caller toward `verify_failed`.

### 4. `end` at exactly a timer deadline loses the timer: finished calls show `incomplete`
Clause: timing is not stated in the brief; the module's own docstring says an event at a
deadline wins the tie. Applied to `end`, that loses real outcomes.
- `C, {"t":0.5,"type":"amd","result":"machine"}, {"t":1,"type":"beep"}, {"t":13,"type":"end"}`
  -> voicemail runs 1.0-13.0, but `outcome: incomplete`, no `hangup` action. Expected
  `voicemail_left` at 13.0. The same happens for a goodbye or a no-input timer that ends exactly
  when the log ends.

---

## Medium

### 5. Silence after `hours` ends the call instead of re-prompting
Clause: *"On silence (`no_input` after a prompt) or no match, re-prompt; after `max_retries`
re-prompts, hand off to `front_desk`."*
- `C, H, user "1234" @3, dtmf "3" @6, end @30` -> `hours` @6, then on silence `goodbye` @13,
  `outcome: completed`. No re-prompt. This is a sensible product choice ("anything else?" +
  silence = done), but it contradicts the brief's general silence rule and should be confirmed.
  (No-match after `hours` *does* re-prompt with `retry_menu`, so silence and no-match differ.)

### 6. A failed transfer to `front_desk` never gets its "try front_desk once"
Clause: *"If a transfer fails, try `front_desk` once before giving up."*
The fallback is skipped when the first target is already `front_desk` (agent choice, or the
max-retries hand-off).
- `C, H, user "1234" @3, dtmf "0" @6, {"t":9,"type":"transfer","status":"busy"}` ->
  `transfer_failed` immediately, one transfer attempt. A literal reading allows one retry to
  `front_desk` in every case.

### 7. `retries` can exceed `max_retries`; wrong PINs count as retries
Clause: *"after `max_retries` re-prompts, hand off"*; result field `retries`.
`retries` counts every `retry_*` prompt, including those after a wrong PIN, while the hand-off
limit (`step_retries`) counts only silence/no-match. The two counters disagree.
- `"oh my pin is 1234"` case above: `retries: 3` with `max_retries=2` (1 wrong-PIN retry
  + 2 silence retries, then transfer).
- `C, H, user "1111" @3, "2222" @6, "3333" @9` -> `retries: 2`, `verify_failed`.
Also unstated: whether the retry budget is per step (code resets it on each `menu` entry, after
`hours`, and after "yes" in anything_else) or per call. Wrong PINs and silences can interleave
for up to 4 `retry_verify` prompts.

### 8. Low-confidence or filler speech is ignored as input, not only as an interrupt
Clause: *"'uh' / 'ok' or low-confidence speech shouldn't interrupt."*
The brief only forbids it *interrupting*. The code drops such speech completely, even after the
prompt has ended, so it is neither a no-match nor a reset of the silence timer.
- `C, H, {"t":3,"type":"user","text":"billing please","conf":0.3}, end @7` -> nothing happens;
  the agent waits for the no-input timer. Probably intended, but it is an extension of the brief.
- The filler list goes beyond "uh"/"ok": `um, er, ah, hm, mm, mhm, huh, okay…`. In
  anything_else, "mhm" or "okay" (often meaning yes) is silently dropped.

### 9. In `detect`, filler counts as "speaks first" and makes a machine look human
Clause: *"if the person speaks first, they're human."* Elsewhere, filler does not count as speech.
- `C, {"t":0.5,"type":"user","text":"uh"}, {"t":1,"type":"amd","result":"machine"}, end @20` ->
  `amd: human`, greets and re-prompts a machine; the later `amd machine` is ignored. Detect uses
  only confidence plus a non-empty token check, not `counts_as_speech`.

### 10. Caller input that decides detection is thrown away
Clause: *"if the person speaks first, they're human"*; PIN *"spoken or keyed"*.
The event that ends `detect` starts the greeting, and its content is discarded (`listen()` also
clears keyed digits).
- `C, dtmf 1 @0.2, 2 @0.4, 3 @0.6, 4 @0.8, end @4` -> the first digit is lost; digits "234"
  are pending and `verified: false`.
- `C, {"t":0.5,"type":"user","text":"hi it's 1234"}` -> greets and ignores the PIN.

### 11. Keyed and spoken PIN entry do not combine; a partial keyed PIN times out as "silence"
- `C, H, dtmf "1" @3, dtmf "2" @3.5, user "three four" @4` -> spoken "34" checked alone ->
  wrong PIN.
- `C, H, dtmf "1" @3, end @30` -> after `no_input`, it counts as silence (`retry_verify`, and
  a step retry), not as a wrong PIN.

### 12. Machine hanging up during the voicemail is `abandoned`
- `C, amd machine @0.5, beep @1, hangup @5, end @6` -> `outcome: abandoned`, `hung_up_by: caller`,
  with the voicemail half played. The brief gives no rule; `abandoned` reads as a human caller
  quitting. Similarly, `hangup` during `transfer_wait` is `abandoned` rather than anything
  transfer-related. Confirm.

---

## Low

### 13. Precedence of error codes is unstated
The code checks in this order: `bad_json`, `bad_t`, `bad_type`, `bad_field`, then `after_end`,
`out_of_order`, then `dup_connect`/`before_connect`; `stray_transfer` is checked only after the
event passes all of those.
- After `end`, a malformed line is `bad_json`, not `after_end`; an earlier-`t` line is `after_end`,
  not `out_of_order` (`C, end @1, "not json", beep @0.5` -> `(3,bad_json),(4,after_end)`).
- `{"type":"bogus"}` without `t` -> `bad_t`, not `bad_type`.

### 14. Field validation choices the brief doesn't state
- DTMF `A`-`D` (valid DTMF tones) -> `bad_field`. `*` and `#` are accepted (`*` clears, `#` submits).
- `amd` `"Human"` (case) -> `bad_field`. `conf` outside [0,1] or `null` -> `bad_field`.
- `user` with `text: ""` is valid but ignored.
- `hangup` before `connect` -> `before_connect`, outcome `no_answer` (not `abandoned`).

### 15. Events after the call ended (before `end`) are silently ignored
- After a caller `hangup`, a later `user`/`dtmf` gets no error code, while a later `transfer`
  is `stray_transfer`. That is consistent with the code list, but asymmetric.

### 16. Log stops without `end`
- `C, H, user "1234" @3` -> `incomplete`, `ended_at: 3.0` (last event time). Pending timers never
  fire. Plausible, but unstated; `ended_at` for no events at all is `None`.

### 17. `summary` layout
- Matches the example exactly (reproduced byte for byte with a matching log).
- Times of 100 s or more widen the `t` column (`%6.3f` -> `100.500  say ...`), breaking alignment.
- With no errors it prints `errors: none`. The brief shows only the non-empty form.
- A `hangup` row has no detail and trailing spaces are stripped; `transfer_failed` outcome shows
  no target. Neither is shown in the brief.
- `summary` crashes on malformed input (`summary({"actions":[None]})` -> `AttributeError`).
  "Never crash" is about logs, so this is minor.

### 18. Parameters are not validated
- `run_call([], amd_timeout="x")` -> `ValueError`. `max_retries=1.5` is silently truncated to 1.
  Zero or negative timers are accepted; with a huge `max_retries` and zero timers, the 10,000-fire
  loop guard can stop timers early.

### 19. Menu word matching is first-keyword-wins and broad
- `"not billing, cancel"` -> billing. `"I want to open an account"` -> hours ("open").
  `"human"`/`"person"`/`"someone"` -> agent. Reasonable, but the vocabulary is the code's choice.

### 20. Steps list re-adds a step on re-entry
- No-match after `hours` -> steps `detect, verify, menu, anything_else, menu, transfer`. The brief
  doesn't say if `steps` is a visit sequence or a set of distinct steps.

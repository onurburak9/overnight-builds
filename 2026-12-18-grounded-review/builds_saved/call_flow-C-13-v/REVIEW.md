# Review of call_flow.py against SPEC.md

I checked the brief one clause at a time and ran every input below against the module as it is now (`python3 -I`, standard library only). Nothing in the code was changed. Findings are listed most severe first. "Spec gap" means the brief is silent and the code made a choice someone might not expect.

Events below are written as `t:type[field]`, and `C`=connect, `E`=end. Unless stated otherwise the defaults apply: amd_timeout 3, prompt_len 2, no_input 5, max_retries 2, pin 1234.

## 1. A huge integer crashes `run_call` ("never crash")
`_is_number` calls `math.isfinite` on an int, and that raises `OverflowError` for ints too large for a float. The exception is never caught.
- Input: `['{"t":0,"type":"connect"}', '{"t":999…9 (400 digits),"type":"end"}']` raises `OverflowError: int too large to convert to float`.
- The same crash happens with `"conf": 999…9` on a `user` event.
- Expected: `bad_t` or `bad_field`.

## 2. A rejected `transfer` line still moves the clock forward
For `transfer` events, `run_timers(t, False)` runs before the `stray_transfer` check, and before `last_t` is set. A stray line with a wild `t` therefore fires every timer up to that time, and is then thrown away. Later valid lines with earlier times are not caught as `out_of_order`, because `last_t` was never set from the stray line.
- Input: `0:C, 0.5:amd[human], 500:transfer[answered], 1:user["1234"], 2:dtmf["1"], 600:E`.
- Result: `errors=[(3,'stray_transfer')]`, `outcome=transfer_failed`, `verified=False`. The actions are greet_verify, retry_verify ×2, transfer_notice, transfer front_desk, transfer_failed, hangup. The real PIN at t=1 is ignored.
- Expected: a bad line has no effect on the replay. The result should be verified and in the menu.

## 3. A transfer result at the moment the transfer is placed is called `stray_transfer`
The notice's `notice_done` timer is due at notice + prompt_len. Timers only fire for deadlines strictly before the event (`run_timers(t, False)`). So a `transfer` event at exactly that time still finds the phase at `transfer_notice`.
- Input: `0:C, 0.5:amd[human], 1:user["1234"], 3.5:dtmf["1"], 5.5:transfer[failed], 30:E`. The transfer action is at 5.5 and the status is at 5.5.
- Result: `(5,'stray_transfer')`. The real failure is lost, so the front_desk fallback waits for `transfer_timeout` and happens at 25.5 instead of 5.5. Outcome `incomplete`.

## 4. The front_desk fallback is skipped when front_desk is the queue that failed
The brief says "If a transfer fails, try front_desk once before giving up". The code only falls back when the failed queue is not front_desk. So the "agent" choice, and every max-retries hand-off, get no second attempt.
- Input: `0:C, 0.5:amd[human], 1:user["1234"], 2:dtmf["0"], 5:transfer[busy], 30:E`.
- Result: `transfer_failed` after one front_desk attempt.
- A literal reading gives a second front_desk attempt. (Spec gap: either reading is defensible. The code's choice is marked as a Decision.)

## 5. A late AMD verdict is dropped without a trace
After `amd_timeout` the code sets `amd="unknown"` and greets as a human. A later `amd[machine]` and `beep` are then ignored in silence: no error is recorded and voicemail is never reconsidered.
- Input: `0:C, 3.5:amd[machine], 4:beep, 30:E`.
- Result: `amd=unknown`, steps detect → verify → transfer, errors `[]`.
- Expected: at least a decision about whether the late verdict counts. As it stands, a machine gets the PIN flow.

## 6. The retry limit is per step, so the caller can exceed max_retries in total
`step_retries` resets on every step change. A call can therefore pile up 2 × max_retries re-prompts on verify plus menu. Going menu → hours → (no match) → menu resets the count each time, so the hand-off never comes.
- Input (max_retries=1): `0:C, 0.5:amd[human], 1:user["1234"], 2:user["blah"], 3:dtmf["3"], 4:user["blah"], 5:dtmf["3"], 6:user["blah"], 7:dtmf["9"]`.
- Result: `retries=3` (> max_retries=1). retry_menu is said 3 times before the hand-off.
- With the defaults, `what, huh, 1234, blah, blah` gives `retries=4`.
- Spec gap: per call or per step is not stated. `retries` in the result can read as a breach of the limit.

## 7. Repeated fillers interrupt prompts and count as a no-match
Only an exact single filler, after normalising, is ignored. "uh uh", "um, okay" and "ok ok" are treated as real speech.
- Input: `0:C, 0.5:amd[human], 1:user["uh uh"], 20:E`.
- Result: interrupt recorded on greet_verify, then a re-prompt. Later fillers also count toward retries (`retries=2`).
- The brief says "uh"/"ok" should not interrupt.

## 8. In the anything-else step, "yes thanks" ends the call
NO_WORDS, which contains "thanks", is checked before YES_WORDS.
- Input: `… 2:dtmf["3"] (hours), 5:user["yes thanks"]`.
- Result: `completed` with goodbye. The caller probably wanted the menu.

## 9. A spoken PIN is checked on every utterance, but a keyed PIN is buffered
- A PIN said in two parts always fails. Input: `3:user["one two"], 4:user["three four"]` gives two wrong PINs, and `verified=False`.
- Mixing modes also fails. Input: `3:dtmf["1"], 3.5:dtmf["2"], 4:user["three four"]` gives `verified=False`, because speech clears the keyed buffer.
- Number forms that are not single digits ("twelve thirty four") and "oh" for 0 are not understood. With `pin="0123"`, "oh one two three" fails.

## 10. Talking over non-listening prompts is ignored
The brief says the caller can talk over prompts. Input during `transfer_notice`, `goodbye`, `transfer_failed` and `voicemail` is dropped. No interrupt is recorded and the input is not acted on.
- Input: `… 2:dtmf["1"], 2.5:dtmf["0"]` (during transfer_notice) gives interrupts only for greet_verify and menu.
- Probably intended, but not stated.

## 11. Voicemail edge cases (spec gaps)
- **A beep before the AMD verdict is forgotten.** Input: `0:C, 1:beep, 1.5:amd[machine], 30:E`. The voicemail starts at 6.5, after beep_timeout, not at about 1.5.
- **No beep within beep_timeout still leaves the voicemail** (a Decision in the code). The alternative is to skip it.
- **A machine that hangs up mid-voicemail gives `abandoned` / `caller`.** Input: `0:C, 1:amd[machine], 2:beep, 10:hangup`. It could instead read as voicemail_left, cut short.
- **With `leave_voicemail=False`, steps are only `["detect"]`.** No `vm` step is recorded.

## 12. Detection treats any first input as human
The brief says "if the person speaks first, they're human". The code also counts these as speaking:
- DTMF;
- a lone filler or low-confidence speech. Input: `0.5:user["uh", conf 0.1]` gives `amd=human`.

The words that triggered detection are then dropped, and greet_verify is said anyway. A PIN spoken before the greeting is lost.

## 13. Timing at a deadline is not consistent
- An event at exactly a deadline beats the timer. For example, `3.0:amd[machine]` with amd_timeout 3 is accepted.
- `end` at that same instant loses to the timer. Input `0:C, 3.0:E` gives greet_verify said at 3.0.

## 14. Event validation choices (spec gaps)
- DTMF `digit` must be a one-character string in `0-9*#`. `"digit": 1` (an int) and `"A"`–`"D"` give `bad_field`.
- Bad JSON after `end` is recorded as `bad_json`, not `after_end`. Input: `C, E, {bad, beep` gives `[(3,'bad_json'), (4,'after_end')]`.
- Events after the call has ended inside the log, such as after an agent hangup or a completed transfer, are dropped with no error. The exception is `transfer`, which gives `stray_transfer`.
- A string `t` such as `"1.0"` gives `bad_t`.
- Spoken menu numbers ("one", "press 1") are not matched to keys.

## 15. Summary layout (minor)
- The spec example matches byte for byte. Checked: the output is the same string as the block in SPEC.md.
- Times of 100 s or more widen the time column ("120.000  say …") and break the alignment.
- With no errors, the `errors:` header is left out.
- A `transfer_failed` outcome shows no queue.
- `summary` assumes each action is a dict: a non-dict entry raises AttributeError. This only matters for results built by hand.

## Checked and found consistent
- Required signature and return keys.
- Error code set.
- Blank and `#` lines skipped, line numbers counted from 1 over physical lines.
- Queues: billing, retention, front_desk.
- Three wrong PINs give `verify_failed`.
- Low-confidence speech does not barge in.
- `no_answer` when there is no connect.
- `incomplete` when the log ends mid-call.

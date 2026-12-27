# Review of call_flow.py against SPEC.md

Reviewed clause by clause. Each item gives a concrete input (events as JSON lines; `C` = `{"t":0,"type":"connect"}`,
`H` = `{"t":1,"type":"amd","result":"human"}`, `P` = `{"t":2.5,"type":"user","text":"1234"}`, default parameters)
and what the code does. I ran every input below against the module. The spec's sample summary is reproduced exactly.

Most severe first.

## 1. "Logs are messy: never crash": a huge integer `t` or `conf` crashes (OverflowError)

`_is_number` calls `math.isfinite(v)` on a Python int. For an int too large for a float, that raises
`OverflowError`, and nothing catches it.

- `{"t": 1000...0 (400 zeros), "type": "connect"}` raises `OverflowError: int too large to convert to float`. It should be `bad_t`.
- `C, H, {"t":2,"type":"user","text":"x","conf":1000...0}` crashes the same way. It should be `bad_field`.

A related non-crash gap: `run_call(5)` (a non-iterable `lines`) raises `TypeError`. That depends on how far
"never crash" reaches beyond line content.

## 2. Transfer: a late or tied status is credited to the fallback leg

Transfer events carry no target. The code also fires timers *inclusively* (`<=`) before a `transfer` event.
Together these mean a status meant for the first leg gets credited to `front_desk`:

- `C, H, P, {"t":3.5,"type":"user","text":"billing"}, {"t":25.5,"type":"transfer","status":"answered"}, end 30`.
  The billing transfer starts at 5.5 and its timeout is exactly 25.5. The timeout fires first, then `transfer front_desk` at 25.5,
  and the `answered` at 25.5 is taken as front_desk answering. The result is `transferred -> front_desk`, `ended_at 25.5`.
  The answer most plausibly came from `billing`, and the call shows a front_desk transfer that never rang.
- The same happens with `answered` at 27 (after billing's timeout): `transferred -> front_desk` at 27.0.

The spec gives no tie rule. Still, an `answered` arriving at the deadline should probably win, or the event's
optional `to` field should be checked if logs have one.

## 3. Menu: the spoken word "oh" (or "o") transfers to an agent

`DIGIT_WORDS` maps "oh"/"o" to "0", and "oh" is not a filler word. So a lone "oh" at the menu reads as key 0.

- `C, H, P, {"t":5,"type":"user","text":"oh"}` goes to `transfer_notice` and then `transfer front_desk`.
  A hesitation should be a no-match or a filler.

## 4. Re-prompt count can exceed `max_retries` in the verify step

Wrong-PIN re-prompts add to `retries` but not to the per-step `step_retries`. The verify step can therefore play
up to 2 (wrong PIN) + `max_retries` (silence/no-match) re-prompts before the hand-off.

- `C, H, {"t":2,"user":"1111"}, {"t":3,"user":"2222"}`, then silence until end 40. The code plays four `retry_verify` prompts
  (2.0, 3.0, 10.0, 17.0), sets `retries: 4`, and then transfers to front_desk. The spec says "after `max_retries` re-prompts,
  hand off". Whether wrong PINs count toward that limit is not stated (see Ambiguities).

## 5. Silence after the hours answer ends the call without a re-prompt

The spec says: "On silence (`no_input` after a prompt) or no match, re-prompt". In `anything_else`, the code treats
silence as "no" and closes at once.

- `C, H, P, {"t":5,"user":"hours"}`, end 30. At 12.0 the code says `goodbye`, hangs up at 14.0, and records `completed` with `retries: 0`.
  It never plays a re-prompt. This is a sensible product choice, but it departs from the literal rule.
- After a no-match in `anything_else`, the re-prompt is `retry_menu`. Silence after that re-prompt still ends the call
  as `completed` (hours, "blah" at 8, then goodbye at 15). The retry prompt asks for a menu choice, yet the step still waits for yes/no.

## 6. Spoken menu choices are rejected when they carry any extra word

Digit words count as a key only if *every* token is a digit or digit word.

- `"one please"` or `"press 2"` at the menu gives `retry_menu` (no-match). Callers often say these.

## 7. Keyword collisions in the menu

- `"close my account"` matches `close` in HOURS_WORDS and plays `hours`. A caller saying this most likely means cancel.
- Negation is ignored: `"I don't want to cancel"` matches cancel.
- A token starting with "bill" matches billing, so "billion" and "Billy" do too.

## 8. A voicemail cut off by a hangup is still `voicemail_left`

- `C, {"t":1,"amd":"machine"}, {"t":2,"beep"}, {"t":5,"hangup"}` gives `voicemail_left`, by `caller`, at 5.0.
  The 12 s message was only 3 s in. The spec doesn't say, but "left" overstates it.

## 9. Speaking first in detect: filler or low-confidence speech still counts as human

- `C, {"t":0.5,"user":"uh"}, {"t":0.6,"amd":"machine"}` sets `amd: human` and greets at 0.5. A later `machine` is ignored.
  Elsewhere the spec says filler and low-confidence speech shouldn't count as a turn. A machine's greeting noise can trip this.

## 10. Beep timeout leaves the voicemail anyway

- `C, {"t":1,"amd":"machine"}`, end 30: no beep arrives, so the code says `voicemail` at 6.0 and records `voicemail_left`.
  The spec only says "wait for the beep (up to `beep_timeout`)". Skipping or hanging up would also be a valid reading.

## 11. A failed `front_desk` transfer is not retried

- Choosing "agent", then `transfer busy` at 6, plays `transfer_failed` at 6.0 and ends `transfer_failed`.
  "Try `front_desk` once before giving up" can be read as a second try even when the first target was front_desk.
  The code reads it as "fall back to front_desk if it wasn't the target".

## 12. Talking over non-input prompts is ignored and not counted

Speech during `transfer_notice`, `goodbye`, `transfer_failed` or `voicemail` is dropped. It records no interrupt and
does not change the action.

- `"wait cancel instead"` at 4.0, during the billing `transfer_notice`, has no effect.
  The spec says "the caller can talk over them" without limiting this to input prompts.

## 13. Smaller parsing and validation points

- DTMF digits `A` to `D` are valid DTMF tones but give `bad_field`.
- A UTF-8 BOM before the first line gives `bad_json` and loses the `connect`. The outcome becomes `no_answer`.
- The code checks error codes in this order: bad_json, bad_t, bad_type, bad_field, after_end, out_of_order, before_connect/dup_connect.
  A malformed line after `end` is reported as `bad_json`, not `after_end`. The spec sets no precedence.
- Lines after a caller `hangup` (but before `end`) are silently ignored, with no error code. The spec has no code for them.
- The spoken PIN needs exactly 4 digits in the whole utterance. Mixing keyed and spoken digits is not supported, and
  "one to three four" is a no-match (3 digits) rather than a wrong PIN.
- In `anything_else`, `"yes that's all"` is a no-match because "thats" is in NO_WORDS.

## 14. summary layout

- The `t` column is `%6s`. Times of 100 s or more ("100.000") are 7 characters wide and push that row's columns out of line.
- With no errors, the `errors:` section is left out. The spec example only shows the case with errors.
- `amd` None prints as `-`, which the spec doesn't show.

## Ambiguities in the spec (how the code decided)

- Retries are counted per step (reset on entering menu and anything_else), and wrong PINs don't count toward `max_retries`.
  The code also hands off to `front_desk` from verify, unverified.
- Low-confidence speech *after* a prompt counts as a no-match (re-prompt). During a prompt it is ignored. Filler is always ignored.
- Timer ties: speech or a hangup exactly at a deadline beats the timeout. `end` and `transfer` at the deadline lose to it.
- Without an `end` line, pending timers never fire and the outcome is `incomplete` at the last event's time.

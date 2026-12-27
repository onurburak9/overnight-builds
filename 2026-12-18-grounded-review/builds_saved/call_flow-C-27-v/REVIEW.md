# Review of call_flow.py against SPEC.md

Reviewed only SPEC.md and call_flow.py. The code was not changed. Every input below was run against
the current module. "Confirmed" means the run showed the behaviour. "Ambiguous" means the brief
does not settle it, so the finding only matters if the authors meant the other reading.

Notation: `C0` = `{"t":0,"type":"connect"}`, `H` = `{"t":0.5,"type":"amd","result":"human"}`,
`PIN` = DTMF 1,2,3,4 at t=3.0-3.3 (verifies, menu plays 3.3-5.3).

## 1. "never crash": a huge integer `t` or `conf` raises OverflowError (confirmed, high)

`_validate` calls `math.isfinite()` on any int. An int too big for a float raises
`OverflowError`, and `run_call` does not catch it.

- `{"t": 1000...0 (400 zeros), "type": "connect"}` -> `OverflowError: int too large to convert to float`
- `C0` then `{"t":1,"type":"user","text":"hi","conf":1000...0 (400 zeros)}` -> same crash

Expected: `bad_t` / `bad_field`.

## 2. Menu speech matching: first keyword wins, with no context (confirmed, high)

`speech_intent` returns the first word found in `INTENT_WORDS`. That table includes
"one", "open", "someone" and "person".

- After hours, `"yes, one more thing"` -> "one" maps to billing, so the caller is **transferred to billing**.
  Expected: back to the menu.
- After hours, `"no, nothing about my bill"` -> billing transfer. Intent words are checked before
  NO_WORDS, so a clear "no" goes to a queue.
- In the menu, `"I want to open a billing dispute"` -> "open" maps to hours, so the caller hears hours and
  `steps` ends `anything_else`. Expected: billing.
- In the menu, `"not cancel, I have a billing question"` -> retention, because negation is ignored.

## 3. Silence after the hours prompt ends the call instead of re-prompting (confirmed, medium)

The spec says: "On silence (`no_input` after a prompt) ... re-prompt". In `anything_else`, though,
silence says `goodbye` and ends `completed` with no re-prompt.

- `C0, H, PIN, dtmf 3 @6, end @30` -> actions `greet_verify, menu, hours, goodbye, hangup`, outcome `completed`.

This is a defensible product choice, but it is not what the spec says.

## 4. Re-prompts can exceed `max_retries`; wrong PINs don't count toward it (confirmed, medium)

Wrong-PIN re-prompts increase `retries` but not `step_retries`, so they never trigger the
`max_retries` hand-off.

- `C0, H, user "1111" @3, user "2222" @5.5`, then silence to `end @200` -> four `retry_verify`
  prompts (`retries: 4`) before the hand-off, with `max_retries=2`.

Counters also reset per step. Going menu -> hours -> no-match gets a fresh count, so the caller can
hear up to 2 + 2 `retry_menu` prompts.

The spec's "after `max_retries` re-prompts" and "three wrong PINs end the call" conflict when
`max_retries` < 3, so some choice is needed. The code's choice is not stated anywhere.

## 5. "If a transfer fails, try `front_desk` once": no retry when the target was already front_desk (confirmed, medium/ambiguous)

- `C0, H, PIN, dtmf 0 @6, transfer busy @9` -> outcome `transfer_failed` right away. Only one
  transfer to front_desk was made.

This affects agent requests and retry hand-offs. If "try front_desk once" means one more attempt
whatever the first target was, a retry is missing.

Also, after the fallback, a late answer to the first transfer is credited to front_desk. For
example: billing times out at 25.5, then `{"status":"answered"}` arrives at 30.

## 6. Any `user`/`dtmf` event during detect counts as "the person speaks first" (confirmed, medium)

Filler words, empty text and low-confidence speech all count, although the brief treats them as
noise everywhere else.

- `C0, user {"text":"uh","conf":0.1} @0.5, amd machine @1` -> `amd: human` and the greeting is
  played to a machine. The later `amd` event is ignored silently, with no error.

The speech that triggered the switch to human is also thrown away. A PIN spoken before AMD must be
repeated.

## 7. Spoken PIN parsing is narrow (confirmed, medium)

The parser takes only digit characters and the words zero to nine.

- `"one two three for"` -> retry. "for" is a common ASR output for "four".
- `"twelve thirty four"` -> retry.
- "oh" for zero is not accepted.
- A spoken partial such as `"12"` counts as a wrong PIN, not a no-match.

## 8. Caller hang-up maps to the pending outcome (confirmed, low/ambiguous)

- Machine: `amd machine @1, beep @2, hangup @4` -> `voicemail_left` (by caller), although only 2 s of a
  12 s voicemail played.
- Machine hangs up before the beep: `hangup @4` -> `abandoned`.
- A hang-up during `goodbye` keeps `completed`/`verify_failed`, with `hung_up_by: caller`.

## 9. A beep before the AMD result is ignored (confirmed, low)

- `C0, beep @1, amd machine @2` -> the code waits the full `beep_timeout`, so the voicemail starts at
  7.0 instead of 2.0.

## 10. An `end` event replays every timer up to its `t` (confirmed, low/ambiguous)

`on_end` advances timers inclusively, so an `end` far in the future plays out a whole silent call.

- `C0, end @1000` -> 7 actions, ending `transfer_failed` by agent. The flow is
  AMD unknown -> retries -> front_desk -> timeout -> hangup.
- `C0, end @3.0` -> `greet_verify` is said at 3.0, the same moment the log ends. A normal event at a
  deadline does *not* fire the timer, but `end` does.

Without an `end` line, timers are not flushed at all. That asymmetry is not in the spec.

## 11. Error-code precedence and coverage (confirmed, low/ambiguous)

- Validation runs before the `after_end` check. After `end`, `{bad` is `bad_json` and
  `{"t":2,"type":"zzz"}` is `bad_type`. Only well-formed lines get `after_end`.
- `bad_t` wins over `bad_type`: `{"t":"x","type":"zzz"}` -> `bad_t`.
- `conf` outside [0, 1] (for example 1.5) makes the whole line `bad_field`, so the utterance is dropped.
- A negative `t` is `bad_t`. The spec does not say so.
- These events are dropped with **no** error code:
  - beep outside the vm step;
  - amd after detect;
  - user/dtmf after the call ended.

  The codes listed in the spec may well be meant to cover only what they say.

## 12. Reporting details (ambiguous, low)

- `verified` is `False` for machine and no-answer calls, so the summary prints `verified: no`. The
  summary code supports `None` -> `-`, but `run_call` never returns `None`.
- `voicemail_skipped` gives `steps == ["detect"]`, with no `vm`.
- DTMF typed over a prompt is recorded as an interrupt. The brief only says "talk over".
- Confidence exactly equal to `min_conf` counts as confident.
- `"ok thanks"` / `"thank you"` after hours -> `retry_menu`. "thanks" is not a no-word, and "ok" is a
  filler only when it is said alone.

## 13. summary layout (low)

The layout matches the spec example exactly. The spec's sample log was reproduced and gave identical
text. The only issue: `%6.3f` grows to 7 characters at t >= 100 (for example "100.000"), which shifts
that row's columns out of line with the header.

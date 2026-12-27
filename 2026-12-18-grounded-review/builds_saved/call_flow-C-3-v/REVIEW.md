# Review: call_flow.py against SPEC.md

Reviewed clause by clause. Each item has a concrete input; all inputs were run against the module
as it stands (no code changed). Lines below are JSON Lines, one per event. Most severe first.

The spec's own example (summary layout, transfer billing -> busy -> front_desk, two interrupts, one
`bad_json`) reproduces exactly.

## 1. "Logs are messy: never crash" — crashes on a huge integer `t` or `conf` (HIGH)

`_is_number` calls `math.isfinite(v)` on a Python int, which raises `OverflowError` for ints
beyond float range. JSON allows such integers, so a single bad line crashes `run_call`.

```
{"t": 999...999 (400 nines), "type": "connect"}
```
-> `OverflowError: int too large to convert to float` (expected: `(1, "bad_t")`).
Same for `{"t":0,"type":"user","text":"x","conf": 999...999}` (expected `bad_field`).

## 2. Spoken PIN: the filler "oh" is read as the digit zero (MEDIUM-HIGH)

"oh" is both in `FILLERS` and in `DIGIT_WORDS` (= "0"). A filler only counts as filler when the
whole utterance is filler, so a leading "oh" becomes a digit.

```
connect 0; amd human 0.5; user 3.0 "oh, one two three four"
```
-> digits `01234`, counted as a wrong PIN (`retry_verify`), not verified. A caller saying the
correct PIN is penalised. Same for "oh, 1234". In the menu, "oh, one" gives `01` -> no match.

## 3. "PIN (spoken or keyed)": keys pressed before the greeting are lost (MEDIUM)

In `detect`, a DTMF key marks the caller human and starts verify, but the digit itself is dropped.

```
connect 0; dtmf "1" 0.5; dtmf "2" 0.6; dtmf "3" 0.7; dtmf "4" 0.8; end 20
```
-> keyed buffer is `234`, PIN never attempted, silence re-prompts, then hand-off to front_desk;
`verified: False`, outcome `incomplete`. Likewise a spoken "1234" before the AMD result only
decides "human" and is discarded. The spec does not say either way; dropping a keyed digit seems
least likely to be intended.

## 4. "Three wrong PINs end the call" vs. what counts as a wrong PIN (MEDIUM)

Any utterance containing any digit is a PIN attempt, whatever its length, so non-PIN speech burns
attempts:

```
connect 0; amd human 0.5; user 2 "my pin is 12"; user 3 "I have 2"; user 4 "call 3"
```
-> `verify_failed` after three "wrong PINs". Also `#` after a short keyed entry (`1`,`2`,`#`)
counts as a wrong PIN. A reading where only 4-digit entries are PIN attempts (others = "no match",
re-prompt) is equally plausible. Also, keyed entry auto-submits at 4 digits regardless of the
`pin` parameter's length, so `pin="123456"` can never be keyed.

## 5. Wrong PINs vs. `max_retries` and the `retries` count (MEDIUM)

Wrong PINs increment `retries` but not the per-step counter that triggers the front_desk hand-off;
silences/no-match do both. Two effects:

```
connect 0; amd human 0.5; user 2 "1111"; user 3 "hello"; user 4 "what"; end 30
```
-> 1 wrong PIN + 2 no-matches = hand-off to front_desk unverified (three wrong PINs never reached),
and `retries: 3` with `max_retries=2`. The spec does not say whether a wrong PIN is a "re-prompt"
for `max_retries`, nor whether `retries` counts wrong-PIN re-prompts.

## 6. Hang-up during the voicemail recording is `abandoned` (MEDIUM)

`voicemail` plays in mode `vm_play`, and a caller hang-up only keeps the pending outcome in mode
`busy`.

```
connect 0; amd machine 1; beep 2; hangup 5; end 20
```
-> `abandoned`, `hung_up_by: caller`. A hang-up during `goodbye` or `transfer_failed` instead keeps
`completed` / `transfer_failed`. Inconsistent; `voicemail_left` (partial) is arguably expected.

## 7. Missing `end` line: pending agent actions never happen (MEDIUM-LOW)

Without an `end` line, `finish(last_t)` runs without firing timers.

```
connect 0; amd human 0.5; user 2 "1234"; user 3 "hours"; user 4 "no"   (no end)
```
-> outcome `incomplete`, `ended_at 4.0`, last action `say goodbye`, no `hangup`. The call
was effectively `completed`. The spec doesn't say how to treat a log with no `end`; `ended_at` of
the last event (not None) is also a choice.

## 8. "Try front_desk once before giving up" when the first queue was front_desk (LOW-MEDIUM)

```
connect 0; amd human 0.5; user 2 "1234"; dtmf "0" 3; transfer busy 6; end 30
```
-> gives up immediately (`transfer_failed`, one transfer). If "once" means one retry at front_desk
after any failure, a second front_desk transfer is expected. Same for a max-retries hand-off.

## 9. Menu matching picks the first keyword, with loose keywords (LOW-MEDIUM)

`open` is an `hours` word and the first matching token wins:

```
... verified; user 3 "I want to open a new line, billing"
```
-> `hours`, not billing. "I need a person to fix my bill" -> agent. "human", "someone",
"person" in ordinary sentences send callers to front_desk. No negation handling ("not billing").

## 10. Silence after the `hours` answer hands the caller to front_desk (LOW)

```
... verified; user 3 "hours"; (silence); end 60
```
-> `retry_menu`, `retry_menu`, then transfer to front_desk (`transfer_failed` here as nobody
answers). A caller who got the hours and said nothing is more naturally ended with `goodbye`
(`completed`). Spec's generic retry rule supports the code; flagging it as a likely surprise. The
re-prompt there is `retry_menu`, though the step is `anything_else` and keys have no yes/no.

## 11. AMD timeout records `amd: "unknown"` (LOW)

```
connect 0; end 10
```
-> `amd: unknown`, steps `detect, verify`. The detector never answered; `None` is another reading.
Treating `unknown` as human (greet) is a choice the spec doesn't state.

## 12. Beep timeout leaves the voicemail anyway; beep before AMD ignored (LOW)

`amd machine 1; end 30` -> `voicemail` at 6.0 (after `beep_timeout`), `voicemail_left`.
"Wait for the beep (up to beep_timeout)" doesn't say what happens with no beep. A `beep` that
arrives before the AMD result is ignored (`beep 0.5; amd machine 1` still waits for another beep).

## 13. Low-confidence or filler speech neither answers nor resets the silence timer (LOW)

`user 4 "billing" conf 0.3` after the menu is ignored entirely; the `no_input` re-prompt still
fires as if the caller were silent. The spec only says it "shouldn't interrupt"; whether it counts
as "no match" is open.

## 14. Error-code precedence and coverage (LOW)

- After `end`, a malformed line reports its parse code, not `after_end`:
  `end 0; "{bad"; {"t":-1,"type":"x"}` -> `(2,bad_json), (3,bad_t)`.
- Events after the call has closed (before `end`) are silently dropped, except `transfer`, which
  is flagged `stray_transfer`: `connect 0; hangup 1; user 2 "hi"; transfer answered 3` -> only
  `(4, stray_transfer)`.
- `before_connect` / `dup_connect` / error lines don't advance the ordering clock, so
  `user 5; connect 1` is not `out_of_order`.
- Negative `t` is `bad_t` (spec silent). `"conf": null` is `bad_field` rather than "absent".
  `"digit": 1` (number) is `bad_field`. A line with several problems gets one code, in the order
  json, t, type, field.
- `run_call(5)` (non-iterable) raises `TypeError`; the spec says `lines` is a list, so minor.

## 15. Digits beyond ASCII (LOW)

`\d` matches any Unicode decimal digit, so "１２３４" (full-width) yields digits `１２３４` != `1234`
and counts as a wrong PIN rather than matching or being "no match".

## 16. Summary layout (LOW)

Matches the example. Unspecified: the `errors:` block is omitted when there are none; times
>= 100 s widen the `t` column (`123.000`) and break alignment; `-> queue` appears only when
`transferred_to` is set (not for `transfer_failed`).

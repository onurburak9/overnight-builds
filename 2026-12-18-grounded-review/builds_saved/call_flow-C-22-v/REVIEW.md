# Review of call_flow.py against SPEC.md

Method: I read SPEC.md and call_flow.py, then ran probe logs through `run_call` and `summary`. No
code was changed. The spec's own example log reproduces the sample summary exactly: same actions,
2 interrupts and `line 4: bad_json`.

Shorthand: `C` = `{"t":0,"type":"connect"}`, `H` = `{"t":0.5,"type":"amd","result":"human"}`,
`P` = `{"t":3,"type":"user","text":"1234"}` (correct PIN). All other parameters are defaults.

## 1. Crash on a huge integer (breaks "never crash")
`_num` calls `math.isfinite(x)` on ints. A huge int raises `OverflowError`, and nothing catches it.
- Input: `C`, then `{"t":1000…(400 zeros),"type":"end"}`. Result: `OverflowError: int too large to convert to float`.
- The same happens for `"conf": 1` followed by 400 zeros on a `user` event.
- Expected: `bad_t` / `bad_field`.

## 2. A filler word in front of real input throws the input away
`_is_filler` looks only at the letters. Any digits are ignored as long as every word is a filler.
- Input: `C, H, {"t":3,"type":"user","text":"uh 1234"}`. Result: nothing happens. The caller gets
  `retry_verify` twice for silence and is then sent to `front_desk` unverified.
- `"ok 1 2 3 4"` behaves the same way.
- In the menu, `"okay 2"` is ignored too.
- The spec says only that "uh"/"ok" shouldn't *interrupt*. It doesn't say to drop the rest of the utterance.

## 3. Spoken PIN parsing turns ordinary words into digits
`DIGIT_WORDS` maps "oh" and "o" to 0 and "one" to 1. `_spoken_digits` then joins every digit in the
utterance.
- `"oh it's 1234"` becomes `01234`, so it counts as a wrong PIN.
- `"one moment please"` becomes `1`, also a wrong PIN.
- Three such replies end the call as `verify_failed`. The caller never said a wrong PIN.
- Related: input with fewer or more than 4 digits counts as a *wrong PIN*, not as a no-match. For
  example `"123"` or `"my pin is 1234 5"`. The spec asks for a 4-digit PIN, so this case is open.

## 4. A stray or out-of-turn event makes time run backwards
Timers fire *before* the `stray_transfer` check, but `last_t` is not advanced for a stray event.
A later event that is earlier in time is then accepted.
- Input: `C, H, {"t":20,"type":"transfer","status":"answered"}, {"t":8,"type":"user","text":"1234"}, {"t":30,"type":"end"}`.
- Resulting action times: `0.5 greet_verify, 7.5 retry_verify, 14.5 retry_verify, 8.0 menu, 15.0 …`.
- The actions are no longer in time order, and line 4 is not flagged `out_of_order`.

## 5. A single "oh" in the menu transfers the caller
`_menu_choice_speech` accepts a lone digit word, and "oh" maps to 0, which is "agent".
- Input: `C,H,P, {"t":6,"type":"user","text":"oh"}`. Result: `transfer_notice`, then `front_desk`.
- "oh" is a common filler. It isn't in `FILLERS`, so it also counts as a barge-in.

## 6. Menu keywords misroute common phrases (first keyword wins)
- `"close my account"` is sent to **hours**, because "close" is an hours keyword. The caller most
  likely meant cancel.
- `"talk to someone about my bill"` is sent to **agent** (`front_desk`), because "someone" comes
  before "bill". Billing is arguably what the caller wanted.
- Expected behaviour isn't defined in the spec, but these are plausible caller phrasings.

## 7. Hang-ups on the voicemail path are reported as `abandoned`
- A hang-up while the voicemail plays is `abandoned`. Input: `C, {"t":1,"type":"amd","result":"machine"}, {"t":2,"type":"beep"}, {"t":6,"type":"hangup"}`.
  The voicemail started at 2.0, so `voicemail_left`, or at least not `abandoned`, would fit better.
- A hang-up before the beep (`… machine at 1, hangup at 2`) is also `abandoned`, with `amd: machine`.
- The spec defines `abandoned` only loosely, but "a machine abandoned the call" is odd.

## 8. "Anything else?" step: yes/no handling
- `"okay"` and `"uh huh"` are thrown away as fillers. So is `"ok"`, which the spec names as a
  filler only for interrupt purposes. The caller then gets `retry_menu` twice and is moved to
  `front_desk`.
- `"thank you"`, `"I'm good"` and `"not really"` are no-matches.
- Silence after `hours` never reaches `completed`. It ends in a hand-off to `front_desk`, and
  with no answer there, in `transfer_failed`. Input: `C,H,P,{"t":6,"type":"dtmf","digit":"3"},{"t":80,"type":"end"}`.
- The spec's generic retry rule allows this reading. Still, a caller who heard the hours and said
  "okay" or nothing is likely done, so `completed` would fit better.
- The re-prompt in this step uses `retry_menu`. The spec has no separate prompt for it, so this is
  open.

## 9. Low-confidence speech is ignored, not handled as a no-match
- Input: `C,H,P,{"t":6,"type":"user","text":"pizza","conf":0.1}`. The agent waits for the
  `no_input` timer, fired at 10.0, which starts the 5 s count from the end of the original prompt.
  It does not re-prompt at 6.0.
- The spec only says low-confidence speech "shouldn't interrupt". Whether it counts as a no-match
  after the prompt has ended is open.

## 10. Wrong PINs are not counted in `retries`
- Three wrong PINs produce two `retry_verify` prompts, but `retries` stays at 0.
- Input: `C,H` plus users `1111`@3, `2222`@4, `3333`@5. Result: `verify_failed`, `retries: 0`.
- Each wrong PIN is a re-prompt, so a reader of `retries` would probably expect 2.

## 11. Speech before AMD marks the call as human, even when it is filler or low-confidence
- Input: `C, {"t":0.5,"type":"user","text":"uh","conf":0.1}, {"t":1,"type":"amd","result":"machine"}`.
  Result: `amd: human`, `greet_verify`, and the later machine verdict is ignored.
- This follows "if the person speaks first, they're human" literally. But a machine's greeting
  heard as noise would get the human flow and no voicemail.

## 12. Silence or no-match during verify hands off to `front_desk` unverified
- Input: `C,H,{"t":60,"type":"end"}`. Result: `transfer_notice` at 21.5, then `front_desk`, with
  `verified: false`.
- This is the spec's retry rule taken literally. Raising it because the spec also says three wrong
  PINs *end* the call, so an unverified hand-off may not be intended.

## 13. Caller speech during a non-listening prompt is dropped silently
- Prompts that don't listen: `transfer_notice`, `goodbye`, `transfer_failed`, `voicemail`.
- Input: `C,H,P,{"t":6,"type":"dtmf","digit":"1"},{"t":6.5,"type":"user","text":"agent please"}`.
  Result: no interrupt is recorded and the input is ignored.
- The spec says "the caller can talk over them" with no exceptions.

## 14. Mixing keys and speech in verify loses digits
- Keys `1`,`2`, then speech `"3 4"`. The code ignores the key buffer and checks `34`, which counts
  as a wrong PIN.

## 15. A timer that falls exactly on `end` still fires
- Input: `C,H,{"t":7.5,"type":"end"}`. Result: `retry_verify` is said at 7.5, the moment the log
  ends, and `retries` becomes 1.
- The same applies to `transfer_timeout` exactly at `end`, which issues a fallback transfer at the
  end time.
- A boundary choice the spec doesn't settle.

## 16. `summary` layout breaks for t ≥ 100 s
- `%6.3f` widens to 7 characters, so rows no longer line up under the header:
  `102.000  say       voicemail` sits under `     t  action    detail`.

## 17. Minor or unspecified choices (not necessarily wrong)
- AMD timeout gives `amd: "unknown"` and the human flow. `amd: unknown` from the detector also
  gives the human flow.
- If no beep comes within `beep_timeout`, the voicemail is left anyway, at the timeout. A beep that
  arrives before the `amd: machine` verdict is ignored.
- DTMF `#` submits a short PIN early, and an empty `#` is a no-match. `*` clears the key buffer.
  DTMF A–D gives `bad_field`.
- Every transfer status other than `answered` is a failure, and a `transfer_timeout` with no event
  counts as `no_answer`. The fallback to `front_desk` has no second `transfer_notice`, which matches
  the spec's example.
- `end` before `connect` is not an error. Every line after it is `after_end`, and `ended_at` is the
  `end` time with outcome `no_answer`.
- Validation runs before the state checks. A malformed line after `end` gets `bad_*`, not
  `after_end`.
- A top-level JSON value that isn't an object (for example `[1,2]`) is reported as `bad_json`.
- Events after the agent has hung up are ignored silently, except for `transfer` (`stray_transfer`)
  and `connect` (`dup_connect`).
- A log with no `end` line never fires pending timers. For example, a voicemail that is never hung
  up ends `incomplete` with `ended_at` = None.

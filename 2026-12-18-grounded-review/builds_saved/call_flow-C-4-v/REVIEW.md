# Review: call_flow.py against SPEC.md

Reviewed only SPEC.md and call_flow.py. Each finding gives a concrete input and what the code does.
I ran every input below against the module. Most severe first. "Spec gap" means the brief is
silent or ambiguous and the code made a choice that a reader could dispute.

Inputs use `C = {"t":0,"type":"connect"}`, `H = {"t":1,"type":"amd","result":"human"}`, and
`PIN = {"t":1.5,"type":"user","text":"1234"}`.

## 1. Crash on a huge integer `t` or `conf`. Breaks "never crash" (HIGH)

`_validate` calls `math.isfinite()` on any int. A JSON integer too large for a float raises
`OverflowError`, which nothing catches.

- `['{"t":0,"type":"connect"}', '{"t":1' + '0'*400 + ',"type":"connect"}']` gives `OverflowError: int too large to convert to float`
- `'{"t":1,"type":"user","text":"hi","conf":1' + '0'*400 + '}'` crashes the same way.

Expected: `bad_t` or `bad_field`. (A number with more than about 4300 digits is caught as
`bad_json` only because `json.loads` refuses it.)

## 2. A failed `front_desk` transfer is never retried (MEDIUM, spec reading)

Spec: "If a transfer fails, try `front_desk` once before giving up." The code retries only when the
first target was not `front_desk` (`transfer_result`: `target != "front_desk"`). So an agent
request (key 0), or the hand-off after `max_retries`, gets one transfer attempt and no retry.

- `C, H, dtmf 1,2,3,4 (t 2-2.3), dtmf "0" @3, transfer busy @6, end @20` gives
  `transfer front_desk @5`, then `say transfer_failed @6`, then `hangup @8`. There is no second
  `front_desk` attempt.

A literal reading wants one more `front_desk` try. The docstring records the choice, but nothing in
the brief limits the retry to other queues.

## 3. `retries` can exceed `max_retries`, and wrong PINs don't count toward the hand-off (MEDIUM)

Spec: "after `max_retries` re-prompts, hand off to `front_desk`." The code counts only silences
and no-matches toward the hand-off (`tries`). A `retry_verify` said after a wrong PIN is a
re-prompt too, and it is counted in `retries`.

- `C, H, user "9999" @3.5, end @60` (max_retries=2) gives the prompts `greet_verify`,
  `retry_verify` (wrong PIN), `retry_verify`, `retry_verify` (two silences), then
  `transfer_notice`. That is three re-prompts before the hand-off, and `retries == 3`.

With two wrong PINs and two silences, the caller hears four re-prompts. Either the hand-off rule or
the `retries` count disagrees with "after max_retries re-prompts".

## 4. Silence after `hours` ends the call without a re-prompt (MEDIUM, spec gap)

Spec: "On silence (`no_input` after a prompt) or no match, re-prompt." In step `anything_else`,
the code treats silence as "no" and closes with `goodbye`, giving `completed`.

- `C, H, user "1234" @3.5, user "hours" @6, end @30` gives `greet_verify, menu, hours, goodbye`
  and outcome `completed`. No `retry_menu` is said.

This is reasonable product behaviour, but it is an exception the brief doesn't state.

## 5. Low-confidence noise or filler during detection counts as a human (MEDIUM)

In step `detect`, `on_user` sets `amd="human"` before any filler or confidence check.

- `C, user "uh" conf 0.1 @0.5, end @30` gives `amd: human`, the verify flow and later a transfer.

The brief says low-confidence speech and "uh" shouldn't interrupt. Applying the same rule here
would let a machine's line noise or a low-confidence ASR hit decide AMD.

## 6. A key press during detection is ignored (MEDIUM-LOW)

`on_dtmf` returns at once, because `detect` is not a listening step.

- `C, dtmf "1" @0.5, end @2` gives `amd None`, no greeting, and outcome `incomplete`. (The AMD
  timeout at 3.0 never comes.)

A key press is as clear a sign of a human as speech. "If the person speaks first" could fairly
include keys, and the brief says the PIN can be "spoken or keyed".

## 7. Low-confidence speech after a prompt is a no-match (LOW-MEDIUM, spec gap)

The brief says only that low-confidence speech "shouldn't interrupt". Outside a prompt, the code
re-prompts on it.

- `C, H, user "1234" conf 0.3 @3.5, end @4` gives `retry_verify` and `retries 1`.

The alternative, ignoring it and letting `no_input` run, is just as defensible. The choice also
uses up a retry.

## 8. Only listening prompts can be talked over (LOW-MEDIUM, spec gap)

The brief says "the caller can talk over them" (prompts). The code records interrupts only for
`greet_verify`, `retry_verify`, `menu`, `retry_menu` and `hours`. Speech during
`transfer_notice`, `goodbye`, `transfer_failed` or `voicemail` is dropped silently, and no
interrupt is recorded. DTMF does count as an interrupt, although the brief speaks only of talking.

## 9. Hang-ups before AMD or on a machine leg give `abandoned` (LOW-MEDIUM, spec gap)

- `C, hangup @1` gives `abandoned` (step `detect`). `no_answer` may be meant here.
- `C, amd machine @1, beep @2, hangup @8` (mid-voicemail) gives `abandoned`, not
  `voicemail_left`.
- `C, amd machine @1, hangup @3` (waiting for the beep) gives `abandoned`.

`no_answer` is used only when no `connect` line exists.

## 10. Spoken PIN parsing gaps (LOW)

- "one two oh four" gives digits `124`, because "oh" is not read as zero. The PIN attempt then
  counts as wrong.
- A spoken partial PIN ("12") is an immediate wrong PIN, but a keyed partial waits for more digits.
- Mixing keys and speech fails: keys "1","2", then speech "34", clears the key buffer and tries
  `34`.
- "twelve thirty-four" is a no-match.

## 11. Menu intent is matched by first keyword, with no negation (LOW)

- "can a person help with my bill" gives `agent`, not billing.
- "not billing, I want to cancel" gives `billing`.
- "press one" gives no match. Only a lone "one" or "1" works.
- "can you open a ticket" gives `hours`.
- An agent request during `verify` ("agent please") is a no-match, so the caller can't skip to a
  person before the PIN. The brief doesn't say they should.

## 12. Filler such as "okay" after `hours` is ignored (LOW)

- `... user "hours" @6, user "okay" @9` is ignored as filler. Silence then gives `goodbye` and
  `completed`. "ok" after "anything else?" usually means yes or "that's all". The outcome happens
  to be the same here, but the reply is not heard.

## 13. Error-code precedence and line handling (LOW)

- Validation runs before `after_end`, `out_of_order` and `before_connect`.
  `connect @0, end @1, '{bad', {"t":2,"type":"nope"}` gives `bad_json`, `bad_type`, not
  `after_end`. A malformed line before `connect` gets its `bad_*` code, not `before_connect`.
- A UTF-8 BOM on the first line (`'\ufeff{"t":0,"type":"connect"}'`) gives `bad_json`, so the
  whole call becomes `no_answer`.
- `"conf": null` gives `bad_field`. It could be read as "conf absent".
- Events after the call has finished (for example speech after `hangup`) are dropped with no error
  code. No listed code fits, so this is probably right.

## 14. Timer ties at `end` (LOW)

At `end`, every deadline up to and including `end.t` fires.

- `C, H, end @8.0` gives a `retry_verify` said at 8.0, the same instant the log ends. Then the
  outcome is `incomplete`.

This is a documented choice, but an action at the very end of the log may surprise test writers.

## 15. Steps and outcome details (LOW)

- `leave_voicemail=False` gives steps `["detect"]` only. Step `vm` is never entered, though a
  machine was handled.
- An AMD timeout records `amd: "unknown"` and continues as a human. The brief lists "unknown" as a
  detector result but doesn't say what a timeout records.
- A late `answered` from the first queue after its `transfer_timeout` is credited to the
  `front_desk` fallback. Example: billing transfer at 4, timeout at 24, `answered` at 30 gives
  `transferred_to front_desk`. Transfer events carry no queue, so this can't be told apart.

## 16. `summary` layout (LOW)

- The spec example reproduces exactly from `C, H, user "1234" @2.5, '{bad' (line 4),
  user "billing" @3.5, transfer busy @6, transfer answered @9`.
- Times of 100 s or more print 7 characters wide, so columns shift (`100.000  hangup`).
- With no errors, the `errors:` section is left out. The brief shows only the case with errors.
- The output has no trailing newline. The brief doesn't say whether there should be one.

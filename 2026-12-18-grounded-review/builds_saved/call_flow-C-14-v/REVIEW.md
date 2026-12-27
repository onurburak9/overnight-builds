# Review: call_flow.py against SPEC.md

Reviewed SPEC.md and call_flow.py only. Every input below was run against the module
(`run_call` with default parameters unless stated). Shorthand used in the inputs:

- `B` = `{"t":0,"type":"connect"}`, `{"t":0.5,"type":"amd","result":"human"}` (greet_verify at 0.5)
- `V` = `B` + `{"t":3,"type":"user","text":"1234"}` (verified, menu said at 3.0)

The brief's own summary example reproduces exactly (actions, interrupts, retries, errors and the
printed layout). The findings are ordered most severe first.

## 1. Spoken PIN: any number word, and "oh", counts as a PIN attempt (high)

Clause: "ask for their 4-digit PIN (spoken or keyed); three wrong PINs end the call" and "'uh' /
'ok' ... shouldn't interrupt".

`_spoken_digits` takes every digit and number word in the utterance, and `o` / `oh` map to `0`.
`oh` is not in `FILLER`. So ordinary non-PIN speech in the verify step becomes a wrong PIN rather
than a no-match:

- `B` + `{"t":1,"type":"user","text":"Oh."}` -> interrupt of greet_verify, wrong PIN 1, `retry_verify`.
- `B` + `{"t":1,"type":"user","text":"oh it's 1234"}` -> digits `01234`, wrong PIN, even though the
  right PIN was spoken.
- `B` + `{"t":3,"type":"user","text":"I have two kids"}` -> `2`, wrong PIN.
- `B` + `"one two three for"` -> `123` (homophones "for"/"to"/"too"/"won" are not mapped), wrong PIN.

Three such utterances ("oh", "hold on one second", "oh sorry") end the call `verify_failed`, where
the spec's no-match path would re-prompt and then hand off to front_desk. A stricter reading would
treat only an utterance that yields exactly `len(pin)` digits (or is mostly digits) as an attempt,
and treat "oh" as filler when it stands alone or leads.

## 2. Menu keyword matching mis-routes common phrasings (high/medium)

Clause: "a menu: billing, cancel, hours, or an agent ... Billing goes to the billing queue, cancel
to retention, an agent to front_desk".

`_menu_choice` returns the first word (in utterance order) found in any keyword list, and `close`,
`open` are hours words:

- `V` + `{"t":6,"type":"user","text":"I want to close my account"}` -> `hours` prompt, not
  retention.
- `V` + `"open a ticket about my bill"` -> `hours`, not billing.
- `V` + `"can someone help with my bill"` -> `someone` wins -> front_desk, not billing.
- `V` + `"I don't want to cancel, just billing"` -> retention (no negation handling).

## 3. Silence after the hours answer ends the call instead of re-prompting (medium)

Clause: "On silence (`no_input` after a prompt) or no match, re-prompt; after `max_retries`
re-prompts, hand off to front_desk."

After the `hours` prompt, silence goes straight to `goodbye` / `completed`:

- `V` + `{"t":6,"type":"user","text":"hours"}`, `{"t":30,"type":"end"}` -> goodbye at 13.0,
  hangup 15.0, outcome `completed`, retries 0.

The spec names no exception for this step. It is also inconsistent with the no-match path from the
same step: `... "hours"` then `{"t":8.5,"type":"user","text":"thank you"}` -> `retry_menu`, then
silence -> `retry_menu` again -> transfer to front_desk. A caller who says "thank you" is
transferred to an agent; a caller who says nothing is thanked and hung up on. "thanks" /
"thank you" are not treated as a closing either.

## 4. Wrong PINs do not count toward `max_retries` (medium, ambiguous)

Clause: "after `max_retries` re-prompts, hand off to front_desk" vs "three wrong PINs end the call".

Wrong-PIN re-prompts increment `retries` but not the per-step counter, so with `max_retries=2` the
verify step can say `retry_verify` four times:

- `B` + `{"t":1,"type":"user","text":"1111"}`, `{"t":2,"type":"user","text":"2222"}`,
  `{"t":60,"type":"end"}` -> retry_verify at 1.0, 2.0, 9.0, 16.0, then transfer_notice; result
  `retries: 4`.

The brief says "after max_retries re-prompts" without exempting wrong-PIN re-prompts. Either
reading is defensible; the module's choice should be confirmed.

## 5. A failed transfer to front_desk is never retried (medium/low, ambiguous)

Clause: "If a transfer fails, try `front_desk` once before giving up."

When the original target is already front_desk (caller chose agent, or a retry/no-match handoff),
a failure gives up at once:

- `V` + `{"t":6,"type":"dtmf","digit":"0"}`, `{"t":9,"type":"transfer","status":"busy"}` ->
  `transfer_failed` said at 9.0, hangup 11.0. Only one transfer attempt is made.

The brief can be read as "always one front_desk attempt after a failure", which would retry
front_desk once here.

## 6. Filler and low-confidence speech during AMD wait counts as a human (medium/low)

Clause: "if the person speaks first, they're human" together with "'uh' / 'ok' or low-confidence
speech shouldn't interrupt". The module's own docstring says filler and low-confidence speech are
"ignored everywhere", but `handle` calls `start_human` before the filler/confidence check:

- `{"t":0,"type":"connect"}`, `{"t":0.5,"type":"user","text":"uh","conf":1.0}` -> `amd: "human"`,
  greet at 0.5.
- `{"t":0,"type":"connect"}`, `{"t":0.5,"type":"user","text":"hello","conf":0.1}` -> same.

Expected by the docstring: ignored, AMD timeout at 3.0, `amd: "unknown"`. A noisy line or a
machine's greeting picked up at low confidence would skip the machine path.

## 7. Caller speech over non-question prompts is ignored (low, ambiguous)

Clause: "Prompts last `prompt_len`; the caller can talk over them".

Only greet_verify, retry_verify, menu, retry_menu and hours can be interrupted; anything said during
transfer_notice, goodbye or transfer_failed is dropped:

- `V` + `{"t":6,"type":"user","text":"billing"}`, `{"t":7,"type":"user","text":"wait, cancel instead"}`
  -> no interrupt recorded, transfer to billing at 8.0.

The brief says "them" (all prompts). Recording an interrupt (even without acting on it) may be
expected. Conversely, DTMF presses are counted as interrupts, which the brief ("talk over") does
not state.

## 8. Mixed keyed and spoken PIN loses the keyed digits (low)

- `B` + `{"t":3,"type":"dtmf","digit":"1"}`, `{"t":3.5,"type":"dtmf","digit":"2"}`,
  `{"t":4,"type":"user","text":"three four"}` -> spoken `34` is checked alone, wrong PIN.

The brief allows "spoken or keyed"; combining them is unaddressed.

## 9. Machine path edge cases (low)

- Beep before the AMD result is ignored: `connect 0`, `beep 1.0`, `amd machine 1.5` -> voicemail
  waits for the beep timeout (6.5) instead of starting at 1.5.
- Hang-up during the voicemail is `abandoned`: `connect 0`, `amd machine 1`, `beep 2`, `hangup 5`
  -> `abandoned`, by caller, though the voicemail was already playing (could be `voicemail_left`
  or a partial voicemail).
- `leave_voicemail=False` with `amd machine 1` -> steps `["detect"]` only; the `vm` step never
  appears, so a skipped voicemail is indistinguishable from a call that ended in detection.

## 10. Error-code edge cases (low)

- An integer `t` too large for a float, e.g. `{"t": 999...(400 digits), "type":"connect"}`, raises
  inside `_parse` and is caught as `bad_json`; it should be `bad_t`. Same for such a `conf` (should
  be `bad_field`).
- A malformed line after `end` is reported with its parse code (`bad_json`), not `after_end`. The
  brief does not say which wins.
- `type` is case-sensitive (`"Connect"` -> `bad_type`) while `amd.result` and `transfer.status` are
  matched case-insensitively. Inconsistent, not specified.
- Events after the call has finished (agent hung up, transfer answered) are dropped with no error
  code, e.g. `hours`, `no`, then `user "billing"` at 20 and `hangup` at 21 -> no errors. The brief
  has no code for this, so silence is probably right, but worth confirming.

## 11. "Never crash" for bad parameters (low)

`run_call([], max_retries=None)` raises `TypeError` (also any non-numeric timeout). The brief's
"never crash" is stated about logs, so this is probably acceptable.

## 12. Summary layout for times of 100 s or more (low, cosmetic)

The time column is `%6s`, so `100.000` (7 characters) shifts that row's action and detail columns
one place right of the header. The brief's example only covers times under 10.

# Review of call_flow.py against SPEC.md

Scope: only SPEC.md and call_flow.py were read. Everything below was checked by running the module
(`python3 -I`, standard library), including a reproduction of the SPEC.md summary example (output
matches byte for byte) and a random fuzz of 40,000 messy logs.

## Contradictions

### 1. `run_call` crashes on a valid JSON integer too large for a float (in `t` or `conf`)

SPEC.md: "Logs are messy: never crash; record bad lines as `(line_number, code)` ..."

`_valid_number` calls `math.isfinite(x)`, which raises `OverflowError` for a Python int above about
1e308. `json.loads` turns a long integer literal into exactly such an int, so one bad line kills
the whole replay. Nothing is recorded in `errors` and no result comes back.

Input (the `t` field):

```python
run_call(['{"t": ' + "9" * 400 + ', "type": "connect"}'])
# OverflowError: int too large to convert to float
```

Input (the `conf` field, which goes through the same check):

```python
run_call(['{"t": 0, "type": "connect"}',
          '{"t": 1, "type": "user", "text": "hi", "conf": ' + "9" * 400 + '}'])
# OverflowError: int too large to convert to float
```

The fuzz run found no other crash.

No other place where the code breaks a sentence of SPEC.md was found. The summary layout matches
the example. The queue mapping, key mapping, prompt, step and outcome names, error codes, action
shapes, the front_desk fallback after a failed billing/retention transfer, three wrong PINs ending
the call (`verify_failed`), filler and low-confidence speech not interrupting, and hand-off to
`front_desk` after `max_retries` silent or unmatched re-prompts all behave as SPEC.md describes.

## Open questions (spec silent)

- **Wrong PINs vs `max_retries`.** A wrong PIN re-prompts (`retry_verify`) and adds to `retries`,
  but it doesn't count toward the `max_retries` hand-off. So two wrong PINs followed by two silences
  give four re-prompts in `verify` before the hand-off. SPEC.md doesn't say whether a wrong PIN is a
  "no match".
- **Partial keyed PIN followed by silence.** A partial keyed entry followed by silence (`dtmf 1`,
  then nothing) is scored as a wrong PIN, not as silence. The timer after a digit runs from the digit
  (`t + no_input`), not from the end of a prompt.
- **Is `max_retries` per step or per call?** The re-prompt count resets on each step change
  (verify, menu, anything_else, and menu again after "yes").
- **A failed transfer to `front_desk` itself.** When the first transfer already went to
  `front_desk` (agent chosen, or a max-retries hand-off) and fails, the code gives up at once with
  no second try at `front_desk`.
- **What ends a transfer attempt.** Any status other than `answered` counts as failed, and so does
  no status within `transfer_timeout`. SPEC.md doesn't say what `transfer_timeout` means.
- **Low-confidence speech outside prompts.** It is ignored everywhere, not only for barge-in. In
  `detect`, low-confidence speech doesn't make the caller human, so the AMD timer runs out and `amd`
  becomes `unknown`. After a prompt has ended, low-confidence speech and fillers ("ok") don't count
  as input either. Speech at exactly `min_conf` is accepted.
- **AMD `unknown` or timeout.** Both are treated as human (greet and verify), and the timeout
  stores `amd: "unknown"`.
- **DTMF during detect.** A key press during detect counts as "the person speaks first" (human),
  and the digit itself is dropped.
- **The first spoken utterance.** It only decides human. It isn't used as a PIN or a menu answer.
- **Talking over the final or notice prompts.** Speech during `transfer_notice`, `goodbye`,
  `transfer_failed` or `voicemail` is ignored, and no interrupt is recorded.
- **Barge-in exactly at the prompt's end.** Speech at exactly the prompt's end time isn't an
  interrupt.
- **Leaving a voicemail without a beep.** When no beep comes within `beep_timeout`, the voicemail is
  left anyway at the deadline (`voicemail_left`).
- **Hangups at odd moments.** A caller hangup in `detect`, while waiting for the beep, or during a
  transfer gives `abandoned`. A hangup during a final prompt keeps the committed outcome, with
  `hung_up_by: "caller"`.
- **No connect.** With no connect, the result is `no_answer`, and `ended_at` is the `end` time (or
  `None`).
- **A committed hang-up after the log ends.** It is still completed, so `ended_at` can be later than
  the `end` event.
- **Lines with more than one fault.** Each line gets one code, checked in this order: `bad_json`,
  `bad_t`, `bad_type`, `bad_field`, `after_end`, `out_of_order`, `before_connect`, `dup_connect`,
  `stray_transfer`. So a malformed line after `end` gets `bad_field` or `bad_type`, not
  `after_end`.
- **What counts as `bad_t` or `bad_field`.** Negative `t` gives `bad_t`. `conf` outside 0..1 gives
  `bad_field`. DTMF digits other than `0-9 * #` (for example `A`-`D`) give `bad_field`. Equal
  timestamps aren't `out_of_order`.
- **Events after a caller hangup.** They are dropped without an error code. A `transfer` there gets
  `stray_transfer`.
- **Spoken PIN parsing.** Every digit in the utterance is joined into one PIN ("my pin is 12" is a
  wrong PIN, not a no-match). "oh" is a filler, not zero. A spoken PIN replaces any partly keyed
  digits.
- **Menu parsing.** The earliest intent word wins ("billing or cancel" goes to billing). A bare
  number word ("three") picks a key, but "option three" doesn't.
- **Summary columns for large times.** Times of 100 s or more are 7 characters wide, so the action
  column shifts by one. The example shows only times under 10.

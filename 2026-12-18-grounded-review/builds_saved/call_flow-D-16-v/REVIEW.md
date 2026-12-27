# Review of call_flow.py against SPEC.md

Scope: only SPEC.md and call_flow.py were read. Each finding below was reproduced by running
`run_call` on the input shown. No code was changed.

## Contradictions (most severe first)

### 1. A large integer in `t` or `conf` crashes `run_call`

SPEC.md: "Logs are messy: never crash; record bad lines as `(line_number, code)` ..."

`_num()` calls `math.isfinite(x)` on any int. Python turns the int into a float first, and an int
above about 1.8e308 raises `OverflowError`. `check()` does not catch it, so one bad line ends the
whole replay. JSON floats such as `1e400` are fine, because they parse to `inf` and are rejected.
Integers written out in full are not.

Input (the second line has a `t` of 1 followed by 400 zeros):

```
{"t": 0, "type": "connect"}
{"t": 1000…000, "type": "end"}
```

Result: `OverflowError: int too large to convert to float`. Expected: an entry
`(2, "bad_t")` and a normal result.

The same crash happens through `conf`:
`{"t": 1, "type": "user", "text": "hi", "conf": 1000…000}` (400 zeros) raises `OverflowError`
instead of being recorded as `bad_field`.

### 2. Silence after the `hours` prompt ends the call instead of re-prompting

SPEC.md: "On silence (`no_input` after a prompt) or no match, re-prompt; after `max_retries`
re-prompts, hand off to `front_desk`."

`hours` is one of the prompts SPEC.md lists. In the `anything_else` step, `no_response(...,
silence=True)` never re-prompts. It says `goodbye` straight away and ends with `completed`. A
no-match in the same step does re-prompt (`retry_menu`), so only silence breaks the rule.

Input (defaults):

```
{"t": 0, "type": "connect"}
{"t": 1, "type": "amd", "result": "human"}
{"t": 4, "type": "user", "text": "1234"}
{"t": 7, "type": "user", "text": "hours"}
{"t": 30, "type": "end"}
```

Actions: `say greet_verify` 1.0, `say menu` 4.0, `say hours` 7.0, `say goodbye` 14.0,
`hangup` 16.0. Outcome: `completed`. Under the quoted sentence, the silence at 14.0 should get a
re-prompt, and only after `max_retries` re-prompts should the call be handed off to `front_desk`.

## Open questions (spec silent)

- **A transfer to `front_desk` that fails.** SPEC.md says "If a transfer fails, try `front_desk`
  once before giving up". It does not say what happens when the failed transfer was already to
  `front_desk`, for example after the agent choice (key 0) or after a retry hand-off. The code
  gives up at once. With `dtmf 0` at 7, then `transfer busy` at 10, the result is `transfer_failed`
  with a single `front_desk` attempt.
- **Wrong PINs and `max_retries`.** SPEC.md does not say whether a wrong PIN counts as a "no
  match". In the code it re-prompts with `retry_verify`, which counts in `retries` but not toward
  the `max_retries` hand-off. So one wrong PIN (`"1111"` at 4) followed by silence gives three
  `retry_verify` prompts before the hand-off, with `max_retries=2`. With `max_retries=0` a wrong
  PIN still gets re-prompted.
- **Whether `max_retries` counts per step or per call.** The code resets the count when the menu
  starts. Two failed verify tries, a correct PIN and then menu failures give 4 re-prompts before the
  hand-off.
- **Which prompts the caller can talk over.** SPEC.md says "the caller can talk over them" about
  prompts in general. The code allows barge-in only on `greet_verify`, `retry_verify`, `menu`,
  `retry_menu` and `hours`. Speech during `transfer_notice`, `goodbye`, `transfer_failed` or
  `voicemail` is ignored and records no interrupt. For example, `"no wait hours"` at 7.5 during
  `transfer_notice` records nothing.
- **Low-confidence or filler speech when no prompt is playing.** SPEC.md only says such speech
  "shouldn't interrupt". The code drops it completely in every step, so it is neither input nor a
  no-match.
- **Low-confidence speech before the AMD result.** The code does not treat it as "the person
  speaks first". Filler speech above `min_conf` (for example "uh") does make the caller human.
- **Keys pressed before the AMD result.** A `dtmf` event during detection makes the caller human.
- **An AMD timeout or an `unknown` result.** SPEC.md does not say what follows. The code sets
  `amd` to `unknown` after a timeout and goes on to verification either way.
- **No beep within `beep_timeout`.** The code leaves the voicemail anyway, at
  `amd_t + beep_timeout`.
- **The transfer timeout.** If no `transfer` event arrives within `transfer_timeout`, the code
  treats the transfer as failed and falls back. A late `answered` event then counts for the
  fallback transfer.
- **Hang-ups during voicemail, a transfer or the transfer notice.** All of these give `abandoned`.
- **Parsing a spoken PIN.** The code joins every digit and digit word in the utterance, and "oh"
  and "o" count as 0. So `"oh it is one two three four"` becomes `01234` and counts as a wrong
  PIN, and a spoken partial PIN counts as a wrong try. Speech that mixes keyed and spoken digits is
  not combined.
- **Parsing a spoken menu choice.** A single "oh" or "o" in an otherwise unmatched utterance
  becomes key 0 and transfers to `front_desk`.
- **The `anything_else` step.** Its yes, no and "that's all" handling, and the `completed`
  outcome, are not described in SPEC.md beyond the step name.
- **Which error code wins when several apply.** For example, a malformed line after `end` is
  recorded as `bad_json`, not `after_end`. Events after the call is over but before `end` are
  ignored without an error.
- **Values SPEC.md does not define.** Negative `t` gives `bad_t`. `conf` outside 0..1 gives
  `bad_field`. A JSON value that is not an object gives `bad_json`. `ended_at` is the time of the
  last accepted event when there is no `end`, and `None` for an empty log.
- **Summary details.** The summary prints `errors: none` when there are no errors and `-` for a
  missing `amd`, `ended` or `by`. A `hangup` row has an empty detail. Columns misalign when `t` is
  100 or more. SPEC.md shows only the layout with errors present.

Check: the layout example in SPEC.md comes out exactly as shown when replayed through `run_call`
and `summary`, including the 2 interrupts and the error on line 4.

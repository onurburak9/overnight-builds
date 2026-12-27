# Review of call_flow.py against SPEC.md

The example in SPEC.md works: run on the matching log, the code gives exactly the summary shown,
with the same layout.

## Contradictions (most severe first)

### 1. A large integer in `t` or `conf` crashes `run_call`

Spec: "Logs are messy: never crash; record bad lines as `(line_number, code)` with codes `bad_json`, `bad_t`, ... `bad_field` ..."

`_is_number` calls `math.isfinite(v)` on whatever `json.loads` returns. JSON integers become
Python ints of any size, and `math.isfinite` raises `OverflowError` for an int too large to fit in
a float. `_parse` runs this check outside its `try`, so the error reaches the caller.

- `run_call(['{"t":0,"type":"connect"}', '{"t": 1' + '0'*400 + ', "type": "connect"}'])`
  raises `OverflowError: int too large to convert to float`. It should record `bad_t`.
- `run_call(['{"t":0,"type":"connect"}', '{"t": 1, "type": "user", "text": "hi", "conf": 1' + '0'*400 + '}'])`
  raises the same error. It should record `bad_field`.

### 2. The caller can't talk over `transfer_notice`, `goodbye` or `transfer_failed`

Spec: "Prompts last `prompt_len`; the caller can talk over them, but "uh" / "ok" or low-confidence speech shouldn't interrupt."

The spec names fillers and low-confidence speech as the only speech that shouldn't interrupt. The
code allows barge-in only on the prompts in `INTERRUPTIBLE` (`greet_verify`, `retry_verify`,
`menu`, `retry_menu`, `hours`). While any other prompt plays, the call is in mode `busy`, and
speech or keys are dropped without being recorded as an interrupt.

- Input: connect 0, amd human 1, dtmf 1,2,3,4 at 1.5-1.8, dtmf "1" at 2.0. `transfer_notice` then
  plays from 2.0 to 4.0. Add `{"t":2.5,"type":"user","text":"wait, actually cancel","conf":0.95}`.
- Result: `interrupts` lists only greet_verify (1.5) and menu (2.0). The clear, full-confidence
  speech at 2.5, during `transfer_notice`, is not counted.

This depends on reading "them" as every prompt. If the spec meant only the prompts that wait for
an answer, this finding falls away.

## Open questions (spec silent)

- **AMD result `unknown`, AMD timeout, DTMF during detection.** The code treats each as a human:
  it greets, sets `amd` to `unknown` for the first two and `human` for a key. The spec only covers
  "speaks first".
- **Filler or low-confidence speech during detection.** Low-confidence speech is ignored, but
  "uh" at full confidence counts as "speaks first". The spec's filler rule is about prompts.
- **No beep before `beep_timeout`.** The code leaves the voicemail anyway, at the timeout.
- **Hangup during the voicemail.** The outcome is `abandoned` (connect, amd machine 1, beep 2,
  hangup 8). A hangup during `goodbye` keeps the pending outcome instead.
- **Wrong PINs and `max_retries`.** A wrong PIN re-prompts with `retry_verify` and adds to
  `retries`, but doesn't count toward `max_retries`. It re-prompts even when `max_retries=0`.
  Only three wrong PINs end verification.
- **Partial or overlong PINs.** Any spoken digit string is a PIN attempt ("12", "12345"), and so is
  a keyed string ended by `#`. "oh" reads as zero, so "oh, one two three four" becomes `01234`
  and counts as a wrong PIN, even though "oh" is in the filler list.
- **Whether `max_retries` counts per step or per call.** The code counts per step: the counter
  resets on each new step, including a return to `menu` from `anything_else`.
- **The flow after "hours".** The `hours` prompt waits for an answer in step `anything_else`. A
  menu word wins over yes/no, so "nothing, I'll ask someone later" transfers to `front_desk`.
  Re-prompts there use `retry_menu`. Filler-only answers ("okay") after the prompt has ended are
  ignored rather than taken as an answer.
- **A failed `front_desk` transfer.** When the first transfer was itself to `front_desk` (the agent
  choice or a retry hand-off), the code gives up at once. It doesn't try `front_desk` a second
  time.
- **`transfer_timeout`.** A timeout counts as a failure. A late `answered` for the first queue,
  arriving after the fallback has started, is credited to `front_desk` (billing transfer at 4,
  answered at 30 gives `transferred -> front_desk`).
- **Events after the agent hung up but before `end`.** These are dropped silently. A `transfer`
  event there is recorded as `stray_transfer`.
- **Which error code wins when several apply.** The code checks in this order: `bad_json` >
  `bad_t` > `bad_type` > `bad_field`, then `after_end` > `out_of_order` > `dup_connect` /
  `before_connect` > `stray_transfer`. Rejected lines don't move the clock, except `stray_transfer`.
- **Which DTMF keys are valid.** Only `0-9*#` are accepted. `A`-`D` and integer digits are
  recorded as `bad_field`.
- **Bad `lines` and arguments.** `lines` that is not iterable, and bad keyword arguments, crash the
  code. The spec's "never crash" is about messy logs, not about the call signature.
- **`summary` with times of 100 s or more.** The `t` column widens past 6 characters.

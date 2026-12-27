# Review of call_flow.py against SPEC.md

Scope: only SPEC.md and call_flow.py were read. Each finding was reproduced by running
`run_call` on the input shown. Most severe first.

## Contradictions

### 1. Crash on an `amd` or `transfer` line whose field is a JSON array or object

Breaks: "Logs are messy: never crash; record bad lines as `(line_number, code)` with codes
`bad_json`, `bad_t`, `bad_type`, `bad_field`, ..."

`_parse` checks `ev.get("result") not in _AMD_RESULTS` and `ev.get("status") not in
_TRANSFER_STATUSES`. Both are set lookups, so an unhashable value raises `TypeError` and
`run_call` raises instead of recording `bad_field`.

```
{"t":0,"type":"connect"}
{"t":1,"type":"amd","result":[]}
```
-> `TypeError: unhashable type: 'list'`.

The same happens with `{"t":5,"type":"transfer","status":{}}`, which gives
`TypeError: unhashable type: 'dict'`. This one fails at the parse step, so it crashes on any
line, whether or not a transfer is waiting.

### 2. Crash on a very large integer `t` or `conf`

Breaks: "Logs are messy: never crash; record bad lines as `(line_number, code)` ..."

`_num` calls `math.isfinite(x)` on a Python int. JSON integers well past the float range
(for example 401 digits) raise `OverflowError` there, before any error code is recorded.

```
{"t":0,"type":"connect"}
{"t":1000...0 (a 1 followed by 400 zeros),"type":"beep"}
```
-> `OverflowError: int too large to convert to float`.

The same happens with `{"t":1,"type":"user","text":"hi","conf":1000...0}`.

### 3. Silence after the `hours` prompt ends the call instead of re-prompting

Breaks: "On silence (`no_input` after a prompt) or no match, re-prompt; after `max_retries`
re-prompts, hand off to `front_desk`."

In the `anything_else` phase, the `no_input` timer goes straight to `goodbye`, outcome
`completed`, with no re-prompt and no retry counted.

```
{"t":0,"type":"connect"}
{"t":0.5,"type":"amd","result":"human"}
{"t":3,"type":"dtmf","digit":"1"}  (then 2, 3, 4 at t=3: PIN ok)
{"t":6,"type":"dtmf","digit":"3"}  (hours)
{"t":30,"type":"end"}
```
-> prompts: greet_verify, menu, hours, goodbye, then hangup. Outcome `completed`, `retries` 0.

The silence after `hours` (from t=8 to t=13) gets no re-prompt. A no-match in the same phase
does re-prompt (`retry_menu`), so silence and no-match are treated differently here, though the
sentence treats them alike.

### 4. Speech over `transfer_notice`, `goodbye`, `transfer_failed` or `voicemail` is not an interruption

Breaks: "Prompts last `prompt_len`; the caller can talk over them, but "uh" / "ok" or
low-confidence speech shouldn't interrupt."

The sentence makes only fillers and low-confidence speech non-interrupting. The code allows
interrupts only for `_INTERRUPTIBLE` = greet_verify, retry_verify, menu, retry_menu and hours.
In the phases that play the other prompts (`notice`, `closing`, `vm`), `event()` never looks at
`user` or `dtmf` events, so clear speech is dropped without an interrupt being recorded.

```
{"t":0,"type":"connect"}
{"t":0.5,"type":"amd","result":"human"}
{"t":1,"type":"user","text":"1 2 3 4"}
{"t":2,"type":"user","text":"billing"}
{"t":2.5,"type":"user","text":"wait, actually cancel","conf":0.95}
{"t":30,"type":"end"}
```
-> `interrupts` lists only greet_verify (t=1) and menu (t=2). The `transfer_notice` playing at
t=2.5 is not interrupted; it plays to t=4.0 and the transfer goes to `billing`.

Saying "wait, billing please" at t=3.5 during `goodbye` (after "hours", then "no" at t=3) is
dropped the same way.

## Open questions (spec silent)

- **AMD `unknown` and AMD timeout.** In both cases the code greets the caller as a human, and
  on a timeout it records `amd: "unknown"`.
- **What counts as "the person speaks first".** During detection, low-confidence speech is
  ignored and does not mark the caller human, while a filler ("uh") does. A DTMF key also marks
  the caller human. The first utterance (for example a spoken PIN) is not used as an answer.
- **Wrong PINs and `max_retries`.** A wrong PIN also counts as a no-match re-prompt. With
  `max_retries=1`, the second wrong PIN hands off to `front_desk`, so three wrong PINs can never
  happen. With the default of 2, two silences followed by one wrong PIN also hand off.
- **Retries per step or per call.** The re-prompt count resets at each step (verify, menu, and
  again after "yes" in anything_else), so a caller can get `max_retries` re-prompts in each
  step, and can loop through hours/yes without limit.
- **Unverified hand-off.** After verify retries run out, an unverified caller is transferred to
  `front_desk`.
- **Front-desk fallback when the first target was `front_desk`.** For the agent choice or a
  retry hand-off, a failed front_desk transfer gives up at once rather than trying front_desk a
  second time.
- **Spoken PIN parsing.** "oh" and "o" map to 0, so "Oh, it's 1 2 3 4" reads as 01234 and is
  rejected. Number words like "twelve thirty-four" give no digits and count as a no-match.
- **Spoken menu digits.** Saying "one" or "1" at the menu is a no-match; only DTMF keys map to
  options.
- **Low-confidence or filler speech while listening.** It is ignored completely: it is neither an
  answer nor a no-match, and it does not reset the silence timer. Speech at exactly
  `conf == min_conf` counts as confident.
- **Caller hangup during voicemail, notice or transfer.** Each gives outcome `abandoned`. During
  `goodbye` or `transfer_failed`, the pending outcome is kept and `hung_up_by` is `caller`.
- **Error-code precedence.** A malformed line after `end` is recorded as `bad_json` or another
  parse code, not `after_end`. `out_of_order` is checked before `before_connect` and
  `dup_connect`.
- **Events after the call is over or in the wrong phase.** These are dropped without an error
  code: a beep during the menu, an `amd` after detection, or a hangup after the agent hung up.
- **Negative `t`.** It is recorded as `bad_t`. Equal timestamps are allowed.
- **Timer ties.** An event at exactly a wait deadline (AMD, beep, no-input, transfer) still
  counts. Speech at exactly the end of a prompt is not an interrupt.
- **Timers after the log ends.** Timers are not run past `end` (or the last event). A call that
  is still waiting is `incomplete`, or `no_answer` if it never connected.
- **Summary details.** A `hangup` row has an empty detail column. Times of 100 s or more widen
  the time column. There is no `errors:` block when there are no errors, and no trailing
  newline. The summary example in SPEC.md is reproduced exactly by a matching log.

# Review of call_flow.py against SPEC.md

Scope: only places where the code breaks something SPEC.md actually says. Every input below was run
against the current `call_flow.py`. No code was changed.

The example in SPEC.md reproduces exactly. This log gives the summary shown in the spec, character
for character: connect 0, amd human 1.0, user "1 2 3 4" 2.5, a bad line 4, user "billing" 3.5,
transfer busy 6.0, transfer answered 9.0, end 9.0.

## Findings (most severe first)

### 1. `run_call` crashes on an `amd` or `transfer` line whose field is a list or object

Spec: "Logs are messy: never crash; record bad lines as `(line_number, code)` with codes `bad_json`, `bad_t`, `bad_type`, `bad_field`, ..."

`_parse` runs `ev.get("result") not in AMD_RESULTS` and `ev.get("status") not in TRANSFER_STATUSES`
on a set. When the value is unhashable, that check raises `TypeError` before anything is recorded.

```
run_call(['{"t":0,"type":"connect"}', '{"t":1,"type":"amd","result":[]}'])
-> TypeError: unhashable type: 'list'
run_call(['{"t":0,"type":"connect"}', '{"t":1,"type":"amd","result":{}}'])
-> TypeError: unhashable type: 'dict'
run_call(['{"t":1,"type":"transfer","status":["x"]}'])
-> TypeError: unhashable type: 'list'
```

The spec expects these to be recorded as `(2, "bad_field")` (or `(1, "bad_field")`), with the call
going on.

### 2. `run_call` crashes on a very large integer `t` or `conf`

Spec: the same sentence: "Logs are messy: never crash; record bad lines as `(line_number, code)` ..."

`_num` calls `math.isfinite(value)` on a JSON integer. If the integer is too large for a float,
that raises `OverflowError`.

```
run_call(['{"t":1' + '0'*400 + ',"type":"connect"}'])
-> OverflowError: int too large to convert to float
run_call(['{"t":0,"type":"connect"}',
          '{"t":1,"type":"user","text":"hi","conf":1' + '0'*400 + '}'])
-> OverflowError: int too large to convert to float
```

The spec expects these lines to be recorded (`bad_t` and `bad_field`), not to raise.

### 3. Silence after the `hours` prompt ends the call instead of re-prompting

Spec: "On silence (`no_input` after a prompt) or no match, re-prompt; after `max_retries` re-prompts, hand off to `front_desk`."

`hours` is a prompt. After it, a silence of `no_input` takes the agent straight to `goodbye` with
outcome `completed`. It does not re-prompt (`retry_menu`), and it does not hand off.

```
connect 0, amd human 1, user "1234" 3.5, user "hours" 6, end 30   (defaults)
-> actions: say greet_verify 1.0, say menu 3.5, say hours 6.0, say goodbye 13.0, hangup 15.0
   outcome: completed, retries: 0
```

The spec rule gives `retry_menu` at 13.0, counted in `retries`. That is not what the code does.

### 4. A rejected `stray_transfer` line still moves the clock, so the code records a silence the caller never had

Spec: the same sentence: "On silence (`no_input` after a prompt) or no match, re-prompt; ..."

`handle` calls `advance(t)` before it checks for `stray_transfer`. A stray line rejected at a late
`t` therefore still fires every timer up to that `t`. It does not update `last_t`, so a real event
with an earlier time is still accepted after those timers have fired.

```
connect 0, amd human 1, transfer busy 10 (-> stray_transfer), user "1234" 5, end 12
-> actions: say greet_verify 1.0, say retry_verify 8.0, say menu 5.0, say retry_menu 12.0
   retries: 2, errors: [(3, "stray_transfer")]
Same log without the stray line:
-> actions: say greet_verify 1.0, say menu 5.0, say retry_menu 12.0, retries: 1
```

The caller gave the PIN at 5.0. That is 2 s after `greet_verify` ended, well inside `no_input`, so
there was no silence. Yet a silence re-prompt (`retry_verify` at 8.0) is recorded and counted, and
the action list goes back in time (8.0, then 5.0). The only cause is a line that was itself
recorded as bad.

## Open questions (spec silent)

- **Retry budget.** It is not said whether `max_retries` applies per step or per call. The code
  resets it per step. For example, two no-matches in verify, then the right PIN, then three
  no-matches in the menu give 4 re-prompts (`retries: 4`) before the hand-off to `front_desk`.
- **A failed transfer that was already to `front_desk`.** This covers the agent choice (key 0) and
  the hand-off after retries. The code tries `front_desk` a second time before giving up
  (transfer front_desk 8.0, busy, transfer front_desk 8.5, busy, then `transfer_failed`).
- **Input during `transfer_notice`, `goodbye`, `transfer_failed` or `voicemail`.** The code
  ignores it: no interrupt, and the prompt is not cut. Example: user "wait, hours please" at 6.5,
  during `transfer_notice` (6.0 to 8.0), leaves `interrupts: []`.
- **What counts as "speaks first" in detect.** Fillers ("uh"), low-confidence speech and DTMF
  keys before the AMD result all make the caller human. That input is used only for detection.
- **AMD.** When AMD times out, the code takes the human path with `amd: "unknown"`. An AMD result
  of `unknown` also takes the human path.
- **No beep within `beep_timeout`.** The code leaves the voicemail at the deadline anyway.
- **`leave_voicemail` off.** The agent hangs up at the moment of the AMD result, without waiting
  for the beep. Step `vm` is not entered (`steps: ["detect"]`).
- **Wrong PIN.** A wrong PIN re-prompts with `retry_verify`. It is not counted in `retries` and
  does not use the re-prompt budget.
- **Caller hangup during voicemail, `transfer_notice` or a transfer.** The outcome is `abandoned`.
- **Low-confidence speech and fillers after a prompt ends.** They are ignored everywhere and the
  silence timer keeps running, rather than counting as a no match. `conf == min_conf` is accepted.
- **Field validation.** `conf` outside 0..1, a `digit` given as a number (e.g. `5`), keys A-D and
  negative `t` are all `bad_field` or `bad_t`.
- **Error precedence and coverage.**
  - Precedence: `after_end` is checked before `out_of_order`, which is checked before
    `before_connect`.
  - An `end` before any connect is not `before_connect`.
  - Events after the call has finished but before `end` are dropped with no error code.
- **Timing edges.**
  - An event at exactly a deadline wins over the timer.
  - Without an `end` line, no timer fires after the last event. `ended_at` is then the last
    accepted event's time.
- **Matching.**
  - Menu phrases that name two choices ("a person about my bill") are a no match.
  - The PIN length follows the `pin` argument, not a fixed 4.
- **`summary` layout beyond the example.**
  - The `errors:` block is left out when there are no errors.
  - A `hangup` row has an empty detail.
  - Missing values print `-`.
  - Times of 100 s or more widen the `t` column.

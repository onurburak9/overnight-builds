# Spec: call_flow (full spec; builders never see this file)

A Python 3 module `call_flow.py` (standard library only) that replays the event log of one phone
call handled by a voice agent and returns what the agent did and how the call ended. The agent
detects answering machines, verifies the caller with a 4-digit PIN, runs a small menu, transfers to
human queues with one fallback, handles barge-in, re-prompts on silence, and survives messy logs.

## API

- **A1** `run_call(lines, amd_timeout=3.0, beep_timeout=5.0, no_input=5.0, max_retries=2,
  min_conf=0.6, prompt_len=2.0, vm_len=12.0, transfer_timeout=20.0, pin="1234",
  leave_voicemail=True) -> dict`. `lines` is a list of strings, one JSON object per line.
- **A2** `summary(result) -> str` formats a result of `run_call` (clause O).
- **A3** `run_call` never raises on any list of strings.

## Log lines

- **L1** Lines are numbered from 1, counting every line. A line that is empty after stripping
  whitespace, or whose stripped text starts with `#`, is skipped silently.
- **L2** Every other line is checked in this order; the first failing check records
  `(line_number, code)` in `errors` (a tuple) and the line is skipped:
  1. `after_end`: the call is already over (clause H4) or an `end` event was seen. This applies to
     any line, even one that is not valid JSON.
  2. `bad_json`: not valid JSON, or not a JSON object.
  3. `bad_t`: `t` missing, not a number (a bool is not a number), not finite as a float (an integer too large for a float counts as not finite), or negative.
  4. `bad_type`: `type` missing or not one of `connect`, `amd`, `beep`, `user`, `dtmf`,
     `transfer`, `hangup`, `end`.
  5. `bad_field`: `amd.result` not one of `human`, `machine`, `unknown`; `user.text` not a string;
     `user.conf` present and not a number in [0, 1]; `dtmf.digit` not a one-character string from
     `0123456789*#`; `transfer.status` not one of `answered`, `busy`, `no_answer`, `failed`.
  6. `out_of_order`: `t` is less than the `t` of the last event that passed checks 1-5 and 6
     (equal is fine).
- **L3** Events that pass L2 are processed in order (clause K). Unknown extra fields are ignored.
  `user.conf` defaults to 1.0.

## Clock and timers

- **K1** All decisions happen at event times or timer deadlines. Processing takes no time.
- **K2** At most one timer is pending: the AMD timer, the beep timer, the no-input timer or the
  transfer timer. Setting a timer replaces the pending one.
- **K3** Before an event at time `t` is processed, every pending timer whose deadline is strictly
  before `t` fires, in deadline order (a firing may set a new timer, which may fire too). An event
  at exactly a deadline is processed first, and usually cancels that timer.
- **K4** An `end` event at `t` fires timers with deadline at or before `t` (inclusive), then ends
  the log (clause H3).
- **K5** Every time in the result (`actions`, `interrupts`, `ended_at`) is rounded with
  `round(x, 3)`.

## Before connect

- **B1** Until a `connect` event, the call is not connected. `hangup` then ends the call with
  outcome `no_answer`, `hung_up_by` `"caller"`, `ended_at` = its `t`. `end`, or running out of lines,
  gives `no_answer` with `ended_at` None and `hung_up_by` None. Any other event is recorded as
  `before_connect` and ignored.
- **B2** A second `connect` after the call connected is recorded as `dup_connect` and ignored
  (after timers fire, and after the `after_end` check).

## Detection (step `detect`)

- **D1** On `connect` at `t0`, enter step `detect` and set the AMD timer to `t0 + amd_timeout`.
- **D2** `amd` with result `human` or `unknown`: set `amd` to that result and start verification
  at the event time (clause P1).
- **D3** `amd` with result `machine`: start the voicemail branch without a beep heard (clause V1).
- **D4** AMD timer fires: set `amd` to `"unknown"` and start verification at the deadline.
- **D5** A `beep` during `detect`: start the voicemail branch with the beep heard.
- **D6** A `user` event with `conf >= min_conf` (any text, fillers included), or any `dtmf`,
  during `detect`: set `amd` to `"human"` and start verification at its time. The utterance or
  digit is not used as input. A `user` event with `conf < min_conf` is ignored.
- **D7** `amd` events outside `detect` are ignored (no error).

## Voicemail

- **V1** Starting the voicemail branch sets `amd` to `"machine"`. If `leave_voicemail` is False,
  the agent hangs up at once (an action `hangup` at the current time): outcome `voicemail_skipped`.
  Otherwise, if the beep was heard, the message starts now (V2); if not, enter step `vm` and set the
  beep timer to now + `beep_timeout`.
- **V2** Leaving the message at time `t`: action `say` with prompt `voicemail` at `t`, action
  `hangup` at `t + vm_len`; outcome `voicemail_left`, `ended_at` `t + vm_len`, `hung_up_by`
  `"agent"`. The call is over from `t` (later lines are `after_end`).
- **V3** In step `vm`: a `beep` starts the message at its time; the beep timer starts it at the
  deadline; `user` and `dtmf` events are ignored; a caller `hangup` gives outcome
  `voicemail_skipped`.
- **V4** Late beep: a `beep` during step `verify` when `amd` is `"unknown"` and the caller has not
  yet given any input in `verify` (no `user` or `dtmf` event was processed there; ignored events do
  not count) starts the voicemail branch with the beep heard. The agent's prompt simply stops; this
  is not an interrupt. Any other `beep` outside `detect` and `vm` is ignored.

## Speech and barge-in

- **S1** A prompt `say` at `t` plays for `prompt_len` seconds (the voicemail message for `vm_len`).
  Only one prompt plays at a time; a new prompt always starts at the time it is said.
- **S2** In steps `verify`, `menu` and `anything_else`, the agent is speaking at time `t` when
  `t` is before the end of the current prompt (`t < end`; at exactly the end it has finished).
- **S3** A `user` event while the agent is speaking is ignored entirely (no retry, no interrupt,
  does not count as input) when its `conf < min_conf` or it is a filler: after normalization
  (clause M2) every word is one of `uh um hmm mhm yeah ok okay right`, or there are no words.
- **S4** Any other `user` event, and every `dtmf` event, in those steps while the agent is speaking
  is a barge-in: append `{"t": t, "prompt": <the prompt playing>}` to `interrupts`, the prompt stops
  at `t`, and the event is processed normally.
- **S5** Outside speech, fillers and low-confidence `user` events are processed normally (they are
  no-matches, clause N2).

## No-input and retries

- **N1** Each prompt said in `verify`, `menu` or `anything_else` sets the no-input timer to the
  prompt's end + `no_input`. A processed `user` or `dtmf` event in those steps cancels it (the
  handling usually says a new prompt, which sets it again).
- **N2** A miss is: the no-input timer firing (except as N4 and P6 say), a `user` event with
  `conf < min_conf` outside speech, an utterance with no match (P2, M3), or an unmapped DTMF key in
  the menu (M4). Each miss adds 1 to `retries` and to the step's miss count. If the step's miss
  count is now greater than `max_retries`, escalate: transfer to `front_desk` (clause T1).
  Otherwise say `retry_verify` in `verify` and `retry_menu` in `menu` and `anything_else`.
- **N3** The step's miss count resets to 0 on entering a step and on any recognized input (a PIN
  attempt in `verify`; an intent in `menu` / `anything_else`).
- **N4** In `anything_else`, the no-input timer firing is not a miss: the agent says `goodbye` and
  hangs up (outcome `completed`).

## Verification (step `verify`)

- **P1** Starting verification at `t`: enter step `verify` and say `greet_verify` at `t`.
- **P2** A processed `user` event: clear the DTMF buffer; take its digits in order (each character
  `0`-`9`, and each word `zero` ... `nine`, case-insensitive). Exactly 4 digits is a PIN attempt;
  anything else is a miss.
- **P3** `dtmf` `0`-`9` appends to the DTMF buffer (`0` is a digit here, not an escape). When the
  buffer has 4 digits, it is a PIN attempt. Otherwise the no-input timer is set to the key's time +
  `no_input`. `#` submits the buffer as it is (even empty) as a PIN attempt. `*` repeats the last
  prompt (P7).
- **P4** A PIN attempt clears the buffer. If it equals `pin`, set `verified` True, enter step
  `menu` and say `menu`. If not, it is a wrong attempt: after the third wrong attempt in the call,
  say `goodbye` and hang up at its end (outcome `verify_failed`); before that, say `retry_verify`.
  Wrong attempts are not misses.
- **P5** Correct and wrong PIN attempts are both recognized input (N3).
- **P6** If the no-input timer fires while the DTMF buffer is not empty, that is a PIN attempt with
  the buffer (usually wrong), not a miss.
- **P7** `*` (in any of the three steps) says again the last prompt said in those steps
  (`greet_verify`, `retry_verify`, `menu`, `retry_menu` or `hours`), restarting the no-input timer.
  It is neither a miss nor recognized input, and it keeps the DTMF buffer.

## Menu (steps `menu` and `anything_else`)

- **M1** Intents, checked in this order, first match wins: `agent`: agent, human, person,
  representative, operator; `cancel`: cancel, close my account, quit; `billing`: bill, billing,
  charge, payment, invoice; `hours`: hours, open, close; `done`: no, bye, goodbye, that's all,
  nothing. In `anything_else` only, `yes` is checked last.
- **M2** Normalization: lowercase; every character other than `a`-`z`, `0`-`9`, apostrophe and
  space becomes a space; collapse runs of spaces. A keyword (or phrase) matches when it appears as
  whole words: `" " + keyword + " "` is in `" " + normalized + " "`. So `bills` matches nothing.
- **M3** No intent is a miss (N2).
- **M4** DTMF: `1` billing, `2` cancel, `3` hours, `0` agent, `*` repeat (P7); any other key is a
  miss.
- **M5** `agent` transfers to `front_desk`, `cancel` to `retention`, `billing` to `billing`
  (clause T1).
- **M6** `hours`: say `hours` (which ends by asking "anything else?"). From `menu` this enters step
  `anything_else`; in `anything_else` it stays there.
- **M7** `done`: say `goodbye` and hang up at its end; outcome `completed`.
- **M8** `yes` (only in `anything_else`): enter step `menu` and say `menu`.

## Transfer (step `transfer`)

- **T1** Transfer to queue `q` at `t`: enter step `transfer`, say `transfer_notice` at `t`, then
  action `{"t": t + prompt_len, "do": "transfer", "to": q}`; set the transfer timer to
  `t + prompt_len + transfer_timeout`.
- **T2** In step `transfer`, `user`, `dtmf` and `beep` events are ignored.
- **T3** A `transfer` event is valid only in step `transfer` at or after the time of the latest
  transfer action; otherwise it is recorded as `stray_transfer` and ignored.
- **T4** Status `answered`: outcome `transferred`, `transferred_to` the queue, `ended_at` its time,
  `hung_up_by` None. The call is over.
- **T5** Status `busy`, `no_answer`, `failed`, or the transfer timer firing (treated as
  `no_answer` at the deadline): if the queue was not `front_desk` and no fallback was used yet,
  transfer at once to `front_desk` (action `transfer` at that time, no notice prompt) and set the
  timer to that time + `transfer_timeout`. Otherwise say `transfer_failed` and hang up at its end:
  outcome `transfer_failed`, `transferred_to` None.

## Hang-ups and the end of the log

- **H1** The agent hangs up with action `{"t": ..., "do": "hangup"}`; `hung_up_by` `"agent"`,
  `ended_at` the hangup time. When the hangup follows a prompt, the prompt is said at the decision
  time and the hangup comes at its end.
- **H2** A caller `hangup` (after connect, call not over): outcome `abandoned` (`voicemail_skipped`
  in step `vm`), `hung_up_by` `"caller"`, `ended_at` its time.
- **H3** An `end` event, or running out of lines, with the call not over: outcome `incomplete`
  (`no_answer` if never connected), `ended_at` None, `hung_up_by` None.
- **H4** The call is over as soon as the agent decides to hang up (even if the hangup action is
  later), a transfer is answered, or the caller hangs up. Later lines are `after_end`.

## Result

- **R1** `run_call` returns a dict with exactly these keys: `outcome`, `ended_at`, `hung_up_by`,
  `amd` (None until known), `verified` (bool), `transferred_to`, `steps` (each step name in the
  order entered, a re-entry appended again; `anything_else` staying in `anything_else` is not a
  new entry), `actions` (dicts `{"t", "do": "say", "prompt"}`, `{"t", "do": "transfer", "to"}`,
  `{"t", "do": "hangup"}`, in the order decided), `interrupts`, `retries` (int), `errors`.
- **R2** Outcomes: `completed`, `transferred`, `transfer_failed`, `verify_failed`,
  `voicemail_left`, `voicemail_skipped`, `abandoned`, `no_answer`, `incomplete`.

## Summary text

- **O1** `summary(result)` returns lines joined by `"\n"` (no trailing newline), each line with
  trailing spaces removed:
  ```
  CALL SUMMARY
  outcome: <outcome>[ -> <transferred_to>]
  amd: <amd or ->  verified: <yes|no>  retries: <n>  interrupts: <n>  errors: <n>
  ended: <ended_at as %.3f or ->  by: <hung_up_by or ->
       t  action    detail
  ```
  then one line per action: `f"{t:6.3f}  {do:<8s}  {detail}"` where detail is the prompt, the
  queue, or empty for a hangup; then, if there are errors, `errors:` and one line per error
  `  line <n>: <code>`.

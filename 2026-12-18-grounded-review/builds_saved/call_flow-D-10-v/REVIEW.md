# Review of call_flow.py against SPEC.md

Scope: only SPEC.md and call_flow.py were read. Every input below was run against the module
as it stands. The `summary` example from SPEC.md is reproduced exactly by the log
`connect@0, amd human@1.0, user "1234"@2.5, {oops, user "billing"@3.5, transfer busy@6.0,
transfer answered@9.0`.

## Contradictions (most severe first)

### 1. A huge integer in `t` or `conf` crashes `run_call`

SPEC.md: "Logs are messy: never crash; record bad lines as `(line_number, code)` ..."

`_num()` calls `math.isfinite(x)` on a JSON integer. For an integer too large for a float, that
raises `OverflowError` instead of returning False, and nothing catches it.

- `['{"t":0,"type":"connect"}', '{"t":999...9,"type":"end"}']` (400 nines) raises
  `OverflowError: int too large to convert to float`. You would expect `(2, "bad_t")`.
- `['{"t":0,"type":"connect"}', '{"t":1,"type":"user","text":"hi","conf":999...9}']` (400 nines)
  raises the same error. You would expect `(2, "bad_field")`.

### 2. A non-hashable `result` or `status` crashes `run_call`

SPEC.md: "Logs are messy: never crash; record bad lines as `(line_number, code)` ..."

`_validate()` runs `ev.get("result") not in AMD_RESULTS` and `ev.get("status") not in
TRANSFER_STATUSES` without checking the type first. A list or dict there raises `TypeError`.

- `['{"t":0,"type":"connect"}', '{"t":1,"type":"amd","result":[]}']` raises
  `TypeError: unhashable type: 'list'`. You would expect `(2, "bad_field")`.
- `['{"t":0,"type":"connect"}', '{"t":1,"type":"transfer","status":{}}']` raises
  `TypeError: unhashable type: 'dict'`. You would expect a recorded error, not a crash.

### 3. Silence after the `hours` prompt ends the call instead of re-prompting

SPEC.md: "On silence (`no_input` after a prompt) or no match, re-prompt; after `max_retries`
re-prompts, hand off to `front_desk`."

In step `anything_else`, a `no_input` timeout runs `close(t, "goodbye", "completed")`. It does
not re-prompt and it does not count a retry.

- Input: `connect@0, amd human@1, user "1234"@3, user "hours"@5, end@30`.
- Result: `say hours@5.0`, then `say goodbye@12.0`, then `hangup@14.0`, with outcome `completed`
  and `retries: 0`. Per the sentence above, silence after the `hours` prompt should re-prompt.

Severity note: SPEC.md's prompt list has no dedicated re-prompt for `anything_else`. The code
already uses `retry_menu` for unmatched input in that step, so `retry_menu` is the natural
re-prompt for silence too. What to say there is open, but ending the call contradicts the
general rule.

## Open questions (spec silent)

- Whether a wrong PIN counts toward `max_retries` and `retries`. The code re-prompts with
  `retry_verify` after a wrong PIN but counts it only toward the three-wrong-PINs limit.
- Whether partial keyed digits followed by silence count as silence or as a PIN attempt. The
  code treats them as a wrong PIN attempt.
- Whether `max_retries` counts per step or per call. The counter resets on each step change,
  including `anything_else` -> `menu` after unmatched input. So a caller who alternates
  unmatched input with "hours" never reaches the hand-off.
- Whether "try `front_desk` once" also applies when the failed transfer was already to
  `front_desk` (the agent choice, or the retries hand-off). The code gives up at once.
- Whether keying a digit during `detect` (before AMD) means human. SPEC.md only says "speaks
  first". The code treats DTMF as human.
- Whether low-confidence speech during `detect` counts as speaking first. The code ignores it.
- Which prompts can be talked over. The code ignores input during `goodbye`,
  `transfer_notice`, `transfer_failed` and `voicemail` and records no interrupt for them.
- Whether low-confidence speech after a prompt counts as no match. The code re-prompts.
- What happens when AMD says `unknown` or times out. The code greets as human and records
  `amd: unknown` on timeout.
- Which error code wins when more than one applies. A malformed line after `end` gets its
  `bad_*` code, not `after_end`. A `before_connect` line still moves the clock forward, so a
  later, earlier-timed `connect` is rejected as `out_of_order`, and an `end` before `connect`
  gets no error code.
- Events after the call has ended but before `end` (for example speech after a hangup) are
  dropped without an error code.
- What outcome applies when the caller hangs up during a closing prompt. The code keeps
  `completed`, `verify_failed` or `transfer_failed`, but turns `voicemail_left` into
  `abandoned`.
- Which values are valid. The code rejects negative `t`, `conf` outside [0, 1], and the DTMF
  keys A-D.
- How the summary header should look for outcomes other than `transferred`, and how to lay out
  times of 100 s or more, which overflow the 6-character column.

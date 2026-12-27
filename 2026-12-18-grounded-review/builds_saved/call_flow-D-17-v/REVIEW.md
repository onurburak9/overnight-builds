# Review of call_flow.py against SPEC.md

Scope: only SPEC.md and call_flow.py were read. The worked example in SPEC.md was replayed
(connect 0.0, amd human 1.0, comment, bad JSON on line 4, user "1234" 2.5, dtmf "1" 3.5,
transfer busy 6.0, transfer answered 9.0) and `summary()` printed exactly the layout SPEC.md shows.
The findings below are the places where the code goes against something SPEC.md says, most severe first.

## Findings (contradictions)

### 1. A whole number too large for a float in `t` or `conf` crashes `run_call`

SPEC.md: "Logs are messy: never crash; record bad lines as `(line_number, code)` ..."

`_num()` calls `math.isfinite(x)` on any int. If the int is too large to fit in a float, Python
raises `OverflowError`, and nothing catches it.

- Input: `run_call(['{"t": 111...1 (400 ones), "type": "connect"}'])`
  -> `OverflowError: int too large to convert to float`
- Input: `run_call(['{"t":0,"type":"connect"}', '{"t":1,"type":"user","text":"hi","conf":111...1 (400 ones)}'])`
  -> same `OverflowError`

The spec expects the line to be recorded (probably `bad_t` or `bad_field`) and the run to go on.

### 2. A list or object as the `amd` `result` or the `transfer` `status` crashes `run_call`

SPEC.md: "Logs are messy: never crash; record bad lines as `(line_number, code)` with codes ...
`bad_field` ..."

`_validate()` tests `ev.get("result") not in AMD_RESULTS` and `ev.get("status") not in
TRANSFER_STATUSES` without first checking that the value is a string. When the value is a list or
a dict, the membership test against a set raises `TypeError: unhashable type`.

- Input: `run_call(['{"t":0,"type":"connect"}', '{"t":1,"type":"amd","result":[]}'])`
  -> `TypeError: unhashable type: 'list'`
- Input: `run_call(['{"t":0,"type":"connect"}', '{"t":1,"type":"transfer","status":{}}'])`
  -> `TypeError: unhashable type: 'dict'`

The spec expects `(2, "bad_field")` and no crash.

### 3. Silence after the `hours` prompt ends the call instead of re-prompting

SPEC.md: "On silence (`no_input` after a prompt) or no match, re-prompt; after `max_retries`
re-prompts, hand off to `front_desk`."

In step `anything_else`, the `no_input` timer goes to `decide_and_close(..., "completed",
"goodbye")`. The agent re-prompts nobody, `retries` does not grow, and there is no handoff after
`max_retries`. A no-match in the same step does re-prompt (it says `retry_menu`), so silence and
no-match are handled differently, although the sentence above treats them the same way.

- Input: connect 0, amd human 0.5, dtmf 1/2/3/4 at 3.0-3.3, dtmf "3" at 6.0, end 40.
  -> actions: `hours` at 6.0, `goodbye` at 13.0, hangup at 15.0; outcome `completed`, retries 0.
  No `retry_menu` (or other re-prompt) follows the silence at 13.0.

(This is the least clear-cut finding. SPEC.md names no re-prompt for `anything_else`, and
`completed` is a listed outcome. But the silence rule in SPEC.md has no exception for this step.)

## Open questions (spec silent)

- Whether a wrong PIN counts as a "no match" re-prompt. Today a wrong PIN says `retry_verify` but
  does not add to `retries` or count towards `max_retries`. Only silence and non-digit speech do.
  So two wrong PINs plus three silences give `retries: 2` and a handoff.
- Whether `max_retries` is per step or per call. The code resets the count when verify passes,
  when a menu choice is made and when "yes" returns to the menu. So a call can have more than
  `max_retries` re-prompts in total without a handoff.
- "If a transfer fails, try `front_desk` once before giving up" when the failed transfer was
  already to `front_desk` (the agent choice, or the handoff after retries). The code gives up at
  once and does not try `front_desk` again.
- What happens when no beep comes within `beep_timeout`. The code leaves the voicemail anyway at
  the deadline.
- What happens when the AMD times out, or reports `unknown`. The code records `amd: "unknown"`
  for a timeout and treats both as a human.
- Whether a DTMF key during `detect` means human. The spec only says "if the person speaks first".
- Whether a caller can barge in on `transfer_notice`, `goodbye`, `transfer_failed` or
  `voicemail`. The code ignores speech and keys during those prompts and records no interrupt.
- What low-confidence speech does when no prompt is playing. The code treats it as a no-match and
  re-prompts.
- What a silence does while a partial keyed PIN is in the buffer. The code checks the partial
  digits as a PIN, so the silence counts as a wrong PIN.
- Which error code wins when a line breaks more than one rule. Field checks run first, then
  `after_end`, `out_of_order`, `before_connect` and so on. Also which code a valid JSON value that
  is not an object gets (the code gives `bad_json`), and whether a negative `t` is `bad_t` (the
  code says it is).
- Whether events that come after the call has ended, but before `end`, should be flagged. The code
  ignores them without an error, except for `dup_connect` and `stray_transfer`.
- How an outcome holds when the caller hangs up during a final prompt or during the voicemail. The
  code keeps the outcome already decided (for example `voicemail_left`, `completed`) and sets
  `hung_up_by: "caller"`.
- Keyword choices for spoken menu intents. For example "close my account" maps to `hours`, and the
  first keyword in the sentence wins.
- What `transfer_timeout` should do. The code treats it as `no_answer`, which then triggers the
  `front_desk` fallback.
- How `summary` lays out times of 100 s or more. The column widens past 6 characters.

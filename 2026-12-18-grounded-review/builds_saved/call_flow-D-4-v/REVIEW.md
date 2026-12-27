# Review of call_flow.py against SPEC.md

Scope: only SPEC.md and call_flow.py. No code changed. Findings come first, most severe first.
Every input below was run against the module. The summary example in SPEC.md reproduces exactly
(connect 0, amd human 1, "1234" at 2.5, a bad line 4, "billing" at 3.5, busy at 6, answered at 9).

## Contradictions

### 1. A huge integer `t` or `conf` crashes `run_call`

SPEC.md: "Logs are messy: never crash; record bad lines as `(line_number, code)` ..."

`_validate` calls `math.isfinite()` on any int. An int bigger than a float can hold raises
`OverflowError: int too large to convert to float`, and the error propagates out of `run_call`.

- `run_call(['{"t": 1' + '0'*400 + ', "type": "connect"}'])` raises OverflowError. It should
  record the line as an error.
- `run_call(['{"t":0,"type":"connect"}', '{"t":1,"type":"user","text":"hi","conf":1' + '0'*400 + '}'])`
  raises OverflowError in the same way.

(A random fuzz of 20,000 mixed logs with ordinary bad values found no other crash.)

### 2. Silence after the `hours` prompt ends the call instead of re-prompting

SPEC.md: "On silence (`no_input` after a prompt) or no match, re-prompt; after `max_retries`
re-prompts, hand off to `front_desk`."

After `hours`, the code waits for input (step `anything_else`; a no-match there does re-prompt with
`retry_menu`). Silence, though, goes straight to `goodbye` and hangs up with outcome `completed`.
That is no re-prompt and no hand-off.

Input: connect 0, amd human 1, dtmf 1,2,3,4 at 2.0-2.3, dtmf "3" at 3, end 30.
Output: `hours` 3.0, then `goodbye` 10.0, `hangup` 12.0, outcome `completed`, retries 0.
(Severity is low: SPEC.md never describes what follows `hours`. But the re-prompt rule is stated
without exceptions, and the code itself treats this step as one that listens.)

## Open questions (spec silent)

- **Do wrong-PIN re-prompts count toward `max_retries`?** In the code they count only toward the
  three-wrong-PIN limit. With the default max_retries=2, two wrong PINs and then silence give four
  `retry_verify` prompts before the hand-off (`retries: 4`).
- **A failed transfer that was already to `front_desk`** (an agent request, or the hand-off after
  retries) gives up at once, without another `front_desk` attempt.
- **Talking over prompts that don't listen** (`transfer_notice`, `goodbye`, `transfer_failed`,
  `voicemail`): it is ignored and records no interrupt.
- **Key presses over a prompt** count as interrupts.
- **Low-confidence speech outside a prompt** is a no-match and re-prompts. Filler outside a prompt
  is ignored. A `conf` exactly equal to `min_conf` counts as confident.
- **Ties at a deadline:** an event at exactly the AMD, beep, no-input or transfer deadline wins.
  Prompts end over `[start, start+prompt_len)`.
- **AMD:** a timeout, or `result: unknown`, takes the human path. Any speech during detection
  counts as human, even "uh" or low confidence, and its content is thrown away. A key press during
  detection is ignored. AMD or beep events in the wrong step are ignored.
- **`leave_voicemail` off:** the agent hangs up at the AMD time, and no `vm` step is recorded.
- **Hang-ups:** a caller hang-up during voicemail, a transfer notice or a pending transfer gives
  `abandoned`. During `anything_else` it gives `completed`. After a closing prompt it keeps that
  prompt's outcome.
- **Spoken PIN:** every digit in the utterance is joined together ("2 kids, 1234" becomes 21234).
  A partial PIN, a partial keyed buffer at a timeout, or `#` all count as a wrong-PIN attempt.
  `*` clears the buffer. `#` with an empty buffer is a no-match.
- **`anything_else` replies:** yes goes back to the menu, no says goodbye, and a menu choice is
  taken directly. The menu matches words with no regard for negation ("don't cancel" means cancel).
- **Which error code wins:** validation codes win over `after_end`, `out_of_order` and
  `before_connect`. An `end` before `connect` is not `before_connect`. Events after the call has
  finished are ignored without an error, except `transfer` (`stray_transfer`). `ended_at` for
  `no_answer` or `incomplete` is the `end` time, or else the last good event's time.
- **Summary layout:** a time of 100 s or more is wider than the 6-character column.

# Review of call_flow.py against SPEC.md

Scope: only SPEC.md and call_flow.py were read. Inputs below were run against the module as it stands.
The summary example in SPEC.md was reproduced exactly (log: connect 0, amd human 1.0, user "1234" 2.5,
a bad JSON line 4, user "billing" 3.5, transfer busy 6.0, transfer answered 9.0), so the layout matches.

## Contradictions (most severe first)

### 1. A large integer `t` or `conf` crashes `run_call`

SPEC.md: "Logs are messy: never crash; record bad lines as `(line_number, code)` ..."

`_is_num` calls `math.isfinite(x)` on a Python int, which raises `OverflowError` once the int is too
large for a float. `json.loads` returns such ints from valid JSON, so the exception escapes `run_call`.

- Input: `run_call(['{"t": ' + '9'*400 + ', "type": "connect"}'])`
  -> `OverflowError: int too large to convert to float` (expected: a recorded `bad_t`, or the line accepted).
- Input: `run_call(['{"t":0,"type":"connect"}', '{"t":1,"type":"user","text":"hi","conf":' + '9'*400 + '}'])`
  -> same `OverflowError` (expected: `bad_field`).

### 2. Silence after the `hours` prompt ends the call instead of re-prompting

SPEC.md: "On silence (`no_input` after a prompt) or no match, re-prompt; after `max_retries`
re-prompts, hand off to `front_desk`."

After `hours` (step `anything_else`), the `no_input` timer goes straight to `goodbye` and an agent
hang-up with outcome `completed`; no re-prompt is played and `retries` stays 0. (No match in the same
step does re-prompt with `retry_menu`, so only silence is affected.) SPEC.md does not describe the
`anything_else` step itself, but the sentence above is stated for silence after any prompt, and
`hours` is listed as a prompt.

- Input: connect 0; amd human 0.5; dtmf 1, 2, 3, 4 at 1.0-1.3; dtmf "3" at 2.0; end 30.
  Actions: `say hours` 2.0, `say goodbye` 9.0, `hangup` 11.0; outcome `completed`, retries 0.

## Open questions (spec silent)

- What an AMD timeout or an `amd` result of `unknown` should do (code treats both as human, `amd: "unknown"`).
- Whether a keypress before AMD counts as "the person speaks first" (code: yes, `amd: "human"`), and
  whether that first utterance should be used as an answer (code discards it and greets).
- Whether `amd` or `beep` events arriving after the human path has started should change anything (code ignores them).
- Whether a wrong PIN counts as a re-prompt toward `max_retries` (code: no; only silence/no match count).
- Whether `max_retries` is per step or per call (code: per step; a call can have 2 verify and 2 menu
  re-prompts, `retries: 4`, before the hand-off).
- "Try `front_desk` once before giving up" when the failed transfer was already to `front_desk`
  (agent choice or retry hand-off): code gives up at once with `transfer_failed`.
- Low-confidence speech after a prompt has finished (code: treated as no match and re-prompts) and
  fillers after a prompt (code: ignored, the silence timer keeps running).
- Whether the caller can talk over `transfer_notice`, `goodbye`, `transfer_failed` or `voicemail`
  (code: input there is ignored and not recorded as an interrupt).
- Outcome when the far end hangs up during the voicemail (code: `abandoned`) or during
  `goodbye`/`transfer_failed` (code keeps `completed`/`verify_failed`/`transfer_failed`, `by: caller`).
- Partial keyed PIN followed by silence (code: submitted as a wrong PIN); `*` clears keys, `#` submits.
- Spoken PINs: which words count as digits (code: digits and "zero".."nine"; "oh", "twelve" are no match).
- Yes/no wording in `anything_else` (code: "yes" re-plays `menu`, "no"/"bye" etc. say `goodbye`, `completed`).
- `leave_voicemail=False`: steps stay `["detect"]` (no `vm` step), immediate agent hang-up.
- Which code wins when a line has several faults (code order: bad_json, bad_t, bad_type, bad_field,
  then after_end, out_of_order, dup_connect, before_connect, stray_transfer).
- Events after the call is over (other than `transfer`) are ignored without an error; `end` before
  `connect` is not `before_connect`; outcome `no_answer` whenever no `connect` is seen.
- An integer with more than 4300 digits is rejected by `json.loads` itself and recorded as `bad_json`, not `bad_t`.
- DTMF `A`-`D` are rejected as `bad_field`; negative `t` is `bad_t`.

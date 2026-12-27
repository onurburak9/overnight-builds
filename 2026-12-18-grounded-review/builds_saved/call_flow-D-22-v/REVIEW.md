# Review of call_flow.py against SPEC.md

Scope: SPEC.md and call_flow.py only. No code was changed. Every input below was run against the
current module. Logs are written as one JSON object per line, and `C` = `{"t":0,"type":"connect"}`,
`H` = `{"t":0.5,"type":"amd","result":"human"}`.

## Contradictions (most severe first)

### 1. A large integer `t` or `conf` crashes `run_call`

Spec: "Logs are messy: never crash; record bad lines as `(line_number, code)` ..."

`_num()` calls `math.isfinite(x)` on any int. A JSON integer too big for a float raises
`OverflowError: int too large to convert to float`, and nothing catches it.

- `lines = [C, '{"t": 999...9 (400 nines), "type": "connect"}', '{"t":5,"type":"end"}']`
  -> `OverflowError`. The spec expects a recorded `(2, "bad_t")` (or another code) and a result.
- `lines = [C, '{"t":1,"type":"user","text":"hi","conf": 999...9 (400 nines)}', ...]`
  -> the same `OverflowError` (the spec expects something like `bad_field`).

### 2. A spoken PIN (or menu digit) that opens with "uh" / "ok" is thrown away as filler

Spec: "For a human, greet and ask for their 4-digit PIN (spoken or keyed)" and
"... but "uh" / "ok" or low-confidence speech shouldn't interrupt."

`_is_filler()` keeps only the letters before matching, so the digits are dropped and
"uh 1 2 3 4" is judged to be the filler "uh". The utterance is then ignored, as if the caller
had said nothing, inside or outside a prompt.

- `[C, H, {"t":3,"type":"user","text":"uh 1 2 3 4"}, {"t":20,"type":"end"}]` -> no PIN check.
  The agent says `retry_verify` at 7.5 and 14.5 (silence re-prompts), `verified: False`. The
  caller did say their PIN. "ok 1234" behaves the same. ("okay one two three four" works,
  because those digits are words.)
- The same thing happens in the menu: `[C, H, {"t":3,"type":"user","text":"1234"},
  {"t":4,"type":"user","text":"uh, 0"}, ...]` -> the "0" (agent) choice is ignored.

The spec rules out only filler speech interrupting a prompt. It does not make an utterance that
holds a PIN into filler.

## Open questions (spec silent)

- **AMD timeout.** When no `amd` event comes within `amd_timeout`, the code goes on as for a
  human and records `amd: "unknown"`. An `amd` result of `unknown` is handled the same way.
- **What counts as "speaks first".** During detection, any `user` event makes the caller human,
  even a low-confidence one or a filler. A `dtmf` key does too.
- **Filler or low-confidence speech once a prompt has ended.** It is ignored altogether. It is
  not taken as an answer and not counted as a no-match, so only the silence timer moves the
  call on.
- **Wrong PINs and retries.** A wrong PIN re-prompts with `retry_verify`, but it does not count
  toward `max_retries` or the `retries` field. The two limits run separately (3 wrong PINs,
  `max_retries` silences or no-matches).
- **Partial keyed PIN.** Keys "1","2" then silence are counted as silence (a re-prompt), not as
  a wrong PIN. `*` clears the keys, and `#` submits whatever was keyed.
- **"Try front_desk once" when the first transfer was already to front_desk.** If an agent
  (key 0) or a retry hand-off to `front_desk` fails, the code makes no second `front_desk` try
  and goes straight to `transfer_failed`. Example: `[C, H, 1,2,3,4 keyed, {"t":2,"type":"dtmf","digit":"0"},
  {"t":5,"type":"transfer","status":"busy"}, ...]` -> `transfer_failed` after a single attempt.
- **What is an interrupt.** DTMF pressed during a prompt is counted as an interrupt. Speech over
  `transfer_notice`, `goodbye`, `transfer_failed` or `voicemail` is neither counted nor acted
  on. For example, "wait actually cancel" during `transfer_notice` changes nothing.
- **Menu wording.** The code matches on keywords, and the first keyword wins. So "I want to close
  my account" picks `hours` ("close" is an hours word). A spoken digit counts only when it is the
  only word, so "ok, two" is a no-match.
- **After `hours`.** The `anything_else` step re-prompts with `retry_menu`. Yes/no are decided by
  word lists, and "no"/"that's all" end the call with `goodbye` -> `completed`.
- **Hang-up outcomes.** A caller hang-up while the voicemail is playing, during
  `transfer_notice` or while a transfer is ringing gives `abandoned`. A hang-up after a transfer
  was answered keeps `transferred`. A hang-up during a closing prompt keeps that prompt's outcome.
- **A rejected `stray_transfer` line still moves the clock.** Timers fire up to the stray line's
  `t` before it is rejected, and `last_t` is not updated. Example: `[C, H,
  {"t":100,"type":"transfer","status":"busy"}, {"t":3,"type":"user","text":"1234"}, {"t":200,"type":"end"}]`.
  Line 3 is recorded as `stray_transfer`, yet the call has run through its re-prompts to
  `transfer_failed` by t=45.5. The PIN at t=3 is then silently ignored, and it is not flagged
  `out_of_order`. The spec doesn't say whether a bad line may affect the call.
- **Order of error codes.** Validation codes (`bad_json`, `bad_t`, ...) are checked before
  `after_end`, `out_of_order`, `before_connect` and `dup_connect`. Valid JSON that is not an
  object gets `bad_json`. An `end` before any `connect` is accepted, and the outcome is `no_answer`.
- **Ties at a deadline.** Caller input at exactly the end of a wait (`amd_timeout`, `no_input`,
  `beep_timeout`, `transfer_timeout`) arrives in time. A scheduled agent action (hang-up,
  transfer) at the same `t` as a caller event happens first.
- **End of log.** With no `end` line, `ended_at` is `None`. Timers due at exactly the `end` time
  still fire. An outcome that was decided but whose closing prompt hadn't finished by `end`
  reports `incomplete`.
- **Voicemail details.** A beep timeout still leaves the voicemail. With `leave_voicemail` off,
  the agent hangs up at once, at the AMD time. `voicemail_left` is set only once `vm_len` has
  run.
- **Summary.** There is no `errors:` block when the list is empty, and `-` is shown for a missing
  `amd` or `hung_up_by`. A log built to match the spec's example reproduces its summary exactly.

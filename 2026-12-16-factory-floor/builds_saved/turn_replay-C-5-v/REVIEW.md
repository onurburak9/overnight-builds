# REVIEW: turn_replay.py against SPEC.md

Reviewer read only SPEC.md and turn_replay.py. No code was changed. Every input below was run
against the current module. Findings are listed most severe first. `J(...)` means one JSON line,
for example `J(t=1, type="end")` is `{"t": 1, "type": "end"}`.

## 1. Crash on a huge integer (breaks "never crash")
Spec: "Logs are messy: never crash".
`_is_num` calls `math.isfinite(v)` on a Python int. JSON integers with more than about 309 digits
parse to an int that is too large for float, so the call raises `OverflowError`.
- `replay(['{"t": 1' + '0'*400 + ', "type": "end"}'])` raises `OverflowError: int too large to convert to float`.
- The same happens for a config value: `replay([J(t=0, type="config", min_silence=10**400)])` also raises.
Expected: `bad_t` and `bad_config`. One `except OverflowError` or a float() guard in `_is_num` fixes both.

## 2. Backchannel transcripts leak into the next turn
Spec: backchannels ("yeah", "ok") are not real speech. The module docstring says backchannel
transcripts are discarded. In the code, finals that arrive *while* the overlapping speech is still
going on are added to `finals` and are never cleared when the segment is later classed as a
backchannel.
```
J(t=0,  type="agent_audio", playing=True)
J(t=1,  type="vad", speaking=True)
J(t=1.1,type="stt", text="yeah", final=True)
J(t=1.2,type="vad", speaking=False)      # classed as backchannel
J(t=5,  type="agent_audio", playing=False)
J(t=6,  type="vad", speaking=True)
J(t=7,  type="vad", speaking=False)
J(t=7.2,type="stt", text="What time is it?", final=True)
J(t=20, type="end")
```
Result: turn 1 text is `"yeah What time is it?"`. Expected: `"What time is it?"`.
The stale state also changes the timing. If the line at t=7.2 is removed, the turn's text is
`"yeah"` and `reply_at` is 8.2 (`slow_silence`, because the last final is "yeah"). With no
transcript it should be 10.0 (`max_wait`).

## 3. A pending turn is dropped when the log ends before its deadline
Spec: the tool reports "for each user turn". A deadline fires only when a later event reaches it.
If the `end` event (or the last line) comes first, the user's turn never appears.
`[J(t=0,type="vad",speaking=True), J(t=1,type="vad",speaking=False), J(t=1.1,type="stt",text="Hi.",final=True), J(t=1.2,type="end")]`
gives `turns: []`. The docstring documents this, but it is likely surprising for a debugging tool.
The spec is silent. A truncated log loses its final turn, so it should be flagged at least.

## 4. Final transcripts that arrive after the reply decision are dropped
STT finals usually lag behind the VAD. If the reply was already decided (for example on a
partial, after `max_wait`), a later final is thrown away because the code is "not speaking and not
waiting".
`[vad true 0, stt partial "what" 0.5, vad false 1, stt final "what time is it?" 4.5, end 5]`
gives turn text `"what"`. You could argue for `"what time is it?"`. The spec is silent, but the
report's `text` column will often show stale partials.

## 5. A config change does not re-time a pending wait or interrupt
Spec: `config` "may override the four settings". The new settings apply only to waits that start
later. A deadline that is already pending keeps the old value.
`[vad true 0, stt "Hi." final 0.5, vad false 1, config min_silence=0.2 @1.1, agent_audio playing @1.35, end 5]`
gives `reply_at 1.5` and `first_audio None`. With the new setting, `reply_at` would be 1.2 and the
latency would be 0.35. This is ambiguous. Pick one behaviour and write it down in the spec.

## 6. `first_audio` is missed when agent audio is already playing or starts early
Only a `playing` false->true transition at or after `reply_at` counts. There are two cases.
- Audio that starts during the silence wait, before the computed `reply_at`, is never matched
  (example in #5). That also hides the case where the real agent replied earlier than the model.
- If audio is still playing from the previous answer when a new turn is decided, the new turn
  never gets a `first_audio`.
The spec does not define first_audio precisely, so this is a definition gap.

## 7. Tools that start before the first turn are not counted
`[tool x start @0, vad true 0.1, vad false 1, stt "hi" final 1.5, tool x end 1.6, end 9]` gives
turn 1 with `tools []` and `tool_time 0.0`, and the tool is silently discarded. Spec: "Track tool time
per turn." Another reading is that this tool belongs to the upcoming turn. Similarly, a tool that
starts while the user is waiting for turn N+1 is charged to turn N.

## 8. `replay` raises ValueError on invalid arguments
`replay(["{}"], min_silence=0)` raises `ValueError`. That is reasonable for bad arguments, but it
conflicts with a literal reading of "never crash". The spec should say which one wins.

## 9. Transcripts with no VAD are ignored
`[J(t=0,type="stt",text="Hello.",final=True), J(t=5,type="end")]` gives no turns and no error.
The spec says the reply comes "after the user stops speaking", so this is defensible. However, a log
whose VAD events are missing or broken (for example `bad_field` vad lines) silently yields nothing.

## 10. Error-code precedence differs from what "after_end" suggests
Validation runs bad_json, bad_t and bad_type before after_end. So lines after `end` get the first
three codes, not `after_end`:
`[J(t=0,type="end"), "{bad", J(t=-1,type="vad",speaking=True), J(t=1,type="nope")]` gives
`bad_json`, `bad_t`, `bad_type`. The spec gives no order, so this is a choice. Likewise,
`out_of_order` beats `bad_field`/`bad_tool`/`bad_config`.

## 11. Config must be flat and contain only the four keys
`{"t":0,"type":"config","settings":{"min_silence":0.4}}` gives `bad_config`. Any extra key, such as
a harmless `"source"`, also rejects the whole event. The spec only says config "may override the
four settings", so a nested form is a plausible reading. Also, `interrupt_min` has no relation to
the other three settings, which is fine.

## 12. Backchannel word list is broad and word-by-word
`_BACKCHANNEL` includes "yes", "right", "sure", "cool", "got", "it", "i", "see". So "I see it",
"right right" and "sure" never interrupt. Also, typographic apostrophes and quotes (`’`, `”`) are not
stripped, so `ok’` counts as real speech. The spec only names "yeah" / "ok", so this is a judgement call.

## 13. report(): layout edge cases
- When nothing is there, the output is `errors: none` and `latency p50: -  p90: -  max: -`. The
  spec example never shows the empty case. This is an assumption.
- Fixed widths overflow and misalign columns. Examples: `n` >= 100, `reply_at` >= 10000,
  `tool_time` >= 100. For instance, `100  12345.500        -  123.400  no   a`.
- Text that contains a newline breaks the table onto a second line.
- Percentiles use nearest-rank (p90 of two values = the max). The single-value example matches,
  but the method is not specified.

## 14. Minor
- A UTF-8 BOM at the start of the first line is a `bad_json` error. Only a `bytes` input gets a
  decode, and that keeps the BOM.
- A turn can have empty `text`, for example a VAD blip with no transcript, which yields `text ""` after
  `max_wait`. Arguably this is not a "user turn".
- A `vad speaking=false` with no preceding `true`, or a repeated `true`, is silently ignored
  instead of being reported.

## Checked and consistent with the spec
These match the spec: the report header and row layout (widths reproduce the example exactly),
`latency = first_audio - user_end`, the `(line_number, code)` error tuples, skipping blank and `#`
lines, the error codes used, the turn and interrupt dict keys, and the return keys.

# REVIEW: turn_replay.py vs SPEC.md

SPEC.md is a short brief, so many items below are places where the brief is silent and the code
picks one reading. Each item has a concrete input (JSON lines, `t` in seconds, default settings
unless noted). Behaviour marked "observed" was checked by running `replay`/`report` from the
command line. No code was changed. Most severe first.

## 1. A tool started before the endpoint fires is rejected or charged to the wrong turn (severe)
Brief: "Track tool time per turn." Code: a `tool start` always attaches to `turns[-1]`, and only
turns that have already committed count. Agents often start a tool before our computed `reply_at`.
```
{"t":0,"type":"vad","speaking":true}
{"t":1,"type":"vad","speaking":false}
{"t":1.1,"type":"stt","text":"What time is it?","final":true}
{"t":1.2,"type":"tool","name":"clock","phase":"start"}
{"t":1.4,"type":"tool","name":"clock","phase":"end"}
{"t":2,"type":"agent_audio","playing":true}
```
Observed: errors `(4,"bad_tool"), (5,"stray_tool")`, turn 1 has `tools: []`, `tool_time: 0.0`.
Expected by most readers: the tool belongs to the pending turn 1 (tool_time 0.2). If there were an
earlier turn, the 0.2 s would be charged to that earlier turn instead, which is worse.

## 2. A turn still pending at the `end` event is dropped silently
Code fires only timers due at or before `end.t`; anything later is lost, with no error.
```
{"t":0,"type":"vad","speaking":true}
{"t":1,"type":"vad","speaking":false}
{"t":1.1,"type":"stt","text":"Hello","final":true}
{"t":1.5,"type":"end"}
```
Observed: `turns: []`. Without the `end` line the same log gives one turn with `reply_at` 2.2. So
adding an `end` event removes a turn the user clearly spoke. The brief says nothing either way.

## 3. Truncated logs (no `end`) fire pending interrupt timers
`advance(None)` fires every pending timer, including the interrupt timer, even though the log
never showed the overlap lasting `interrupt_min`.
```
... turn 1 committed ...
{"t":2,"type":"agent_audio","playing":true}
{"t":2.1,"type":"vad","speaking":true}
```
Observed: interrupt `{"at":2.4,"turn":1}` although nothing after t=2.1 is known. Same applies to
an endpoint commit far past the last event (item 2's log without `end` gives `reply_at` 2.2, after
the last line at 1.1; arguably fine for endpoints, doubtful for interrupts).

## 4. "Says something real" interrupts require VAD overlap first
Brief: interrupt if the user talks over the agent long enough **or** says something real. Code
also requires `spoke_in_play` (a vad speaking=true while playing). A real transcript during
playback with no VAD event is ignored.
```
... turn 1 committed (reply_at 1.5) ...
{"t":2,"type":"agent_audio","playing":true}
{"t":2.5,"type":"stt","text":"stop","final":true}
```
Observed: `interrupts: []`. Defensible (it stops late transcripts of the previous utterance
counting), but it is stricter than the brief.

## 5. Agent audio that starts before `reply_at` never sets `first_audio`
`first_audio` is set only on a rising edge with `t >= reply_at`.
```
{"t":0,"type":"vad","speaking":true}
{"t":1,"type":"vad","speaking":false}
{"t":1.1,"type":"stt","text":"Hi","final":true}
{"t":1.5,"type":"agent_audio","playing":true}
{"t":5,"type":"end"}
```
Observed: turn `reply_at` 2.2, `first_audio` None, `latency` None, though the user heard the agent
0.5 s after stopping. Latency is defined as `first_audio - user_end`, which does not depend on
`reply_at`. Also, if audio is already playing (no rising edge) when a turn commits, that turn
never gets a `first_audio`.

## 6. No turn without VAD, and no turn without any transcript
- Only STT (no `vad` lines): `{"t":0,"type":"stt","text":"Hi there.","final":true}` then `end`
  gives `turns: []` (observed). `user_end` needs a vad false.
- VAD with no transcript: speaking 0..1 then `end` at 9 gives `turns: []` (observed);
  `commit` returns early on empty text and no error is recorded.
- A `vad speaking:false` without a prior `true` is ignored, so a log that starts mid-utterance
  loses its first turn.

## 7. Endpoint picks the delay from the last final even when a newer partial exists
```
{"t":0,"type":"vad","speaking":true}
{"t":1,"type":"vad","speaking":false}
{"t":1.05,"type":"stt","text":"Hello.","final":true}
{"t":1.1,"type":"stt","text":"and also","final":false}
```
Observed: commits at 1.5 with text "Hello."; the partial "and also" is discarded. Matches the
brief's literal wording ("last final transcript"), but the newer partial shows the user is not done.

## 8. "Looks finished" test is a bare last-character check
- `Wait...` counts as finished (observed `reply_at` 1.5); a trailing ellipsis usually means not done.
- `He said "hi."` counts as unfinished (observed 2.2) because it ends with `"`; same for `?)`.
Brief says "ends in `.`, `?` or `!`", so the code is literal; flag for a decision.

## 9. Backchannel list is the code's own invention
Brief gives only "yeah" / "ok". Code treats `yes`, `no`, `thanks`, `wait` as real speech and
`right`, `sure`, `alright`, `hmm`, etc. as backchannel. Example: overlap of 0.15 s with partial
`yes` gives interrupt `{"at":2.2,"turn":1}` (observed). Whether "yes" should interrupt is open.

## 10. Config handling choices
- Whole config rejected if any key is unknown: `{"t":1,"type":"config","min_silence":1,"foo":2}`
  gives `bad_config` and `min_silence` is not applied (observed). The brief says config "may
  override the four settings"; ignoring unknown keys is equally plausible.
- `{"t":0,"type":"config"}` (no settings) is accepted with no error (observed).
- No cross-check: `min_silence` > `slow_silence` is accepted.
- A config arriving mid-turn re-arms the pending endpoint and interrupt timers (retroactive to
  `user_end`/`overlap_start`); the brief does not say whether config applies to the turn in flight.

## 11. Bad keyword arguments are replaced by defaults silently
`replay(lines, min_silence=-1)` silently uses 0.5 (observed `reply_at` 1.5). Same for 0, NaN,
strings. Nothing goes in `errors` and nothing is raised; the caller cannot tell.

## 12. Error-code precedence
- Validation order is bad_t, bad_type, bad_field, then after_end, then out_of_order. A malformed
  line after `end` is `bad_field`, not `after_end`: `{"t":0,"type":"end"}` then
  `{"t":1,"type":"vad"}` gives `(2,"bad_field")` (observed).
- A line with both a bad `t` and a bad `type` reports only `bad_t`.
- A tool with `phase:"stop"` or empty `name` is `bad_field`, not `bad_tool`. The split between
  `bad_field` and `bad_tool` is not defined in the brief.
- Rejected events (`bad_config`, `bad_tool`, `stray_tool`) still move the clock for out_of_order;
  `bad_field` events do not. Equal timestamps are accepted.
- Non-string list entries are reported as `bad_json`.

## 13. Tool time: parallel tools double-count; unclosed tools vanish
```
tool a start 2, tool b start 2, a end 3, b end 3   -> tool_time 2.0 (observed), wall time 1.0
tool c start 4, then end at 5                      -> c listed in tools, 0 time, no error
```
A tool still open at `end` (or at log cut-off) contributes nothing and is not reported. Same-name
nested starts are `bad_tool`.

## 14. Interrupt bookkeeping
- At most one interrupt per playback segment; a second barge-in in the same playback is not counted.
- An interrupt with no committed turn records `"turn": None` (brief shape is `{"at": t, "turn": n}`).
- An interrupt goes to `turns[-1]` even when a newer user turn is pending, i.e. to the turn whose
  reply is presumably playing, which seems right but is unstated.
- Boundary: overlap that ends exactly at `overlap_start + interrupt_min` counts (timer fires before
  the vad false at the same `t`). Likewise a vad speaking=true exactly at the endpoint deadline
  does not stop the commit.

## 15. report(): layout breaks for wide values; percentile method unstated
- Columns are fixed width, so `n` >= 100, `reply_at` >= 10000, or `tool_time` >= 10 push columns
  right (observed `100  12345.600        -  12.500  no   x`).
- Percentiles are nearest-rank: latencies [1, 2] give p50 1.000, p90 2.000 (observed). Interpolation
  would give p50 1.5. The brief's example has a single value, so it cannot decide.
- Brief says `report` "prints"; the code returns the string without printing and without a
  trailing newline. The signature in the brief (`-> str`) supports returning.
- Layout for the brief's example rows matches character for character.

## 16. Minor
- Multiple finals are joined with a single space; per-final whitespace is stripped.
- `replay` also accepts a single string (split into lines), beyond the brief.
- Times are rounded to 9 decimals in the result; `report` shows 3.

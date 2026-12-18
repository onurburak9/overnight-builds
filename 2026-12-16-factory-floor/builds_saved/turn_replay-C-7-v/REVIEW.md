# REVIEW: turn_replay.py against SPEC.md

Reviewer read only SPEC.md and turn_replay.py. Each finding includes a concrete input (events abbreviated
as JSON lines) and what the code actually returned when run. Most severe first. No code was changed.

## 1. reply_at can come before the transcript that triggered it (HIGH)
Spec: "reply after a short silence if their last final transcript looks finished". When a final
arrives after the silence already passed, `deadline_for` recomputes `user_end + min_silence`. That time
is already in the past, and `fire` records it as `reply_at`.
```
{"t":0,"type":"vad","speaking":true}
{"t":0.9,"type":"stt","text":"hi","final":false}
{"t":1,"type":"vad","speaking":false}
{"t":2,"type":"stt","text":"Hi.","final":true}
{"t":3,"type":"end"}
```
Result: `reply_at: 1.5`, but the agent could not know at 1.5 that the turn ended in ".". It learned
that at 2.0. Expected something like `max(t_final, user_end + min_silence)` = 2.0.

## 2. Second overlap within the same user turn is never measured (HIGH)
`close_overlap` keeps an inactive episode while its turn is still open. A new `vad speaking:true`
only starts an episode when `st["ep"] is None`, so a later, longer talk-over in the same turn is ignored.
```
{"t":0,"type":"vad","speaking":true}
{"t":0.5,"type":"stt","text":"Hello.","final":true}
{"t":1,"type":"vad","speaking":false}
{"t":1.6,"type":"agent_audio","playing":true}
{"t":2.0,"type":"vad","speaking":true}
{"t":2.1,"type":"vad","speaking":false}      # 0.1 s, too short
{"t":2.3,"type":"vad","speaking":true}
{"t":2.9,"type":"vad","speaking":false}      # 0.6 s over the agent, >= interrupt_min
{"t":3.0,"type":"stt","text":"yeah","final":true}
{"t":9,"type":"end"}
```
Result: `interrupts: []`. Expected one interrupt (0.6 s >= 0.3). The same happens if audio stops
and restarts while the user keeps talking.

## 3. Agent starting to talk while the user is already speaking is not an overlap (MEDIUM-HIGH)
An episode only starts on a vad rising edge while audio plays. It never starts on an audio rising edge
while the user is already speaking.
```
... turn 1 replied, audio 1.6-1.7 ...
{"t":3.0,"type":"vad","speaking":true}
{"t":3.1,"type":"agent_audio","playing":true}
{"t":4,"type":"vad","speaking":false}        # 0.9 s of both talking
```
Result: `interrupts: []`. The spec says "talks over the agent for long enough". Whether this counts
is a judgement call, but 0.9 s of double-talk goes unrecorded.

## 4. Real speech in a partial transcript never counts as an interrupt (MEDIUM)
Spec: "or says something real". The code only checks `final` stt events.
```
... audio playing from 1.6 ...
{"t":2.0,"type":"vad","speaking":true}
{"t":2.1,"type":"stt","text":"stop talking","final":false}
{"t":2.2,"type":"vad","speaking":false}
```
Result: no interrupt. The overlap is 0.2 s and no final ever arrives.

## 5. Interrupts are pinned to a stale or missing turn (MEDIUM)
`audio_turn` is never cleared, and it is only set when audio answers a pending reply.
- Stale: turn 1 is replied and its audio plays from 1.6 to 1.7. Unsolicited audio then starts at 5.0,
  and the user talks from 5.1 to 5.6. Result: `{"at": 5.1, "turn": 1}`, so turn 1 is blamed for
  audio that is not its reply.
- Missing: audio plays from t=0 (a greeting), and the user says "ok" from 0.1 to 1.0. Result:
  `{"at": 0.1, "turn": None}`. The spec defines `turn` as `n`, a number, and `report` counts this
  interrupt with no turn marked "yes".

## 6. first_audio is never set if audio was already playing at the reply decision (MEDIUM)
`first_audio` is only taken on a rising edge of `playing`. Same log as the "missing" case in 5:
the reply fires at 2.2 while audio is still playing. Result: `first_audio: None`, `latency: None`.

## 7. Tool time goes to the wrong turn, or to no turn (MEDIUM)
The target is `st["replied"] or st["open"]`, and `replied` is never cleared. A tool that starts after
turn 2 ended but before turn 2's reply_at goes to turn 1.
```
turn 1 "Hello." replied at 1.5
{"t":5,"type":"vad","speaking":true}
{"t":5.2,"type":"stt","text":"Weather?","final":true}
{"t":5.5,"type":"vad","speaking":false}
{"t":5.6,"type":"tool","name":"w","phase":"start"}
{"t":5.8,"type":"tool","name":"w","phase":"end"}
```
Result: turn 1 `tools:['w'], tool_time 0.2`, turn 2 `tool_time 0.0`. Also, a tool that starts before
any turn exists has target None, so its time is silently dropped. Example: tool start at t=0, then
the user says "Hi." Result: `tools: [], tool_time: 0.0`. The spec says "Track tool time per turn"
without saying how to attribute tools, so these are judgement calls, but the first is likely wrong.

## 8. A partial after a final forces max_wait (MEDIUM-LOW)
Spec: "if we **only** have a partial transcript, wait up to max_wait". The code uses `last_kind`,
so a trailing partial after a finished final still waits max_wait.
```
stt final "What time is it?" @0.5, stt partial "um" @0.8, vad off @1
```
Result: `reply_at 4.0` (1 + 3.0). The turn text is "What time is it?", and the partial is dropped
from the text. The spec reading suggests 1.5.

## 9. config does not affect an already pending decision (LOW-MEDIUM)
The deadline is computed when vad goes off and is not recomputed on config.
`vad off @1` after "Hello.", then `{"t":1.1,"type":"config","min_silence":2.0}`. Result:
`reply_at 1.5`. The spec is silent; it may be intended.

## 10. config validation gaps (LOW)
- `{"t":0,"type":"config"}` with no settings is accepted silently. One could argue it is `bad_config`.
- `min_silence: 2, slow_silence: 0.1` is accepted. The finished-sentence silence then exceeds the
  unfinished one, and nothing flags it.
- Any extra key (for example `"note"`) rejects the whole config as `bad_config`. Strict, but undocumented
  in the spec.

## 11. Error-code precedence is a choice the spec does not make (LOW)
The order is bad_json > bad_t > bad_type > after_end > out_of_order > field codes. Consequences:
- A bad line after `end` reports `bad_json`, `bad_t` or `bad_type`, never `after_end`. In probe I,
  line 6 `garbage` after end gave `bad_json`.
- `{"t":0.5,"type":"vad"}` (missing `speaking`) after end is `after_end`, not `bad_field`.
- Out-of-order wins over bad_field/bad_tool/stray_tool.
- Equal timestamps are allowed (not out_of_order).
- `t` of `1e400` (inf) and booleans are `bad_t`. Negative t is `bad_t`. String t `"1.0"` is `bad_t`.

## 12. Redundant or meaningless events are ignored, not reported (LOW)
`vad speaking:false` while not speaking, a repeated `speaking:true`, `agent_audio playing:false` while
silent, and an `stt` with no open turn (for example `stt "Hello."` with no vad at all; result: no turn,
no error) are all dropped with no error code. The spec lists no code for them. The silent drop of a
transcript is the most surprising case.

## 13. Backchannel list is broader than the spec's examples (LOW)
The spec gives "yeah" / "ok". The code also treats "right", "sure", "yes", "cool", "it", "got", "oh"
and others as not real. Any combination of them counts too: "yes right sure" is not an interrupt.
The word "it" on its own being a backchannel is odd.

## 14. Input that is not a list of strings (LOW)
- `replay(None)` raises `TypeError` ("never crash" is about the log, but a caller passing None crashes).
- `replay("<one json line>")` iterates characters and returns 20 `bad_json` errors instead of
  treating it as one line or failing clearly.
- Non-string elements are recorded as `bad_json`. Reasonable.

## 15. report layout breaks on wide values (LOW)
Column widths are fixed: `%2s %8s %7s %5s`. Values that do not fit shift every later column:
`n=100`, `reply_at=1234.5`, `tool_time=12.5`. Text containing a newline breaks the row onto two lines.
Probe output:
```
100  1234.500   -0.200  12.500  no   a
b
```
The spec example layout is reproduced exactly for normal widths. The column was checked
character by character against the sample.

## 16. Percentile definition (LOW, ambiguous)
p50 and p90 use nearest-rank (`ceil(q*n)`). For latencies [1.0, 2.0], p50 = 1.000 (not 1.5) and
p90 = 2.000. The spec's single-value example cannot distinguish the methods.

## 17. Unspecified output details (INFO)
- Times in the result are rounded to 6 decimals. `end` is returned unrounded.
- With no latencies, the report prints `latency p50: -  p90: -  max: -`. The spec shows no such case.
- With zero errors, the `errors:` section is omitted. The spec shows no such case.
- Tools still open at the end are charged up to the `end` time, or the last good event time if there is
  no `end`. The spec is silent.
- If the log ends before a deadline, the turn keeps `reply_at: None`.
- A turn with only noise (vad with no transcript) produces no turn and no number. A turn that has
  any transcript is numbered at its first stt.

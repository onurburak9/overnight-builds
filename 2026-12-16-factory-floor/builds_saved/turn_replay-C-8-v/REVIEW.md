# REVIEW: turn_replay.py against SPEC.md

Reviewer read only SPEC.md and turn_replay.py. Each finding names the spec clause, what the code
does, and a concrete input (events written as JSON objects, one per line). Findings marked
"verified" were run against the module. Most severe first.

## 1. Crash on very large integers ("never crash") — verified
`_is_num` calls `math.isfinite(v)` on a Python int, which raises `OverflowError` for ints too big
for a float. Nothing catches it, so `replay` raises.
- `{"t": 1000…000 (400 zeros), "type": "end"}` raises `OverflowError: int too large to convert to float`.
- The same happens for a config value: `{"t":0,"type":"config","max_wait": <400-digit int>}`.
Expected: `bad_t` / `bad_config`.

## 2. Float rounding makes the reply fire late, so first_audio and latency are lost — verified
The due check `due <= t` (line 149) has no tolerance. Because `user_end + wait` can come out a hair
above the decimal value, an audio event logged at exactly the deadline does not count as at or after
`reply_at`.
```
{"t":0,"type":"vad","speaking":true}
{"t":2.0,"type":"stt","text":"so I was","final":true}
{"t":2.2,"type":"vad","speaking":false}
{"t":3.4,"type":"agent_audio","playing":true}
{"t":5,"type":"end"}
```
2.2 + 1.2 = 3.4000000000000004 > 3.4, so the reply fires only at `end`. `reply_at` reports 3.4 after
rounding, but `first_audio` and `latency` are None. The spec's first-audio rule is met (3.4 >= 3.4),
so latency should be 1.2. (`check_overlap` has an epsilon, so the two comparisons are also inconsistent.)

## 3. A transcript arriving after the reply fires is dropped from the turn text — verified
`advance(t)` fires the reply before the stt event is processed, which sets `pending` to None. The
stt handler then ignores the line: the turn has no text, and no error is recorded.
```
{"t":0,"type":"vad","speaking":true}
{"t":1,"type":"vad","speaking":false}
{"t":4.5,"type":"stt","text":"Book a table.","final":true}
{"t":5,"type":"end"}
```
Result: `text: ""`, `reply_at: 4.0`. The spec asks what the user said in each turn, and that
transcript belongs to turn 1. The same silent drop applies to any stt that comes when no turn is
pending (see 7).

## 4. first_audio missed when agent audio is already playing or repeats playing=true — verified
`first_audio` is set only when audio goes from not playing to playing. The doc's own rule is "first
agent_audio playing=true at or after reply_at", but a `playing:true` while already playing is ignored.
- Greeting never stopped: `{"t":0,agent_audio playing:true}`, then a user turn with "Hi." ending at
  1.2, then `{"t":1.8,agent_audio playing:true}` gives `first_audio: None`. (Here the user also gets
  an interrupt with `turn: None`.)
- Duplicate starts: playing:true at 1.2 (before reply 1.5) and again at 1.6 gives `first_audio: None`.

## 5. Report columns break for wide values ("match the layout") — verified
Fixed widths (`n` 2, reply_at 8, latency 7, tools 5) are minimums, not limits. A `tool_time` of 12.5
prints `12.500`, which pushes `int` and `text` one column right:
` 1         -        -  12.500  no`. Also `n >= 100`, `reply_at >= 100000` or `latency >= 1000`.
A transcript text that contains `\n` splits a report row in two (verified with text `"a\nb."`).

## 6. Interrupt `turn` can be None, and which turn is "interrupted" is a guess
The spec gives `{"at": t, "turn": n}`. The code uses the turn whose reply audio was playing; with
no replied turn (a greeting) it gives `turn: None` (verified: audio playing:true at 0, user speaks
1.0–1.5 → `[{"at": 1, "turn": None}]`). `n` might instead mean the user's interrupting turn, which
always exists. The per-turn `interrupted` flag has the same ambiguity. In the spec example turn 1
shows `yes` and turn 2 is "ok", which fits either reading. `at` is the start of the user's speech,
not the moment the interrupt became certain; the spec does not say which.

## 7. Transcripts with no vad never make a turn — verified
`{"t":0,"type":"stt","text":"Hello there.","final":true}` then `end` gives `turns: []` and no error.
The spec says "for each user turn"; a log with lost vad events silently loses the turn.

## 8. Agent talking over the user is never an interrupt — verified
A barge is only created on a vad speaking=true while audio plays. Here the user speaks 0–2 and the
agent starts at 0.5: there are 1.5 s of overlap, but `interrupts: []`. Arguably correct ("user
talks over the agent"), but the spec does not settle it.
- Related: a "real" final transcript only counts if a vad-detected overlap began first. A final
  that arrives while audio plays, with the vad missing, never counts.

## 9. Timing settles only when a later event arrives
Replies and overlap durations are decided only when an event arrives. With no later event (and no
`end`), the reply stays None and a long overlap is never counted, for example a log that stops at
`vad speaking:false` with no `end`. This is reasonable for a replay, but it is not in the spec.

## 10. Partial transcript after a final uses the final's wait — verified
"Hi." (final) followed by the partial "and also", then the user stops at 1.0: reply at 1.5
(min_silence). The text is "Hi.", and the partial is dropped. The spec says "if we only have a
partial transcript, wait up to max_wait". Since the newest transcript is unfinished, a longer wait
is defensible. It matches the literal "last final transcript" rule, though.

## 11. Backchannel list is broader than the spec's examples
The spec gives "yeah" / "ok". The code also treats "yes", "right", "sure", "k", "oh" and others as
not real. "Right." or "Yes." said over the agent counts only on overlap length, even though it may be
a real answer.

## 12. Error code precedence is invented
- `after_end` beats `bad_t`/`bad_type`, but `bad_json` after end stays `bad_json` (verified:
  `end`, `nope`, `{"type":"x"}` gives `[(2,'bad_json'),(3,'after_end')]`).
- `bad_t` beats `bad_type` (`{"type":"bogus"}` gives bad_t).
- `bad_field`/`bad_tool`/`stray_tool`/`bad_config` beat `out_of_order`.
- A tool with `name: ""` is `bad_field`, not `bad_tool`.
- A negative `t` is rejected as `bad_t`; the spec only says "a time".
The spec lists the codes but no order; tests that assume another order will disagree.

## 13. Silent drops with no error code
These are dropped with nothing in `errors`:
- vad speaking:false with no preceding true;
- duplicate vad / agent_audio states;
- stt with no pending turn;
- a tool still open in a log with no `end` (its time is not counted);
- a config event with none of the four settings.
The spec's code list may be meant to cover some of these.

## 14. Config validation stricter than the spec
The spec says config "may override the four settings". The code rejects a whole event that would
break `min_silence <= slow_silence <= max_wait`, or any value <= 0. Example: `{"t":0,"type":"config",
"slow_silence":0.4}` (default min 0.5) is `bad_config`. Changes also apply to an already-pending
turn's deadline.

## 15. Bad function arguments crash
`replay(log, max_wait=None)` raises TypeError (verified). The arguments are not validated the way
config events are. This is minor, since "never crash" is stated about logs.

## 16. Input-shape edges
- A whole-log `str` is split with `splitlines()`, which also splits on U+2028, \x0b, \x1c and others.
  A JSON line that holds a raw U+2028 in a string becomes two `bad_json` lines, and the line numbers
  after it shift (verified).
- A UTF-8 BOM at the start of a line gives `bad_json` (verified).
- Line numbers count blank and comment lines. That is not stated, but it is the natural reading.

## 17. Report details the spec leaves open
- Percentiles use nearest rank: for latencies [0.1, 0.2], p50 = 0.100 (an interpolated p50 would
  be 0.150).
- With no latencies, the code prints `latency p50: -  p90: -  max: -`.
- With no errors, the `errors:` header is left out.
- There is no trailing newline.
- The `tools` column shows `tool_time`, not the tool names, which matches the example's `0.250`.

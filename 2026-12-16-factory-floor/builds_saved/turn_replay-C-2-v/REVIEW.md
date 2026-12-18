# REVIEW: turn_replay.py against SPEC.md

Fresh review, clause by clause. No code changed. Each finding gives a concrete input and what
the code returns, checked by running `replay`/`report`. Events are written as JSON objects, one
per line. Defaults apply unless stated. Ordered most severe first.

## High

### 1. A real word said over the agent is missed when its transcript arrives after VAD stops
Spec: "If the user talks over the agent ... or says something real ... count an interrupt."
The real-speech check only runs while `overlap_start` is set, meaning the user is still speaking.
STT finals usually arrive after VAD-off, so a short "stop" is never counted.
```
{"t":0,"type":"vad","speaking":true}
{"t":0.5,"type":"stt","text":"Hi.","final":true}
{"t":1.0,"type":"vad","speaking":false}
{"t":2.0,"type":"agent_audio","playing":true}
{"t":3.0,"type":"vad","speaking":true}
{"t":3.2,"type":"vad","speaking":false}
{"t":3.4,"type":"stt","text":"stop","final":true}
{"t":10,"type":"end"}
```
Result: `interrupts: []`, and turn 1 `interrupted: false`, even though the user said "stop" over the agent.

### 2. A trailing partial overrides an earlier final, so the reply waits the full max_wait
Spec: short or long silence based on "their last final transcript"; `max_wait` only "if we only
have a partial transcript". The code uses `max_wait` whenever the latest STT event is a partial,
even when a final exists.
```
{"t":0,"type":"vad","speaking":true}
{"t":0.5,"type":"stt","text":"Hi.","final":true}
{"t":0.9,"type":"stt","text":"and","final":false}
{"t":1.0,"type":"vad","speaking":false}
{"t":10,"type":"end"}
```
Result: `reply_at` 4.0 (max_wait). Read literally, the spec gives 1.5 (the last final "Hi." looks
finished). This is a debatable reading, but the spec's wording favours 1.5.

### 3. first_audio (and so latency) is lost when the agent is already playing at reply time
`first_audio` is set only when `agent_audio` goes from not playing to playing. If audio from an
earlier reply is still playing, the next turn never gets a first_audio.
```
{"t":0,"type":"vad","speaking":true}
{"t":0.5,"type":"stt","text":"Hi.","final":true}
{"t":1.0,"type":"vad","speaking":false}
{"t":2.0,"type":"agent_audio","playing":true}
{"t":3.0,"type":"vad","speaking":true}
{"t":3.1,"type":"stt","text":"Wait what?","final":true}
{"t":3.2,"type":"vad","speaking":false}
{"t":9,"type":"agent_audio","playing":false}
{"t":10,"type":"end"}
```
Result: turn 2 `reply_at` 3.7, `first_audio` null, `latency` null.
A related case: audio that starts before `reply_at` is ignored, and while it keeps playing no
later start is ever recorded.

### 4. A late audio start is credited to an older turn
`first_audio` goes to `replied_turn` whenever that turn has none yet, even after a new user turn
has begun.
```
{"t":0,"type":"vad","speaking":true}
{"t":0.5,"type":"stt","text":"Hi.","final":true}
{"t":1.0,"type":"vad","speaking":false}
{"t":2.0,"type":"vad","speaking":true}
{"t":2.5,"type":"vad","speaking":false}
{"t":2.6,"type":"agent_audio","playing":true}
{"t":10,"type":"end"}
```
Result: turn 1 `first_audio` 2.6, `latency` 1.6. The spec doesn't say which turn this audio
belongs to.

## Medium

### 5. A final transcript that arrives after the reply fired is dropped from the turn text
After the reply fires, `open_turn` is None and STT events are ignored.
```
{"t":0,"type":"vad","speaking":true}
{"t":0.8,"type":"stt","text":"what time","final":false}
{"t":1.0,"type":"vad","speaking":false}
{"t":4.5,"type":"stt","text":"What time is it?","final":true}
{"t":10,"type":"end"}
```
Result: `text` "what time" (the partial), not the final.

### 6. A pending reply is handled differently with and without an `end` event
- `vad on 0`, `vad off 1.0` and no `end`: `reply_at` 4.0, a time after the last event.
- The same two events followed by `{"t":1.1,"type":"end"}`: `reply_at` null.

The spec doesn't say which is right. As written, one rule gives two different results.

### 7. Float rounding stops a reply that is due at exactly the event time
The deadline check is `user_end + wait <= t` with no tolerance. With `max_wait=0.2`, `vad on 0`,
`vad off 0.1` and `end 0.3`, the result is `reply_at` null, because 0.1+0.2 = 0.30000000000000004 > 0.3.
The same issue affects the overlap threshold `overlap_start + interrupt_min`.

### 8. A config change can put reply_at before the config event
STT updates clamp the deadline to `max(base, t)`, but config updates do not.
`vad on 0`, `vad off 1.0`, `{"t":2.0,"type":"config","max_wait":0.1}`, `end 10` gives `reply_at`
1.1: the decision is placed at a time before the setting that caused it existed.

### 9. Only one interrupt is counted per replied turn
`do_interrupt` returns early if the target turn is already `interrupted`. Two separate barge-ins
over the same reply (3.0 to 3.5 and 4.0 to 4.5, with the agent playing from 2.0) give one
interrupt. The spec's "count an interrupt" suggests each one is counted.

### 10. No interrupt when the agent starts talking over a user who is already speaking
An overlap counts only if the user's speech starts while the agent is playing.
`vad on 2.0`, `agent_audio playing 2.1`, `vad off 4.0` is 1.9 s of overlap, and the result is
no interrupt. The spec says "talks over the agent for long enough". This could be intended, but
it is not stated.

### 11. Error-code choices the spec leaves open
- A tool event with a bad `phase` (`"pause"`) or an empty or missing `name` gives `bad_field`, not
  `bad_tool`. `bad_tool` is used only for a duplicate start of the same name.
- A tool `start` with no turn yet gives `stray_tool`. The spec may have meant `stray_tool` only for
  an `end` without a `start`.
- A config event with any unknown key (for example `{"t":0,"type":"config","note":"hi"}`) is
  wholly `bad_config`, and so are values <= 0.
- Precedence: a malformed line after `end` gives `bad_json`, `bad_t` or `bad_type`, not `after_end`.
  `after_end` is checked before `out_of_order` and `bad_field`.
- A negative `t` gives `bad_t`; the spec doesn't say negative times are invalid.
- Any unexpected exception is recorded as `bad_field`, which can hide internal bugs.

### 12. `lines` input shapes
- `replay(5)` raises `TypeError: 'int' object is not iterable`, because the loop is outside the
  try block. This breaks "never crash" if non-list input counts.
- `replay("{}")` iterates the characters and gives `[(1,'bad_json'),(2,'bad_json')]`.

## Low

### 13. No turn without VAD
A log with only STT events (`{"t":0,"type":"stt","text":"Hello.","final":true}` then `end`)
gives zero turns. The spec doesn't define what starts a turn.

### 14. Backchannel list makes some real phrases count as not real
"i", "it" and "see" are in the list (from "got it" and "i see"), so "i see it" and "I got it"
count as backchannels. Words like "no" or "stop" correctly count as real. The spec's list is only
"yeah" / "ok", so the extended list is a guess.

### 15. Report layout is fixed-width and breaks on wide or odd values
- `n` >= 100, `reply_at` >= 10000 and `tool_time` >= 10 overflow their columns. For example, n=100
  with tool_time 12.5 prints `100  1234567.000        -  12.500  no   a`.
- Text containing `\n` breaks the row across lines.
- `report({"turns":[{"n":1,"latency":"x"}]})` raises `TypeError`. A missing `n` or `text` prints
  `None` or an empty string.
- `errors:` is printed even when there are no errors (the spec's example only shows the case with errors).
- p50 and p90 use nearest-rank (ceil). The spec doesn't define a percentile method; it can't be
  checked against the one-value example.

### 16. Other unstated choices
- Tie-break: a deadline equal to the next event's time fires before that event is handled
  (`vad on` exactly at `reply_at` 1.5 still gives a reply at 1.5 and starts a new turn).
- Every time in the output is rounded to 6 decimal places.
- An unclosed tool is charged up to `end`, or to the last event when there is no `end`.
- `_looks_finished` fails on text with closing quotes or brackets, for example `He said "stop."`
  and `(ok?)`.

## Checked and found consistent
The return keys and the turn and interrupt dict fields; `latency = first_audio - user_end`;
blank lines and `#` comments are skipped; error line numbers are 1-based; NaN and Infinity give
`bad_t`; the report reproduces the spec example layout exactly when given that example's values.

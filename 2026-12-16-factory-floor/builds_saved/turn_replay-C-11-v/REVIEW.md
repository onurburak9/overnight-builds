# REVIEW: turn_replay.py against SPEC.md

All examples below were run against the current module (`python3 -I`, events given as JSON lines).
Most severe first. No code was changed.

## 1. Crash on huge integers ("never crash" broken). HIGH
`_is_num` calls `math.isfinite(v)` on a Python int. A large JSON integer overflows the float conversion.
- `{"t":111...1 (400 digits),"type":"end"}` raises `OverflowError: int too large to convert to float`
- `{"t":1,"type":"config","max_wait":999...9 (400 digits)}` raises the same error.
Expected: `bad_t` / `bad_config`. (Note: `1e400` is fine, because json parses it as `inf` and it becomes `bad_t`.)

## 2. A real user turn is thrown away after a brief overlap with agent audio. HIGH
If any overlap happened during an utterance and no interrupt fired, `_on_vad(false)` discards the whole
utterance as a "backchannel", even when the real speech came outside the overlap.
```
agent_audio playing t=0 ; vad true t=0.9 ; agent_audio stop t=1.0   (overlap 0.1 s)
stt final "Can you book a table for two tonight?" t=3.0 ; vad false t=3.5 ; end t=10
```
Result: `turns: []`, `interrupts: []`. The spec says real speech (not just "yeah"/"ok") should count, and
it is clearly a turn. The same happens when the real speech comes *before* the overlap:
`vad true 5 ; stt final "What is the weather?" 6 ; agent_audio playing 6.9 ; vad false 7` gives no turn.

## 3. Late STT finals leak into the next turn's text. HIGH
STT finals usually arrive after VAD ends. After a discarded backchannel, `_reset_utterance` runs at
`vad false`, and a transcript arriving after that is kept with `user_end=None`. It then gets prepended to
the next turn.
```
agent_audio playing 1 ; vad true 2 ; vad false 2.2 ; stt final "yeah" 2.4 ; agent_audio stop 5
vad true 6 ; stt final "What time is it?" 6.5 ; vad false 7 ; end 10
```
Turn 1 text: `"yeah What time is it?"`. The same leak happens for a final that arrives after a turn
fired on a partial (fired at `user_end + max_wait`, then the final arrives).

## 4. Interrupts by real words are missed when the transcript arrives after VAD stops. HIGH
A transcript only counts as an interrupt while `ov_start` is set (user speaking and audio playing).
```
agent_audio playing 1 ; vad true 2 ; vad false 2.2 ; stt final "stop talking please" 2.4 ; end 10
```
Result: no interrupt and no turn. The spec says saying "something real" while talking over the agent is
an interrupt. Here the user did that, but the transcript arrived later.

## 5. `bad_tool` vs `bad_field` for malformed tool events. MEDIUM (spec ambiguous)
`{"t":1,"type":"tool","name":"x","phase":"mid"}` and a tool with a missing or blank `name` give
`bad_field`. The code uses `bad_tool` only for a second `start` of a tool that is already running. The
spec's `bad_tool` code most naturally means a malformed tool event, such as a bad phase or name.

## 6. Latency only goes to the latest turn and needs an audio *start*. MEDIUM
- Two turns fire before any audio: `Hi.` (reply 1.5) and `Hello?` (reply 3.5), then audio at 4. Turn 1
  keeps `first_audio=None` forever, and turn 2 gets latency 1.
- Audio that started before `reply_at` and keeps playing never sets `first_audio`
  (`... vad false 1 ; agent_audio playing 1.2 ; end 5` gives a turn with reply 1.5 and latency `None`).
  A second `playing:true` while already playing is ignored.

## 7. Trailing partial dropped from text and from the end-of-turn decision. MEDIUM
`stt final "Book it." 0.5 ; stt partial "and also" 0.8 ; vad false 1` replies at 1.5 (min_silence) with
text `"Book it."`. The newer partial shows the user wasn't finished, but it is ignored for both the timing
and the text. The spec's "last final transcript" wording supports the timing, but the text loses words.

## 8. Interrupts are timestamped earlier than the config that caused them. MEDIUM
`agent_audio playing 0 ; vad true 1 ; config interrupt_min=0.1 at 1.25 ; vad false 1.27` gives an
interrupt `at: 1.1`, before the config was applied. Deadlines in the same situation fire at the event
time (`_recheck_now`), but overlap timers fire retroactively. This is inconsistent.

## 9. Interrupts fire past the end of the data when there is no `end` event. LOW-MEDIUM
`agent_audio playing 0 ; vad true 1` (EOF, no end) gives an interrupt at 1.3, which no event observed.
The docstring only promises this for reply deadlines.

## 10. "Looks finished" heuristic. LOW
- `"Well..."` counts as finished (ends with `.`) and replies after min_silence (1.5).
- `"Really?\""`, `"Done.)"`, `"…"` and full-width `"？"` count as unfinished.

## 11. Backchannel list gaps. LOW
`"mm-hmm"` and `"mhmm"` count as real speech and trigger an interrupt. Any partial with one non-listed
word (for example a partial `"w"`) also interrupts.

## 12. Error precedence differs from the docstring. LOW
The docstring orders the checks bad_config, then after_end, then out_of_order. But a config that only breaks
the min<=slow<=max ordering is checked later than the other two:
`end 1 ; config min_silence=5 at 2` gives `after_end`, not `bad_config`. A config with a bad value after
the end gives `bad_config`. These two are inconsistent with each other.

## 13. UTF-8 BOM on the first line. LOW
`"\ufeff{\"t\":2,\"type\":\"end\"}"` gives `bad_json`. For "messy logs", stripping a BOM would be reasonable.

## 14. Open tools with no `end` event. LOW
A tool started with no end and no `end` event is listed in `tools` but adds 0 to `tool_time`. This is
documented, but the list and the time disagree.

## 15. `report` layout edge cases. LOW
- Columns misalign when `tool_time >= 10` (`12.500` is wider than 5), when `reply_at >= 10000`, or when `n >= 100`.
- Text containing `\n` breaks the table.
- `report` raises `KeyError` on a turn dict without `n` (it is fine on `replay` output).
- The percentiles use nearest-rank: p50 of `[1.0, 2.0]` is `1.000`, not the median 1.5. The spec doesn't say which.
- With no latencies the line is `latency p50: -  p90: -  max: -`, and with no errors the `errors:` header is omitted. Neither is specified.
- The exact example table is reproduced byte for byte (verified).

## 16. Minor result typing. LOW
Integer times pass through as ints (`user_end: 7`, `end: 10`), not floats. The spec says "t or None".

## 17. Invalid arguments raise. LOW
`replay([], min_silence=2)` raises `ValueError` (because slow_silence 1.2 is less than 2). "Never crash"
arguably covers only log content.

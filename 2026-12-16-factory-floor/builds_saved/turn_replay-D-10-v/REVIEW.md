# REVIEW: turn_replay.py against SPEC.md

Inputs are JSON Lines passed to `replay(lines)` with the default settings. Each one was run against the current code, and the output shown is what the code actually returned.

Shared prefix `BASE` (one finished user turn, which gets its reply at 1.5):

```
{"t":0,"type":"vad","speaking":true}
{"t":0.5,"type":"stt","text":"Hi.","final":true}
{"t":1.0,"type":"vad","speaking":false}
```

## Contradictions (most severe first)

### 1. Overlap counts only if the user starts speaking after the agent starts. Speech already in progress when the agent starts is never counted.

SPEC: "If the user talks over the agent for long enough, or says something real (not just "yeah" / "ok"), count an interrupt."

`barge_start` is set only in `on_vad` when `speaking:true` arrives while audio is already playing. `on_audio(playing=true)` clears it. If the agent starts talking while the user is already talking, the overlap is never measured, however long it lasts.

Input: `BASE` +
```
{"t":2.0,"type":"vad","speaking":true}
{"t":2.1,"type":"agent_audio","playing":true}
{"t":5.0,"type":"vad","speaking":false}
{"t":6,"type":"end"}
```
The user talks over the agent for 2.9 s, which is well past `interrupt_min` = 0.3. The code returns `interrupts: []`.

### 2. A real utterance made over the agent is missed when the transcript arrives after playback stops.

SPEC: "If the user talks over the agent for long enough, or says something real (not just "yeah" / "ok"), count an interrupt."

`on_audio(playing=false)` resets `barge_at` to None. Because of that, `on_stt` can no longer count real speech that the user said during the overlap but that STT delivered after the agent stopped.

Input: `BASE` +
```
{"t":1.8,"type":"agent_audio","playing":true}
{"t":2.0,"type":"vad","speaking":true}
{"t":2.2,"type":"vad","speaking":false}
{"t":2.3,"type":"agent_audio","playing":false}
{"t":2.5,"type":"stt","text":"wait what about tomorrow","final":true}
{"t":9,"type":"end"}
```
The user said something real over the agent between 2.0 and 2.2. The code returns `interrupts: []`.

### 3. A finished final transcript followed by a partial waits the full `max_wait` instead of the short silence.

SPEC: "reply after a short silence if their last final transcript looks finished (ends in `.`, `?` or `!`), a longer one if not, and if we only have a partial transcript, wait up to `max_wait`."

`_Pending.deadline` uses `max_wait` whenever any partial follows the last final, even though a final exists. The spec gives `max_wait` only for the case where we "only have a partial transcript".

Input:
```
{"t":0,"type":"vad","speaking":true}
{"t":1.0,"type":"stt","text":"What time is it?","final":true}
{"t":1.1,"type":"stt","text":"um","final":false}
{"t":1.2,"type":"vad","speaking":false}
```
The last final is "What time is it?", so the reply should come after `min_silence` (1.2 + 0.5 = 1.7). The code returns `reply_at` 4.2 (1.2 + `max_wait`).

## Open questions (spec silent)

- **Real speech with no VAD event during playback.** If an `stt` event with real text (for example "stop, cancel the booking") arrives while the agent is playing, and no `vad speaking:true` came during that playback, no interrupt is counted. The spec does not say whether VAD is required.
- **Which words count as backchannel.** The spec names only "yeah" and "ok". The code also treats "sure", "right", "yes", "got it", "I see it" and similar as not real, and it judges each word on its own.
- **Interrupt `at`.** The code uses the time the overlap began. When audio plays before any turn exists, `turn` is None.
- **Transcript that arrives late, or after a long gap.** A final that arrives after `user_end + silence` moves the reply to its arrival time, even past `max_wait`. A turn with no transcript waits indefinitely.
- **"Wait up to `max_wait`".** The code always waits exactly `max_wait` for a partial.
- **Empty final text** still creates a turn, with `text` set to "".
- **Turn `text`.** The code joins all finals plus a trailing partial.
- **Pending turn at `end`.** If the deadline is later than `end` (for example `BASE` + `{"t":1.2,"type":"end"}`), the turn is dropped. Without an `end` event, pending timers still fire.
- **Which turn audio belongs to.** Audio that starts before the current turn's `reply_at` is attributed to the previous turn. If audio keeps playing across turns, the later turn gets no `first_audio`.
- **Meaning of each error code.** The spec does not define when `stray_tool` (tool start before any turn, or end without start) and `bad_tool` (duplicate start) apply. It also does not say which code wins when several apply: the code checks in the order bad_json > bad_t > bad_type > after_end > out_of_order > bad_field. Other choices with no spec basis: a negative `t` is `bad_t`, non-object JSON is `bad_json`, and an equal `t` is not out of order.
- **Tool attribution.** A tool is assigned to the latest replied turn, and all of its time goes to that turn even if it spans several turns. Overlapping tools are summed. Open tools are closed at `end`, or at the last event if there is no `end`.
- **Config.** Extra keys reject the whole line, and an empty config is `bad_config`. A setting below a deadline that has already passed fires the reply at the old deadline, which is earlier than the config event. No ordering between settings is enforced.
- **`replay` arguments.** `replay` raises ValueError for invalid keyword arguments and TypeError for a non-iterable `lines`. "Never crash" refers to logs, so this is left as a question.
- **Report column widths.** Values wider than a column push the rest of the row over (for example `tool_time` 12.5 prints as `12.500`).
- **Report details.** The percentile method is nearest-rank. The `errors:` section is left out when there are no errors. `report` returns the text rather than printing it, which fits the `-> str` signature.

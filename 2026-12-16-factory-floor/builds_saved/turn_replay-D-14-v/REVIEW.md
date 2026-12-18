# Review of turn_replay.py against SPEC.md

Scope: only SPEC.md and turn_replay.py were read. No code was changed.

SPEC.md is a short brief. Most of the module's behaviour comes from decisions in its own docstring, not from the brief. I checked every concrete statement in SPEC.md: the signatures, event types and fields, the reply rule, the interrupt rule, the error codes, skipping blank and `#` lines, the shape of the result dict, and the report layout. The report layout matches the example character for character: header, row padding, `-` for a missing value, the latency line and the errors block. I found only one place where the code contradicts what the brief actually says.

## Contradictions

### 1. "O.K." is counted as a real utterance, so it triggers an interrupt (low severity)

SPEC.md: "If the user talks over the agent for long enough, or says something real (not just "yeah" / "ok"), count an interrupt."

`_is_real` turns every non-alphanumeric character into a space before it splits the text into words. So `"O.K."` becomes the words `o` and `k`. `k` is in `_BACKCHANNEL` but `o` is not, so the transcript counts as real speech, even though it is just "ok".

Input (the overlap is shorter than `interrupt_min` = 0.3):

```
{"t":0,"type":"vad","speaking":true}
{"t":1,"type":"vad","speaking":false}
{"t":1.0,"type":"stt","text":"Hi.","final":true}
{"t":1.6,"type":"agent_audio","playing":true}
{"t":2.0,"type":"vad","speaking":true}
{"t":2.1,"type":"stt","text":"O.K.","final":true}
{"t":2.2,"type":"vad","speaking":false}
{"t":5,"type":"end"}
```

- Actual: `interrupts == [{"at": 2.1, "turn": 1}]`
- With `"text":"ok"` in the same log: `interrupts == []`

## Open questions (spec silent)

- **Who starts the overlap.** An interrupt is only detected when the user *starts* speaking while agent audio is already playing. Say the user is already speaking when the agent starts (vad start at 1.55, audio at 1.6), the user keeps talking until 4.0, and a partial "wait stop that" arrives at 1.65. No interrupt is recorded. The brief does not say whether that counts as the user "talking over the agent".
- **Which words are backchannels.** The brief only names "yeah" and "ok". The code also treats "yes", "right", "sure", "fine", "cool", "got", "it" and others as backchannels.
- **Interrupt with no replied turn.** If agent audio plays before any turn has been replied to (for example a greeting), the interrupt is recorded as `{"at": 0.4, "turn": None}`. The brief shows the turn as `n`.
- **Error codes for numbers too large for a float.** An integer `t` too large for a float (for example 1 followed by 400 zeros) makes `math.isfinite` raise inside the catch-all handler. The line is recorded as `bad_json`, not `bad_t`. The same happens to a config value of that size: it is recorded as `bad_json`, not `bad_config`. More generally, any internal exception is filed under `bad_json`. The brief lists the codes but does not define them.
- **Config ordering rule.** A config event is rejected (`bad_config`) unless `min_silence <= slow_silence <= max_wait` after merging. For example, `{"t":0,"type":"config","min_silence":2.0}` is rejected when `slow_silence` is at its default of 1.2. The same values passed as `replay()` arguments are not checked at all.
- **Precedence between error codes on one line**, and whether line numbers count blank and comment lines.
- **Turns with no transcript.** The code waits `max_wait`. Turns whose deadline falls after the last event get `reply_at` = None.
- **Late transcripts.** A transcript that arrives after a turn's reply has fired is dropped from that turn's text, or attached to the next open turn.
- **Tool time.** Tools that start before any turn add no time to any turn. So do tools still running when the log ends. A tool that spans several turns counts only toward the turn it started in.
- **Overlap boundary.** An overlap of exactly `interrupt_min` counts as an interrupt. A `config` change does not affect a deadline or overlap that is already running.
- **Report details.** Latency percentiles use the nearest-rank method. When there are no latencies the line reads `latency p50: -  p90: -  max: -`. The `errors:` block is left out when there are no errors.
- **Crashing on a malformed result.** `report()` raises on a malformed result dict such as `{"turns": 5}`. The brief's "never crash" is stated about logs, not about `report` input.

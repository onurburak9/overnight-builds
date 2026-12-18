# REVIEW: turn_replay.py against SPEC.md

Scope: only SPEC.md and turn_replay.py were read. No code was changed.

I checked the report layout by building a log that reproduces the SPEC example (two turns, one
interrupt, `bad_json` on line 3). `report()` printed it exactly, character for character. I found
no crash in `replay()` on malformed input: a non-list `lines`, non-string entries, NaN, huge ints
and deep JSON all ended up in `errors` or were dropped. It did not raise.

## Contradictions (most severe first)

### 1. An interrupt made before the first turn is never counted

SPEC: "If the user talks over the agent for long enough, or says something real (not just
"yeah" / "ok"), count an interrupt."

`_interrupt()` adds to `interrupts` only `if self.turns:`. If the user talks over the agent's
opening audio (a greeting) before any turn has been committed, the code drops the interrupt,
whether the trigger was a long overlap or real speech.

Input (default settings):
```
{"t":0,"type":"agent_audio","playing":true}
{"t":0.5,"type":"vad","speaking":true}
{"t":2.0,"type":"stt","text":"Stop talking please.","final":true}
{"t":2.1,"type":"vad","speaking":false}
{"t":3,"type":"agent_audio","playing":false}
{"t":5,"type":"end"}
```
The user talks over the agent for 1.6 s (well over `interrupt_min` = 0.3) and says something real.
Result: `interrupts == []`, and turn 1 has `interrupted: False`.

(SPEC's interrupt shape `{"at": t, "turn": n}` does not say which `n` this case should get. That
part is open. Counting nothing contradicts the sentence above.)

### 2. Latency is missing when the agent's audio starts before the replayed `reply_at`

SPEC: "...tells us, for each user turn, when the agent decided the user had finished and how long
the user waited before hearing the agent." and "`latency` (`first_audio - user_end`)".

`first_audio` is only given to a turn that has already been committed, inside `turns[-1]`. If the
logged agent audio starts after `user_end` but before the replayed `reply_at`, that audio goes to
no turn. The user did hear the agent, but the turn reports no `first_audio` and no latency.

Input (default settings):
```
{"t":0,"type":"vad","speaking":true}
{"t":0.9,"type":"stt","text":"Hi.","final":true}
{"t":1.0,"type":"vad","speaking":false}
{"t":1.2,"type":"agent_audio","playing":true}
{"t":3,"type":"agent_audio","playing":false}
{"t":4,"type":"end"}
```
Result: turn 1 has `reply_at` 1.5, `first_audio` None and `latency` None (shown as `-`). The user
waited 0.2 s before hearing the agent.

## Open questions (spec silent)

- **Which turn an interrupt belongs to.** The code uses the last committed turn, the one the agent
  is answering. SPEC only gives `{"at": t, "turn": n}`.
- **What "wait up to `max_wait`" means.** With only a partial transcript, the code always waits
  exactly `max_wait`. It also uses `max_wait` when there is no transcript at all.
- **When a reply can be decided.** A transcript or `config` event that arrives after the user goes
  silent moves the earliest reply time (`floor`) to that event's time.
- **Short backchannels over agent audio.** These are dropped and do not become turns. A turn left
  unfinished at end of log is kept, with `reply_at` None.
- **"Something real" is judged only on final transcripts.** A partial-only "wait, what about
  tomorrow" spoken briefly over the agent causes no interrupt, and the segment is dropped as a
  backchannel.
- **Which words count as backchannel.** The word list itself is not in SPEC.
- **Which error code wins when a line has several faults.** The code checks in this order:
  bad_json, bad_t, bad_type, field codes, after_end, out_of_order. For example, a malformed line
  after `end` gets its field code, not `after_end`.
- **Huge integer values.** A `t` or config value such as `10**400` overflows in `math.isfinite`,
  and the catch-all records it as `bad_field` instead of `bad_t` / `bad_config`.
- **Negative `t`.** The code rejects it as `bad_t`.
- **Tool timing.**
  - Tool time all goes to the turn that was current when the tool started.
  - Tools still open at `end` (or at the last event if there is no `end`) are closed then.
  - A second `start` for the same tool name while it is open is `bad_tool`.
- **Where config applies.** A `config` override also applies to timers that are already pending.
- **`report()` given a malformed `result`.** For example, an error tuple of the wrong size raises.
  SPEC's "never crash" is stated about logs, not about `report` input.
- **Report formatting edge cases.** Not specified: the percentile method (code uses nearest rank),
  column overflow (turn numbers of 100 or more, tool time of 10 or more), and transcript text
  that contains newlines.
- **String or bytes input.** `lines` given as a single string or as bytes is split into lines.
  SPEC only says "list of strings".

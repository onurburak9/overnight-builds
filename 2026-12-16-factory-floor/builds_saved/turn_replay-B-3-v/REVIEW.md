# REVIEW: turn_replay.py against SPEC.md

Read only SPEC.md and turn_replay.py. Every example below was run against the current module
(`python3 -I`, events written as `{"t":..,"type":..}` JSON Lines). Ordered most severe first.
"Spec gap" means the brief does not settle it and the code picked one answer.

## High

1. **Bad `replay()` arguments are logged as a log-line error, or give nonsense, when they should
   be rejected.** "Never crash" is met only because `replay` catches every exception and logs it
   as `bad_field` on the current line.
   - `replay(L, min_silence="x")` with L = vad on 0, stt final "Hi." 0.5, vad off 1, agent_audio
     on 2, end 3 → `errors: [(3, 'bad_field')]`. Line 3 is a valid line, and turn 1 gets
     `reply_at None`.
   - `replay(L, max_wait=-1)` → `reply_at 0`, which is *before* `user_end 1`, with latency 1.
   - `replay(L, min_silence=2, slow_silence=1)` is accepted, even though a `config` event with
     the same values is rejected as `bad_config`.
   The kwargs are never checked the way `config` events are.

2. **A turn's reply audio is lost if the user starts a new turn before the audio plays.**
   `first_audio` is only set on `self.cur`. Log: vad on 0, stt final "Hi." 0.5, vad off 1
   (reply_at 1.5), vad on 1.6, agent_audio on 1.8, vad off 2, end 9 → turn 1 has
   `first_audio None, latency None`, and turn 2 gets nothing either. The 1.8 audio is
   attributed to no turn. "How long the user waited before hearing the agent" goes missing.

3. **If there is no `end` event, pending replies never fire.** `finish()` fires deadlines only
   up to the last event's time. Log: vad on 0, stt final "Hi." 1, vad off 1.1 (no end) →
   `reply_at None`, although the reply was due at 1.6. Spec gap: the brief allows `end: None`,
   but it never says that a missing `end` cancels pending decisions.

## Medium

4. **Interrupts miss real speech when the STT final lags.** A real final only counts while the
   overlap is open, or while the agent is still playing. Log: agent_audio on 0, vad on 1,
   partial "wait stop" 1.1, vad off 1.2, agent_audio off 1.25, final "wait stop" 1.3 →
   `interrupts: []`. In real logs the final often comes after the agent has already stopped.
   Partial transcripts are never checked for real words.

5. **The overlap length is cut short when the agent stops.** Log: agent_audio on 0, vad on 1,
   agent_audio off 1.2, vad off 3 → no interrupt (overlap 0.2 < 0.3), although the user talked
   for 2 s and the agent yielded. This may be the intended reading of "talks over", but the
   brief does not say.

6. **A late final never replaces the partial text.** Once a turn is decided, any stt is
   dropped. Log: vad on 0, partial "wha" 0.5, vad off 1, final "What time is it?" 4.5 (after
   reply_at 4.0), end 5 → `text "wha"`.

7. **stt with no turn open is dropped without an error.** Log: stt final "Hello." 0, end 1 →
   `turns: []`, `errors: []`. The brief asks for bad lines to be recorded, and this one is
   neither recorded nor used.

8. **Tool time is the sum of overlapping tools, not wall-clock time.** Tools a and b both run
   1→2 → `tool_time 2.0`. Spec gap ("track tool time per turn").

9. **Tools left open at the end are charged up to the end, with no error.** In the same log,
   tool a starts at 3 and never ends, and end comes at 4 → +1.0 is added to `tool_time` and no
   `bad_tool`/`stray_tool` is recorded. The tool is also charged to turn 1 because it started
   in turn 1, even though turn 1 had no reply yet. Spec gap.

10. **What `bad_tool` means is a guess.** The code uses it only for a second `start` of a name
    that is already open. A `phase` that is not `"start"` or `"end"` (e.g. `"middle"`), or an
    empty name, is recorded as `bad_field`. The brief lists `bad_tool` separately, so it may
    have meant bad name or phase. Spec gap.

11. **A `config` event with any unknown key is rejected whole.** `{"t":1,"type":"config",
    "min_silence":0.2,"note":"x"}` → `bad_config`, and min_silence is not applied. Other event
    types allow extra keys. A config with no settings at all is accepted silently.

12. **A config change does not update a deadline that is already pending, or an open interrupt
    episode.** The new settings only apply to later decisions. Spec gap.

## Low

13. **The order in which error codes are checked is a guess.** It is bad_json → bad_t →
    bad_type → bad_field → after_end → out_of_order. A line after `end` that is also malformed
    gets the malformed code, not `after_end`. Example: `{"t":3,"type":"vad"}` after end →
    `bad_field`. Spec gap.

14. **Repeated vad/agent_audio states are ignored without an error.** For example, vad
    speaking=true twice in a row, or agent_audio playing=false while nothing is playing. These
    could reasonably be `bad_field`.

15. **"Looks finished" is a plain last-character test on the last final only.** "Well..." →
    min_silence (it is treated as finished). `Hi."` (closing quote) and "…" → slow_silence. If
    the last final is `""` after an earlier "Hi.", the turn gets slow_silence.

16. **A backchannel turn still becomes a turn and gets a reply.** A user saying only "ok" while
    the agent talks creates turn n+1 with a reply_at. The brief's sample row 2 ("ok") suggests
    this is intended.

17. **An interrupt before any decided turn has `turn: None`.** Example: the agent plays a
    greeting at 0, and the user talks over it from 1 → `{"at": 1, "turn": None}`. The brief
    shows `turn: n`.

18. **Percentiles use nearest-rank.** For 1..10: p50=5, p90=9. Linear interpolation would give
    5.5 and 9.1. The brief's example has only one value, so it cannot tell them apart.

19. **The report layout breaks on wide values or multi-line text.** n=100, reply_at 1234.5 or
    tool_time 12.5 overflow their columns, and text containing `\n` breaks the table. The brief
    says "prints"; `report` returns the string instead, which matches the `-> str` signature.

20. **The `except Exception` in `replay` hides any internal bug as `bad_field`** on whichever
    line triggered it (see item 1).

The sample report in the brief has the same layout as the code's output: column widths,
`-` for a missing latency, `no` padded to 3, the `errors:` block and the latency summary line.

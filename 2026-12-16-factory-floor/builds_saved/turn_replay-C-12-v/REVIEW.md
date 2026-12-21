# REVIEW: turn_replay.py vs SPEC.md

Fresh review, clause by clause. Most severe first. Each item names the spec clause, the
behaviour, and a concrete input (JSON events abbreviated `{t,type,...}`). Items marked
(verified) were run against the module; the rest come from reading the code.
No code was changed.

## High

1. **Bad arguments to `replay()` turn valid lines into `bad_field`, and events and turns are lost.**
   Clause: "never crash; record bad lines as ...". The four settings passed as arguments are never
   validated. A bad value raises inside `advance()` and the catch-all in `replay` blames the
   *log line* being processed. (verified)
   Input: `replay(L, min_silence="x")` with
   `vad on@0, stt "hi." final@0.5, vad off@1, vad on@2, end@3`
   gives `errors [(4,'bad_field'),(5,'bad_field')]`, `turns []`, `end None`. The log is fine.
   `min_silence=-5` is accepted silently and gives `reply_at 1` (= user_end). Config events
   reject `v <= 0`, but arguments do not.

2. **An interrupt before the first turn is never counted.**
   Clause: "If the user talks over the agent for long enough, or says something real ... count an
   interrupt." `_interrupt` records only `if self.turns`, so barge-in over a greeting or other
   agent audio before turn 1 is lost. (verified)
   Input: `agent_audio on@0, vad on@1, vad off@2, stt "wait stop." final@2.1, end@5`
   gives 1 turn and `interrupts []`, although the user spoke over audio for 1.0 s (> 0.3) and said
   real words.

3. **Latency is lost when agent audio starts before the modelled `reply_at`.**
   Clause: "how long the user waited before hearing the agent"; `latency = first_audio - user_end`.
   `first_audio` is set only on a playing=true edge *after* the turn is committed. If the
   real agent spoke earlier than the model predicts, the turn gets `first_audio None` and
   `latency None`. If an earlier turn exists, that earlier turn gets the audio instead. (verified)
   Input: `vad on@0, stt "hi." final@0.9, vad off@1, agent_audio on@1.2, end@3`
   gives reply_at 1.5 and latency None. The user heard the agent 0.2 s after stopping.
   The same happens when audio from a previous reply is still playing at commit: there is no
   new edge, so latency is None.

4. **The catch-all `except Exception` reports internal faults as `bad_field`.**
   Any bug or unexpected type in `event()` or `tool()` is recorded as `bad_field` against a
   possibly valid line, after state has been partly changed. This hides defects (see #1) and
   gives `bad_field` a meaning the spec does not give it.

## Medium

5. **A missing `end` and a present `end` treat pending replies differently.**
   With no `end`, `finish()` fires the pending reply at a time beyond the last event. With `end`,
   that turn gets `reply_at None`. (verified)
   Input: `vad on@0, vad off@1` gives `reply_at 4.0`. Adding `end@1.1` gives `reply_at None`.
   The spec says nothing either way; this is a documented decision, but the two results
   disagree.

6. **A VAD blip with no transcript becomes a turn with empty text.**
   Clause: "if we only have a partial transcript, wait up to `max_wait`". No transcript at
   all is handled the same as a partial. (verified)
   Input: `vad on@0, vad off@0.05, end@5` gives turn 1, text `""`, reply_at 3.05. A noise click
   becomes a turn.

7. **A log with STT but no VAD gives no turns.**
   STT with `cur is None` is dropped silently (no error). (verified)
   Input: `stt "hello." final@0, end@3` gives `turns []`, `errors []`.

8. **A late final transcript is dropped silently.**
   A final that arrives after the turn has been committed is ignored, with no error and no text
   added. (verified)
   Input: `vad on@0, stt "hi." final@0.9, vad off@1, stt "there." final@1.8, end@3` gives
   text `"hi."`.

9. **Backchannel speech over agent audio is removed from the turns.**
   Decision in `_commit`: a segment that overlapped agent audio, was not an interrupt and ended
   while audio played is discarded. The spec only says such speech is not an *interrupt*. It
   does not say it is not a turn. Turn numbering then differs from a reading that keeps it.
   Input: `agent_audio on@0, vad on@1, vad off@1.2, stt "yeah" final@1.25, end@5` gives no turn.

10. **A "real speech" interrupt ignores time and agent state.**
    A final with real words interrupts if the segment *ever* overlapped audio, even when the
    overlap was tiny and the agent has since stopped. The interrupt time is the STT time, not the
    overlap time.
    Input: `agent_audio on@0, vad on@0.98, agent_audio off@1.0, vad off@2, stt "tell me more" final@2.1`
    gives an interrupt at 2.1 after a 0.02 s overlap.

11. **The backchannel list is a guess.**
    Clause: "not just 'yeah' / 'ok'". `BACKCHANNEL` includes `yes`, `right`, `sure`, `got it`,
    `oh`, `k`. It does not include `no`, `thanks` or `cool`, so `"no"` over audio is an
    interrupt and `"cool"` is real speech. Only finals count; a long real-word partial does not.

12. **Precedence between error codes is not in the spec.**
    The order is bad_json > bad_t > bad_type > bad_field/bad_tool/bad_config > after_end >
    out_of_order. A malformed line after `end` is reported as its malformation, not `after_end`.
    (verified)
    Input: `end@1`, `{t:2,type:vad}` gives `bad_field`, and `{t:"x",type:end}` gives `bad_t`.
    An out-of-order line after end gives `after_end`.

13. **One unknown key rejects the whole config.**
    `{t:0,type:config,min_silence:0.1,foo:1}` gives `bad_config`, and the valid `min_silence` is
    not applied. (verified: reply_at 1.5, not 1.1) Also, `slow_silence < min_silence` is
    accepted, and `interrupt_min: 0` is rejected.

14. **Negative `t` is `bad_t`.**
    The spec does not say this. `{t:-0.1,...}` gives `bad_t`. Equal timestamps are allowed
    (not `out_of_order`).

15. **Tools attach to the last *committed* turn.**
    A tool that starts while the next user segment is still pending is added to the previous
    turn. A tool before any turn is `stray_tool`. A second start of an open tool name is
    `bad_tool`. An end with no start is `stray_tool`. A tool still open is closed at `end`, or
    at the last event time when there is no `end`. A tool that spans turns counts entirely to
    its start turn. All of these are reasonable, but none is in the spec.

## Low

16. **Ties go to the reply.**
    A timer due exactly at an event's `t` fires before the event (`x <= t`). (verified)
    Input: `vad on@0, stt "hi." final@0.5, vad off@1, vad on@1.5` commits turn 1 at 1.5, and
    the new speech starts turn 2. It is not treated as the same turn resuming.

17. **The "looks finished" test is strict.**
    `"Really?"` with a closing quote, `"(ok.)"` or `"wait…"` ends in a character other than
    `.?!`, so it waits `slow_silence`. The test also uses only the last final, so a later partial
    is ignored for both timing and `text`.

18. **`report()` can crash, and wide values break the layout.**
    Clause: "match the layout". The example layout matches exactly (verified). But
    `report(None)`, `{"turns":[None]}` and `{"turns":[{"n":1,"reply_at":"x"}]}` all raise
    (verified). Turn 100+, reply_at >= 10000 and tool_time >= 10 overflow the fixed widths and
    shift columns. Text with a newline breaks a row onto two lines. (verified with `n=100`,
    `reply_at 12345.6`, `tool_time 1000.25`, text `"a\nb"`)

19. **The percentile method is undefined in the spec.**
    The code uses nearest rank: latencies [1.0, 2.0] give p50 1.000 and p90 2.000 (verified).
    An interpolating reader would give p50 1.500.

20. **Values are rounded to 6 decimals.**
    `reply_at`, `latency` and `tool_time` are rounded with `round(x, 6)`. Callers that compare
    with exact float sums can differ in the last digits.

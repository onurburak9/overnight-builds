# FIX_NOTES: REVIEW.md findings -> decision

| # | Finding | Decision | Why |
|---|---------|----------|-----|
| 1 | Tool started before endpoint rejected / charged to wrong turn | **Fixed** | "Track tool time per turn": a tool started while a turn is pending (user stopped, words heard) now belongs to that pending turn. The turn dict is built early and reused at commit, so open tools keep pointing at it. With no pending or committed turn, a start is still `bad_tool`. |
| 2 | Pending turn at `end` dropped silently | **Fixed** | The user clearly spoke; adding `end` should not delete a turn. At end of input (end event or cut-off) a pending turn commits at its computed endpoint (same result as without `end`; `reply_at` may be after `end`). |
| 3 | Cut-off logs fire pending interrupt timers | **Fixed** | An interrupt needs the overlap to be seen lasting `interrupt_min`. Pending interrupt timers are now dropped at end of input; endpoint timers still fire. |
| 4 | Real speech interrupt requires VAD overlap | **Fixed (partly)** | Brief says "long enough **or** says something real". Real (non-backchannel) STT during playback now interrupts without VAD overlap, except while a turn is still pending (that STT is most likely the pending turn's own late transcript). |
| 5 | Audio before `reply_at` never sets `first_audio` | **Fixed** | Latency is `first_audio - user_end`, independent of our computed `reply_at`. Audio starting while a turn is pending is recorded as that turn's `first_audio`; cleared if the user resumes speaking (turn continues). Audio already playing at commit (no rising edge) is still not counted: that is the previous reply. |
| 6 | No turn without VAD / without transcript / mid-utterance start | Rejected | Brief times everything from "after the user stops speaking" (VAD), and a turn has a `text`; VAD with no words is treated as noise. A lone leading `vad false` is ambiguous (could be a duplicate). |
| 7 | Newer partial ignored when a final exists | Rejected | Brief literally says the delay depends on the "last final transcript"; partial-only gets `max_wait`. |
| 8 | Bare last-character "finished" test | Rejected | Brief: "ends in `.`, `?` or `!`". Kept literal. |
| 9 | Backchannel list beyond yeah/ok | Rejected | Brief gives examples ("not just ..."); list of fillers is a reasonable reading; yes/no kept as real answers. |
| 10 | Config choices | Rejected | Rejecting a config with unknown/invalid keys as `bad_config` is the safer reading; re-arming in-flight timers is a defensible choice. No behaviour change. |
| 11 | Bad kwargs silently replaced by defaults | Rejected | Errors are `(line, code)` for log lines; `replay` must never crash. Kept fallback. |
| 12 | Error-code precedence | Rejected | Order (schema checks, then after_end, then out_of_order) is consistent; brief does not define it. |
| 13 | Parallel tools double-count; unclosed tools vanish | Partly fixed | Unclosed tools at end of input are now reported as `(start_line, "bad_tool")` (errors kept sorted by line); no time is charged. Parallel tools still sum per-tool time (brief says "tool time", not wall time). |
| 14 | Interrupt bookkeeping | Rejected | One interrupt per playback, `turn: None` with no turn, boundary choices are reasonable and unstated by brief. |
| 15 | Report width / percentile / prints vs returns | Rejected | Example layout matches exactly; signature `-> str`; nearest-rank is a standard percentile. |
| 16 | Minor | Rejected | Harmless. |

## Checks run
- `python3 -m pytest -q`: 11 passed (4 original, unchanged and still passing; 7 new for findings 1-5, 13).
- Reviewer's example logs for 1-5 rerun via the new tests.
- Random fuzz (50k logs, ordered and shuffled): no exceptions, no negative latency or tool time.

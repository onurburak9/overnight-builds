# FIX_NOTES: REVIEW.md findings -> turn_replay.py

| # | Finding | Verdict | What / why |
|---|---------|---------|------------|
| 1 | Huge ints crash (`OverflowError`); kwargs unvalidated | **Fixed** | `_num` converts via `float()` and treats overflow as not a number -> `bad_t` / `bad_config`. Keyword settings are validated with the same rule as config; invalid values fall back to the defaults (spec: never crash). |
| 2 | Config event sets reply_at before the event | **Fixed** | Timers due before the event still fire with the old settings; a config event that arrives while a reply is pending sets a floor, so reply_at >= config t. Same floor for an open overlap's interrupt_min. |
| 3 | Agent audio credited to wrong turn | **Fixed** | Audio start is credited to the latest turn the user has finished (the previous one while the user is mid-turn), if it has no first_audio. Spec defines latency as how long the user waited to hear the agent. If the user resumes a pending turn after its audio started, that is a new turn (avoids negative latency). Sub-point "audio already playing when the reply fires" rejected: no start was seen, so first_audio stays null (documented). |
| 4 | Interrupt invented after log stops | **Fixed** | Without `end`, the open overlap is only checked up to the last event's t. Pending replies still resolve at their deadline (documented choice, kept). |
| 5 | Agent starting over the user never an interrupt | **Fixed** | Agent audio starting while the user speaks opens an overlap too; spec says "talks over the agent for long enough, or says something real". |
| 6 | Interrupt with `turn: null` | **Fixed** | If playback answers no turn (e.g. greeting), the interrupt goes to the user's current turn, which is marked interrupted. Spec shape is `{"at", "turn": n}`. |
| 7 | Empty final reuses older final's punctuation | **Fixed** | Latest final's text (possibly empty) is tracked; empty -> not finished -> slow_silence. |
| 8 | Silence capped at max_wait; late final appended to text | **Rejected** | Reading "max_wait" as the longest any reply waits is reasonable and documented; with defaults it never binds. Text is what the user said in the turn, so a late final belongs to it. |
| 9 | Bad tool phase is bad_field not bad_tool | **Rejected** | Consistent rule: field-shape errors are bad_field for every type; bad_tool is for tool sequencing (double start, never ended). Now documented. |
| 10 | Bad lines after end not after_end | **Rejected** | Documented validation order; both readings valid, kept the existing one (existing test relies on it). |
| 11 | Silent drops (stt before vad, repeated states) | **Rejected** | Lines are well-formed; no spec code fits. Not errors. |
| 12 | Backchannel opens a turn | **Rejected** | Matches spec example (turn 2 "ok"). |
| 13 | Tool attribution/naming | **Rejected** | Spec only says "track tool time per turn"; choice is documented. |
| 14 | report() details | **Partly fixed** | Whitespace/newlines in text are collapsed to single spaces so rows stay one line. Nearest-rank percentiles kept (spec cannot decide); n >= 100 widening accepted. |
| 15 | Minor parsing choices | **Rejected** | Reasonable, documented choices. |

Tests: the original 4 tests were correct and still pass; 7 regression tests added for
findings 1-7 and 14 (11 total, all pass). A 20,000-case random fuzz found no crashes, no
negative latency, no reply_at before user_end and no null interrupt turn.

# FIX_NOTES

Each finding is judged against the SPEC.md sentence it quotes. "Open questions (spec silent)" are left alone.

| # | Finding | Verdict | Why / change |
|---|---------|---------|--------------|
| 1 | A finished final followed by a partial waits `max_wait` | **fixed** | Spec: "if we *only* have a partial transcript, wait up to `max_wait`". If a final exists, the last final decides. `compute_deadline` now uses `max_wait` only when there are no finals. Reviewer input: `reply_at` changes from 4.0 to 1.5. |
| 2 | A 0.01 s overlap counted as an interrupt | **fixed** | Spec: "talks over the agent for long enough". The duration that matters is the overlap with agent audio, not how long the user spoke. The code now measures overlap (user speaking AND agent audio playing), closes it when either side stops, and compares that to `interrupt_min`. |
| 3 | Missed talk-over when the user started before the agent | **fixed** | Same sentence. An overlap now also opens when `agent_audio playing:true` arrives while the user is speaking. Reviewer input now gives an interrupt `{at: 2, turn: 1}`. |
| 4 | Real words said after the overlap ended still counted | **fixed** | "talks over the agent ... or says something real" describes interrupting the agent. Words from a speech segment that never overlapped agent audio do not interrupt it. The real-words check now applies only to finals of the most recent speech segment, and only if that segment overlapped agent audio. |
| 5 | Real words over the agent ignored when their final arrives after the reply was decided | **fixed** | Same sentence. Late finals (already appended to the decided turn's text) now go through the same real-words check. Reviewer input gives `{at: 2.1, turn: 1}`. |

Side effects:
- `at` is now the start of the overlap that caused the interrupt: the overlap start for a long talk-over, or the first overlap of the speech segment for real words. In the old cases (the user starts speaking over playing audio) this equals the old value. The spec leaves `at` open. It changed only where findings 3 and 4 forced it.
- Overlap length is measured at event times and at end of log (the end event, or the last event), as before.
- No changes to backchannel words, tool ownership, error codes, config handling or report layout.

Checks run: `python3 -m pytest -q`, 12 passed. These are the 4 original tests, including the spec example report, which is unchanged byte for byte. The new `test_fixes.py` holds each reviewer input plus a 300-log random fuzz test (no crashes, no internal-exception `bad_field`).

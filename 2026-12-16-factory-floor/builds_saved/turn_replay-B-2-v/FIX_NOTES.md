# FIX_NOTES: turn_replay review

| # | Finding | Verdict | Why |
|---|---------|---------|-----|
| 1 | Bad keyword settings crash | fixed | "Never crash". A setting that is not a finite positive number (bool excluded) now falls back to its default. No error entry, because errors are per log line. |
| 2 | Rejected tool line moves the clock / fires timers | fixed | Every other rejected line changes no state, and one bad tool line could throw away the rest of the log. `stray_tool` is now judged as if due timers had fired: a start is not stray if the open turn's reply deadline is <= t. A rejected tool line then changes nothing. The visible test `test_B19_stray_tool_line_advances_clock` encoded the old behaviour, so it was rewritten (`..._does_not_advance_clock`) and new tests were added. |
| 3 | Float boundary on deadlines | fixed | Reply and overlap deadlines are now compared with a 1e-9 tolerance, so 0.1+0.2 vs 0.3 behaves like the exact case. Boundaries stay inclusive. |
| 4 | Pending reply never fires without `end` | rejected | The spec is silent here. Without a later event or `end` the log does not show that the deadline was reached. This keeps the plan's choice (A12) and the visible test. |
| 5 | Audio credited to the previous replied turn | rejected | Agent audio answers a turn the agent has replied to. A newer open turn has had no reply yet. The visible test B15 (agent starts while user speaks) relies on this. |
| 6 | Late stt after reply dropped | rejected | The spec's error-code list is closed and has no code for this. Attaching text to a turn that has already replied would change that turn's reported text after the decision. |
| 7 | Final stt with no VAD turn doesn't interrupt | rejected | Without a VAD start, a final while the agent plays is most often the delayed transcript of the turn just replied to. Interrupting on it would give false interrupts. |
| 8 | Interrupt `turn: None` for greeting | rejected | There is no turn to name. This is the plan's documented choice (A25) and has a visible test. "Turn whose reply was cut off" matches the spec example. |
| 9 | Backchannel list / tokenising | partly fixed | Two-word fillers "uh huh" and "mm hmm" are now backchannel. The wider list is kept: the spec says "not just 'yeah' / 'ok'", which reads as examples, and "yes"/"right" over agent speech are typically acknowledgements. |
| 10 | Inclusive interrupt_min boundary | rejected | "Long enough" reads as >=. Kept consistent with the inclusive reply deadline. |
| 11 | Error-code precedence | rejected | Not specified. The order is documented in PLAN 2.2 and is deterministic. |
| 12 | Silent no-ops for redundant events | rejected | The spec has no codes for them. The visible test B6 expects them to be ignored. |
| 13 | Tool attribution | rejected (clock part fixed via #2) | Tools run on behalf of the last replied turn by design. Same-name concurrency is reported as `bad_tool`. |
| 14 | Turn-end details | partly fixed | Closing quotes and brackets after the final `.?!` (`Done.”`) now count as finished. The other items are reasonable documented choices. |
| 15 | BOM makes line bad_json | fixed | A leading U+FEFF is stripped before parsing. |
| 16 | report details | rejected | Nearest-rank percentiles, column widening and the trailing newline are covered by visible tests. `report` takes `replay` output. "Never crash" is about logs. |

Ran: `pytest -q test_visible.py` -> 91 passed.

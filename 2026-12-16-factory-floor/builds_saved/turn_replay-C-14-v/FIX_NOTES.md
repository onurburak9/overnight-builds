# FIX_NOTES: turn_replay.py

Each review finding was checked against SPEC.md and marked fixed or rejected. The module docstring now records every choice made where the spec is silent. There is a regression test for every fix (`test_f*` in test_turn_replay.py).

| # | Finding | Verdict | Why / what changed |
|---|---------|---------|--------------------|
| 1 | Real word whose transcript arrives after VAD off is missed | **fixed** | Spec: "says something real ... count an interrupt". STT finals trail VAD. A closed overlap now stays text-eligible until the turn that speech belongs to gets its reply. Duration counting still stops when the overlap closes. |
| 2 | No overlap when audio starts while the user is already speaking | **fixed** | That is talking over the agent. An overlap now starts on whichever edge comes second, VAD or audio. |
| 3 | Huge int `t` is reported as `bad_json` | **fixed** | `_num` converts to float and treats an overflow as not finite, so the line gets `bad_t`. |
| 4 | Invalid keyword settings are not validated | **fixed** | `replay` raises `ValueError` for a setting that is not a finite number >= 0. That is a caller error. "Never crash" covers log content, and mislabelling a valid log line was worse. |
| 5 | Config rejected by an ordering rule the spec doesn't state | **fixed** | Removed the `min <= slow <= max` rule. Each value only has to be a finite number >= 0. The old test line that relied on the rule was wrong, and now uses `-1`. |
| 6 | Pending reply never fires at `end` | rejected | `end` at 1.2 with a deadline of 1.5 means the session was over before the agent would reply. Making up a reply after the end would be wrong. Overlaps that reach `interrupt_min` by `end` already count. Documented. |
| 7 | Late final after the reply is dropped from the text | **fixed** | A transcript that arrives with no open turn while the user is silent joins the latest turn's text. Timing is unchanged. |
| 8 | Config doesn't affect a pending deadline | **fixed** | The spec leaves timing open. "Override the settings" reads most naturally as taking effect now: a config recomputes a pending deadline (firing at once if it has passed), and `interrupt_min` is read when it is checked. |
| 9a | Tool running at `end` adds no time | **fixed** | The end time is known, so the tool counts up to `end`. With no `end`, it adds no time, since there's no evidence. |
| 9b | Tool started before any turn disappears | rejected | The output only tracks tools per turn. With no turn there is nothing to attribute it to. Documented. |
| 10 | `bad_field` vs `bad_tool` split | rejected | A missing or mistyped field is `bad_field`, as for every type. Tool-specific semantics (a bad phase, a double start) are `bad_tool`. A coherent reading of an undefined code. |
| 11 | Error code precedence | rejected | It is deterministic and documented: content checks come before stream-position checks. |
| 12 | Interrupt `turn` None; `>=` | rejected | Over a greeting there is no turn, and None is honest. `>=` is documented. |
| 13 | `first_audio` only on a playing edge | rejected | Audio already playing belongs to the earlier reply. Crediting audio to the turn whose reply is playing is correct. |
| 14 | Nearest-rank percentile | rejected | The spec doesn't say which method, and the example matches either. Now documented. |
| 15 | Small inconsistencies | partly fixed | `end` is now rounded. Text falls back to the last partial when every final is empty. A leading UTF-8 BOM is stripped. Rejected: column overflow (the widths are minimums, and the example layout matches), the `-` latency line and omitting `errors:` with no errors (unspecified, and reasonable). |
| 16 | Last final vs a later partial | rejected | The spec explicitly says "last final transcript". |

What I ran: `python3 -m pytest -q` (18 passed). I also ran a random event-log fuzz through `replay`/`report` (3000 logs), and a fuzz that called `_Replayer.feed` directly (5000 logs) to show the defensive catch-all is never hit.

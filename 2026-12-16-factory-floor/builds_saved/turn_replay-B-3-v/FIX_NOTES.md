# FIX_NOTES: REVIEW.md findings

| # | Verdict | Why / what changed |
|---|---------|--------------------|
| 1 | fixed | Bad kwargs are caller errors, not log lines ("never crash" is about messy logs). `replay` now raises `ValueError` for any setting that is not a finite number > 0, or when slow_silence < min_silence (same rules as `config`). Test added. |
| 2 | fixed | "How long the user waited before hearing the agent": a reply's audio now goes to the latest decided turn that has no `first_audio` yet (reply_at <= t), even if the user has started a new, undecided turn. Test added. |
| 3 | rejected | Spec gap. Without `end` we do not know the log kept running or that the user stayed silent; we keep "horizon = last event" (PLAN D17) and do not invent a decision. |
| 4 | fixed | "Says something real" while talking over the agent: the episode stays eligible after the agent stops, until the next vad speaking=true, so a lagging real final still counts. The visible test that expected no interrupt in that exact case was changed; new tests for real vs backchannel lagging finals. Partials are still not used (unstable). |
| 5 | rejected | "Talks over" = simultaneous speech; overlap ends when the agent stops. Real words after that are covered by #4. |
| 6 | fixed | A final that arrives after a partial-only turn was decided (user not speaking, no newer turn) now sets the turn's text. Timing is not revisited. Test added. |
| 7 | rejected | The line is well formed; none of the brief's codes describes it. Ignored as before. |
| 8 | rejected | Spec gap; sum of tool durations kept (PLAN D21, visible test). |
| 9 | rejected | Spec gap; unclosed tools close at the horizon and stay with the turn they started in (D21). |
| 10 | fixed | `bad_tool` is the brief's tool-specific code, so a tool event with an empty name or a phase other than start/end is now `bad_tool` (duplicate start stays `bad_tool`). Missing / wrong-type name or phase stays `bad_field`, like other types. Visible test B9 updated, one added. |
| 11 | rejected | Rejecting unknown keys catches typos in settings ("min_silense"), which is the point of `bad_config`; empty config is a harmless no-op. |
| 12 | rejected | Spec gap; config applies from its time onward (D11, visible test). |
| 13 | rejected | Spec gap; a malformed line keeps its parse code (D6/D9, visible test). |
| 14 | rejected | Repeated states are harmless in messy logs; treating them as no-ops is safer than flagging. |
| 15 | rejected | Brief says literally "ends in `.`, `?` or `!`" of the last final; the code does exactly that. |
| 16 | rejected | Intended, as the brief's sample row 2 ("ok") shows. |
| 17 | rejected | A greeting interrupt answers no user turn; `None` is the honest value. |
| 18 | rejected | Spec gap; nearest-rank kept (D24). |
| 19 | fixed (part) | Whitespace/newlines in text are collapsed to single spaces in the report so a row stays one line. Wide values just widen the column (D23). `report` returns a str per the `-> str` signature. |
| 20 | rejected | The catch-all is the "never crash" safety net; with #1 fixed it no longer masks argument errors. |

Ran: `pytest -q test_visible.py` -> 98 passed.

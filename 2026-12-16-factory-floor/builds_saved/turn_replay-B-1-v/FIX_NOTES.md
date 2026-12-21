# FIX_NOTES

Tests: `pytest -q test_visible.py` -> 83 passed (78 original + 5 new regression tests).

| # | Finding | Verdict | Why / what |
|---|---------|---------|-----------|
| 1 | OverflowError on huge ints (t, config, kwargs) | **fixed** | Breaks "never crash". Added `_finite()` (isfinite that catches OverflowError). Huge `t` -> `bad_t`, huge config value -> `bad_config`, huge kwarg -> ValueError. |
| 2 | `report(None)` / `report({"turns":[None]})` crash | **fixed** | Cheap defensiveness. Non-dict result is treated as empty, non-dict turns are skipped, non-finite latencies are ignored for percentiles. |
| 3 | Late STT final after reply / stt before any vad dropped | rejected | Spec gap. A turn's text is what was known when the agent decided; the brief explicitly allows replying on a partial. Attaching later text would misrepresent the decision. Kept as is. |
| 4 | No latency when audio already playing at reply time | rejected | Latency needs an audio *start* after the reply; audio already playing is not the reply. Crediting late audio to the last replied turn is a consistent choice. |
| 5 | Interrupt with `turn: None` | rejected | Talking over audio that belongs to no turn (e.g. greeting) is still an interrupt; `None` honestly says there is no turn. |
| 6 | Backchannel is exact whole-string match | **fixed** (main part) | "just yeah / ok" naturally includes combinations like "yeah, ok", "yeah yeah", "uh-huh yeah". Now a final is non-real if it consists only of backchannel phrases. "ok thanks" stays real speech. Partial-only and audio-starts-mid-speech behaviour unchanged (spec gap). |
| 7 | Unclosed tool -> tool_time 0 + stray_tool | rejected | Spec gap; an unmatched start is a stray event and its duration is unknown. Kept. |
| 8 | Pending replies not fired past last event / end | rejected | Intended: nothing happened after the log ended. |
| 9 | Config takes effect at its own t | rejected | Reasonable; a reply cannot be decided before the setting was known. |
| 10 | Strict config validation | rejected | Matches `bad_config` code in the brief; consistent choices. |
| 11 | Literal finished-sentence test | rejected | Brief says literally "ends in `.`, `?` or `!`". |
| 12 | Error code precedence | rejected | Consistent, unspecified. |
| 13 | report layout details | partly fixed | Newlines in turn text are now flattened to spaces so a row stays one line. Nearest-rank percentiles, column overflow for wide values, and omitting `errors:` when empty are kept (layout matches the example). |
| 14 | Minor | rejected | Behaviour is reasonable; no change. |

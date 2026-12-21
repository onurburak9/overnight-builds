# FIX_NOTES: turn_replay (T5)

| # | Finding | Verdict | Why / what changed |
|---|---------|---------|--------------------|
| 1 | `replay` raises OverflowError for huge int `t` (timer arithmetic) | **Fixed** | Spec: "`replay` never raises for bad log content", and P3 accepts any int. Added `_add`/`_sub`: on OverflowError (or a non-finite float result) they compute exactly with `fractions.Fraction`. Used for reply due (R2/R3), interrupt due (B1), latency (G2) and tool_time (G3/G4, which had the same bug). Normal inputs are unchanged (plain int/float arithmetic). Ints were not rejected as `bad_t` because the spec allows them. |
| 2 | `report` raises OverflowError formatting huge times | **Fixed** | O2 defines no error path. Added `_f3`: uses `format(x, ".3f")` exactly as O4 states, and only if that raises falls back to exact half-even rounding to 3 decimals. Row/latency-line widths are unchanged (`>8`, `>7`, `>5`). |
| 3 | Newlines inside turn text break report lines | **Rejected** | O4 says text_field is the text (truncated at 30). Spec gives no escaping rule; every line still ends with `\n` (O2). Code follows the literal wording; spec gap noted. |
| 4 | Float due times (0.1+0.2 > 0.3) | **Rejected** | R2 says due at `vad_off + silence`, no tolerance; current behaviour is spec-conformant. |
| 5 | Function arguments not validated | **Rejected** | Spec only validates `config` events (C1) and "never raises" covers log content, not arguments. |
| 6 | Word-less partial replaces pending partial | **Rejected** | U2: the latest partial is the pending partial; R3 then needs >=1 word. Code matches. |

Tests: added `test_huge_int_t_never_raises` to `test_visible.py`. `pytest -q test_visible.py` -> 80 passed.

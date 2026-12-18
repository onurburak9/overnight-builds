# FIX_NOTES

| # | Finding | Decision |
| --- | --- | --- |
| 1 | OverflowError on huge ints | **Fixed** |
| 2 | Newlines in turn text break report rows | Rejected (spec gap, O4 followed literally) |
| 3 | Float rounding in due-time comparisons | Rejected (float arithmetic is the spec's reading) |
| 4 | `reply_at` can go backwards (R4 partial) | Rejected (the spec requires it) |
| 5 | Non-str lines crash | Rejected (outside the API) |
| 6 | Python whitespace wider than ASCII | Rejected (reading choice, kept) |

## 1. Fixed
P3 and C1 accept any finite int, and a Python int is always finite, so a 401-digit `t` or config
value is valid. The crash came from mixing such an int with a float (`vad_off + silence`, the
interrupt due time, `latency`, `tool_time += ...`), which contradicts "replay never raises".
The fix adds `_add`/`_sub`, which do normal arithmetic and fall back to exact `Fraction`
arithmetic only on OverflowError. Comparisons between int, float and Fraction are exact in
Python, so the timer logic is unchanged. Ordinary logs still produce plain int/float values.
`report` formats through `_f3`, which uses `f"{x:.3f}"` and falls back to exact half-even
rounding of the value, so huge values print as digits instead of raising.

## 2. Rejected
O4 defines `text_field` as the text, or its first 27 characters plus `...`. It says nothing
about escaping or replacing characters. Changing the text would break O4 as written. Spec gap:
the code still follows the spec as written.

## 3. Rejected
P2 says JSON is parsed with `json.loads` defaults, so `0.1` and `0.2` are binary floats.
Even exact arithmetic on those floats gives `0.1 + 0.2 > 0.3`. Getting the reviewer's result
would need decimal parsing, which the spec rules out.

## 4. Rejected
R4 says a partial's past-due R3 reply "fires at its due time (`reply_at < t`)". The behaviour
the reviewer saw is what the spec requires.

## 5. Rejected
The API takes "a list of strings". "Never raises for bad log content" is about the content of
those strings, not about other input types.

## 6. Rejected
The spec says "stripped of surrounding whitespace" and "whitespace-separated", and the module
is Python. `str.strip()` and `str.split()` are the natural reading, so the code stays as it is.

## Tests
The earlier tests were correct and still pass. Three tests were added: huge-int times through
turns, tools, latency and report; a huge config value; and a check that normal values stay
plain numbers. `python3 -m pytest -q` passes 11 of 11. The reviewer's repro inputs for 1 now
return results and no longer raise.

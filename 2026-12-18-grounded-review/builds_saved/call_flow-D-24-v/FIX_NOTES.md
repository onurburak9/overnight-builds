# Fix notes

| Finding | Verdict | Why |
|---|---|---|
| 1. Huge integer `t` / `conf` raises OverflowError | **Fixed** | Contradicts "Logs are messy: never crash; record bad lines as `(line_number, code)`". `_number()` now catches `OverflowError` from `math.isfinite`, so such a `t` is `bad_t` and such a `conf` is `bad_field`. |
| 2. "uhh" and "O.K." interrupt a prompt | **Fixed (narrowly)** | Contradicts "the caller can talk over them, but "uh" / "ok" ... shouldn't interrupt". "O.K." is the word ok with dots, and "uhh" is the word uh drawn out; the code already accepts "Okay." and "Uh, okay.", so these were a normalisation gap. Only `_is_filler()` changed: letter-dot-letter is joined ("o.k." -> "ok") and `u+h+` reads as "uh". PIN and menu parsing are untouched. Other fillers ("mm-hmm") stay as they were (listed under open questions). |

Open questions (spec silent): left as they are; no behaviour there was changed.

## Checks run
- `pytest -q`: 10 passed (6 original in `test_call_flow.py`, 4 new in `test_fixes.py` covering both fixes and that real speech after "ok" still barges in).
- Spec summary example still matches exactly (original test).
- Random fuzz, 20,000 messy logs (huge ints, NaN, wrong types, odd fields) through `run_call` + `summary`: no exception.

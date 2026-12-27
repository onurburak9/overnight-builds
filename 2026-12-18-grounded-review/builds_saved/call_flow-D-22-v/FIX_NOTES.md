# Fix notes

## 1. A large integer `t` or `conf` crashes `run_call` -> FIXED

Spec: "Logs are messy: never crash; record bad lines as `(line_number, code)` ...".
Reproduced: a 400-digit integer in `t` or `conf` raised `OverflowError` from `math.isfinite`.
`_num()` now treats a number too large for a float as not a valid number, so the line is recorded
as `bad_t` (for `t`) or `bad_field` (for `conf`), the same codes the module already uses for other
non-finite values. Test: `test_fix_huge_int_does_not_crash`.

## 2. A spoken PIN that opens with "uh" / "ok" is thrown away as filler -> FIXED (filler part only)

Spec: "ask for their 4-digit PIN (spoken or keyed)" and ""uh" / "ok" or low-confidence speech
shouldn't interrupt." Reproduced: "uh 1 2 3 4" was judged filler (digits were stripped before
matching) and ignored, while "okay one two three four" worked. The spec only keeps filler from
interrupting; it does not make a spoken PIN filler. `_is_filler()` now returns False for any
utterance that contains a digit. "uh 1 2 3 4" and "ok 1234" now verify; pure filler ("uh, ok")
is still ignored and still does not interrupt. Test: `test_fix_filler_prefixed_pin`.

Not changed: how menu speech is matched. "uh, 0" in the menu is no longer ignored; it is now a
no-match and re-prompts, the same as "ok, two". The review lists "a spoken digit counts only when
it is the only word" under Open questions (spec silent), so that rule stays as it is.

## Open questions

Left exactly as they were, per instructions.

## Checks run

- `python3 -m pytest -q`: 14 passed (12 original + 2 new).
- Both review reproductions rerun: no crash (errors `(2, "bad_t")`, `(2, "bad_field")`);
  "uh 1 2 3 4" -> `verified: True`, `menu` said at 3.0.
- The spec's summary example test still matches byte for byte.

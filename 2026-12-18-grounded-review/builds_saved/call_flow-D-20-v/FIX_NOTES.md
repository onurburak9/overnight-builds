# Fix notes for call_flow.py

| Finding | Decision | Why |
|---|---|---|
| 1. Deeply nested JSON raises RecursionError | **Fixed** | Contradicts "Logs are messy: never crash; record bad lines as `(line_number, code)`". `json.loads` is now guarded for `RecursionError` as well as `ValueError`; the line is recorded as `bad_json` (both a bare `[[[...` line and nesting inside an otherwise valid event). |
| 2. Int `t` / `conf` too large for a float raises OverflowError | **Fixed** | Same sentence. `_num` now returns False when `math.isfinite` overflows, so such a `t` is `bad_t` and such a `conf` is `bad_field`, the codes the spec lists for those fields. |
| 3. Caller cannot talk over `transfer_notice`, `goodbye`, `transfer_failed` | **Rejected (no change)** | The sentence "the caller can talk over them, but ... shouldn't interrupt" reads naturally as barge-in on the prompts that wait for an answer, which the code supports. Applying it to closing prompts would require deciding what such an interrupt does (cancel the transfer? reopen the menu? hang up early?), which the spec does not settle; the review itself lists that effect as an open question. Changing it would invent behaviour, so it stays as it is. |

Open questions in REVIEW.md were left untouched.

## Checks run
- `python3 -m pytest -q`: 12 passed (10 original + 2 new tests for findings 1 and 2).
- Replayed the review's inputs: 100000 `[` -> `(2, "bad_json")`; nested extra field -> `bad_json`;
  400-digit `t` -> `bad_t`; 400-digit `conf` -> `bad_field`; a 5000-digit int (beyond Python's
  int-parse limit) -> `bad_json`, no crash. The spec example summary still matches exactly.

# Fix notes

| Finding | Verdict | Why |
|---|---|---|
| 1. A `result` or `status` that can't be hashed crashes `run_call` | **fixed** | This breaks the spec's "Logs are messy: never crash". `_validate` now checks that `result`/`status` is a string before the set lookup, so these lines are recorded as `bad_field`. |
| 2. A huge integer `t` or `conf` crashes `run_call` (OverflowError) | **fixed** | This also breaks "never crash". `_num` now catches the `OverflowError` and returns False, so the line is recorded as `bad_t` or `bad_field`. |
| 3. A failed transfer to `front_desk` gets no second `front_desk` try | **rejected** | The spec says "If a transfer fails, try `front_desk` once before giving up." That sentence fits two readings: "attempt `front_desk` once in all" or "one more attempt after any failure". The code follows the first reading, which is consistent with the sentence. The review itself notes the other reading. Since the spec doesn't settle it, the behaviour stays as it is. |

The "Open questions (spec silent)" section was left as it is.

## Checks run
- `python3 -m pytest -q`: 10 passed. That is the 8 original tests plus 2 new regression tests, one for each fix.
- A fuzz run of 20,000 random logs through `run_call` and `summary`, with fields of mixed types, NaN, huge ints, lists and dicts: no exceptions.

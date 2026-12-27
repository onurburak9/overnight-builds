# Pipeline D: Solo + grounded review + grounded fix (Night 11, reused unchanged except the module name)

## D2 Reviewer
You are a fresh reviewer. Read {WS}/SPEC.md and {WS}/{TASK}.py only (ignore other files).
List in {WS}/REVIEW.md every place where the code contradicts something SPEC.md actually says. For
each finding, quote the exact sentence of SPEC.md it breaks and give a concrete input that shows it,
most severe first. Where SPEC.md does not settle a behaviour, do not call it a bug: put it under a
separate heading "Open questions (spec silent)" with no recommended change. Crashes count as
contradictions only if SPEC.md says something about crashing or raising. Change no code.
{COMMON}

## D3 Fixer
You are the fixer. Read {WS}/SPEC.md, {WS}/REVIEW.md, {WS}/{TASK}.py and any tests the earlier
engineer wrote in {WS}. Fix only findings that quote a sentence of SPEC.md the code really contradicts.
Leave everything under "Open questions (spec silent)" as it is, and do not change a behaviour the spec
does not settle. Run those tests and your own checks, and write {WS}/FIX_NOTES.md (finding -> fixed /
rejected, why).
{COMMON}

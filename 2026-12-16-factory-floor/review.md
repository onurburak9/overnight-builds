# Outside review: Factory Floor (index.html, Dec 17)

## Verdict
The numbers on the page match results/results.json: all 38 builds in `D`, the 16 before/after rows in the review table, the means, ranges and the "never guessed" counts. The data does not support three claims, though, and two headline framings overreach given n=3 to 12 per cell. The core findings hold: Solo reaches the ceiling on precise specs, and from the vague brief the spread between runs is larger than the gaps between pipelines. Several mechanism stories can't be checked from this folder, because builds_saved/ holds only SPEC.md (no code) and progress.md is absent.

## High
**H1. The O5 claim is false.** Findings, "Input checking" bullet: "Only two Factory runs got two report details right (O2 trailing newline, O5 percentiles), because their planner wrote them out." The data says B-1-v and B-2-v pass only 1/4 O5 tests. C-2-v and C-5-v pass **4/4** O5, both after the Solo pass and at final. *Fix:* rewrite it as "only the two Factory runs passed one O2 test; two Solo passes (C-2, C-5) got all four percentile tests; the Factory runs got one".

**H2. The C-5 / "only C-6" claim is false.** "Only one other Solo pass (C-6) got even one of them, the end event." E1 (`test_E1_end_fires_due_timers`) is fully passed after the Solo pass in **C-1, C-4, C-5 and C-6**. So three other Solo passes got the end-event rule, not one. The same bullet says the fixer "removed all four", while the "Rules no brief build guessed" section says C-5 had "three of these". *Fix:* correct the list and reconcile the 3 vs 4.

**H3. The precise-spec loss story doesn't match the snapshots.** "every score loss came after a review on turn_fsm: 3 of the 4 reviewed runs dropped from 37 to 34." turn_fsm-B-2's `after_build` row is already **34/37**. It never stood at 37, and its loss came before review. Also, "Each Solo first pass (3 of 3)... scored 37/37" has only two recorded snapshots: turn_fsm-C-1 has no `after_solo` row. *Fix:* "2 of 4 reviewed runs dropped 37→34 after review; in a third the Factory test writer picked the other reading before review."

**H4. The headline reads as a causal result.** "the usual review step lowered the score in 7 of 12 runs" is arithmetically right (C-2..C-6, B-2, B-3). But the other runs were 2 up (C-1 +8, C-7 +3) and 3 level, and a sign test on 7 vs 2 gives p≈0.18. On rung V, "lowered" means "moved away from the spec author's unstated choices", not "made worse". *Fix:* move it out of the H1 or qualify it: "changed the score in 9 of 12 runs (7 down, 2 up; net −11 tests); not significant at n=12".

## Medium
**M1. D vs C looks better than it is.** "A grounded review lost no test in 4 runs" is true at clause level: 0 lost, 1 gained. But D's fixer may only touch quoted contradictions. It ran 22–57 s, against 83–198 s for C. Module size changed by +1 to +13 LOC for D, against +38 to +93 for C. So "lost nothing" largely means "changed almost nothing". The page half-says this ("gained almost nothing"). n=4, one shared Solo pass per pair, and pipeline D was designed after C's results were seen. *Fix:* put the LOC/time delta next to the claim, say "post-hoc variant, n=4", and soften "stopped the churn" to "changed little and lost nothing".

**M2. The fuzz claims go beyond the data.** (a) Key figure "0 fuzz crashes in reviewed builds": only 3 reviewed builds were fuzzed (turn_replay-B-1, C-1-bf, C-2-bf), all from the precise spec. No rung V or turn_fsm build was fuzzed, and Solo A-2-bf also crashed 0 times. (b) The note says all builds match the reference "except one float-precision corner". diff_turn_replay.json shows C-2-bf differing on **22/2000** logs, and its first example differs in the interrupt count ("interrupts: 1" vs "0"). (c) "With those removed... 0 of 2,000": no `fuzz_turn_replay_nohuge.json` is present. (d) "It still fixed the crash on huge ints" (D) and "Review did fix real crashes... in most runs" (V) have no data file. *Fix:* label the figure "0 of 3 fuzzed", and either add the missing data or mark these as notes.

**M3. The leak check is lenient and the thresholds were set after the fact.** courtside_game-B-1 `after_build` has `leak: true` in results.json. The thresholds in score.py were then relaxed, with a comment naming that same build. For turn_replay a build needs ≥25 identical 45-char lines (10% of 249), or >63 of 126 names, before it is flagged. The rationale ("both suites copy the spec's wording") doesn't hold: 0 long lines are shared between the spec and the hidden suite. During builds the vault is moved to /tmp/.ff_vault, which is on the same machine, so it is moved, not access-controlled. *Fix:* report the flagged snapshot on the page, rerun the leak check with fixed thresholds, and state what the builders could reach.

**M4. Factory cost ratio.** The key figure "6.0x" pools unmatched sets. The Solo pool includes 2 brownfield builds that B never ran, and turn_fsm counts twice for B. Matched by task, the ratio is 5.1x (courtside_box) to 7.3x (batch_scaler), and 5.7x pooled without X. The findings bullet says "4 to 7 times". *Fix:* "5 to 7x, matched by task".

**M5. Reproducibility.** builds_saved/ contains only SPEC.md, and the per-build result JSONs are absent, so scores, fuzz and diff can't be rerun. build_results.py also drops `error` (collection failure). Pipeline D has no entry in runner.py STAGES.

## Low
- The header says "three ways to build"; there are four pipelines (D).
- "S = three ~500-word specs": specs/turn_fsm.md is 706 words.
- "1 to 2 minutes each": the S builds took 54–58 s. "110-140k tokens": the minimum is 107.7k.
- score.py: when pytest-timeout is absent, a hanging build raises instead of scoring 0. Snapshot `calls` values are inconsistent.
- tests/test_score.py never covers turn_replay, the main task, and has no test for validate_suites.py. `test_hidden_tests_all_tagged` stops on the first missing file. All 126 turn_replay tests are tagged (checked).
- Brief builds' scoring against the full spec is explained, but only below the fold; put it in the header.

## Acceptance criteria (plan.md, as revised)
| # | Criterion | Status | Evidence |
|---|---|---|---|
| 1 | 3 specs, 25+ hidden tests, ref 100%, ≥3 mutants caught | Partly (verifiable here) | turn_fsm 37 tests / 6 mutants and turn_replay 167 / 12 mutants all pass. The S/M suites aren't in this folder. |
| 2 | (Rev 1) A and B ≥2× on M and L, B once on each S; record pass, calls, time, LOC; no access to hidden | Partly | B ran **once** on M (courtside_game) and once on L. B once on each S ✓. Fields recorded (agent seconds, not wall time). One leak flag (M3). |
| 3 | results.json, table of mean and per-run rates, clause-level failure analysis | Partly | results.json ✓. Per-run bars ✓. No mean table (means only in prose for V). Clause analysis is prose, with errors H1–H3. |
| 4 | Page: per task/pipeline rates, clause heatmap, cost-vs-quality scatter, click a clause to see the spec line, phone-readable | Not met | Bars by rung only. Clause data is embedded but never drawn. No scatter, no click-through. Responsive CSS ✓. |
| 5 | pytest for scorer and validator; README | Partly / not met | Scorer tests exist (turn_replay not covered). No validator test. No README. |

## Test results
- `python3 validate_suites.py`: exit 0. turn_fsm reference 37/37, all 6 mutants caught. turn_replay reference 167/167, all 12 mutants caught. (Only these two tasks are present.)
- `python3 -m pytest -q tests`: **4 passed, 9 failed**. All 9 failures are `FileNotFoundError` for the reference or hidden files of courtside_box, batch_scaler and courtside_game, which were not restored here. They are expected and are not scorer bugs. Passing: `test_clause_of`, `test_reference_scores_full[turn_fsm]`, `test_every_mutant_scores_lower[turn_fsm]`, `test_missing_module`.

## Would a demanding voice-agent engineer accept it?
Not as it stands. They would accept "Solo hits the ceiling on precise specs, at 5–7x lower cost". They would push back on the review-harms headline (n=12, p≈0.18, "harm" measured against one author's unstated choices) and on the D claim (a post-hoc fix that barely touched the code). Three wrong specifics (H1–H3) would make them doubt the rest. What would change their mind: correct H1–H3; re-time the claims with n, ranges and a significance note; show the per-clause heatmap; save the build code so fuzz, diff and scores can be rerun; and run 3–5 more paired C/D trials from fresh Solo passes, including a D variant whose fixer may act on open questions.

## Response and fixes (3:17 run, Dec 17)
- Note on M5 and part of M2: this review ran on a partial restore. The artifact itself holds every build's code (builds_saved/*/), the per-build results/*.json and results/fuzz_turn_replay_nohuge.json; they were not copied into the review folder. So reproducibility is better than the review could see. Still true: pipeline D has no runner.py support (prompts filled by hand).
- Fixed on the page (v7): H1 (O5/O2 now: Factory 1/4 and 1/2, Solo C-2 and C-5 4/4), H2 (end-event rule in C-1, C-4, C-5, C-6; three fixers broke it; C-5's four timer tests vs three "never" rules reconciled), H3 (turn_fsm: B-1 and C-2 lost after review, B-2 at the test writer before review; Solo 37/37 in the two snapshotted passes), H4 (headline no longer says "lowered in 7 of 12"; finding gives 7 down / 2 up / 3 level and sign test p about 0.18), M1 (grounded: post-hoc, n=4, shared Solo pass, 1-13 vs 38-93 lines changed, "touched little"), M2 (key figure "0 of 3 fuzzed reviewed builds"; C-2-bf diff stated with the interrupt count; rung V crash fixes marked as fixers' notes), M4 ("5-7x, matched by task"), Low: four pipelines, 500-700-word specs, 105-140k tokens, brief-scoring explained in the header.
- M3 addressed: leak_audit.py applies one fixed rule to all 38 saved builds (results/leak_audit.json): max 1 shared long line outside spec strings, max 9/36 test names; the earlier courtside_game-B-1 flag came from 7 asserts that quote the spec's own strings. Page note added.
- Not fixed yet: criterion 4 (heatmap, cost-vs-quality scatter and click-through to build code added for rung V), criterion 5 (README; validator test), score.py timeout fallback.

# Grounded review on a voice agent spec

Follow-up to Factory Floor (Dec 16, 2026), run Dec 18, 2026. `index.html` is the results page.

**The spec is a stand-in.** Claude wrote the voice agent spec, the brief and the tests. No real
product spec was used. With a real one, the same harness can run again, but it needs its own brief,
hidden tests, reference and mutants.

## Question

Does a review that must quote the spec sentence each finding breaks ("grounded review") help more,
and more reliably, than a usual review, when builders only have a short brief?

## Setup

- Task `call_flow.py`: replay an outbound voice agent call's JSONL event log (answering machine
  detection and voicemail, PIN check, menu, transfer with front_desk fallback, barge-in, retries,
  error codes, summary).
- `specs/call_flow.md`: the full spec, 2,144 words. `reference/call_flow.py` passes 243 of 243 tests
  in `hidden/test_call_flow.py`, and all 15 mutants in `mutants/` are caught.
- `briefs/call_flow.md`: a 408-word brief. Builders, reviewers and fixers saw only this, as SPEC.md.
- 30 solo builds (`pipelines/solo.md`). Each was copied after the solo stage, then:
  - C: usual review and fix (`pipelines/solo_review.md`, with prompts from `pipelines/factory.md`);
  - D: grounded review and fix (`pipelines/grounded.md`).
- Calibration: two solo builds from the full spec (A-1, A-2) scored 243 of 243.
- During every agent stage the hidden tests, reference, full spec and mutants were in a locked
  folder (`runner.py vault lock`).

## Results (`results/analysis.json`)

| | Usual (C) | Grounded (D) |
|---|---|---|
| Net tests over 30 runs | -14 | +25 |
| Runs up / down / level | 16 / 9 / 5 | 22 / 6 / 2 |
| Sign test p | 0.23 | 0.004 |
| SD of net per run | 4.8 | 1.2 |
| Worst / best run | -12 / +7 | -2 / +3 |
| Pairs 11-30 gained / lost | 82 / 74 | 34 / 17 |
| Mean fix time, pairs 21-30 | 203 s | 53 s |

- Solo builds from the brief: 144 to 162 of 243 (mean 151.5, SD 4.7).
- D's final score against C's, pair by pair: D higher in 11, C in 12, level in 7. The averages are
  close; the risk is very different.
- 14 of D's 17 losses (pairs 11-30) are one test, N4. After silence at "anything else?" the full spec
  says goodbye, but the brief's general rule says re-prompt and gives no exception. 14 of 20 solo
  builds got it right, and the grounded fixers changed all 14 to the brief's wording. Only 2 of 30 D
  finals pass that test (C: 10 of 30). Without it, D on pairs 11-30 is +34 / -3.
- D's gains are almost all crash fixes the brief rules out ("never crash"): a huge integer `t` (17
  builds) and other odd values (15).
- C's losses spread over many clauses the brief doesn't settle (filler as human, the "close my
  account" phrase, retry counts, transfer timeout, PIN parsing).
- Leak audit (`results/leak_audit.json`): 0 of 62 builds flagged; no build has a hidden test name.

## Caveats

- The spec is a stand-in, and the brief's missing N4 exception is its writer's mistake, not a planted
  one.
- Pairs 1-10: their per-test solo results were overwritten by a rerun after the fixes, so only the
  totals were recovered (`per_test_lost: true`). Nets are correct; gains and losses are not split.
  `runner.py snap` now refuses to overwrite.
- `builds_saved/` holds each build as it ended. The code as it stood after the solo stage was not
  kept, so the solo scores can be read in `results/` but not scored again.
- One model, one task. Agent calls: `results/agent_calls.json` (exact for pairs 21-30, ranges before).
- Some agents wrote scratch files in /tmp against the workspace rule. Access times can't rule out that
  an agent read the locked folder; the leak audit is the remaining check.

## Check it

Python 3 and pytest. Run from this folder:

```
python3 validate_suites.py                                 # reference passes, every mutant caught
python3 score.py call_flow builds_saved/call_flow-D-11-v   # score one saved build
python3 analyze.py                                         # rebuilds results/analysis.json
python3 leak_audit.py                                      # rebuilds results/leak_audit.json
```

## Run new builds

`runner.py` makes build folders in `../builds`, beside this folder, and prints the prompt for each
stage. You run the agents yourself, one per stage.

```
python3 runner.py prep call_flow C 31 brief             # makes ../builds/call_flow-C-31-v
python3 runner.py vault lock                            # hide the tests while agents work
python3 runner.py prompt call_flow-C-31-v solo          # then review and fix
python3 runner.py vault unlock
python3 runner.py snap call_flow-C-31-v after_solo      # per-test score, never overwritten
python3 runner.py pair call_flow-C-31-v                 # copy to D-31 (stages greview and gfix)
python3 runner.py score call_flow-C-31-v                # results/call_flow-C-31-v.json
```

`runner.py` also has a brownfield mode from Factory Floor; its files are not in this folder.

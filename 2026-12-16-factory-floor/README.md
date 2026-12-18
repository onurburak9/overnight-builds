# Factory Floor: does an AI "software factory" beat one agent?

Night of Dec 16, 2026 (overnight shift). GitHub was read-only that night, so the project was built in a
private artifact and copied into this folder the next morning.

The same written spec is built by different agent pipelines on the same model. Each build is
scored by a frozen hidden pytest suite that no builder ever sees. The page (`index.html`) shows the
results; `review.md` is an outside review of the page and the fixes made in response.

## Pipelines

- **A, Solo:** one agent builds from the spec in one go.
- **B, Factory:** plan, write tests, build, review, fix (five role agents in a row).
- **C, Solo + review + fix:** a Solo build, then a reviewer and a fixer.
- **D, Solo + grounded review:** like C, but the reviewer must quote the spec sentence each
  finding breaks, and the fixer fixes only quoted contradictions (`pipelines/grounded.md`).
  D was added during the night, after C's results; it reuses C's Solo stage.

## Tasks (rungs)

- **S, M, L:** precise specs (`specs/`): batch_scaler, turn_fsm, courtside_box, courtside_game.
- **X:** brownfield change to existing code (`pipelines/brownfield.md`).
- **V:** a 300-word brief (`briefs/turn_replay.md`), scored against the full spec's 167 hidden
  tests (`specs/turn_replay.md`).

## Main findings (see the page for the numbers and caveats)

- With a precise spec, one agent was enough: every Solo build passed every hidden test on S, M, L
  and X; the only losses were Factory and review runs on turn_fsm (34 of 37).
- From the vague brief (31 builds), runs of the same pipeline differed more than the pipelines did.
  Solo first passes scored 100 to 124 of 167 (18 runs, mean about 113).
- The usual review step mostly moved the score down: over 18 runs it gained 49 tests and lost 59
  (10 down, 5 up, 3 level; sign test p about 0.30, so not conclusive).
- Grounded review changed little: over 10 runs it gained 7 and lost 2 (5 level).
- The Factory used 5 to 7 times the agent time of Solo on the same task.
- Leak audit: 0 of 46 builds flagged under one fixed rule (`results/leak_audit.json`).

## How to rerun

```
python3 validate_suites.py                      # reference passes, every mutant caught
python3 runner.py prep <task> <A|B|C> <rep>     # make a build folder
python3 runner.py vault lock                    # hide hidden/, reference/, mutants/ while agents work
python3 runner.py prompt <build> <stage>        # exact prompt for each stage; run one agent per stage
python3 runner.py mark <build> <stage> start|end
python3 runner.py vault unlock
python3 runner.py score <build>                 # writes results/<build>.json
python3 build_results.py                        # rebuilds results/results.json for the page
python3 leak_audit.py                           # checks builds for copied hidden tests
python3 heat_section.py .                       # writes the rules heatmap fragment
python3 scatter_section.py                      # score vs agent time scatter (SVG fragment)
python3 fuzz_turn_replay.py / diff_turn_replay.py   # crash fuzzing and output diffs vs the reference
```

Clear `/tmp/pytest-of-*` before each stage. Stages: A solo; B plan, tests, build, review, fix;
C solo, review, fix; D solo (shared with C), grounded review, grounded fix.

## Checks (run at FINISH, Dec 17 5:20 AM)

- `python3 validate_suites.py`: every reference passes its hidden suite (51, 37, 47, 87, 167 tests);
  all 38 mutants are caught.
- `python3 -m pytest -q tests`: 13 pass (scorer and suite validator).
- Page checked in headless Chromium at 1280 px and 390 px (no sideways scroll, no script errors) and
  in dark mode; all 31 click-through links point at saved build files.

## Files

- `index.html`: the results page (heatmap, review table, pass rates, cost).
- `specs/`, `briefs/`: what the builders saw. `hidden/`, `reference/`, `mutants/`: what they never saw
  (frozen suites, reference code, planted bugs). `pipelines/`: the fixed prompt text for each stage.
- `runner.py`, `score.py`, `build_results.py`, `validate_suites.py`, `leak_audit.py`: the harness.
  `tests/`: pytest for the harness.
- `results/`: per-build scores, `results.json`, `agent_calls.json`, `leak_audit.json`.
- `builds_saved/`: the code each build produced.
- `plan.md`, `review.md`: the night's plan and outside review. (The run log stayed private.)

## Limits

Small n per cell; one model; agent time measured by wall clock in one container; D was designed
after C's results were seen. Treat the findings as leads to repeat at larger n, not settled.

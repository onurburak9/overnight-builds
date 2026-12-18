# Overnight 2026-12-16: Factory Floor (does an AI "software factory" beat one agent?)

GITHUB READ-ONLY tonight: no add_repo tool in this run, so nothing can be pushed. The public clone
was read for brief.md, the log and past folders. All work lived in a private artifact that night
and was copied into this folder the next morning.

## Candidates (1-5: value / fit with feedback / ambition / checkable = total)

| # | Candidate | Source / evidence | V | F | A | C | Total |
|---|-----------|-------------------|---|---|---|---|-------|
| 1 | AI software factory bake-off: the same written spec built by (A) one agent in one go and (B) a factory line of role agents (planner, test writer, builder, runner/fixer, reviewer), each scored by a hidden acceptance suite the builders never see | Ideas Doc "An AI software factory" (Onur's Dec 11 feedback, the one idea never picked); Dec 13 plan scored it C=2 because no model API was reachable, but this run can start sub-agents, so the factory can be real | 5 | 5 | 5 | 5 | 20 |
| 2 | Courtside Voice / Clip Factory follow-ups | last two nights | 3 | 2 | 3 | 4 | 12 (same area as last night; waits on Onur's word) |
| 3 | CampBuddy PR #3 README conflict + more tests | campbuddy repo, PR #3 open | 3 | 2 | 1 | 5 | 11 (small, and it's their repo PR) |

Rotation: Dec 15 was basketball/voice. Tonight is dev tooling / AI agents: new ground.

## Pick: #1, and why
Onur named it twice (feedback Dec 11, ideas Doc) and it was never built. It answers a real
question they would face as an engineer and a product owner: does splitting work across role
agents (the "software factory" pattern) actually produce better software than one capable agent,
and what does it cost in calls and time? Tonight it can be measured, not mocked.

## Spec
**Problem.** "Software factory" pitches claim that pipelines of specialised agents ship better
code. Most evidence is demos. We want a small, honest, repeatable measurement: same spec, same
model, hidden tests, two pipelines, several repeats.

**Who.** Onur, deciding how to structure agent work in their own projects (and a possible talk or
post later, which is theirs to decide).

**The specs (tasks).** Three small, pure-Python (stdlib only) modules, each with a written spec
that a builder sees, and a hidden pytest suite it never sees, checked against a reference
implementation (must pass 100%) and hand-made buggy mutants (each must fail at least one test):
- T1 `courtside_box`: spoken basketball call lines into a box score (subs, and-ones, undo,
  fouls, ambiguous names). From Courtside Voice (Dec 15).
- T2 `turn_fsm`: a voice-agent end-of-turn and barge-in state machine driven by timestamped
  events (VAD, transcripts, agent audio), emitting actions. From Onur's LiveKit work.
- T3 `batch_scaler`: scale a hot sauce recipe to a target bottle count with unit conversion,
  rounding rules and an acidity safety check. From the hot sauce hobby.

**Pipelines (both use the same sub-agent model, same tools, same workspace rules).**
- A, Solo: one agent gets the spec, writes the module (it may write and run its own tests).
- B, Factory: Planner (spec -> design notes and test list) -> Test writer (writes a visible test
  suite from the spec only) -> Builder (writes the module to pass them) -> Runner/fixer loop
  (up to 3 rounds) -> Reviewer (reads spec and code fresh, lists spec gaps) -> Fixer (one round).
- (Stretch) C, Solo + reviewer: A plus one fresh reviewer and one fix round, to separate
  "more eyes" from "more roles".

**Done means (acceptance criteria).**
1. 3 specs, each with a hidden suite of 25+ tests; reference passes 100%; each of at least 3
   mutants per task fails at least one hidden test (scripted check `validate_suites.py`).
2. Each pipeline runs on each task at least 2 times (A and B, 12+ builds), each build in its own
   empty folder with no access path to the hidden suites; per build we record hidden pass rate,
   number of agent calls, wall time and lines of code.
3. `results/results.json` and a table with mean and per-run pass rates; a short written analysis
   of where each pipeline's failures came from (which spec clauses), checked by reading the
   failing tests.
4. A private interactive page: per task and per pipeline pass rates, per-clause failure heatmap,
   cost (calls, minutes) vs quality scatter; readable on a phone.
5. pytest for the scorer and the suite validator; README with how to rerun the bake-off.

**Demo for the morning.** Open the page: pick a task, see A vs B bars and the clause heatmap,
click a failing clause to see the spec line and the failing test name.

**Out of scope.** A general orchestration framework; any outside API; publishing; other models.

## Milestones (one run each)
1. 11:23: plan, the three specs, T1 hidden suite + reference + mutants.
2. 12:17: T2 and T3 suites + references + mutants; `validate_suites.py`; scorer `score.py`.
3. 1:17: pipeline prompts (fixed text, stored), run A x2 and B x1 on all tasks.
4. 2:17: remaining runs (B x2 total, C if time), results.json, failure clause analysis.
5. 3:17: REVIEW (outside reviewer sub-agent), page v1.
6. 4:17 FIX, 5:17 FINISH.

## Test plan
- Suites validated against reference (100%) and mutants (each caught).
- Scorer unit tests (parses pytest junit output, maps test names to spec clauses).
- Page check in headless Chromium at desktop and phone widths.

## Risks
- Leakage: a builder could find the hidden suites on disk. Mitigation: hidden suites live only in
  the artifact and in /home/user/ovn/factory/hidden; builders work in /home/user/ovn/builds/<id>
  and are told to read only their folder; after each build, grep the build's files for hidden
  test names; a leak voids the build.
- Small n: 2-3 repeats per cell is anecdote-level. Say so; report per-run spread, not just means.
- My own bias: I write the specs, the suites and the pipelines. Mitigation: suites are frozen
  (sha256 in the night's run log) before any build runs; the outside reviewer checks spec/suite fairness.
- Sub-agent budget and run time: each build may take minutes; cap runner loops at 3.
- Same-model sub-agents only; results say nothing about mixing models.

## Challenge (self, as a demanding staff engineer) and what changed
- "Tasks this small favour Solo; factories pay off on bigger work." Fair. Kept small so each
  build fits one run, but specs are dense with edge cases (where a test-writer role should help),
  and the write-up will say the finding is about small modules only.
- "Pass rate alone hides cost." Added calls, wall time and LOC per build, and the cost/quality
  scatter.
- "More agents = more review, not roles." Added stretch pipeline C (solo + one reviewer) to
  separate the two.
- "Hidden suites written by the same author as the spec may test things the spec never says."
  Every hidden test is tagged with the spec clause id it checks; the reviewer checks each tag.

## Revision 1 (Dec 16, 11:34 PM, after the first 3 builds)
Solo (pipeline A) scored 100% on all three hidden suites (turn_fsm 37/37 in 1.6 min,
courtside_box 51/51 and batch_scaler 47/47 in about 1 min each, one agent call each, ~110k
tokens a call). At this size the specs sit below the ceiling of one capable agent, so A vs B on
them can only show cost, not quality. That is the first finding, not a failure, but it means the
experiment needs harder work to say anything about quality.

Change: a difficulty ladder. Keep the three small specs as rung S (cost comparison only: run B
once on each to measure the price of the line when quality is already maxed). Add bigger rungs
built by extending the same domains, so the question becomes "at what spec size does Solo start
missing clauses, and does the Factory line hold up longer?":
- Rung M: one spec about 2.5x S (e.g. courtside_box + game clock, periods, team fouls and bonus
  free throws, possession arrow, a fixed-format text box score report).
- Rung L: about 5x S, several modules (e.g. a full turn manager plus an endpointing replay tool
  that reads a JSONL event log and writes a per-turn latency report in an exact format).
Each rung keeps the same rules: hidden suites tagged by clause, reference passes 100%, mutants
caught, suites frozen (sha256) before any build. Acceptance criterion 2 becomes: A and B at least
twice on rung M and L tasks, B once on each S task. The page's main chart becomes pass rate by
rung for A, B (and C), plus cost by rung.
Risk added: if even L stays at 100% for Solo, the finding is "below ~X lines of spec, one agent
is enough", and the page says so with the cost numbers.

## Revision 2 (Dec 17, 00:38, after rung L)
Rung L (turn_replay, ~1,770-word spec, 167 hidden tests) is also 100% for Solo x2 and Factory x1.
Precise greenfield specs of this size do not separate the pipelines on hidden score. Two new axes
to test, since those are where a software factory claims to help: (X) brownfield: fix a buggy
existing module against the spec; (V) a vague product brief instead of a precise spec. The page
reports the ceiling finding with cost, plus the robustness probes (where review did add value).

## Revision 3 (Dec 17, ~1:45 AM, after rung V)
Rung V: the turn_replay task built from a 300-word product brief (briefs/turn_replay.md, sha256
d5372271...) instead of the 1,770-word spec, scored by the same frozen 167-test suite. Same
pipeline prompts word for word (only SPEC.md's content differs). Not a pass/fail rung: the
score measures how close each pipeline's guesses land to the full spec. First quality gap:
Factory 116 and 115, Solo 106 and 112.

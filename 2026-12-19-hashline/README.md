# Hashline for Claude Code (overnight 2026-12-19)

oh-my-pi (omp) edits files by line number plus a 4-hex file tag ("hashline") instead of retyping
the old text. This folder ports that format to Claude Code as a dependency-free MCP server and
measures it against Claude Code's own exact-text `str_replace` edits.

Results page: index.html.

## Key findings
- Accuracy: 33/33 tasks right on the first try in each format in the main rounds (25 everyday tasks
  + 8 hard ones, 6 of them on a 2,690-line file); over all 52 tasks str_replace 52/52, hashline 51/52 (one
  refused repeated header, right on retry), fresh Claude sub-agent per task and format. One sample each: a tie, not proof
  of equality.
- Cost: hashline wrote about half as much (0.45x as JSON tool arguments, 0.48x raw, 0.53x by a
  rough token proxy). The biggest savings are renames, replace_all traps and re-indents.
- Stale files: in rebase mode, hashline was nearly as safe as plain str_replace (no wrong-line edits
  in the trials; it can land on a surviving identical line when a teammate deletes one, see review.md,
  so by the decision rule set beforehand this is a judgement, not a pass);
  strict mode equals Claude Code's own "modified since read" check (refuses every change, even far
  away); line numbers without the tag edit the wrong lines after an insert above.
- Random-drift trial (drift_trial.py, results/drift*.json and drift_s21*.json, no model): 3,840 cases over five
  of the six suites (not the ambiguity round) and two seeds; a teammate makes 1-3 random changes (incl. copies of nearby lines) after the read,
  truth from exact positions. Both changes kept: rebase 3,484, str_replace 3,169 (377 needless refusals),
  strict and Claude Code's read check 0. Silently wrong: rebase 6, str_replace 19; all 6 rebase errors wrote
  through a real clash. Rebase also put 8 edits on or against a pasted twin of the target line (str_replace 0).
  Every rebase miss involved a copied or blank line. 4:17 AM: the twin label now needs a line that really
  occurs twice within 2 lines of the swap (moved 1 case each for str_replace and rebase to "kept", the new line landed between two same-point teammate lines);
  a pass on a third seed (`drift_trial.py 40 22 --v2`: appends past the last line, 13 cases did, every per-edit
  insert order; results/drift_s22_v2*.json, 1,918 cases) gave rebase 1,706 kept / 3 wrong / 3 twin vs
  str_replace 1,554 / 12 / 0; an end-of-file check
  (`--eof`, results/drift_eof*.json, 144 cases) rebase 144 right, str_replace 138 (6 needless refusals).
- Late review (3:17 AM, review.md Review 8): fixed path aliases in one patch (`a.txt` + `./a.txt`
  lost an edit), a 4-hex tag collision fooling both modes (the tool now compares the full snapshot
  text), `"params": null` stopping the MCP server, and the rules hook failing open or checking a
  multi-file patch as one blob, and mixed line endings turning all CRLF (tests/test_review8.py).
- Several edits from one read: strict mode refuses step 2 unless the agent re-reads; mixing a new
  tag with old line numbers is silently wrong when lines moved; rebase completes every chain with
  no extra reads. A live check through the real server agreed (strict 6 calls with 3 reads, rebase
  4 calls with 1 read, both files exact).
- Ambiguity round (runs/r3): 4 tasks where the target line appears 3-5 times word for word: 4/4
  each, hashline 0.37x as JSON.
- LiveKit round (runs/r4, runs/r4b, suite/tasks_lk.py): 6 voice agent edits on LiveKit Agents'
  voice/audio_recognition.py (2,672 lines, Apache-2.0, commit 35ad2fe), each done twice by fresh
  agents: 12/12 each, hashline 0.35x as JSON. Stale trial on it: results/stale_lk.json. Live teammate check on it through hl_cli
  (loop/lk_*, results/loop_lk_teammate.json): 4/4 exact; strict 2 refusals each, rebase 1 (the clash).
- LiveKit tool-execution round (runs/r6, suite/tasks_lkg.py, voice/generation.py, 1,615 lines, commit 35ad2fe):
  6 edits with repeated log lines (an `extra=` line twice, a key pair 3 times), run twice (r6, r6b): str_replace 12/12, hashline 12/12
  (hashline answers byte-identical across runs),
  hashline 0.47x as JSON. Stale check (results/stale_lkg.json): rebase 12/12 far and above edits right, strict refused all 12 needlessly.
  Live teammate check on generation.py (loop/gen_*, prompts loop/prompt_gen_*.md, the expected file was not kept,
  results/loop_gen_teammate.json): 4/4 exact; strict 2 refusals each, rebase 1 (the clash).
- LiveKit multi-site round (runs/r5, runs/r5b, suite/tasks_lkm.py, agent_activity.py, 6,518 lines):
  first try sr 3/3, hl 2/3: the night's only hashline format error (the file's header written twice,
  once per edit; refused, nothing written, retry right). FORMAT.md now says "One header per file";
  with it 3 new agents per format: 3/3 each, and 3 more hashline agents (runs/r5c) 3/3. Chain trial (results/chain_lkm.json): rebase 3/3,
  strict-with-new-tag-old-numbers 2/3 silently wrong. Live (loop/aa_*, results/loop_lk_multisite.json):
  2 agents, both exact; both re-read a window before each edit (1,114 / 839 read chars).
- Speed (bench_speed.py, results/speed.json): read and strict edit stay under 13 ms at 26k lines.
  Rebase first ran difflib over the whole file (1.7 s at 26k lines); hashline.py now matches the
  unchanged head and tail first (about 20 ms at 26k lines), then splits a big middle at lines unique on both sides
  (patience diff, two levels deep): two far-apart teammate changes on the 6.5k-line LiveKit file
  16 ms (was 101 ms). A piece still over 100M cells is left unmapped, so an edit into it is refused
  with a re-read message. Every trial result stayed byte-identical. Two fresh reviews (review.md).
- Live checks on a 2,690-line file with window reads and grep (results/loop_*.json): 4/4 exact;
  rebase agents re-read anyway, so the modes cost the same there. With a second writer changing
  the file mid-task, 7/7 exact and the other writer's lines kept; strict refused far-away changes
  too, rebase refused only the real clash on the same line.
- advisor/: omp's "advisor" (a second model reviews the agent's work) as a Claude Code hook. In two
  blind rounds on 13 recorded turns, 5/5 planted mistakes got a blocker; of 8 clean turns, 5 were
  silent, 2 showed the user a concern, 1 was blocked. Reviewed by a fresh sub-agent and fixed.

## Run it
Checked in the 5:17 AM FINISH run (Dec 20): 115 + 28 tests pass; selftests print sr 25 / hl 25 (suite
0a8c5376e0a45ffd), hard 8 / 8, lk 6 / 6, lkg 6 / 6 (suite 559867a4000d0c87). suite/files/generation.py is
LiveKit's file at commit 35ad2fe, unchanged (1,615 lines). build_page.py also needs the runs/ folders on disk.

```
python3 -m pytest -q tests                      # 115 tests
(cd advisor && python3 -m pytest -q tests)      # 28 tests
python3 -I harness.py selftest                  # reference payloads: 25/25 both arms
HARNESS_SUITE=hard python3 -I harness.py selftest
HARNESS_SUITE=amb python3 -I harness.py selftest   # ambiguity round r3
HARNESS_SUITE=lk python3 -I harness.py selftest    # LiveKit round r4
HARNESS_SUITE=lkg python3 -I harness.py selftest   # LiveKit tool-call round r6 (suite 559867a4000d0c87)
HARNESS_SUITE=lkm python3 -I harness.py selftest   # LiveKit multi-site round r5
python3 -I harness.py stale | chain             # deterministic trials -> results/
python3 -I build_page.py
```
Use in Claude Code: copy mcp.json into a project's .mcp.json and fill in the absolute path to
hashline_mcp.py (keep hashline.py and FORMAT.md beside it). HASHLINE_MODE=rebase is the default.
Or from the project folder (checked against the Claude Code MCP docs, Dec 20 2:35 AM):
```
claude mcp add --scope project --env HASHLINE_MODE=rebase --transport stdio hashline -- python3 /ABSOLUTE/PATH/TO/hashline_mcp.py
```
`--scope project` writes .mcp.json; Claude Code asks once, in an interactive session, before it uses a
project-scoped server. For a fair trial, make hashline the only file-edit tool (Bash can still write files): add
`{"permissions": {"deny": ["Edit", "Write"]}}` to that project's .claude/settings.local.json (rules take
the form `Tool` or `Tool(content)`, so a bare `Edit` denies the whole tool; remove it after the trial).
Not tried in a real Claude Code session yet: that is the first check to make.

## Files
- hashline.py: the format: read view, tag, parser, applier, strict and rebase modes, session store.
- hashline_mcp.py: stdio MCP server with hl_read and hl_edit (stdlib only). FORMAT.md: the
  model-facing format doc. mcp.json: sample config. hl_cli.py: command-line driver used for the
  live loop checks (keeps snapshots between calls in .hl_state.json; HL_INJECT_FILE switches on a
  test-only "second writer" for the teammate checks).
- harness.py: bake-off harness: prompts, appliers with Claude Code's Edit rules, scoring, sizes,
  retry prompts, stale trial, chain trial. suite/tasks.py (25 tasks), suite/tasks_hard.py (8) and suite/tasks_amb.py (4), suite/tasks_lk.py (6, real LiveKit file), suite/tasks_lkg.py (6, generation.py), suite/tasks_lkm.py (3 multi-site, agent_activity.py),
  source files in suite/files/ (Python 3.13 stdlib, omp TypeScript, a vim Makefile, LiveKit Agents
  voice/audio_recognition.py, voice/generation.py and voice/agent_activity.py under Apache-2.0).
- runs/r1 to r6b (r5c included): every agent payload (prompts are regenerated by `harness.py prompts`).
  results/: scored runs and trials. loop/: the live check. review.md: the fresh-eyes review.
- bench_speed.py: speed of read, strict edit and rebased edit on real files of growing size.
- stream_rules.py + rules.example.json: omp's stream rules as a Claude Code PreToolUse hook.
- advisor/: advisor_hook.py (PostToolBatch + Stop hook), .claude/agents/advisor.md,
  settings.example.json, tests, trial/ (recorded turns, blind answers), review_notes.md. See its README.
- build_page.py: the results page.
- loop/*_hl.sh and loop/prompt_*.md are records of the live checks and keep the paths of the machine they ran on.
- LICENSES/ and THIRD_PARTY.md: the bundled files that come from other projects.

plan.md and progress.md, which the reviews and some comments mention, were working notes and are not in the repo.

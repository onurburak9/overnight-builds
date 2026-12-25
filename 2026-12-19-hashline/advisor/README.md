# Advisor hook (omp's "advisor", ported to Claude Code)

omp can pair a second model with the main agent: it reads each turn and sends short notes (nit,
concern, blocker) that the agent weighs. Claude Code has no slot for that, so `advisor_hook.py`
uses two hook events (checked against https://code.claude.com/docs/en/hooks on Dec 20):

- **PostToolBatch**: after each batch of tool calls, the batch (from the event's own `tool_calls`,
  since the transcript file can lag) and any newer transcript lines go to the advisor; its notes
  come back as `additionalContext` before the next model call. Nothing is blocked.
- **Stop**: the advisor also sees the agent's final message. A blocker blocks the stop once
  (`decision: block`, notes as the reason); a concern is shown to the user as a `systemMessage`
  with no extra turn; nits are dropped. On `stop_hook_active` the hook returns at once (no call).

Every prompt carries the user's latest request (kept in state), so drift and a premature "done"
can be judged from a slice. Transcript rows go in as JSON strings, and the prompt says they are
data. `ADVISOR_PER_BATCH=0` makes it Stop-only: one model call per turn instead of one per batch.

The advisor is any command in `ADVISOR_CMD` that reads a prompt on stdin and prints
`{"notes": [...]}`, for example `claude -p --agent advisor` with `.claude/agents/advisor.md`.
A broken advisor never blocks: the unseen lines stay queued, the error goes to
`advisor-errors.log`, and the user gets one `systemMessage` per session. Skipped: the advisor's own
session (`ADVISOR_INSIDE` or `agent_type` "advisor") and subagents (`agent_id` set: their hooks see
the main transcript). State is one JSON file per session under `~/.cache/claude-advisor`
(or `ADVISOR_STATE_DIR`), locked with flock and written atomically; a damaged file or a replaced
transcript restarts from the recent end, never from 0. Repeats are dropped (also within one
reply), at most 6 notes of at most 600 characters (well under the 10,000-character hook cap), and a
note can come back once as a blocker at Stop (as in omp). Notes are only recorded once delivered,
and the advisor is told which ones only the user saw.

A fresh review sub-agent (review_notes.md, Dec 20 ~00:37) found 4 high and 7 medium issues in the
first version (stale transcript at PostToolBatch, no user request after the first slice, subagent
crosstalk, state races, transcript text able to steer the advisor, notes marked sent when dropped,
silent advisor failures, no output cap, repeat blockers, cost, replaced transcripts). All of those
are fixed above, with 27 tests. Still open: L1 (real transcript extras like images are only
partly modelled), L5-L7 handled, L8 (another blocking Stop hook switches the advisor's block off
for that stop).
Later (3:17 AM, overall review 8): rows and the request now escape `<` so a planted
`</transcript>` cannot close the block, and the state lock waits at most ADVISOR_LOCK_WAIT_S
(default 20 s) before it logs and skips, and the advisor call gets only what is left of
ADVISOR_HOOK_BUDGET_S (110 s), so wait + call stay under the 120 s hook timeout. 28 tests.

Files: `advisor_hook.py` (the hook), `.claude/agents/advisor.md` (the reviewer's instructions, in
my own words after omp's), `settings.example.json`, `tests/` (28 tests with a stand-in advisor),
`trial/` (5 recorded turns, prompts, blind answers).

Live check (trial/, results/advisor_trial.json): 13 recorded voice-agent coding turns in two
blind rounds, fresh sub-agents as the advisor. Planted flaws, 5/5 blocked: test edited to pass,
"done" with no test run, rewrite after "nothing else", a test that can't fail, the edit made to
the wrong one of two similar functions (one answer also found a real missing import). Clean turns,
8: 5 silent, 2 concerns shown to the user (grep beyond one folder; Write over a file it had only
partly read), 1 blocked (the agent honestly stopped short of finishing an upgrade the user asked
for; the advisor pushed it to finish). After round 1 a concern stopped blocking. Small n, recorded
turns: a sign it works, not a measurement. The trial prompts were built by the first version
(no separate request block); replaying the blind answers through the fixed hook gives the same
13 outcomes.

Not tried in a real Claude Code session: the nested `claude -p` call, its latency and cost per
batch are untested. Running the advisor on every PostToolBatch costs one model call per batch;
running it at Stop only is the cheap setting (drop the PostToolBatch entry).

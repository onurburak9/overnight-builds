# Review: advisor_hook.py and the hl_cli.py `.hl_inject` hook (Dec 20)

Tests as shipped: `advisor/tests` 19 passed; `tests/test_cli_inject.py` 3 passed. Both suites pass only
because they cover the happy path. Probes are in /tmp/review_probe/probe.py and inject_probe.py.
I edited no files except this one.

## 1. advisor_hook.py

The output shapes match /tmp/hooks.md. PostToolBatch returns
`hookSpecificOutput{hookEventName:"PostToolBatch", additionalContext}` (doc l.2620-2635). Stop returns
top-level `decision:"block"` + `reason` (l.3050-3060). `systemMessage` is a universal field (l.1159).
Event names and input fields (`stop_hook_active`, `last_assistant_message`, `agent_type`,
`session_id`, `transcript_path`) are also right. The problems are in what the hook reads, what it
remembers, and when it runs.

### High

**H1. At PostToolBatch it reviews a stale transcript and ignores the authoritative input.**
The doc says (l.783): "The transcript file is written asynchronously and may lag the in-memory
conversation, so it may not yet include the current turn's most recent messages when a hook fires."
PostToolBatch input carries `tool_calls[]` with `tool_input` and `tool_response`: "the same content
the model receives" (l.2588-2616). The hook never reads `tool_calls`. It reads whatever has been
flushed and moves the offset past it, so advice about batch N can arrive after the model has already
acted on batch N. The feature's whole premise ("notes come back beside the tool results") depends on
this, and no test can catch it, because the tests write the transcript before they call the hook.
Fix: build the batch slice from `tool_calls`, and use the transcript only for the assistant text
before it.

**H2. The advisor never sees what the user asked after the first batch, so it can't judge "drift" or
"premature done".** Only bytes after the stored offset are sent, plus `last_assistant_message` at
Stop. Probe 9: the user writes "Only change parser.py", the agent edits lexer.py, and the Stop prompt
does not contain the request. The trial (trial/cases/*.jsonl, 5-9 hand-written lines, each fed whole
with the request at the top) never exercised this slicing. So the 5/5 result doesn't carry over to
real sessions. Fix: keep the last real user prompt (and maybe a running summary) in state and always
include it. `UserPromptSubmit` or `prompt_id` can mark turn boundaries.

**H3. Subagents share the main session's state and get advice about the wrong conversation.**
Doc l.279: hooks from settings "also run inside subagents. When a subagent calls a tool, tool events
... fire the same configured hooks". Doc l.2840: `transcript_path` there "is the main session's
transcript". The hook keys state only on `session_id`, and it skips only `agent_type == "advisor"`.
So in an Explore or general-purpose subagent, PostToolBatch:
(a) reads the *main* transcript, which doesn't hold the subagent's tool calls;
(b) injects advice about the parent's work into the subagent;
(c) advances the shared offset, so the parent's next batch skips those lines;
(d) races with parallel subagents, as in H4.
Fix: return early when `agent_id` is present, or key state on `(session_id, agent_id)` and read
`agent_transcript_path` / `tool_calls`.

**H4. The state file has a read-modify-write race and a non-atomic write, and corruption resets
everything.** `load_state` → advisor call (up to 90 s) → `save_state` with `open(...,"w")`. Two
overlapping hooks for one session do this: parallel subagents (H3), two terminals on `--continue`,
or Stop arriving while an earlier hook is still running after a cancel. Probe 10: two concurrent
PostToolBatch calls both sent the same lines to the advisor (double cost), and `sent` kept only one
of the two notes (lost update), so the other note will be repeated later. Probe 1: a torn write
(`{"offset": 4`) makes `load_state` return `{"offset":0,"sent":[]}`. The full transcript tail is
re-sent ("ORIGINAL REQUEST re-sent: True") and an already delivered note is delivered again.
Fix: `fcntl.flock` on a lock file around the whole handle, write to tmp + `os.replace`, and on a
parse error keep the offset at EOF rather than 0.

### Medium

**M1. Prompt injection from transcript text into the advisor, then into the main agent with
authority.** Tool results (file contents, web pages, command output) go raw inside
`<transcript>...</transcript>`. Probe 5: a tool_result holding `</transcript>` plus a fake "user"
instruction ends up in the prompt with two closing tags. The advisor's answer comes back to the main
agent as a stop **block** framed "An advisor model reviewed this turn". That gives a planted string
in a fetched page a channel to the main agent that is more trusted than the page. Escaping only the
*notes* (`render`) doesn't help: the attacker controls their content. The `given` list is also
inserted unescaped. Fix: escape or fence the transcript (e.g. JSON-encode each row, or use a random
delimiter), say in the prompt that the content is data, and cap a single note's length.

**M2. Notes are marked "sent" when they were never delivered, and "given" when only the user saw
them.** The `st["sent"] += notes` line runs before the Stop branch decides anything:
- Probe 3: with `stop_hook_active=true`, the advisor is still called (one paid call per
  continuation). Its blocker "Real bug in foo()" is dropped, but it is stored in `sent`.
- Probe 4: a nit at Stop is dropped, stored, and then suppressed in the next turn ("later batch out:
  None").
- Concerns at Stop go only to the user (`systemMessage`), yet they are listed to the advisor as
  "Advice already given". The advisor is told not to repeat them, so the agent never hears them.
Fix: record only what was actually delivered, and record where it went. At `stop_hook_active`,
advance the offset and return before `ask_advisor`.

**M3. A failure is silent and permanent, and the reviewed lines are lost.** `ask_advisor` swallows
every error, ignores the exit code and discards stderr, but the offset still advances (probe 8:
"IMPORTANT LINE ever reached advisor: False"). A misconfigured advisor fails every call without
anyone knowing. Auth expiry, rate limit, a wrong `--agent` path, or a nested-`claude -p` refusal
would all do this (the environment sets `CLAUDECODE=1`; I could not confirm whether 2.1.353
refuses a nested launch). The trial never ran the real nested command (README says so). Fix: log
stderr and the exit code to a file, show one `systemMessage` on the first failure, and don't advance
the offset when the advisor failed (or retry once).

**M4. Output isn't bounded against the doc's 10,000-char cap.** Doc l.1142: `additionalContext` and
`systemMessage` "are capped at 10,000 characters ... Claude Code saves the output to a file ... and
a preview of up to the first 2,000 characters", and it "doesn't ask Claude to read the file".
Blockers are uncapped and notes have no length limit. Probe 7: 30 blockers gave 32,479 chars, so
Claude would see about 2 KB. Fix: cap the note length and the total number of notes, blockers
included.

**M5. Re-raise isn't "once".** `filter_notes(..., reraise_blockers=True)` lets any blocker through
whenever it was sent before, on every Stop of every later turn. Within one reply, duplicates pass too:
probe 6 rendered the same blocker 3 times. The prompt asks for "once", but the code doesn't enforce
it. Fix: track `reraised` keys and dedupe within the reply.

**M6. Cost and latency on the critical path.** PostToolBatch runs "before the next model call"
(l.51), so every batch waits synchronously for a fresh `claude -p` session. That session has its own
system prompt and CLAUDE.md load, up to 60k chars of transcript, and up to 2-3 Read/Grep tool turns
per advisor.md. It can take up to 90 s. Every Stop also pays a call, even for a one-line chat answer
and on `stop_hook_active` continuations (M2). With 30-50 batches in a turn, that is 30-50 nested
agent runs per turn. Options: Stop-only by default; `async`/`asyncRewake` for batches (doc l.481-482);
skip batches that only read; debounce (advise every N batches or every N KB).

**M7. Transcript replacement or truncation is not detected.** Only an offset is stored: no inode, no
size, no path. If `transcript_path` for a session changes or shrinks, the hook either stops forever
or resumes mid-line. Probe 2: after the file was replaced by a shorter one, the state stayed at
offset 561 with 0 new advisor calls. When the file grows past that point, the first partial line is
silently dropped by `json.loads`. Fix: store path, inode and size; reset to EOF (not 0) when they
differ or when `size < offset`.

### Low

- L1. The real transcript format is not modelled. Hook-injected `additionalContext` is itself saved
  in the transcript (doc l.1240, "Claude Code saves the injected text in the session transcript").
  So the advisor reads its own past advisories, plus system reminders and meta lines, all labelled
  `user:`, as if the user wrote them. Image blocks become base64 cut at 2000 chars. Recent thinking
  blocks are often empty or redacted. The tests use only the simplified `{type,message}` shape.
  Fix: filter `isMeta` and attachment entries, and label hook text.
- L2. At Stop the final message is appended from `last_assistant_message`. When the transcript
  catches up, the same message is sent again at the start of the next turn as ordinary text, and
  sometimes it already appears twice in one prompt.
- L3. The `<advisory ... guidance="weigh, don't blindly obey">` framing and imperative notes go
  against doc l.1238: "Text framed as out-of-band system commands can trigger Claude's
  prompt-injection defenses, which causes Claude to surface the text to you instead". Consider a
  plain factual prefix ("A reviewer model noted: ...").
- L4. `out.find("{")..rfind("}")`: any prose with a brace before the JSON makes the parse fail
  silently. Using `--output-format json` and reading `.result` would be sturdier.
- L5. A timeout kills only the direct child. Grandchildren of `claude -p` (its tools) are orphaned.
  The probe returned on time (2.0 s), so it doesn't hang, but it leaks. Use `start_new_session=True`
  and `os.killpg`.
- L6. State goes into the shared `/tmp` under a predictable name (`advisor-<session>.json`). On a
  multi-user host another user can pre-create or symlink it to suppress advice or clobber a file.
  The `"default"` session fallback also merges unrelated sessions. Use a per-user dir (e.g.
  `~/.claude/advisor/`) and open with `O_NOFOLLOW`.
- L7. `f.read()` of the whole remainder is unbounded: a first run on a resumed 100 MB transcript
  reads all of it to keep the last 60 KB. Seek to `max(offset, size-N)`.
- L8. Blocking is bounded, but only because of `stop_hook_active` (once per turn) and Claude Code's
  8-continuation cap (l.2998). Another Stop hook (e.g. `/goal`) that blocks sets
  `stop_hook_active`, which silently disables the advisor's block for that stop while still paying
  for the call.
- L9. Test gaps: no test for real transcript entries, `tool_calls` input, `agent_id`/subagent
  events, concurrency, a corrupt state file, a shrunk file, the size cap, or the advisor's
  exit code and stderr.

## 2. hl_cli.py `.hl_inject` hook

### High

**I1. A test-only file mutator runs in the production CLI path, triggered by a file in the work tree,
with no confinement to the root.** It is active whenever `<root>/.hl_inject` exists, and root is the
user's project. `os.path.join(root, it["path"])` accepts absolute paths and `..`. Probe: an inject
item with `path` set to a file outside root changed `victim.txt` from `SAFE` to `CLOBBERED` on the
first `edit`. A cloned repo that ships a `.hl_inject` can therefore rewrite any file the user can
write (e.g. shell rc files) as soon as an agent edits through hl_cli. Fix: gate it behind an explicit
env var that names the inject file (e.g. `HL_TEST_INJECT=/abs/path`), resolve with `realpath`,
require it to stay under root, and ideally move it into a test wrapper rather than hl_cli.py.

### Medium

- **I2. `assert` is used as validation.** Under `python -O` the check disappears and `str.replace`
  changes *every* match. Probe: `old:"\n"` turned `a\nb\nc\n` into `a\nZ\nb\nZ\nC\nZ\n`. Without
  `-O`, a non-unique anchor crashes with a traceback to stderr and empty stdout; the edit never
  runs, but `.hl_edits` is already 1. Raise a real error and print an `ERROR inject_...` line the
  harness can see.
- **I3. The counter is fragile.** It is per root, not per file or per run. It counts every `edit`
  call, failed ones included (probe: an `edit` with a missing patch file still moved `.hl_edits`
  to 1). It is never reset, so a stale `.hl_edits=3` left over from an earlier run makes a
  `before_edit:1` inject silently never fire, and the run looks like a clean pass for "strict".
  The read-modify-write has no lock, so parallel agents (the scenario this simulates) can fire an
  item twice or skip it, and `int("")` crashes on a torn read. Write the counter atomically under
  `flock`, and fail loudly if an item's `before_edit` is already behind the counter.
- **I4. The injection isn't recorded in `.hl_log`** (probe: "log mentions inject: False"). Results
  analysis can't tell an injected run from a clean one, or check that the inject actually fired.
- **I5. The tests depend on the environment.** `hl_cli` prefers `HASHLINE_MODE` over `.hl_mode`, and
  the tests inherit `os.environ`. `HASHLINE_MODE=rebase pytest tests/test_cli_inject.py` gives
  1 failed (test_strict_refuses_after_inject). Pop `HASHLINE_MODE` in `run()`.

### Low

- I6. It only simulates a change *between* calls. It never races inside an edit (between the tag
  check and the write), so "rebase handles a concurrent writer" is tested only for the easy
  interleaving. Say so in the results.
- I7. Files are opened without `encoding=`, so behaviour depends on the locale. Handles aren't closed
  (`open(...).write`). The inject writes non-atomically.
- I8. Only 3 tests. Missing: non-unique or missing anchor, `before_edit>1`, multiple items, a path
  outside root, a stale counter, and an absent `.hl_inject` leaving `.hl_edits` untouched.

## Verdict

- **advisor_hook.py**: an expert would accept it as a *Stop-only* prototype for single-session use,
  if M2 (don't record undelivered notes, return before the call on `stop_hook_active`), M3 (log
  failures, don't advance on failure) and H2 (always include the user's request) are fixed first.
  They would not accept the PostToolBatch mode as it stands: H1 (stale transcript, `tool_calls`
  ignored), H3 (subagents) and H4 (races) make its advice late, misdirected or duplicated. M6 makes
  it expensive. The README's live-trial numbers come from hand-built whole-turn transcripts, so they
  say nothing about the hook's incremental behaviour.
- **`.hl_inject`**: fine as a harness hack in spirit. Not acceptable as written, because it is armed
  by a file in the user's tree and can write outside the root (I1). Gate it behind an env var,
  confine paths, replace the `assert`, and log the injection; then it is an acceptable test fixture.

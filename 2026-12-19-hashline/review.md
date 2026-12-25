# Review: Hashline for Claude Code (on19)

**Runs:** pytest 55 passed. selftest: sr 25/25, hl 25/25 (suite 0a8c…). Hard selftest: 8/8 (e375…).

## Acceptance criteria
1. **Core, partly met.** strict and rebase both work, every op is tested, and so are kinds a/b/c. The tests check error *types*, not messages. The StaleTarget "no longer next to each other" path has no test.
2. **MCP, met.** The round trip passes and `mcp.json` is present, with a placeholder path. It is fragile, though (H2).
3. **Suite, met.** 25 tasks, 5×5, selftest passes. Caveat: 3 of the 5 `rep` tasks (rep2, rep3, rep5) have targets that occur only once, so the group is mislabeled.
4. **Bake-off, partly met.** r1/r2 exist, but I left them unread as told. There is no retry-prompt generator, so retries can't be reproduced. `chars_in` is the file view only.
5. **Page, not verified.** `index.html` exists, but I didn't check it at 1280 or 390 px. `stream_rules.py` and the whole-file arm are absent (descoped).

## High
**H1. Two sections for one path silently lose the first edit.** hashline.py:342-348: every section is applied to the original text, and the last put wins. Repro (/tmp/review/probe_hl.py): `[f#T] PUT 1:+ONE` followed by `[f#T] PUT 4:+FOUR` gives `1 2 3 FOUR`. Fix: merge sections by path, or refuse duplicate paths.

**H2. Any malformed call kills the MCP server.** hashline_mcp.py:66-80 catches only HashlineError, OSError and KeyError. Each of these exits the process with rc 1 (/tmp/review/probe_mcp.py): `start:"x"`, `end:"1"`, a non-UTF-8 file, `arguments` as a list, a JSON message that isn't an object, `patch:5`. Fix: validate types, catch `Exception` and return `isError`, and guard `handle` against non-dict messages.

**H3. Following FORMAT.md in strict mode gives a silent wrong-line edit.** FORMAT.md:16 says "use the new tag from the result", but old line numbers are still valid only if the agent edits bottom-up. A strict chain that takes the fresh tag each step leaves multi2 **SILENT WRONG** (/tmp/review/probe_chain.py). Fix: say the numbers are invalid after an edit and require a re-read, or return the new view after each edit.

## Medium
**M1. CRLF files are rewritten as LF.** `_norm` / `_join` at hashline.py:67 and :256-260 turn every line ending in the file to LF on any edit. The tag also ignores line endings, so strict mode misses a concurrent CRLF↔LF change. A lone `\r` inside a line becomes a line break. Fix: detect and keep the file's EOL, and hash the raw bytes.

**M2. A bare blank row inside a body is silently dropped.** hashline.py:162-166: `+x`, a blank row, `+z` gives `x z`. Fix: raise ParseError.

**M3. The chain trial's strict refusal is built in.** harness.py:410/421 replays the read-time `tag0`. The real tool returns a new tag, and the docs tell the agent to use it. "Strict refuses every chain" is therefore true by construction, and the realistic strict behavior is H3. The trial also covers only 5 tasks, 4 of which change no line counts. `chain_trial` is defined after `__main__` (line 400), so the CLI can't run it.

**M4. The stale trial doesn't separate the formats.** In the summary, `sr_bare` gets 25/25 correct on a_far and b_above and 25/25 refused_ok on c_overlap. `hl_rebase` gets the same, except c_overlap: 20 refused plus 5 `applied_beside_change`. `sr_stale` is a hard-coded raise (line 257), the same as `hl_strict` by definition. Only `hl_notag`, a strawman, goes wrong. `applied_over_change` (lines 268-270) mixes "overwrote the change" with "kept the mark but edited wrong lines". c_overlap marks the line *above* an insert (line 193), but rebase checks the anchor *below* it (line 133), so the anchor check is never tested.

**M5. The character comparison is biased.** `chars_out` counts the str_replace arm as JSON with escapes, and hashline as raw text. On the reference payloads, hl/sr is 0.38 against the JSON but 0.51 against the raw strings. In real tool calls both arms are JSON-encoded. It also counts characters, not tokens.

## Low
- harness.py:86: `lstrip("./")` strips any leading dots, so `../x` matches `x` and `.github/x` fails.
- hashline.py:121: a path containing `#` is split at the wrong `#`.
- A 4-hex tag collides 1 time in 65,536.
- `applied1` at line 352 is never used.
- The two format docs differ: 557 vs 810 chars (prompts 4.7k vs 5.0k).
- Two inserts at the same point (e.g. `PUT <3:` with `PUT >2:`) are refused as overlapping.
- `Store.snaps` grows without bound.

## Would a demanding expert accept the conclusions?
**No, not as stated.**
- **"Equally correct":** one sample per task-arm on 33 tasks, mostly easy and unique-target. That can't show equivalence. It needs repeated runs, paired counts with intervals, a real tool call instead of a format-as-text prompt, and an arm with a real read-staleness check.
- **"~60% fewer characters":** inflated by JSON escaping (M5). On raw strings it is about 50%, and tokens are unmeasured.
- **"Strict refuses every chain, rebase completes":** an artifact of reusing a stale tag (M3). Plain str_replace completes all the chains too. The stale trial shows rebase about equal to str_replace (M4).

What's missing: tokens, a real Claude Code tool loop, variance across runs, tasks where content anchoring is ambiguous (where the format should win), and the H1-H3 fixes.

## Review 3 (Dec 20, 1:17 run): `_line_map` head/tail change
Fresh sub-agent, 350k fuzz cases against ground-truth line origins (tiny alphabet of repeated
lines, and code-like files), compared with the old difflib-only map.
- High: none. Never maps unequal lines, order always kept (0 violations); identical, empty and
  totally different files behave as before.
- Medium (both versions, not new): when a teammate deletes or changes one of several identical
  lines, any content-only map can map an old line that is gone, so an edit aimed at it lands on a
  surviving identical line instead of being refused. Example: old `[')','','','',')',')']` ->
  new `['',')','','',')']`: new map gives 6->5. The new map does this less often (49,609 vs 51,636
  on the tiny alphabet; 2,866 vs 2,980 code-like) and has fewer wrong-position mappings
  (47,951 vs 59,587; 970 vs 1,027).
- Low: maps differ in ~19% (tiny) / 3% (code-like) of cases, usually by keeping more lines; docstring
  wording (fixed). Speed: 10 ms for one insert at 26k lines; 2 ms for two fully different 3k-line files.
Verdict: safe; the speedup is real and the new map is at least as safe.
Follow-up (same run): a cheap guard (refuse a rebase target when an old line with the same text
within W lines was removed or changed) was fuzzed with review_probes/guard_fuzz.py. On code-like
files only 0.26% of mapped lines are wrong (2,365 of 918,378); the guard removed 27-28% of those
(W=3/10) while refusing 7,552-24,950 good targets. Not adopted. Strict mode stays the answer when
a file is full of repeated lines and a teammate is editing nearby.

## Review 4 (Dec 20, 1:17 run): unique-line anchors in `_line_map`
Change: after head/tail, a middle over 4M cells is split at lines unique on both sides (longest
increasing run), recursively, then difflib on the pieces. Fresh sub-agent, 20k forced-anchor fuzz
cases: no unequal pairs, order kept, LIS code correct. Medium found and fixed: a hostile input
(each split frees one new unique line) recursed once per anchor and hit RecursionError after 10 s
on 30k/45k lines, which apply_ops would raise instead of refusing. Fix: anchors only two levels
deep, and a piece still over 100M cells is left unmapped (edits into it are refused). The hostile
input now returns in 0.1 s. Low: in ~3% of fuzz cases the new map picks a different but equally
long match than difflib alone. Trial results (stale, chain, all suites) byte-identical.

## Review 5 (Dec 20, 1:17 run): fresh read of page, README and summary
Fixed: the "only the 2-agent live check ... retry never ran" limit (now 21 live agents, retry ran
once); the headline now says "about as accurate" and the intro names the one hashline miss; tag,
strict and rebase explained in the intro; "word count" -> "rough token proxy"; README "as safe" ->
"nearly as safe" with the identical-line caveat; README speed figure (about 20 ms).
Open (for FINISH): r3b's str_replace sizes equal r3's exactly (1119 JSON chars), unlike other repeats;
CHECKED in the same run: runs/r3b's str_replace payloads and order.json are byte-identical to runs/r3 (same seed), so r3b is not counted as a second sample on the page (was "8 new agents") (hashline payloads being
identical is expected: one natural way to write each). Summary still uses sr/hl shorthand.

## Review 6 (2:17 run, fresh fact-check of page, README and summary after round r6)
Every r6 / generation.py / stale_lkg number checked out (rebuild and rescoring reproduced the JSON).
Fixed: header "13 more tasks over 4 later rounds" -> 19 over 5 (stale since r6); live-check count 21 -> 19
(the Review 5 line above said 21; the loop results add up to 19); README test count 81 -> 92, runs list
now r1 to r6, hard round "6 of them on a 2,690-line file", all three LiveKit files named; summary "as safe"
-> "nearly as safe" with the identical-line caveat, per-file LiveKit ratios, "12 later hashline runs",
bake-off run total; page: "Another LiveKit file, its tool-execution code", "reads each", main-rounds-only
heading (lkg6: hashline 151 vs 110 JSON chars). Later in the run the generation.py live teammate check added 4 agents, so the page now says 23.
Not changed: mcp.json Copy button can cover the first
line on very narrow screens (low).
Note on the generation.py live check: edit 1 says "directly before the line `class _ToolOutput:`", which sits
under `@dataclass`. The expected file takes the words literally (comments between decorator and class); all 4
agents did the same and 3 of them pointed out the odd spot in their reply. Valid Python, but a sharper task
would say "above the decorator". It does not change the strict/rebase comparison.

## Review 7 (2:17 run, second fresh fact-check after r6b, the generation.py live check and the quickstart)
All new numbers reproduced (rescoring, rebuild, logs). Fixed: "12 later hashline runs" -> 18 (r6b added 6);
"first of 3 identical lines" -> 5 identical speech_id lines (3 identical function/speech_id pairs), also in
loop_gen_teammate.json; header "5 later rounds" -> "4 later suites"; 161 explained as scored bake-off answers
(+1 retry, +23 live agents); r6b noted as weak extra evidence (5 of 6 str_replace answers matched r6 too);
deny tip reworded: Bash can still write files; README "strict refused all 12 needlessly". Kept off the page:
the `claude mcp add` line (README only).


## Review 8 (3:17 run, full fresh review per the brief: plan.md + code, all criteria, hostile probes)
A fresh sub-agent, not shown earlier reviews, ran all tests (92 + 27) and every suite selftest (all pass),
recomputed 9 groups of numbers from results/*.json (all match), and probed the code.
Verdict: careful work and an honest write-up, but not "finished" for a demanding expert: accuracy is at
ceiling for both arms, the absolute saving is ~150 chars per edit, never run in real Claude Code.

Fixed this run (tests/test_review8.py, 14 tests; 106 + 28 pass; stale/chain outputs byte-identical):
- HIGH H1: `[a.txt#T]` and `[./a.txt#T]` in one patch passed the duplicate check and the second write lost
  the first edit; rebase across the two spellings found no snapshot. Store now keys files by a resolved
  path (MCP server: the root-resolved path; default os.path.normpath).
- MED M2: a 16-bit tag can collide (reviewer built a top insert with the same tag; both modes edited the
  wrong line). apply_ops now treats the file as unchanged only if it equals the stored snapshot text.
- MED M1: `"params": null` / a list in initialize crashed the server. Guarded, plus a -32603 catch-all.
- MED M4: stream_rules.py crashed (exit 1 = non-blocking) on a missing/broken rules file or odd input:
  rules now validated up front and a broken file blocks with exit 2 and a message; odd inputs pass.
- MED M5: multi-file hl_edit patches were checked as one blob against joined paths: now per file.
- LOW L3 (any `mcp__<server>__hl_edit` name) and L4 (Edit context lines copied from old_string no longer
  trigger a rule) fixed too.
Disclosed, not fixed:
- MED M3: rebase can land on a surviving identical line (already in the limits; guard fuzzed at 01:34 and
  rejected). The page now says plainly that by the pre-registered decision rule this is a judgement.
- MED M6 fixed later this run: mixed-ending files keep each line's own ending (replaced rows take the old
  line's ending, new rows the file's main ending); 3 tests; 20k random edits match the old path modulo
  endings (review_probes/eol_fuzz.py); uniform files use the old code path, so trial outputs are unchanged.
- LOW fixed later this run: L1 writes now go to a temp file + os.replace; L5 advisor escapes `<` in rows
  and the request (test updated: the planted `</transcript>` now appears escaped).
- LOW L7 fixed: advisor lock waits at most ADVISOR_LOCK_WAIT_S (20 s), then logs and skips (1 test).
- LOW L8 fixed: at most 32 snapshots per file (1 test). L1 also tested end to end (mode kept, no temp left).
- LOW open: PUT >1 + PUT <2 refused as overlap (kept: two inserts at one point have no clear order), advisor hook fields unverified in a live
  session.
Not a real finding: "most raw payloads missing" came from this run's partial local rebuild; the artifact
holds runs/r1..r6b, loop/ and advisor/trial/.

### Review 8b (same run, fresh sub-agent on the fixes above; probes in /tmp, not kept)
No regressions in the EOL path (20k multi-op edits), the collision check, path keys (outside root,
symlinks, \x00 all isError), hl_cli state. Found and fixed (3 tests; 109 + 28 pass; trial outputs
byte-identical):
- MED: the 32-snapshot cap broke the recommended rebase flow after 32 edits from one read: a snapshot
  in use is now re-marked newest.
- MED: lock wait 60 s + advisor 90 s could pass the 120 s hook timeout: wait now 20 s and the advisor
  call gets only what is left of ADVISOR_HOOK_BUDGET_S (110 s); env numbers parsed safely.
- MED: wrong field types in rules (paths: 5, tools: "Edit") still crashed with exit 1: validated, exit 2.
  The block message now says to tell the user and not to edit the rules file or hook settings.
- MED: temp + rename broke hard links and overwrote 0444 files: read-only files are refused, hard-linked
  files are written in place.
- LOW: a new copy of an existing line slipped past the rules (set compare): now a multiset.

### Review 9 (same run, fresh fact-check of the drift section, the new limit bullets, README, summary)
All numbers reproduced (all 10 drift result files regenerated exactly; 3,840 / 293 / every table cell; 204
chars per task; 65,536). Fixed wording: "five of the six suites" (drift skips the ambiguity round); the clash
definition now names inserts inside a replaced block; rebase's 6 silent errors are all clash write-throughs (5 a
pasted copy inside the block); "edited the twin line" covers 3 insert-side cases, one arguably right (edge2,
seed 21: a three-line order the either-order rule does not list); "per task over the 33 tasks of the main and
hard rounds"; Claude Code's check is simulated; collision caught only while the snapshot is held (32 per file).
Method gaps noted, not changed: the teammate never appends at end of file; either-order flips all insert hunks
together; _swapped_copy does not check the swapped lines were identical (docstring now says so).

## Review 10 (4:17 AM run): drift-trial gaps + fresh sub-agent check

Changes this run (drift_trial.py): identity check in `_swapped_copy` (a duplicate of one swapped line must
sit within 2 lines of the swap in the drifted file); new outcome `kept_both_split` (`_split_truths`, the
edit's new line between two same-point teammate lines; counted as kept on the page); `--v2` (far drifts may
land at end of file; every per-hunk insert order via `_order_sets`); `--eof` targeted end-of-file check.
Default mode unchanged: seeds 20/21 outputs byte-identical except drift_s21.json, where the identity check
moved edge2 drift 12 (sr_bare and hl_rebase) from `edited_identical_copy` to `kept_both_split`.

Fresh sub-agent (code + page only): 114 tests pass; v2/eof outputs reproduce byte-identical; default
run(40,20/21) equals the saved files. Findings and what was done:
- Mismatch: page said "the other 8" twin edits for seed 21; it is 7 after the relabel. Fixed.
- Medium: first v2 run reused seed 20, and `randrange(n+1)` repeats most of seed 20's drifts (1,358 of
  1,920 identical); only 15 EOF cases. Fixed: v2 now on fresh seed 22 (results/drift_s22_v2*.json, 1,918
  cases, 13 EOF appends); page says how few EOF cases it has and leans on the targeted --eof check.
- Medium: identity check counted the duplicate anywhere in the file. Fixed (+-2 window); seeds 20/21
  unchanged; test added.
- Low: `_split_truths` ignored other hunks' orders (now loops `_order_sets`); test that only compared the
  code with itself (now pins run(40,20) to results/drift.json); "one case per arm" wording (now "str_replace
  and rebase"); `task_at_eof` renamed `task_appends_at_eof`; delete-after-change quirk noted in a comment
  (not fixed: would shift seeds 20/21).

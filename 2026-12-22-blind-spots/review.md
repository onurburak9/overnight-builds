# Review 1 (fresh sub-agent, about 12:01 AM)
Harness judged sound and reproducible. High, all fixed: (1) unheard_words_kept was marked missed by the judge, but the call that failed the record was never
shown to graders: now graded, caught 3 of 3 (6 of 16, was 5); (2) the slow-tool note left out that the result is never announced; (3) the with_filler claim had no
test: bugs/extra.json, confirmed in real time; (4) graders' false alarms weren't on the page.
Medium, fixed in wording: "set off" means different, not harmful; "modelled on" LiveKit fixes; graders saw at most 4 calls a bug; two near-copies.
Medium, open: second_yes_books_twice has no caller who says yes twice; clock() skips silence after the agent stops itself (speaker_cannot_pause: 9 s).
Low, fixed: hand-typed 400 now read from logs/baseline50.txt (800 calls). Batch 3 graded.
Not met yet: real-audio arm (plan calls it core); reusable checks with an example on another AgentSession; no tuning/held-out split beyond "checks frozen first".

# Review 2 (fresh sub-agent, about 1:57 AM)
High, all fixed in wording: v3's fall blamed on "9.30" (it was spelled-out birth dates); 4 of the 11 re-run turn-taking bugs dropped from the page without saying so; the text link described as a clear win
(fully right falls 17 to 15; 4 typed bookings become links). Medium, fixed: "everything else unchanged", unlike numbers compared (84 full records vs 15 partial), v6's best result left out, easier answers in the real-voice test not said,
second reader of v3 left out. Low, fixed: README stale, freeze.txt hash of checks.py, v5/v6 missing from the typed table. Low, open: join_dots joins "Thursday. Anna at" (changed no score).
No scoring bug found. Criteria: 1, 2, 3, 6 met; 4 and 5 partly (no tuning/held-out split for bugs; a few fixed facts typed on the page).

# Review 3 (cold reader about 2:22, fact checker about 2:52 AM)
Cold reader: lead with the caller finding, toggles by the grid, fold the side topics, give a prompt to copy. All taken.
Fact checker: "Mm-hmm" 5 of 8 in its rerun against 8 of 8 (three full reruns here gave 40 of 40, and its own script agreed when run again; now said on the page, title softened). Adaptive interruption is the default when
hosted or in dev mode: now said up front. Spelling chart compared a full name with a surname: now surname only (8 became 13 of 24). Simulated time, left-out beta calls and late speakers now disclosed. Tables, variants, versions, prompt test checked out.

# Review 4 (fresh sub-agent, about 3:39 AM; the new handoff, transfer and scan sections)
Core claims hold; its full rerun of transfer_task.py matched 288 of 288. High, fixed: "38 tools, none protected" left out that many announce from inside the tool (now a softer SPEAKS note, 18 of 38); "left out only the phone call" understated what was replaced.
Medium, fixed: discard setting only matters in the first half second; fix never tested with it off (now 100 of 100 in the JSON); the fix's cost; dev mode is adaptive; pooled columns split by time. Low, fixed: linter counted conditional guards, link to the tag.
Low, open: linter misses agents kept on self or in untyped dicts, renamed imports (said in its docstring). A slow recogniser without word timing wasn't tried in adaptive mode.

# Review 5 (two fresh sub-agents, about 3:54 AM)
handoff_check.py, by a senior engineer on personal_shopper, doheny-surf-desk and otel_trace: same headline result on all three. Fixed: an agent's own models were still used (and tried to connect), Agent.default overrides, a fixed wait that failed
slow healthy handoffs, a remark after the handoff counted as a pass (now in_time), wrong tool names, leaked patches, pytest-asyncio, log level. Documented: on_enter is skipped, min_words / manual turn detection / on_user_turn_completed play no part.
Page, by a cold reader: lead with the handoff, one clear fix, fold about half, describe the agent at the top. All taken. Contradiction fixed: the page recommended disallow_interruptions() and later update_agent(); now update_agent() first, with a test.

# Review 6 (fact checker, about 4:03 AM, reordered page)
12 findings, 11 applied. Worst: "with update_agent() the billing agent hears the correction" was false; rerun through LiveKit's own turn path (handoff_correction.py) and corrected everywhere. Kept: "broke seven versions in a row" (compare_all.json, caller slow_system, fails v1 to v7).

# Review 7 (fresh sub-agent, about 4:40 AM, handoff_listen.py)
High, fixed with tests: second tool call switched twice; non-Latin or digit remarks counted as consent; typed corrections ignored. Medium, fixed: first agent spoke again after the switch (now returns None), refusal came late during a look-up, no upper limit on waiting,
ran on after hang-up. Low, fixed: regex blow-up, "Okay?" as consent. Open, documented: "Okay." + pause + "wait, not billing" is two remarks; a realtime model without transcription; not tried with answering machine detection on.

# Review 8 (fact checker, about 4:51 AM, the new section)
All counts matched its own recount; the example runs. Added: how the docs way splits by timing, that the script was adjusted after a trial on the harder set, four runs per remark, pass a look-up as work=, "almost anything". Its point that the extra reply was untested led to the next-turn test (listen/next_turn).

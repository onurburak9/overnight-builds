# Review (3:17 run, night of 2026-12-15)

A sub-agent got plan.md, the code, results/, README.md, summary-draft.md and index.html, and nothing else.
It reran render_all and the 43 tests (all passed), then the text scorers. Findings are below by severity.
"Fixed" means fixed in this run; anything still open was carried to the next run.
Verdict as it stood: "A demanding expert would not accept this as it stands." The engineering and the
self-critique are good. The problems are tuning on the test data, an oracle push-to-talk, a frozen-v1 result that
was hidden, and README and page claims that contradict the results files.

## High
1. **AC1 was not met, and the docs didn't say so.** The frozen parser_v1 scores 87.7% on the blind text set
   (below the 90% bar). Only v2 (99.1%) was quoted, and v2 was written after seeing v1's failures.
   Fixed: README and summary now report both.
2. **Stream numbers are not blind.** The gym VAD setting, auto LIMIT=0.5, snap2's grammar and ASR fixes, and
   the tight push-to-talk window were all chosen while looking at the same 3 games x 5 conditions they are scored on.
   Fixed: a held-out render was added (new Piper keeper and chatter voices, two new MS-SNSD babble files, new
   seeds; pipeline frozen first), with all main systems rerun on it. See results/heldout.txt. README now labels
   the page's numbers "tuned on these streams".
3. **Push-to-talk is an oracle.** Its segments are the true call times plus or minus 0.15 s, so 0 false events
   and no merges hold by construction. Fixed in wording: README and summary call it an upper bound (a perfect
   button). The page now calls it an ideal button / upper bound in the facts card and the take-aways. A human-button mode was added (`--vad ptt_human`: press up to 0.4 s late). It loses 19 to 31 points, and a 0.5 s rolling buffer
   (`ptt_human_buf`) gets back within 0 to 6 points of the ideal button. See results/heldout.txt.
4. **The headline call_acc re-parses all text assigned to a truth line, joined together.** The live log applies
   each segment on its own. Fixed: bench now also reports live_acc. A call counts as right only if exactly one
   event was logged for it and it is the right one. Held-out results report both. Box-score errors stay high
   (about 30 or more wrong cells per game), and README now says so.

## Medium
5. summary.py grouped runs without the guard and tight flags. A guard-only run with the default VAD also crashed
   (KeyError). Fixed: `summary.vad_label` keeps the flags in the key, with a new test (44 pytest).
   export_page uses the same labels.
6. calib counts duplicate logs as right, and "catches 73% of wrong events" leaves out missed calls. snap2 caps
   confidence at 0.85, so "ask below 0.9" means asking on every snapped event. Open: worded in README;
   calib fix queued.
7. auto VAD looks ahead: it measures the first 60 s, then applies its pick from t=0. Fixed as an option:
   `--vad auto_causal` runs the stock VAD for the first 60 s and switches after. See results/heldout.txt for what it costs.
8. errsplit.txt and auto_vad_snap_parakeet_hw.txt come from the 12:17 render, not the page's.
   Open: flagged in README's file list.

## Number claims checked against summary_streams.txt and calib.txt
- OK: push-to-talk 62% vs always-on 47% at gym10; calib's 48%, 73% and 601 events.
- Wrong, fixed in README and summary:
  - "Push-to-talk beats every always-on setup in a crowd." It is true for the gym babble only: at other10,
    auto scores 59.8 vs push-to-talk 59.1, and at cafe10 they tie.
  - "+10 to +16 in every render" holds at gym10 only.
  - "Snapping +10 to +22 over plain rules on the same audio." With the same stock VAD, snapping adds +21
    in quiet, other babble and cafe, but only +4 to +6 in the gym crowd.
  - "Boost 2.5 is 10 points worse" comes from the 12:17 tuning set (results/calls_asr/sweep_hw25.jsonl), not
    the streams. Reworded.
  - "Picks the right setting on all 15" is from the 12:17 render and circular. Reworded.
  - The gym VAD hurts on noise it was not picked on (snap v1 other10 51.3 vs 56.1 stock). Now stated.

## Acceptance criteria (reviewer)
- AC1 not met for v1 (87.7%). v2 is 99.1%, post hoc.
- AC2 mostly met.
- AC3 partly met: zipformer ran on isolated calls only.
- AC4 partly met: one box-score test; no Nine Cat JSON export.
- AC5 partly met: the page has audio, system and noise switches, but no per-event confidence or confirm chips.
  Fixed in part: the call feed now shows, for events below 90% confidence, the question the phone would ask.
  There are still no tappable chips.
- AC6 (own-voice kit) done; dry run with a Piper voice only.
- The `bench --all` single command does not exist.

## Low
The scoreboard tick uses the segment end; flagged uses <0.75 while the page uses 0.9; latency_p50 is a mean of
medians; Whisper and plain Parakeet rows print hw=2.0 though they have no hotwords.

## Single best change (reviewer)
Freeze the pipeline and rerun every system on a new held-out set, scoring the live event log. This run did the
held-out part with new voices and noise (same game scripts) in results/heldout.txt.

## Second review pass (4:17 run)
A sub-agent read only index.html, README.md, summary-draft.md, review.md and results/*.txt and checked every written
claim against the results files. Verdict before fixes: the held-out table checks out, but the written claims were not
yet acceptable. Fixed in this run (README, summary-draft, page):
- The page's confirm bars (48% asked / 73% caught, 601 events) use the old rule (duplicates counted as right); now said on
  the page, with the held-out 51% / 76% (duplicates as wrong) beside it. (Closes #6 for the docs; the page's bars are not
  recomputed because the 2:17 streams were not kept.)
- Facts card claimed the noise-aware row had the loop guard; it didn't. Fixed. "No missed or merged calls" with the
  ideal button now says the detector can't miss or merge, the speech model still mishears.
- Ranges corrected: push-to-talk lead +12 to +16 held in four renders only (the 12:17 render gave +10); quiet/other/cafe
  -1.3 to +2.4 (was "+2 to +7"); held-out push-to-talk lead +2 to +4 over the noise-aware detector, and the gym setting beat
  it on one recording (was "+2 to +5"); buffer lengths within 1 to 7 points (was "about 3"); live_acc 0 to 6 below call_acc
  (was "3 to 5"); snapping +19 to +22 (was "+21"); 10 dB score error 13 to 20 (was "13 to 17"); cafe example replaced.
- "Calls logged right" on the page and in the summary reported call_acc; now "calls right", with the caption saying the
  live log is 0 to 6 points lower.
- "Order of systems held every time" now says it held across renders but not on held-out noise.
- "8 of 12" was not checkable from heldout.txt; rerun per game on a second held-out render: results/heldout_auto_check.txt
  (also 8 of 12).
- Open review items AC3, AC4, AC5 (no tappable chips) are now listed in README.
AC5 (4:17 run, later): the call feed has tappable Yes / "No, say it again" chips on events below 0.9; answering
updates the "calls right" counter (fixed calls added, right calls you rejected taken away), not the score or box score.
Not changed: the page's push-to-talk row is ptt_tight (its id says so; summary.py prints its vad as "ptt").

## Deepen (4:17 run): confirm replay
courtside/confirm_sim.py replays held-out logs with a perfect keeper: deleting on "no" doubles the quiet score error
(8 -> 19 of 42), "say it again" cuts box-score errors 40 -> 19 cells at ~3 prompts/min, and no game ends exact even when
every event is confirmed (missed calls). results/confirm_sim.txt. Test added (47 pytest).
Third check (4:17 run, sub-agent on confirm_sim, miss_kinds and their write-ups): scripts reproduce their results files
and the chip counter is right. Fixed: "more than half on chatter" -> 56% overall, 39-67% by condition; "biggest loss"
holds in babble only (ties in quiet); "say it again" is now called an upper bound (the repeat is always heard right) and
the docs say it does not improve the final score in babble (box cells do improve). Known, no effect on results: in
confirm_sim's fix policy, a wrong event at or above the cut-off followed by a wrong duplicate below it would add the true
call too (0 such cases in the held-out streams).

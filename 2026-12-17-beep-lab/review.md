# Beep Lab: outside review (2026-12-18)

Scope: plan.md, beeplab/*.py, eval_*.py, make_results.py, build_page.py, tests/, page/index.html, results/results.json, README.md. Tests: 69 passed. Checks I ran are in a scratch folder (check_stream.py, sit.py, shot.js).

## Acceptance criteria

| | Verdict | Evidence |
|---|---|---|
| A1 Corpus | Partly | dev 240 calls is fine. The negatives come to **9.35 min, under the 10 min required** (`beep.dev.negatives.negative_minutes`; `negatives.py:55` takes `minutes=12` and never uses it). The human-side negatives that A1 lists (notification tones, "hello?...hello?") are missing from the negatives set. "Other voices" means other speaker IDs of the same Piper libritts model (8 speakers, which heldout2 reuses). The freeze hashes prove what the files contain, not when they were frozen. |
| A2 Beep/SIT detector | **Not met** | False triggers: the A2 rate counts only the `speech` source (`eval_beep.py:30`). Counting every source, it is 4.28 per 10 min on the negatives (appliance) and 6.5 (dev), 7.5 (heldoutB) and 5.2 (heldout2B) per 10 min with notification chimes included, against a limit of 1 or fewer. Recall on the honest sets: heldout2B 36/40 = **90%**; heldoutB 38/40 = 95% (95% CI 83 to 99%). CPU cost was measured (about 60 µs per frame). SIT recall was never reported; I measured 16/16 and 14/14, with 0 SIT triggers on human calls. |
| A3 Classification | Partly | All the systems are reported per split. But the held-out 100% for transcript rules and for fusion comes from leakage (H4), and time to decision appears on the page only for fresh 1. |
| A4 Start policies | Partly | Curves over gaps 0 to 3 s and a TTS sweep from 150 to 600 ms are present. The Pareto chart plots clip against *no-beep wait*, not against dead air. The hang-up cutoff stays fixed at 5 s, is never swept, and `lost_after_cutoff` is 0 everywhere and not shown. The sample is very small (M3). |
| A5 Stage machine | Met | `tests/test_stages.py` covers each listed behaviour. The behaviours we added (grace, restart) are labelled. |
| A6 One script, page from JSON | Mostly | make_results.py writes results.json, the page inlines it, and the run chooses the demo (heldout-033). But the prose hard-codes numbers that contradict the JSON (M7), and the relative links (plan.md, code/, refsub.py) break in a self-contained page. |
| A7 Limits | Met | The Limits section is present and candid. |

## High

**H1. A2's false-trigger rule was relaxed without saying so.** `eval_beep.py:26-30` puts `sit_tone` and `notification` triggers in their own buckets, and only `speech` counts toward the per-10-min rate. A1 names notification tones and appliance beeps as the negatives this limit is about, and the dedicated negatives set alone gives 4.28 per 10 min. The page turns this into "the classifier handles those by timing". SIT tones also emit `beep_start` (3 per SIT in my check, 130 on dev), so anything consuming raw beep events gets SIT as beeps.
*Fix:* report the rate over all sources as the A2 number and mark A2 failed. Either add a beep-versus-chime discriminator (context: greeting speech before the tone, duration, the 0.8 s SIT hold) and score the *system* rate, or rewrite A2 openly. Suppress `beep_start` for tones matching SIT frequencies, or tag them.

**H2. A2's recall threshold is not met on the only clean test sets.** heldout2B scores 90%, with 4 dual_wide misses. heldoutB's 95% sits exactly on the bar with a 12-point CI. With n=40 the corpus cannot show 95% or better at all.
*Fix:* say "A2 not met" on the page and in the README. Use 200 or more held-out beep calls per synth so the threshold is testable.

**H3. Held-out data leaked into detector tuning, and the page claims the opposite.** results.json stores held-out scores for v1, v2, v3.1, v3.2 and v3.3. The only held-out-1 miss under v3.2 is `heldout-001 chirp`. The v3.3 change is commented "fast high chirps smear over 3+ bins" (`detect.py:122`), and "chirp" is a held-out-1 shape name (dev calls it "sweep"). v3.3 recovers exactly that call. Meanwhile the page says the held-out shapes were "frozen before any tuning" and were "never [looked at] to choose a change", and calls the fresh beeps "never seen before". In fact heldoutB/2B are new seeds of the same shape generators, scripts and speakers (`corpus.py:76-78`).
*Fix:* relabel heldout/heldout2 as validation. Call the B sets "fresh draws of seen distributions". For a real test number, write a third beep synth and use a new TTS voice or model that nobody tunes on, and evaluate once.

**H4. The transcript rules contain held-out script phrases.** In `classify.py:57-60`, VM matches "away at the moment" and "nobody is available", and UNAV matches "no longer in service" and "circuits are busy". These appear only in `scripts.HELDOUT` (`scripts.py:194-201`). The 100% held-out accuracy for `transcript_rules` and for `fused` (which falls back to it) is therefore fitted. On top of that, transcripts are the exact script text with oracle phrase timings.
*Fix:* remove the held-out-only keywords and lead with `transcript_strict` plus the STT-noise sweep. Mark the 100% rows as an upper bound on the dev vocabulary.

## Medium

**M1. The streaming detector re-arms after a cancel, and offline scoring hides cancelled starts.** In `push()`, a cancel (`detect.py:151-155`) clears `run`, and the very next tonal frame starts a new run. A steady tone of 1.7 to 3.2 s therefore produces a false beep at its tail. My check: a 2.0 s 1 kHz tone gives a beep from 2.14 to 2.5 s, and a 2.5 s tone gives 2.14 to 3.0 s. That covers a fax CED tone (2100 Hz, 2.6 to 4 s), which is under `fmax`. Separately, `detect()` deletes cancelled `beep_start` events retroactively (`detect.py:219-224`), so the evals never count the start a live consumer would already have acted on. `classify.tones/fused` decide at `beep_start.at`. The cancel path also leaves `run_q` stale (the same bug class as the "v3 fix" at line 184).
*Fix:* latch after a cancel until the tone stops (a frequency change or silence), reset `run_q`, score from the raw streaming events, and add tests for a 2 to 3 s held tone and for CED.

**M2. The negatives fall short of the spec** (9.35 min, no human-side items). *Fix:* render 10 min or more, including notification tones and paused "hello?" answers, and count all of it.

**M3. The policy curves rest on 12 to 16 unique calls.** `eval_policies.py:166` reuses call k at every gap, so dev has 16 unique greetings/beeps and held-out has 12 (6 in the 0 to 6 s sweep). The README's "about 1%" is 1 call out of 78. No result has a CI. *Fix:* use 100 or more unique calls per gap (or random gaps plus binned estimates) and add Wilson intervals to the curves and table.

**M4. The "heldoutB" policy results duplicate heldout.** `FRESH` maps heldoutB to heldout and the seed is a fixed 505, so `policies.heldoutB` curves equal `policies.heldout` exactly. Only the no-beep wait differs. The docstring also says "dev voices and dev beeps", which is wrong for held-out splits. *Fix:* seed from the split label, or drop the result.

**M5. The dead-air metric counts clipped calls as 0.** `eval_policies.py:193` takes the median of `max(0, st-b1)` over all calls, so the page table shows "dead air at 1.5 s gap: 0.00 s" for the 1.5 s rule because 67% of those calls clip. `eval_pareto.py:31` excludes clipped calls, so the two scripts disagree. *Fix:* compute dead air over unclipped calls only, show n, and use one definition everywhere.

**M6. The LiveKit-like baseline and the headline number need caveats.** `speech_end` is the exact end of the script phrase, with no VAD hangover and no STT finalization, so the "LiveKit-like" rule speaks earlier than a real one and the clip rate is biased upward. The 55% headline is a uniform-gap average, which plan.md explicitly says to avoid ("never as one headline percent"), yet it leads both the page and the README. *Fix:* lead with the curve, add an endpointing latency term (sweep 0.2 to 0.8 s), and state the uniform-gap assumption next to any averaged number.

**M7. The page and README text contradict results.json.**
- The page's Limits section says held-out 1 speech false triggers were "1.6 in this one; the fresh renders read 0.4". The JSON says 0.00 and 0.79/0.00.
- The README's echo result, "34% -> 68%", disagrees with the page's computed 54% to 80%.
- The README's "about 1%" comes from the 0 to 6 s sweep, but it sits in a bullet about 0 to 3 s, where the value is 0%.
- The README says 68 tests (there are 69) and gives a run time of 10 min (run_all.sh says 15; the brief says about 30).
- The page says "Every number on this page is read from results.json", which these hard-coded numbers make false.

*Fix:* generate every number in the prose from the JSON, or delete it.

**M8. A4's Pareto chart and hang-up cutoff are only partly done.** *Fix:* add clip against dead air as A4 specifies, sweep the cutoff (2 to 8 s) on a gap range where it matters, and show "lost" calls.

## Low

- `eval_restart.py:61` counts every decision after `speech_end + fallback` as a restart, including beeps that started before the fallback, which gives 9% "restarts" for the 3.5 s variant on 0 to 3 s gaps. `policies.restarted()` exists but nothing calls it.
- `stages.py:124`: the restart check runs before the `done` guard, so a restart can fire after a timeout or completion.
- SIT recall and latency (I measured a median of 0.67 s) belong in results.json and on the page.
- The page's "Wait for the beep, else 3.5 s" curve sits exactly under the restart curve, so it is invisible. Offset it or dash it.
- At 390 px, the detector table is cut off on the right with no scroll hint. Wrapped table headers make the rows tall, and the waveform axis labels are tiny.
- No JS console errors or failed requests at either width. Layout at 1280 px is clean and readable.
- The plan's demo asks for gap and TTS sliders; the page uses buttons and a dropdown. This is fine, but the wording differs.

## Verdict

No, a demanding expert would not accept this as it stands. The engineering is solid, and the echo and reference-subtraction work is a real plus. But the headline claims rest on criteria that were relaxed without saying so (A2's false-trigger rate counts speech only), a recall bar that fails on the clean sets, held-out sets that informed tuning while the page calls them frozen and never looked at, and a transcript classifier that contains held-out phrases. The policy curves come from 12 to 16 unique calls with no intervals, and several numbers in the prose contradict results.json. Fix H1 to H4 and M3/M7, re-label the splits honestly, and the result becomes a credible negative/qualified finding: a beep-gated start clearly beats a 1.5 s silence rule on synthetic audio.

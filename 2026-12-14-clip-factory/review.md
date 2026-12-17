# Clip Factory review (outside reviewer, from plan.md and code only)

Reproduced: `pytest -q tests` gives 64 passed (29 s). Re-ran `clipfactory.evaluate` on results/v5 (A-D, transcript_rs) with
v6 weights, frozen weights and raw transcripts. 15-min timing run (tiny fixture looped to 900 s, default CLI incl. edge check):
104.6 s total (asr 80 s, score 17 s).

## Acceptance criteria (revised list)

| # | Verdict | Evidence |
|---|---|---|
| 1 one command, <7.5 min / 15 min, per-stage times | **Met** | 105 s on 4 CPUs, timings dict has load/vad/asr/score/render. (Clean looped TTS only.) |
| 2 recall@K + CI, precision, decoys, all baselines; text-only > every baseline | **Partly** | All numbers are produced. Headline 22/30 (0.73) vs structure-only 17/30 uses v6 weights, which were changed after seeing held-out D. The pre-registered frozen weights get 13/30 (0.43): below structure-only (0.57) and equal to hook-only (0.43). Honest held-out C+D with v5 unit weights: 9/16, structure-only 10/16; with the edge check (the CLI default): 8/16. "factory_all" is the same as factory_text because loudness/rate weights are 0, so "all features" is never really tested. |
| 3 zero boundaries inside a spoken **line**, all 4 streams | **Not met** | evaluate.py:126 checks `truth["sentences"]`, not lines. v6 result: 2 sentence violations; against lines: A 5, B 0, C 11, D 4 = **20**. 0 only in results_v5_rs_unit_edges.json (sentences, v5 weights); v6 + edges was never evaluated. |
| 4 page tests that fail on no re-rank / 390 px overflow | **Not met as stated** | tests/page/check.js only `console.log`s a JSON; it never exits non-zero, is not run by pytest, and puppeteer is not installed here. Page loads `data/*.json` with `fetch` (index.html:161,197), so it fails from `file://`: "loads offline" needs a local server. |
| 5 named tests pass, incl. e2e | **Met (count)** | 64 pass; e2e covers outputs, WER<0.2, sentence boundaries, wav length. The list in the run log (not in this repo) could not be checked (not reviewed). |
| 6 README | **Not met in this tree** | There is no README in /tmp/rev. |

## High

**H1. The headline number leaks held-out data and loses to a trivial baseline once that is removed.** score.py:30-33 (ad-read regex) and
score.py:65-67 / v6_weights.json (`housekeeping -0.1`) were added after a run on held-out D. That moves D from 3/8 to 5/8 and the
total from 20 to 22/30. Clean numbers: v5 unit C+D 9/16 vs structure-only 10/16 (discordant labels 1:2). With edges 8/16 vs 10/16.
Leave-one-stream-out (results/v5/leave_one_out.txt): unit 13/30, frozen 13/30, **structure-only 17/30**. Even v6 vs structure on all
30 is 8:3 discordant labels (exact McNemar p about 0.23). Most of that gap comes from the tuning streams A+B.
*Fix:* make the frozen or LOSO numbers the headline, report v6 as "post-hoc", and state plainly that "clip length ~35 s + long segments"
matches or beats the text scorer on held-out data.

**H2. Lexical cues were copied from the tuning scripts.** score.py:40-46. INVITE/REACTION contain "we disagree", "you're going to
anyway", "i love this one", "people need to hear", "i can live with", "mug". `grep` on bench_scripts.json shows each one appears in A
(or B), and most of them appear 0 times in C/D. So they memorise A+B rather than generalise. The A+B "tuned" scores (A 6/7, B 5/7) are
inflated by this. tune.py:304's claim that the unit-weight model "cannot memorise 14 labels" ignores that the features were hand-built
from A+B errors. That is where the overfitting happened.
*Fix:* remove the phrase-specific alternations, keep only generic ones (`?$`, `go ahead`, `wow`, `!`), and re-run LOSO.

**H3. AC3 was quietly weakened, and the shipped configuration has never been evaluated.** evaluate.py:126 and test_e2e.py:53 use
sentences, while the revised AC3 says lines (20 line violations above). The CLI default (`__main__.py`: tuned v6 + resegment + noise
auto + edge check) matches no saved result: v6 has no edges run, and the edges run uses v5 weights.
*Fix:* either change the criterion openly to "sentence" or report both. Add an evaluate run of the exact CLI default.

**H4. Baselines are not length-matched, though the plan says they are.** evaluate.py:118-121. Mean clip lengths from the v6 run:
hook_only picks 45-60 s windows (raw hook *count* grows with length, so IoU with ~30 s labels is low), loudness_only picks 15-20 s
windows (mean RMS favours short spans). Meanwhile the factory and structure-only get the `length` prior peaked at 35 s, and the labels
average 29.8 s. Hook-only and loudness-only are handicapped, so "beats both baselines" says little.
*Fix:* normalise hook per word/second, or pick baselines only among windows length-matched to the factory clips, as random does.

## Medium

**M1. edges.py:156-168, `joined_keeps_break` misfires in both directions.** Repros:
`j("it was 3.5 million that year", "it was 3.")` returns True: the decimal point is read as a kept full stop, so a mid-sentence edge is
allowed. `j("we went to the U.S. office and", "...the U.S.")` returns True (abbreviation). When the left tail words repeat later in the
right segment, the *last* match is used: `j("i love the game. and then ... i love the game so much", "i love the game.")` returns False
and vetoes a valid edge. Any re-wording ("$5." vs "five dollars") returns None, which the caller turns into True (edges.py:188), so it
fails open. *Fix:* search only within the first len(left)+slack characters of the joint decode, take the first match after the left
segment's word offset, require `[.!?]` followed by whitespace+capital or end, and treat None as "unknown". At least log it.

**M2. resegment.py:24, the sentence splitter breaks on abbreviations.** `sentences("Dr. Smith ... The U.S. Army came.")` gives
`['Dr.', 'Smith…', …, 'The U.S.', 'Army came.']`, and "5 p.m. Mr. Jones" gives `['5 p.m.', 'Mr.', 'Jones left']`. The quiet-frame check
and min_piece usually save it, but every such split also shifts the char-share time estimate for later cuts. Then `is_boundary_after`
(score.py:101) treats "Mr." as a sentence end. *Fix:* use an abbreviation list (Mr, Mrs, Dr, St, U.S., e.g., i.e., a.m., p.m.).
Decimals ("3.5") are handled correctly.

**M3. resegment.py:47-54, the auto noise switch uses the median of all frames, silence included.** On a clean stream that is two-thirds
silence (a pause-heavy talk, a stream with dead air), noise_ratio is 0.95 (repro: 20 s of speech + 40 s of 0.002 noise), so "auto" turns
noise-aware on (hold=2, floor) for clean audio. *Fix:* use the ratio of noise floor to a speech-level percentile (e.g. p90), or
measure only inside VAD segments.

**M4. The benchmark gaps are digital silence.** gen_stream.py:88-96 inserts `np.zeros` gaps plus 0.002 Gaussian noise, so resegment's
"5% of median" rule (tuned on A) and Silero VAD have perfect pause cues. Real recordings have room tone, breaths and overlap. The
noise experiments partly cover this, but the clean numbers say nothing about real-audio boundary safety. Say so in the "what this proves"
note.

**M5. CIs are too narrow, and baselines get none.** evaluate.py:83-88 bootstraps 30 pooled label flags as if they were i.i.d. They are
not: labels within a stream compete for the same K picks, and there are only 4 streams. Random has no CI, and no paired comparison is
reported. *Fix:* use a stream-cluster or paired bootstrap of factory minus baseline. My cluster bootstrap of v5 unit vs structure: diff CI
[-0.13, 0.29] on all streams and [-0.25, 0.12] on C+D, i.e. no evidence of a difference.

**M6. Inconsistent `weights=None` semantics.** score.rank (score.py:256) maps None to TUNED, but evaluate_stream (evaluate.py:110) passes None to
`S.score`, which maps it to DEFAULT (frozen). `evaluate` without `--weights` therefore reports frozen numbers while the CLI ships tuned.
Also `__main__.page_data` (line 18) always writes TUNED_WEIGHTS as the page's slider state, even with `--weights frozen`, so the page re-ranks to a
different order than clips.json. *Fix:* pass the effective weights through.

**M7. HOOK regex over-fires (score.py:21-24).** It has no word boundaries: "history" matches `story`, "bestseller" matches `best`,
"Nevertheless" matches `never`. NUMBER matches "no one" and "one of". The tuned hook weight is negative, so this mostly adds noise, but the
hook_only baseline inherits it. *Fix:* wrap the alternation in `\b…\b`.

## Low

- tune.py:250: `(best[0], -best[1]) + (1e-9, 0)` concatenates tuples (giving a 4-tuple), so the epsilon does nothing. The logic still works because of
  the lexicographic comparison plus the second clause. tune.py:91 calls `main()` before `auc`/`unit_weights` are defined, and unit_weights has
  no CLI, so TUNED_WEIGHTS cannot be regenerated with a command.
- Random recall is macro-averaged over streams (evaluate.py:176), while method recall is micro over 30 labels. The difference is small (7/7/8/8 labels), but use the same definition for both.
- K = number of labels gives the method oracle knowledge of K. That is fine for recall@K, but the CLI default is k=8 regardless.
- score.py:93-98 `looks_like_fragment` blocks legitimate endings ("And that was the lesson.", "So it worked."), which loses candidate windows.
- resegment.py:69: on an all-zero segment `level = 1e-6` and every frame counts as "quiet", so it splits at every estimate. This is harmless but arbitrary.
- render.py:149: the `subtitles=` path is not escaped (`:`, `,`, `'` in --out break the filter). make_windows can set the last clip's end past the stream duration
  (+0.15 s). ffmpeg truncates it, but clips.json then states a longer clip than the file.
- tools/holdsweep.py:4 hardcodes `/home/user/night` and `/tmp/b8_*`, so it does not run from this tree. tools/place.py is unrelated to the product.
- `__main__.run`: `--transcript` pointing at a missing file silently re-transcribes.

## Tests: weak or missing

- No test checks lines-based boundary safety or any of the 4 benchmark streams (AC3). The e2e test uses sentences, k=2, on a 40 s fixture.
- Page tests are not in pytest and cannot fail (check.js has no assert or exit code).
- test_e2e: `1 <= len(clips) <= 2` and "file size > 0" are weak. Nothing checks that clip audio contains the expected words (e.g. by re-ASR).
- test_tuned_weights_have_provenance only checks two signs. No test covers M1-M3 (decimals/abbreviations/repeats in edges, abbreviations
  in sentences, auto switch on a silence-heavy clean stream). No test covers tune.unit_weights end to end.
- test_saved_v5_tuned_result_reproduces / test_saved_v6_diagnosis_reproduces pin saved outputs. These are good regression guards, but they freeze the
  leaked v6 configuration as "correct".

## Would a demanding expert accept it?

As engineering, the POC is good: it is fast, offline, readable, tested, and honest in places (the D leak is disclosed in comments and on
the page). As evidence that the scorer finds highlights, **no**. The pre-registered weights lose to a length prior, the held-out gain
disappears without the D-informed rule, some lexical features are copied from the tuning scripts, AC3 was measured against a looser truth
than specified, and two of the three baselines are length-handicapped. To be accepted it needs LOSO or frozen numbers as the
headline, length-matched baselines, paired stream-level CIs, generic-only cue lists, a lines-based AC3 (or an openly revised one) on the
exact CLI config, a failing page test and a README.

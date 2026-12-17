# Courtside Voice (night of 2026-12-15)

Written at 1:17, revised at 3:17 and 4:17 after outside review passes (see review.md), finalized at 5:17.

A voice stat keeper for pickup basketball, tested offline. A phone on the bench hears short calls
("Mike three, no good", "board Dev", "scratch that") and keeps a live score and box score. The night measured
where this breaks: the words, the speech model, the roster names, or the voice detector in a loud gym.

The page (`index.html` + `data.json`) lets you play a game, watch calls turn into a box score, switch noise and
speech system, and see where misses come from. Serve this folder (`python -m http.server`) and open it. The game
audio (`audio/*.mp3`, about 27 MB) is not in the repo; `python -m courtside.export_page` rebuilds it from bench runs.

All voices are synthetic (Piper) and the noise is mixed in (MS-SNSD babble and cafe plus ball bounces), so every
number is a best case. The own-voice kit below turns this into a real-voice number.

## Key findings
Two caveats first. Every voice is synthetic. And the page's numbers come from settings tuned while looking at the
same 3 games x 5 noise conditions they are scored on. The held-out check (further down) is the fairer number.
"Calls right" below is call_acc (all text heard on a call, parsed together). live_acc, what the keeper's log
actually shows, is 0 to 6 points lower.
- Typed calls: the parser frozen before the blind set was written (parser_v1) reads 87.7% of the blind text calls
  right, below the plan's 90% bar. v2, written after seeing v1's misses, reads 99.1%. So v2's score is not blind.
- In the page's crowd babble the voice detector fails first. With stock Silero settings the babble keeps it on and
  calls merge: about a third of calls at 10 dB (over half at 5 dB) never reach the speech model as their own piece.
  A gym setting (threshold 0.7, 0.2 s silence, 3 s max piece) fixes most of that in the babble it was picked on, but
  it can do worse elsewhere (snap v1, page's render: other babble 51% vs 56% stock, quiet 65% vs 69%; cafe about even,
  62% vs 61%). So a noise-aware switch picks the setting from how much of the first minute reads as speech. The page's
  switch looks ahead; a causal version (`--vad auto_causal`: stock for the first minute, then switch) scores the same
  or slightly better (results/heldout.txt).
- Push-to-talk is an upper bound, not a measured button. Its pieces are the true call times, so the voice detector
  can't merge, miss or log chatter (the speech model still mishears). In the page's gym babble it beats always-on:
  62% vs 47% at 10 dB (+15). Four other renders in one container gave +12 to +16; the 12:17 render gave +10.
  In quiet, other babble and cafe it comes out even (-1.3 to +2.4 points against the noise-aware detector).
- Boosting roster names in Parakeet is worth +6 to +8 points on the isolated-call tuning set. 1.5 beats 1.0
  slightly, and 2.5 is about 10 points worse (12:17 tuning set). At 1.5 Parakeet sometimes loops on short names
  ("Kai Kai Kai ... Kai assist"). A loop guard that decodes again at 1.0, then with no boost, fixes it.
- Snapping heard text to the nearest valid call, same stock VAD and audio: +19 to +22 points in quiet, other babble
  and cafe, but only +4 to +6 in the gym crowd, where calls never reach the speech model.
- Asking "Mike three?" below 0.9 confidence asks about 48% of logged events and catches 73% of the wrong ones on the
  page (601 events, gym VAD + loop guard). That older count treats a duplicate log as right; held-out, with duplicates
  counted as wrong, it is 51% asked and 76% caught. Missed calls aren't in either count, and snapped events are capped
  at 0.85 confidence, so this rule asks about every snapped event.
- The box score stays rough: even the best quiet setup gets about 30 cells per game wrong, out of about 67 nonzero ones.
- Numbers move between setups. Renders inside one container agree within a few points, but containers differed by 6
  (quiet) to 11 (10 dB crowd) points, and single games moved up to 20. The order of the page's main systems held across
  those renders, but not on held-out noise. The page's numbers all come from one render (2:17 run, requirements.txt).
- Known gap: the page's noise-aware VAD row ran without the loop guard (a flag bug, now fixed in bench.py).
- AC5 in part: the call feed now has Yes / "No, say it again" chips on unsure events (4:17 run); the counter and the final
  score after your answers update (made shots only), the live score and box score don't. Not done: no Nine Cat JSON export (AC4), and zipformer ran on isolated calls only (AC3).
- **Held-out check (3:17 run, results/heldout.txt).** The pipeline was frozen first. Then the same game scripts were
  read by new voices, with two babble recordings never used for tuning and new seeds. Snap2 + Parakeet + boost +
  noise-aware VAD: 74% quiet, 58% at 10 dB babble, 46% at 5 dB, 58% on the second new babble. The quiet number holds up.
  - Snapping still adds +13 to +23 points over plain rules.
  - The VAD story does not hold up. The new babble barely triggers the stock detector: 98-100% of calls get their own
    piece, against about 70% for the page's gym babble. So stock beats the gym setting (46% vs 40% at 5 dB), and
    push-to-talk leads the noise-aware detector by only +2 to +4. On the second new babble the gym setting beats
    push-to-talk (62% vs 60%). The stock detector reads the page's gym babble alone as speech 88% of the time and the
    new babble 3% (results/noise_share.txt): what matters is whether the crowd sounds like nearby talkers, not how loud
    it is. Whether a real gym looks like the page's recording needs a real recording.
  - On the second new babble the stock detector misses 12% of calls, the gym setting wins (62% vs 50%), and the auto
    switch picked it on 2 of 3 games. Over all 12 held-out streams it picked the better or an equal setting on 8
    (checked per game on a second render in the 4:17 run: results/heldout_auto_check.txt, also 8 of 12).
  - A real thumb isn't exact. If the press lands up to 0.4 s late, it clips the player's name, and push-to-talk falls
    from 79% to 48% in quiet and from 62% to 39% in babble. A rolling 0.5 s buffer before the press brings it back to
    76% and 61% (`--vad ptt_human_buf`). Buffers of 0.3 to 0.8 s land within 1 to 7 points of each other, with no clear
    best length. This still assumes exactly one press per call, so it stays optimistic.
  - The final score is never exactly right. Built from the live log, the best quiet setup is off by about 7 of 42
    points per game, and the 10 dB babbles by 13 to 20. No game in any setup ended on the true score.
- **Does asking fix the score? (4:17 run, results/confirm_sim.txt, courtside/confirm_sim.py.)** Replaying the held-out
  logs with a keeper who always answers right and a repeat that is always heard right, so "say it again" is an upper
  bound (a second render of the held-out set, noise-aware causal VAD):
  - On "no", deleting the event makes the score worse (quiet: 8 -> 19 points off), because the log already runs short of points
    (missed calls) and about 3 in 10 of the wrong events asked about still carry the right team's points with a wrong
    detail (25 of 86 on held-out). The phone has to ask the keeper to say the call again instead.
  - With "say it again", asking below 0.9 cuts quiet box-score errors from 40 to 19 cells and the score error from 8 to
    6 of 42 points, at about 3 prompts a minute. Asking about every event (about 7 a minute) only gets to 17 cells and
    5 points.
  - No game ends exact even then, because calls that never became an event can't be asked about. In 10 dB babble the
    score error stays about the same (16 points). So the product also needs a way to notice a missed call: a short
    tone per logged event (silence = missed) or an end-of-game check against the players' own count.
- **Where the live log loses calls (4:17 run, results/miss_kinds.txt).** On the same held-out render, in babble the biggest
  loss is not mishearing but pieces that log nothing (in quiet the two tie): the detector cut a piece for the call, but the parser found no call in
  the text (15% of calls in quiet, 23-40% in babble; wrong events are 15-18%, no piece at all 0-5%). A phone that says
  "didn't catch that, say again?" for such pieces would reach those calls. With the ideal button every such piece is a call (by
  construction: the presses follow the true call times), so that costs 1 to 3 prompts a minute. Always-on, 56% of those
  prompts would land on chatter or noise (39-67% by condition; 3.6 to 5.5 prompts a minute). That is a second, separate argument for a button.
- **Is the repeat heard right? (4:17 run, results/say_again.txt, courtside/say_again.py.)** The same keeper voice says each
  re-asked call again (same words, fresh noise) and it goes alone through the frozen recognizer and snap2: logged right
  only 37% of the time (40% when spoken slower; 54% in quiet, 17-45% in babble). Calls that fail once tend to fail again,
  so the "say it again" rows above are an upper bound for voice alone. Read them as "say it again, then tap if it is
  misheard again": about 6 in 10 of those fixes would end in a tap (player and stat on screen). A real keeper might rephrase, so this is a rough guide.
- **Speed (second held-out render, results/heldout_render2_summary.txt; 3 jobs in parallel on 4 CPUs, so decode times run
  high).** Median time from the end of a call to the logged event: 0.47 to 0.52 s with the human button (release ends the
  piece) against 0.63 to 0.93 s always-on (the detector waits for silence; the gym setting's shorter silence is fastest).
  A third, smaller point for the button.

## Run it
Models go in `/tmp/models`, all from GitHub release assets (`https://github.com/k2-fsa/sherpa-onnx/releases/download/`):
- `asr-models/`: `sherpa-onnx-whisper-base.en`, `sherpa-onnx-zipformer-small-en-2023-06-26` and
  `sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8` (`.tar.bz2`, extract each), plus `silero_vad.onnx`.
  In each transducer folder build the hotword vocab: `awk '{print $1"\t-1"}' tokens.txt > bpe.vocab`.
- `tts-models/vits-piper-en_US-libritts_r-medium.tar.bz2` (Piper voice).
- Noise in `/tmp/models/noise/`, from `raw.githubusercontent.com/microsoft/MS-SNSD/master/`: `noise_train/Babble_1.wav`
  saved as `noise_train_Babble_1.wav`, `noise_test/Babble_1.wav` as `noise_test_Babble_1.wav`, `noise_train/Cafe_1.wav`
  as `noise_train_Cafe_1.wav` (and Babble_2 the same way for the held-out render).

Then:

    pip install -r requirements.txt
    python -m courtside.render_all          # synthetic game streams, 5 noise conditions
    python -m pytest -q tests               # 49 tests (one needs the models)
    python -m courtside.bench --systems parakeet_hw --parser courtside.snap2 --hw-score 1.5 --conds clean,gym10 --vad auto_causal --guard
    python -m courtside.render_heldout       # held-out voices and noise (needs MS-SNSD Babble_2 train + test files)
    CV_AUDIO=/tmp/cv_heldout CV_STREAMS=streams_heldout python -m courtside.bench ... --conds hclean,hbabble10,hbabble5,htest10

## Own-voice kit

    python -m courtside.own_voice card              # 30 numbered calls to read aloud
    python -m courtside.own_voice score my_calls/   # scores my_calls/01.wav, 02.wav ...

## Files (courtside/)
- game.py: game state (events with undo and fixes) and the box score; names.py: roster name matching (exact, then
  phonetic + edit distance).
- score_text.py: parsers on the blind typed calls; score_game.py: one game's accuracy, event log and box-score cells
  wrong; score_calls_asr.py: parsers on the isolated-call tuning set.
- parser.py / parser_v1.py: rule parser (v1 frozen before the blind set was written); snap.py / snap2.py: snap heard text to the nearest valid call.
- asr.py: Silero VAD + Whisper / zipformer / Parakeet recognizers (with hotwords); loop_guard.py: re-decode on name loops.
- audio.py, render_all.py: Piper rendering and noise mixing; bench.py: stream to VAD to ASR to parser to box score, scored.
- errsplit.py, calib.py, vad_sweep.py, auto_vad.py, render_var.py, summary.py: analyses behind results/*.txt.
  errsplit.txt and auto_vad_snap_parakeet_hw.txt come from the 12:17 render, not the page's, so don't compare them
  with summary_streams.txt.
- confirm_sim.py: replays a stream's live log with a confirm step (keep / drop / say it again) and scores the final
  score and box score (results/confirm_sim.txt).
- results/heldout_render2_summary.txt: the five frozen snap2 systems rerun in the 4:17 run on a second held-out render
  (feeds confirm_sim, miss_kinds, heldout_auto_check).
- say_again.py: re-renders each re-asked call in the keeper's voice and checks whether the repeat is heard right
  (results/say_again.txt).
- miss_kinds.py: sorts each call in the live log into right / no piece / heard as nothing / wrong / duplicate, and
  counts the "say again?" prompts a phone would need (results/miss_kinds.txt).
- noise_share.py: how much of each noise file alone the stock VAD reads as speech.
- run_all.py: one command for every compared system (`python -m courtside.run_all page` or `heldout`).
- render_heldout.py: the held-out render (new voices and noise). Run bench with CV_AUDIO=/tmp/cv_heldout
  CV_STREAMS=streams_heldout. bench now also reports live_acc: right only if exactly one event was logged for the
  call and it is the right one.
- calls_asr.py, score_hw.py: the isolated-call tuning set and hotword sweeps; own_voice.py: the kit; export_page.py: the page data.

## Other files
- tests/: 49 pytest tests (parser, snapping, tools, own-voice kit; one end-to-end test runs only when the models are
  downloaded).
- data/: the roster and the blind sets (calls.jsonl, games.jsonl) written from CALLSPEC.md before parser v2.
- results/: every number quoted here and on the page, one text file per analysis.
- index.html + data.json: the page (audio left out, see above). plan.md, review.md: the night's plan and the three
  review passes. The night's run log stayed out of the repo.
- results/calls_asr/*.jsonl: raw recognizer output on the isolated-call tuning set (behind tuning_*.txt and summary_calls_asr.txt).

# Beep Lab (overnight build, Dec 17-18, 2026)

75 tests; reviewed twice: review.md, review2.md.

Can a voice agent hear the voicemail beep, and does it matter when it starts talking? An offline lab on synthetic
phone calls (Piper voices through a simulated phone line) that measures:

- a streaming beep / carrier-tone (SIT) detector with a 20 ms frame API,
- person / voicemail / unreachable classifiers (Asterisk app_amd port, transcript rules as an LLM stand-in, fused),
- when to start the voicemail message: a LiveKit-like "1.5 s of silence" rule vs fixed waits vs waiting for the beep
  vs listen-and-restart, as curves over the unknown greeting-to-beep gap,
- whether listen-and-restart survives the agent's own echo, and a reference-aware echo suppression front end.

Results page: `index.html` (holds a copy of results/results.json).

## Run it

```
pip install -r requirements.txt     # sherpa-onnx pinned to 1.13.8: 2.0.4 drops the espeak frontend Piper needs
mkdir -p models && cd models
curl -LO https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/vits-piper-en_US-libritts_r-medium.tar.bz2
tar xjf vits-piper-en_US-libritts_r-medium.tar.bz2
curl -L -o vad.onnx https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx
for v in en_GB-alan-medium en_US-amy-medium; do   # held-out 3 voices (other Piper models)
  curl -LO https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/vits-piper-$v.tar.bz2 && tar xjf vits-piper-$v.tar.bz2; done
cd ..
python3 -m beeplab.corpus dev 240 101; python3 -m beeplab.corpus heldout 80 202; python3 -m beeplab.corpus heldout2 80 404
python3 -m beeplab.corpus heldoutB 160 909; python3 -m beeplab.corpus heldout2B 160 808
python3 -m beeplab.corpus heldout3 240 1313   # the test set: score it, never tune on it
python3 -m pytest -q tests          # 75 tests
bash run_all.sh                     # results for the dev and validation splits + results/results.json (~15-30 min on 4 cores); held-out 3 was scored once by hand (eval_beep/eval_classify/eval_stt_noise heldout3)
```

## Files

| File | What it does |
| --- | --- |
| beeplab/detect.py | Streaming tone detector v3.4 (= v3.3 + it ignores a tone too long for a beep, such as a 2100 Hz fax tone, until it stops; v3.3 could fire at its tail; identical output on every corpus call, none of which holds such a tone): beeps, SIT; ~80 us per 20 ms frame; `detect(raw=True)` gives the live event stream |
| beeplab/detect_v1.py, detect_v2.py | Earlier detectors, kept for the comparison table |
| beeplab/refsub.py | Reference-aware echo suppression in front of the detector (delay by cross-correlation, spectral subtraction) |
| beeplab/corpus.py, phone.py, tts.py, scripts.py | Call generator: scripts, Piper speech, beeps, phone line (band-pass, mu-law, loss, AGC, noise), exact truth |
| beeplab/tones.py, tones_heldout.py, tones_heldout2.py, tones_heldout3.py, negatives.py | Dev beep shapes; two validation beep synths (frozen, but their scores informed tuning); the held-out 3 test synth (written after the review, scored once); 10.4 min of beep-free negatives |
| review.md, review2.md | The two outside reviews (Dec 18, 3:17 and 4:17 runs) and what they found |
| beeplab/classify.py | Asterisk app_amd port (default and adaptive), transcript rules, tones only, fused |
| beeplab/policies.py, stages.py | Start-of-message policies; stage machine inferred from LiveKit's docs |
| eval_*.py, make_results.py, run_all.sh | Each eval writes results/*.json; make_results.py collects results.json |

`classify.asterisk()` follows the logic and defaults of Asterisk's `app_amd.c`, which is GPLv2. Check what that means before reusing it.
plan.md and progress.md, which the reviews and some comments mention, were working notes and are not in the repo.

## Key findings (synthetic audio; see the page for every number)

Read first: an outside review (review.md) found that the first two held-out sets informed detector tuning and that
the transcript rules held four held-out phrases. Both are fixed; the numbers to quote come from held-out 3 (new beep
shapes, new scripts, two voices from other Piper models), scored once.

- Test set (held-out 3): the frozen detector finds 55 of 60 beeps (92%, 95% interval 82-96%); misses are two double
  pips, two tones below its 350 Hz floor and one three-note melody. Speech false triggers 0.25 per 10 min, but phone
  notification chimes also trigger it (6.5 per 10 min from non-SIT sources on the test calls, 19.2 on the 10.4 min of beep-free negatives), so the plan's detector line (>= 95% recall,
  <= 1 false trigger per 10 min) is not met. The decision step (fused, which also uses greeting length from speech timing)
  is what keeps those person-side chimes from turning a person into a machine.
- The 350 Hz floor is a trade-off, not an oversight (dev-only probe_fmin.py): lowering it to 300 Hz finds all 40 synthetic
  300-345 Hz beeps but raises speech false triggers from 0.75 (this render; results.json reads 0.50 from another) to 6 per 10 min (320 Hz: 24 of 40, 2 per 10 min).
- Close two-tone beeps are a blind spot (dev-only probe_lowdual.py): pairs 40-50 Hz apart (400+450, 440+480 Hz) are missed 4 of 4;
  pairs 90 Hz or more apart are found; a 3-8 s US dial tone never triggers.
- Test set classifiers: keyword transcript rules written from dev scripts fall to 52% on new phrasings (an LLM might not; none was run); fused (tones + rules + timing) reaches 78% with 0 person/machine mix-ups, 98% on voicemail with a beep;
  Asterisk's defaults 50% (every person called a machine on this line, a fixed silence level near the noise floor
  after gain control).
- A "speak after 1.5 s of silence" rule talks over the beep on 55% of held-out voicemail calls when the gap is drawn
  evenly from 0-3 s (an assumption; the curve: 0% up to a 0.75 s gap, 100% from 1.75 s). It also has no VAD or
  STT delay here, so it leans early.
- Listen-and-restart (start after 1.5 s, restart if a beep comes) keeps the same 1.8 s wait on no-beep greetings and
  talks over the beep on 0% of the 12 held-out and 16 dev paired calls at gaps 0-3 s (0% dev, 1% held-out in the 0-6 s sweep,
  from missed beeps), at the cost of restarting on 52-54% of beep calls at gaps 0-3 s (median 1.4 s of speech unheard; 76% and 2.9 s at 0-6 s).
- Hang-up cutoff (voicemail that stops recording after a silence, gaps 0-6 s, eval_cutoff.py): waiting rules keep dead air under
  their own wait (1.5 s silence rule: median 0.8 s, 90th percentile 1.4-1.6 s; 3 s wait: 1.6 s / 2.7-2.9 s), so only a cutoff
  of 3 s or less loses messages (a 3 s wait loses 17% at a 2 s cutoff, 1-4% at 3 s, none at 4 s or more). Beep rules sit at
  ~0.55 s dead air. On 8 dev / 6 validation distinct calls reused at every gap, with no echo and no endpointing delay, talking over the beep cost far more than dead air.
- Under the agent's own echo, beeps within ~10 dB of the echo are mostly missed; subtracting the agent's known audio
  brings them back on a simple echo path and lifts detection on a harder codec + room path from 54% to 80% (offline;
  78-79% streaming) in this build. An earlier build read 34% -> 68% on the same path (33% -> 66-67% at a second seed): absolute echo numbers move with
  which Piper render of the agent message got cached, the gain holds.

## Limits

Synthetic audio only; transcript rules stand in for an LLM; the real gap distribution and beep loudness are unknown;
the echo paths are simulated. A real carrier recording set is the next honest test.

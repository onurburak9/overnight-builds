# Clip Factory (Dec 14 night)

A long talk, stream or podcast goes in; the best 15–60 s stretches come out as clips (wav, mp3, captions,
optional vertical 9:16 video), with an interactive page that shows why each one was picked and lets you
re-rank with sliders. Fully offline: Silero VAD + Whisper base.en through sherpa-onnx, ffmpeg.

Interactive page: open `index.html` from this folder through a local web server (for example
`python -m http.server`), since it loads `data/` and `audio/`.

## Key findings (details and every number below)
- On 4 blind synthetic 12-minute streams (30 highlights, 14 decoys), the exact CLI command finds 20/30 on fresh
  renders with 0 clip edges inside a sentence; the A+B-only weights (`--weights ab`, no look at held-out data) 19/30.
- A no-words baseline, "a ~35 s stretch of steady speech", finds 16-17/30. The word cues' lead over it has a 95% range
  that includes zero: this benchmark can't show that word cues find more highlights. They do give tighter clips,
  no more decoys (A+B-only 4 vs structure 4 on v5, 5 vs 7 on v10) and picks that stay the same when the audio is re-rendered (18-19 stable vs 12 for structure).
- Blind spot: fast back-and-forth exchanges (3 highlights no method finds); fixing it needs speaker turns.
- Background noise mostly breaks pause detection, not transcription; the automatic noise-aware mode
  (`--noise auto`) brings babble at 10 dB from 8 to 17-18 of 30.
- Same scripts, re-rendered TTS audio: about +-4 hits of 30, bigger than most method differences.

## Setup
Models (sherpa-onnx GitHub release assets) in `/tmp/models`: `asr-models/silero_vad.onnx`,
`asr-models/sherpa-onnx-whisper-base.en.tar.bz2`, `tts-models/vits-piper-en_US-libritts_r-medium.tar.bz2` (untar both).
`python3 -m venv .venv && .venv/bin/pip install -r requirements.lock` (sherpa-onnx 1.13.8; 2.0.4 breaks Piper), ffmpeg on PATH.
Tests: `python -m pytest -q tests` (79 pass, Dec 15 5:30 AM, models present; the 4 end-to-end/video tests skip without them).

## Try it
```
python -m clipfactory run talk.mp3 --out out/ -k 8 [--video] [--weights tuned|ab|structure|frozen] [--noise auto|on|off] [--judge]
python -m clipfactory.label out/ my-labels.txt     # score it against moments you would have clipped
```
`--weights`: `tuned` (default, v6) = signs learned on A+B plus a hand-set -0.1 on the housekeeping phrase list (screen
share, "in the chat", subscribe, ad reads; the ad-read phrases were added after a run on held-out D); `ab` = the same
signs with housekeeping at 0 (learned on A+B only); `structure` = length + long unbroken speech, no words; `frozen` =
the weights set before any benchmark run. The default stays `tuned` until it's decided.

A 12-minute stream runs end to end in about 2 minutes on 4 CPUs (ASR 90–155 s, scoring + edge check 10–16 s,
render ~1 s, or ~32 s with --video).

## How it works
1. **Ingest**: Silero VAD speech regions, each transcribed by Whisper.
2. **Resegment** (`resegment.py`): VAD often keeps a whole exchange in one 10–20 s segment, so long segments
   are split at sentence ends; each cut is snapped to the quietest 50 ms frame nearby and kept only if it is
   really quiet. 74–145 segments become 217–285; 4 of ~560 cuts land inside a true sentence.
3. **Score** (`score.py`): every 15–60 s run of whole sentences gets transparent features: distinct words, low
   filler, length near 35 s, share of long unbroken speech, a host inviting the story just before, a reaction
   just after, vague references, housekeeping and ad reads, hook words. Weights: one plus/minus sign per
   feature, learned on streams A and B only (`tune.py`, an "improper linear model").
4. **Pick**: greedy non-overlapping top K. **Edge check** (`edges.py`): an edge between two VAD segments is
   re-decoded with both segments together; if Whisper's full stop disappears, the edge is inside a sentence and
   the clip is skipped. With it, 0 clip edges cut a sentence on the benchmark.
5. **Optional LLM re-rank** (`judge.py`, `--judge`): the top 30 go to a model in one prompt with the line
   before and after; its 1–10 rating is blended in. Not run (no API key was available).

## Benchmark (synthetic, blind)
Two sub-agents that never saw the scorer wrote four 12-minute scripts (a voice-agent podcast, a pickup
basketball + hot sauce hangout, a Postgres job-queue talk, a football watch-along) with 30 highlights and 14
decoys; Piper TTS read them with random speed and loudness. Hit = IoU ≥ 0.3 with a highlight (strict: 0.5).

| method (resegmented transcripts) | recall | strict | precision | decoys | held out C+D |
|---|---|---|---|---|---|
| tuned (signs from A+B) | 67% | 63% | 0.59 | 4 | 9/16 |
| tuned + clip-edge check | 63% | 60% | 0.56 | 5 | 8/16 |
| v6: tuned + ad-read veto (found on D, not blind) | 73% | 70% | 0.64 | 3 | 11/16 |
| frozen (set before any run) | 43% | 30% | 0.37 | 9 | 7/16 |
| length + long speech only, no words | 57% | 40% | 0.41 | 4 | 10/16 |
| random, length-matched | 34% | | 0.31 | 1.0 | |

**Leave one stream out** (learn on 3, score the 4th): tuned 13/30, frozen 13/30, length + long speech 17/30.
What this proves: on these scripts, *how long and how steadily someone talks* is the most reliable
highlight signal; word-level cues make clips tighter and avoid decoys, but don't reliably find more
highlights across authors. Caveat: synthetic speech, and blind authors wrote highlights as ~30 s near-monologues.

**After the outside review (v9, Dec 15 3 AM; `review.md`, `results/v9/`).** A fresh reviewer found six invite/reaction
phrases copied word for word from the A/B scripts, hook words matching inside other words ("history" -> "story"),
baselines that weren't length-matched, and confidence intervals that treated 30 labels from 4 streams as independent.
All fixed; same v5 transcripts:

| v9 | all 30 | held out C+D | decoys | v6 minus structure-only, 95% CI (streams resampled) |
|---|---|---|---|---|
| frozen (set before any run) | 14 | 7/16 | 9 | |
| signs relearned on A+B only (no look at C/D) | 20 | 9/16 | 4 | [-0.19, +0.38] |
| v6 (slider/CLI default; ad-read rule seen on D) | 22 | 11/16 | 3 | [-0.03, +0.40] |
| length + long speech only, no words | 17 | 10/16 | 4 | |
| hook words only, 25-45 s windows | 7 | 6/16 | 7 | |
| loudness only, 25-45 s windows | 14 | 7/16 | 1 | |
| leave one stream out | 15 | 9/16 | 6 | [-0.24, +0.10] |

Honest headline: on held-out data, word cues do not beat "a ~35 s stretch of steady speech" with any confidence.
With signs learned on A+B they give tighter clips (strict IoU 0.5: 63% vs 40%; 70% with the v6 ad-read rule) and
planted decoys don't rise (A+B-only signs 4, v6 3, structure 4), but
learned leave-one-stream-out they add decoys (6 vs 4), and adding them to the structure score as a tie-breaker never
helps (`tools/hybrid.py`: weight 0 / 0.1 / 0.25 / 0.5 / 1 gives 17 / 17 / 15 / 15 / 15 of 30; on the v10 renders
16 / 16 / 15 / 13 / 12).
**Clip edges:** 0-3 cut inside a *sentence* (0 with the edge check), but every method starts or ends 20-35 clips
between two sentences of one speaker's turn. The plan's criterion said "inside a spoken line", so that criterion is
not met as written; clips are allowed to start at a sentence start mid-turn. The exact CLI default (v6 + edge check)
needs the v5 stream audio, which isn't saved, so it was checked separately: **v10**, the exact CLI command
(`python -m clipfactory run <wav> -k <labels>`: resegment, `--noise auto`, v6 weights, edge check) on four fresh renders
(new audio and a fresh Whisper pass; `tools/cli_bench.sh`, `tools/cli_score.py`, `results/v10/`): 20/30 hits
(A 4/7, B 5/7, C 7/8, D 4/8; held out C+D 11/16), 18/30 at strict IoU 0.5, 0 sentence cuts, 17 mid-turn edges,
4 decoys. Auto noise mode stayed off on all four (noise ratio 0.010-0.013).
On the same v10 transcripts (v6 weights, no edge check: also 20/30, strict 60%), length + long speech alone finds 16/30
(strict 47%, 7 decoys); the shipped weights' lead over it has a
95% range of -13 to +39 points (streams resampled). Same story as v9: tighter clips and fewer decoys, no proven gain in hits.
**v11 (Dec 15, 4:20 AM): the review re-run on the fresh v10 renders** (`tools/v9eval.py` on `results/v10/`,
`results/v11/v9eval_on_v10.json`). Signs relearned on A+B come out identical to the v9 ones, and each named weight set
scores (A/B/C/D, held out C+D): tuned 20/30 (4/5/7/4, 11/16), ab 19/30 (4/5/7/3, 10/16), structure 16/30 (2/4/5/5,
10/16; 7 decoys vs 5 for ab), frozen 10/30, leave one stream out 12/30 (15 on the v5 render). So the A+B-only signs are
stable across renders (20 -> 19) and the housekeeping penalty is worth hits on D only (two on the v5 render, one on v10); word cues learned on three
streams are not (15 -> 12, below structure). ab minus structure, 95% range -22 to +38 points.
**Stability across renders** (`tools/stability.py`, `results/v11/stability.json`): of the 30 highlights, tuned finds 19 on
both renders and 4 on only one; ab 18 and 3; structure only 12 and 9. So word cues don't add many hits, but they make
the picks repeatable when the audio changes slightly; structure alone flips on almost a third. Three highlights are
missed by every set on both renders (A4, C8, D8), and all three are fast back-and-forth exchanges of 4-5 short lines
(a two-person argument, a Q&A punchline, a live goal reaction) rather than one person talking: the scorer's clearest
blind spot. A real fix needs speaker turns (diarization) and a turn-rate feature. A text-only stand-in, tried post hoc (found from
those misses, `tools/exchange.py`: share of short segments ending in ! or ?), makes things worse: at weight 0.05-0.2 hits
fall (tuned 22 -> 20-16 on v5, 20 -> 19-18 on v10), decoys rise on v5 (3 -> 5-8; flat on v10), and only C8 comes
back, at weight 0.1-0.2. Not adopted.

If speaker turns were known exactly (truth used as an oracle; the pipeline has no diarization), allowing edges only at
turns would cost 4 hits (22 -> 18 of 30) and remove all mid-turn edges (`tools/turn_edges.py`).

## Background noise (v7)
The same four scripts with steady pink noise or background talk ("babble", the stream itself shifted and
resampled six times) mixed in at 10 dB SNR, tuned v6 weights, all on one regenerated base audio:

| condition | Whisper WER | VAD segments A/B/C/D | plain resegment: hits / sentence cuts | noise-aware: hits / cuts | held out C+D, plain -> noise-aware |
|---|---|---|---|---|---|
| clean | 6-8% | 89/135/112/71 | 18/30 / 1 | 20/30 / 4 | 7/16 -> 8/16 |
| pink 10 dB | 11-16% | 41/57/32/34 | 11/30 / 7 | 16/30 / 13 | 3/16 -> 8/16 |
| babble 10 dB | 21-50% | 24/30/16/24 | 8/30 / 8 | 18/30 / 17 | 3/16 -> 7/16 |

In noise, VAD finds few pauses, segments run to the 20 s cap, and the plain "quiet frame" rule can't split
them: that, more than the word errors, is what breaks clip picking. `--noise` (default `auto`) measures the
dip above the stream's noise floor instead; auto switches it on when the 5th-percentile frame level is at least
3% of the speech level (90th percentile of frames at least 4x that floor). Stream A: clean 1.1%, 20 dB noise 4.1-4.3%,
10 dB 10.4-10.6%; a mostly silent clean stream (6 s of speech in a minute) 2.7%. So the switch sits between roughly
30 dB and 20 dB SNR: a thin margin, and untested on real recordings. Before the review it divided by the median, which made a clean stream with long pauses look noisy;
the v7/v8 numbers below were run with that older rule, which sorted all 12 of those streams correctly. Clean audio keeps the plain rule,
because noise-aware splits there add sentence cuts for little gain. Noise-aware cuts were tuned on A and B only.
**v8 replication** (all four streams re-rendered again, so new base audio; `results/v8_noise/`): babble 10 dB
plain 8/30, noise-aware 18/30 (19 mid-sentence edges), noise-aware with `hold=2` (a pause must stay quiet for
100 ms, so breaths and consonant gaps don't count) 17/30 with 9 edges; pink 10 dB 14/30, 17/30 (11), 16/30 (5);
held out C+D babble 5 -> 8 -> 9 of 16, pink 5 -> 7 -> 7. Clean, plain vs noise-aware with hold=2: 21/30 vs 19/30 (C+D 10/16 vs 8/16), which is why
`auto` leaves clean audio on the plain rule; the noise ratio separates all 12 v8 streams (clean 0.032-0.037,
noisy 0.31-0.35). So `hold=2` is now the noise-aware default; it was
chosen after seeing C+D, so treat that part as tuned. About half the extra "cuts" in noise are clip edges
within 0.25 s of a sentence end (timing slop); the rest come from sentence times estimated by character share
when Whisper's text is garbled. The clip-edge check doesn't help here: these cuts sit inside VAD segments,
not at the VAD junctions it re-decodes (babble A, pink A+B: no change).
Words still beat the no-words structure baseline in noise (babble: 60% vs 33%). Run-to-run TTS/ASR variance on
the same scripts is about +-4 hits of 30, larger than most method differences here.

## Files
`clipfactory/`: ingest, resegment, score, edges, judge, render, evaluate, tune, pagebuild, label, gen_stream,
`__main__` (CLI), diagnose (why each miss was missed), noise (pink/babble mixing). `tools/`: one-off experiment
scripts behind the v9-v11 and noise results (each named in the text above). `bench_scripts*.json`: the four blind scripts. `tests/` (79 pytest + a puppeteer page check that exits 1 on failure: `node tests/page/check.js <url> <shot dir>`). `results/v5/`: transcripts, truth and every
results file behind the first table; `results/v9/` + `tools/v9eval.py`: the review re-run. `index.html` + `data/` + `audio/`: the interactive page.
Note: results/A–D and results_v1–v4 are from an earlier audio render; TTS output is not bit-identical across
machines, so v5 was re-rendered and re-transcribed and is the one to cite.

## Known limits (left on purpose, after two reviews)
- Synthetic speech only: pauses between lines are near-digital silence, so boundary safety on real recordings is untested.
  The noise switch (`--noise auto`, threshold 0.03) is calibrated on these synthetic streams only.
- Clips may start or end between two sentences of one speaker's turn; edges only at speaker turns would need diarization.
- A short last sentence that opens with "so", "and", "because" ("So it worked.") is treated as a cut-off clause and not
  used as a clip end; "one" counts as a number in the specifics feature (weight 0 in the shipped weights).
- Regenerating the same scripts gives slightly different audio and transcripts (about +-4 hits of 30).
- The housekeeping penalty (on in `tuned`, off in `ab`) is a blunt phrase list. On stream D, without it (`ab`) the v5
  render picks the ad-read decoy and a non-highlight "Gary in the chat" stretch, pushing out two highlights; on v10 it
  picks a different decoy. It also fires on "in the chat" inside some real highlights (D is a watch-along with a running
  chat joke). Net, `tuned` wins by one or two hits, on D only (`tools/ab_vs_tuned.py`, `results/v11/ab_vs_tuned.txt`).

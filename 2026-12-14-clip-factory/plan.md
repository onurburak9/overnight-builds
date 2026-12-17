# Overnight 2026-12-14: Clip Factory

The plan written at the start of the night, kept as it was apart from personal notes. The run log is
not in this repo.

## Candidates (scored 1-5: value, fit with feedback, ambition, checkable)

| # | Candidate | Source / evidence | Value | Fit | Ambition | Checkable | Total |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | **Clip Factory**: long stream/podcast audio -> ranked short clips with captions, fully offline (VAD + Whisper + scoring + ffmpeg), interactive timeline page | "Overnight project ideas" Doc: "A clip factory that turns a long stream into short clips (from a conversation Dec 10)"; Dec 11 feedback asks for new product surfaces and greenfield POCs; Walzr inspiration (interactive data) | 4 | 5 | 5 | 4 | **18** |
| 2 | AI "software factory": planner/builder/tester/reviewer agents that build a small app | Ideas Doc + Dec 11 feedback ("a new software factory for AIs") | 4 | 5 | 5 | 2 (no API key in scheduled runs; agents only as in-session sub-agents, hard to show as a reusable thing) | 16 |
| 3 | New basketball product surface on nine-cat-shots-poc | Repo list, Dec 10 night, feedback likes basketball | 3 | 4 | 3 | 4 | 14 |
| 4 | Walzr-style data piece on a new dataset (e.g. Spotify listening or a public dataset) | Inspirations in brief.md | 3 | 4 | 3 | 3 (most data hosts are blocked from this container) | 13 |
| 5-6 | Two follow-ups on earlier nights | earlier nights | | | | | 10 |

Area rotation: last night (Dec 13) was voice agents (SDK bake-off). Tonight is media / a new product
surface. It reuses a familiar voice stack (VAD, STT, TTS) but the product is not a voice agent.

Already built? Checked earlier nights' pages, the ideas list and the repo folders (latency-lab, hot-sauce-tracker, turn-budget-lab,
voice-sdk-bakeoff, heat-atlas branch). Nothing clip- or highlight-related exists.

Network check done before picking: Hugging Face, archive.org, YouTube and Wikimedia are blocked here,
but GitHub release assets and PyPI work, so sherpa-onnx (Whisper base.en, Silero VAD, Piper TTS) runs
fully offline. Downloads verified at 11:24 PM.

## Pick: Clip Factory

### Problem
Long recordings (a stream, a podcast, a meetup talk, a long call) hold a few moments worth sharing,
but finding them means listening to the whole thing. Clipping tools exist (Opus Clip and friends) but
they are cloud black boxes. A transparent, offline
pipeline with a score you can see and tune is both a product POC and a way to learn how these tools
work.

### Who uses it
The owner first: as a POC of a product surface, and as something to point at their own recordings
(basketball streams, talks, voice-agent call recordings later). The interactive page is for judging
whether the ranking is any good.

### What it does
1. Audio in (wav/mp3/mp4 via ffmpeg) -> 16 kHz mono.
2. Silero VAD -> speech segments. Whisper base.en (sherpa-onnx, int8) -> text per segment.
3. Candidate windows of 15-60 s that start and end at speech gaps (never mid-word).
4. Score each window with transparent features: hook phrases and questions, a complete thought
   (does not start with "and/so/but", ends a sentence), keyword density vs the whole stream (TF-IDF
   novelty), loudness and pitch movement (excitement), speaking rate, speaker turns, numbers and named
   things. Weighted sum, weights editable.
5. Non-overlapping top-K (NMS), with a minimum gap between clips.
6. Render: each clip as wav + mp4 (vertical 9:16 with burned captions) + .srt, plus clips.json.
7. Interactive page: whole-stream timeline with the score curve, clip bars, transcript, a "why this
   clip" feature breakdown, weight sliders that re-rank in the browser, and audio playback.

### Done means (acceptance criteria)
1. One command (`python -m clipfactory run <audio> --out <dir>`) writes clips.json, per-clip
   wav/mp4/srt and the page data, for a 15-minute file in under 7.5 minutes on this 4-CPU box.
2. Blind benchmark: at least 2 synthetic streams (multi-voice Piper TTS) with at least 12 labeled
   highlights in total, whose scripts and labels are written by a sub-agent that never sees the
   scorer. Report recall@K (K = number of labels; a hit = clip overlaps a label by at least 50% of
   the label) for the factory and for two baselines (random windows, loudness-only). Target: factory
   recall at least 60% and above both baselines. Report the true number whatever it is.
3. Every clip boundary falls inside a VAD gap (no mid-word cuts): checked by a test, 100%.
4. The page loads offline, re-ranks live when a slider moves, plays clip audio, and works at desktop
   and phone width (headless screenshots, a jsdom or Chrome test).
5. At least 25 pytest tests pass, including an end-to-end run on a short fixture.
6. README with how to run, what each file does and the benchmark numbers.

### Demo to try in the morning
Open the page: the timeline of a 15-minute synthetic "stream" with the score curve, the top clips
marked, play one, drag the "hooks" slider to zero and watch the ranking change, read why a clip was
picked. Then the one-command run on any audio file of theirs.

### Out of scope
Video understanding (faces, scene cuts), speaker diarization models, cloud APIs, uploading or
posting clips anywhere, an LLM judge (only an interface and a prompt, since no API key runs here).

### Milestones (one run each)
- M1 (11:23 PM, 12:17): ingest + VAD + ASR -> transcript.json; blind benchmark scripts from a
  sub-agent; TTS stream generator with ground-truth timings.
- M2 (1:17): candidate windows, features, scorer, NMS, baselines, eval script with recall@K.
- M3 (2:17): render: ffmpeg cuts, fades, srt, vertical mp4 with burned captions; timing.
- M4 (3:17): interactive page + page data; headless check.
- M5 (4:17): review by a fresh sub-agent, fixes, second benchmark pass, weight tuning on stream A
  only and report on stream B (held out).
- FINISH (5:17): README, summary-draft, publish.

### Test plan
Unit: window generation respects gaps and lengths, NMS non-overlap, each feature on hand-made text,
scorer weights, srt formatting, recall@K math, ffmpeg command building. Integration: end-to-end on a
40-second TTS fixture. Benchmark: recall@K vs baselines on held-out stream. Page: jsdom test that
sliders re-rank, plus Chrome screenshots (puppeteer worked on Dec 12; Playwright's Chrome did not).

### Risks
- TTS speech is flat, so loudness/pitch features say little on synthetic audio: real-audio claims
  must be hedged. Mitigation: the sub-agent may mark excited lines and the generator raises speed
  and volume there; report text-only vs all features separately.
- Circularity: if I write the script and the scorer, recall is meaningless. Mitigation: blind
  sub-agent writes scripts and labels; weights tuned only on stream A.
- Whisper base.en on CPU may be slow: measure early; int8 models; fall back to tiny.en.
- Artifact size limits for audio: publish the page with short clip audio only (mp3/opus), not the
  whole stream if too big.

## Challenge (sub-agent review of this plan) and changes

A sub-agent that saw only this plan argued against it (11:30 PM). Its main points and what changed:

- **Prosody leak:** raising speed/volume on lines the script author marked "excited" writes labels
  into the audio. *Changed:* the generator varies speed and loudness at random (seeded), never from
  labels or "excited" flags. Text-only results are the headline; audio features are reported apart.
- **Shared priors:** an LLM author writes highlights full of hooks, questions and numbers, which is
  what the scorer counts. *Changed:* a second blind author wrote streams C and D with at least half
  the highlights plainly worded and 3-4 hook-stuffed decoys each. A hook-word-counter baseline is
  added, so the factory has to beat "count the hook words".
- **Too few labels:** *Changed:* 4 streams (A: voice-AI podcast, B: basketball + hot sauce hangout,
  C: meetup talk + Q&A, D: watch-along stream), 30 highlights, 14 decoys. Bootstrap 95% intervals
  on every recall number.
- **Recall@K favours long clips:** *Changed:* a hit is IoU >= 0.3 between a clip and a label (not
  "covers 50% of the label"). Also reported: precision (share of clip seconds inside any label) and
  decoy hits. Baselines are length-matched to the factory's clips; random is averaged over 100 seeds.
- **AC3 was circular** (windows come from VAD gaps, so "boundaries in VAD gaps" always passes).
  *Changed:* boundaries are checked against the generator's true line timings: no clip boundary may
  fall inside a spoken line. WER of Whisper vs the script is reported too.
- **Weight tuning on ~6 labels fits noise.** *Changed:* default weights are fixed before the first
  benchmark run and written into the run log; any tuning is reported as anecdotal, tuned on A+B and
  scored on C+D.
- **Scope:** vertical 9:16 mp4 with burned captions is now a stretch goal; wav + srt + page first.
  "Speaker turns" is dropped as a feature (no diarization); pitch is dropped (meaningless on TTS).
- **Real audio:** *Added:* `label.py`, a small tool where you mark 5 moments in your own recording
  and gets recall on it. README must say plainly what synthetic numbers do and do not prove.
- **Missing risks added:** Whisper hallucinating on silence (VAD-gated ASR only, drop segments with
  low avg confidence/repeated tokens), memory on long files (stream VAD in chunks), fonts/libass for
  burned captions (stretch only). Stage timings (VAD, ASR, score, render) are logged separately.

### Revised acceptance criteria
1. `python -m clipfactory run <audio> --out <dir>` writes clips.json, per-clip wav + srt and the page
   data; 15 min of audio in under 7.5 min on 4 CPUs, with per-stage times.
2. On 4 blind streams (30 labels): recall@K (IoU >= 0.3) with bootstrap CI, precision and decoy
   hits, for the factory text-only, factory all features, random (100 seeds), loudness-only and
   hook-word baselines. Honest numbers; target factory text-only > every baseline.
3. Zero clip boundaries inside a spoken line (generator truth), on all 4 streams.
4. Page: a test that fails if moving a weight slider does not change the ranking, and a test that
   fails if the layout overflows at 390 px width (scrollWidth > clientWidth).
5. Named pytest tests (listed in the run log) all pass, including an end-to-end run.
6. README with run steps, file map, benchmark table and the "what this proves" note.

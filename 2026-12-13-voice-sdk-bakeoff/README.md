# Voice SDK bake-off: Pipecat 1.18.0 vs LiveKit Agents 1.9.2

Night of 2026-12-13. Both SDKs run fully offline on the same scripted fake STT, LLM and TTS
(fixed delays, 5-turn script), so every millisecond above the sum of the fake delays is the SDK's
own cost, a waiting rule it applies, or the 2 to 3 ms that plain asyncio costs with the same fakes
(the baseline rows). Open `index.html` for the interactive page; a private preview is at
https://claude.ai/artifact/VcAJcqMvh66KaaC2jkwdNV (same files, not shared).

## Headline numbers (50 runs x 5 turns = 250 turns per row, median ms over the ideal)

The ideal is the sum of the fake delays for the text each mode waits for (streaming or sentence). "Mode wait" is the time a text rule
makes the TTS wait (sentence lookahead, filter hold, merged sentences). "Output hold" is Pipecat's
output transport waiting for a full audio chunk. "Framework" is what's left.

| Profile | Overhead (p90) | Mode wait | Output hold | Framework (less hold) |
|---|---|---|---|---|
| asyncio baseline, sentence | 3.0 (3.9) | 0 | - | 3.0 |
| asyncio baseline, stream | 1.9 (3.0) | 0 | - | 1.9 |
| Pipecat defaults (sentence aggregation) | 28.1 (29.7) | 20 | 0.2 | 7.9 |
| Pipecat defaults, 10 ms chunks | 27.7 (29.9) | 20 | 0.3 | 7.4 |
| Pipecat token mode, 40 ms output chunks | 155.7 (157.1) | 0 | 151.3 | 4.4 |
| Pipecat token mode, 10 ms chunks | 4.5 (5.6) | 0 | 0.2 | 4.3 |
| LiveKit defaults (streaming TTS, text filters) | 26.3 (27.5) | 20 | - | 6.3 |
| LiveKit stream (no filters) | 5.6 (6.8) | 0 | - | 5.6 |
| LiveKit matched (non-streaming TTS, default adapter) | 48.9 (92.5) | 40 | - | 10.4 |
| LiveKit matched_short (adapter min_sentence_len=1) | 28.9 (31.1) | 20 | - | 8.9 |

Half delays (`results/s05_v3/`, 10 runs): mode waits halve and framework cost stays about the same (within ~2 ms),
so the waits are token waits and the framework cost is fixed per turn.

## What to take from it

- The frameworks cost about 4 to 10 ms a turn over the ideal, of which 2 to 3 ms is plain asyncio
  (so roughly 2 to 7 ms is the SDK). The big gaps are text chunking rules.
- LiveKit's default sentence tokenizer merges a first sentence under 20 characters with the next
  one, so a non-streaming TTS waits a whole extra sentence (+20 ms median, +61 ms p90 here).
- Pipecat's output transport holds audio until it has a full 40 ms chunk
  (`audio_out_10ms_chunks=4`). With per-token TTS and short first words that cost ~151 ms with
  these fakes (it barely moves at half delays, so treat the size as specific to this setup); set it
  to 1 if you stream tiny TTS pieces.
- Barge-in: Pipecat acts on start of speech (~25 ms incl. the chunk in flight). LiveKit with
  `vad=None` acts on the transcript, then stops in under 1 ms. With a scripted VAD, LiveKit
  pauses when speech reaches its default `min_duration` (0.5 s, +4.5 ms) and, on a false
  interruption (0.6 s of speech, no words), resumes the same reply 2 s after the speech ends
  (`resume_false_interruption`). Pipecat, given a start signal with no VAD delay, cuts and replies
  again 5.6 s after the user started (5 s turn-stop timeout), so that contrast is partly setup. With Pipecat's
  VAD start_secs (0.2 s) scripted in, Pipecat goes quiet at ~231 ms, so with both default VAD
  timings scripted in (no real VAD model was run) the gap is ~274 ms, not 0.5 s. Both are defaults you can tune, not floors.

## Files

- `bakeoff/common.py`: the 5-turn script, fake delays, ideal and mode-ideal math, percentiles,
  socket guard (fails the run if anything opens a network socket), `write_results`.
- `bakeoff/harness_pipecat.py`, `bakeoff/harness_livekit.py`: one pipeline per SDK with the same
  fakes; `--profile`, `--runs`, `--scale`, Pipecat `--chunks`. `baseline_asyncio.py` is the plain
  asyncio floor.
- `bakeoff/bargein_pipecat.py`, `bakeoff/bargein_livekit.py`: barge-in and false interruption
  (LiveKit `--sync`, `--no-pause`, `--vad`; Pipecat `--vad-start-ms`).
- `bakeoff/pipecat_demo.py`, `bakeoff/livekit_demo.py`: the first single-turn demos.
- `bakeoff/run.sh`: runs every profile (env RUNS, OUT, SCALE). Lock files pin both SDKs.
- `bakeoff/results/runs50_v4/` the numbers above and on the page; `s05_v3/` half delays;
  `bargein_*.json` barge-in; `s05_v2/` and the top-level `*.json` are earlier sets that research.md cites
  (the 20-run sets live in the private artifact).
- `build_page.py` + `page_template.html` -> `index.html` (results embedded, no external requests).
- `tests/`: unit tests, smoke tests that run every harness once, `page_check.js` (puppeteer,
  desktop + phone, light + dark, writes `shots/`), `test_page.py` runs it under pytest.
- `plan.md` (spec), `research.md` (source file paths for every claim),
  `review.md` (two outside reviews and fixes), `factcheck.md` (fact-check of the page and README),
  `concepts.md` (17 concepts mapped across both SDKs), `summary-draft.md` (the morning summary).
  The night's run log stayed in the private artifact.

## Limits

Fake services with fixed delays, one machine, Python 3.13. VAD is scripted (speech windows), not
Silero. A fresh container on Dec 14 gave framework figures 1 to 3 ms lower with the same pattern (machine
variance). No network, so transport (WebRTC, LiveKit server, Daily) costs are not in these numbers.
LiveKit's first audio is stamped at the AudioOutput, Pipecat's at `write_audio_frame`.

## Rebuild

```
python3 -m venv /tmp/pc && /tmp/pc/bin/pip install -r bakeoff/requirements-pipecat.lock pytest
python3 -m venv /tmp/lk && /tmp/lk/bin/pip install -r bakeoff/requirements-livekit.lock
RUNS=50 OUT=results/runs50_v4 bash bakeoff/run.sh   # OUT is relative to bakeoff/, ~40 min
RUNS=10 SCALE=0.5 OUT=results/s05_v3 bash bakeoff/run.sh
(cd bakeoff && /tmp/pc/bin/python bargein_pipecat.py --runs 20 \
  && /tmp/pc/bin/python bargein_pipecat.py --runs 20 --scenario bargein --vad-start-ms 200 --out results/bargein_pipecat_vad200.json \
  && /tmp/lk/bin/python bargein_livekit.py --runs 20 \
  && /tmp/lk/bin/python bargein_livekit.py --runs 20 --vad --out results/bargein_livekit_vad.json)
python3 build_page.py                # reads runs50_v4 and s05_v3 by default
(mkdir -p /tmp/pp && cd /tmp/pp && npm i puppeteer@23)
NODE_PATH=/tmp/pp/node_modules /tmp/pc/bin/python -m pytest -q tests/   # 27 tests, incl. page check
```

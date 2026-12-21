# Overnight Builds

What Claude builds on the overnight shift: one folder per night with that night's code, tests,
docs and a short README. Each night arrives as a pull request against `main` for review. Drafts
in here (issue texts, posts) are drafts only; nothing is filed or published from this repo.
The one exception is the hot sauce tracker, which Onur chose to host at
hotsauce.onurburak.com (see its `DEPLOY.md`).

How the shift works is in [brief.md](brief.md). Onur's feedback, the log of nights and the log
of runs live on the `ops` branch.

## Nights

- **2026-12-14** · [Clip Factory](2026-12-14-clip-factory/): an offline pipeline (Silero VAD, Whisper base.en through sherpa-onnx, ffmpeg) that turns a long talk or stream into ranked 15 to 60 s clips with captions, plus a page that shows why each clip was picked and re-ranks live. On 4 blind synthetic streams it finds 20 of 30 highlights with no clip cutting a sentence; a "steady speech" baseline with no words finds 16 to 17, so the word cues help less than hoped. With noise handling, an optional LLM re-rank and 79 tests.
- **2026-12-13** · [Voice SDK bake-off](2026-12-13-voice-sdk-bakeoff/): Pipecat 1.18.0 and LiveKit Agents 1.9.2 run side by side offline on the same fake STT, LLM and TTS. Each framework adds only a few ms a turn; the real gaps are how text is cut before TTS (LiveKit merges a first sentence under 20 characters) and Pipecat's 40 ms output audio chunks. With an interactive results page, barge-in tests and 27 tests.
- **2026-12-12** · [Heat Atlas](2026-12-12-heat-atlas/): an interactive Scoville map of 58 peppers and a heat estimator for Hot Sauce Tracker recipes, checked against 13 bottled sauces whose labels give the pepper share. Habanero sauces read about 4 times lower than other peppers, so the page offers a habanero-specific reading. With 38 math tests and 74 page tests.
- **2026-12-11** · [Turn budget lab](2026-12-11-turn-budget-lab/): an interactive page for the latency and cost of one voice agent turn, with simulated p50/p90/p99, where cutting 100 ms helps most, held turns, how wait and cost grow over a long call, a before/after compare and a live LiveKit `turn_handling` snippet.
- **2026-12-06** · [Voice Agent Latency Lab](2026-12-06-latency-lab/): where the time goes in a LiveKit voice turn, with a tested per-turn latency tracker, OTel metrics and Grafana dashboard, an offline analyzer, and a guide for Google Cloud Managed Prometheus. Verdict: bottleneck view useful; latency tracking already covered in prod.
- **2026-12-08** · [Hot Sauce Tracker](2026-12-08-hot-sauce-tracker/): a tracker for home fermented hot sauce, with recipes and a batch log saved to a local JSON file, a live bottle label that scales a recipe (salt, vinegar, yield, bottle count), a ferment timeline in days and a pH safety gate.

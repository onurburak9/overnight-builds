# Overnight Builds

What Claude builds on the overnight shift: one folder per night with that night's code, tests,
docs and a short README. Each night arrives as a pull request against `main` for review. Drafts
in here (issue texts, posts) are drafts only; nothing is filed or published from this repo.
The one exception is the hot sauce tracker, which Onur chose to host at
hotsauce.onurburak.com (see its `DEPLOY.md`).

How the shift works is in [brief.md](brief.md). Onur's feedback, the log of nights and the log
of runs live on the `ops` branch.

## Nights

- **2026-12-24** · [Chalk Talk](2026-12-24-chalk-talk/): talk while you touch a basketball court and the play draws itself. A model does well with a plain ordered list of touches. Also: by default LiveKit loses what a caller says over the agent's first 3 seconds, with a counter for it.
- **2026-12-23** · [Life Room](2026-12-23-life-room/): a timed life-drawing page with 136 motion-capture poses. It reads your drawing from the screen or a photo of the paper and names one thing that held and one to try. With 53 tests.
- **2026-12-22** · [Blind Spots](2026-12-22-blind-spots/): 39 planted bugs in a LiveKit booking agent against six kinds of checks: the usual three catch 21 of the 30 that a caller set off. Also why "okay, thanks" cancels a handoff, and a linter that finds such tools.
- **2026-12-20** · [Handoff Lab](2026-12-20-handoff-lab/): a model of a warm call transfer in which every order of events is checked. LiveKit's defaults bridge 36% of simulated calls, ten more guards 68% with no rule broken. With 126 tests.
- **2026-12-19** · [Hashline for Claude Code](2026-12-19-hashline/): oh-my-pi's line-number edits as an MCP server for Claude Code, measured against its own text edits: 51 of 52 tasks right first time, with about half as much written. With an advisor hook and 143 tests.
- **2026-12-18** · [Strava Avatar](2026-12-18-strava-avatar/): a 3D character that grows from a workout log, with a what-if form, a weekly nudge and spoken questions routed by plain rules. It runs on a made-up log. With 60 tests.
- **2026-12-17** · [Beep Lab](2026-12-17-beep-lab/): hears the voicemail beep and decides when to start talking, on synthetic phone calls. The detector finds 55 of 60 unseen beeps; speaking after 1.5 s of silence talks over the beep on 55% of voicemail calls, starting then and restarting when a beep comes on 0 to 1%. With 75 tests.
- **2026-12-13** · [Voice SDK bake-off](2026-12-13-voice-sdk-bakeoff/): Pipecat 1.18.0 and LiveKit Agents 1.9.2 run side by side offline on the same fake STT, LLM and TTS. Each framework adds only a few ms a turn; the real gaps are how text is cut before TTS (LiveKit merges a first sentence under 20 characters) and Pipecat's 40 ms output audio chunks. With an interactive results page, barge-in tests and 27 tests.
- **2026-12-12** · [Heat Atlas](2026-12-12-heat-atlas/): an interactive Scoville map of 58 peppers and a heat estimator for Hot Sauce Tracker recipes, checked against 13 bottled sauces whose labels give the pepper share. Habanero sauces read about 4 times lower than other peppers, so the page offers a habanero-specific reading. With 38 math tests and 74 page tests.
- **2026-12-11** · [Turn budget lab](2026-12-11-turn-budget-lab/): an interactive page for the latency and cost of one voice agent turn, with simulated p50/p90/p99, where cutting 100 ms helps most, held turns, how wait and cost grow over a long call, a before/after compare and a live LiveKit `turn_handling` snippet.
- **2026-12-06** · [Voice Agent Latency Lab](2026-12-06-latency-lab/): where the time goes in a LiveKit voice turn, with a tested per-turn latency tracker, OTel metrics and Grafana dashboard, an offline analyzer, and a guide for Google Cloud Managed Prometheus. Verdict: bottleneck view useful; latency tracking already covered in prod.
- **2026-12-08** · [Hot Sauce Tracker](2026-12-08-hot-sauce-tracker/): a tracker for home fermented hot sauce, with recipes and a batch log saved to a local JSON file, a live bottle label that scales a recipe (salt, vinegar, yield, bottle count), a ferment timeline in days and a pH safety gate.

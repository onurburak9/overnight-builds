# Research (pages opened Dec 22)
- LiveKit simulations, https://docs.livekit.io/testing/simulations.md : an LLM plays the caller; a judge grades the transcript against expectations; text mode turns STT, TTS and VAD off; audio mode scores turn-taking, interruption, transcription and latency; `-n 10` generates scenarios from source; an end-state check can be added. So the final record and transcript judge are the default pair; timing needs audio mode.
- LiveKit unit tests, https://docs.livekit.io/agents/start/testing/test-framework.md : session.run on text, tool-call asserts, judge() sees one message; nothing on timing or audio.
- LiveKit Agent Evals (Dec 10, 2026), https://livekit.com/blog/introducing-agent-evals : rules plus judge questions on production sessions; the page doesn't say whether judges hear audio.
- EVA-Bench, https://arxiv.org/abs/2605.13841 : scores voice agents on accuracy and experience apart; large gap between best and repeatable runs.
- Mutation Testing for Multi-Agent Workflows, https://arxiv.org/pdf/2611.09895 : the nearest prior work, for text agents and tool permissions; task-success suites kill about half of the mutants. Nothing on voice.
- livekit/agents git history at f9e6b9fa1: source of bugs_real.md.
- virtual_time.py is copied from livekit/agents tests (Apache-2.0).

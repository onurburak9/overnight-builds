# Blind Spots (night of Dec 22)
Which bugs in a voice agent does each kind of test see? A small clinic booking agent runs on a real LiveKit `AgentSession` (1.9.7); code decides
every step, no language model. Page: index.html (reads data.json).

**Start here**
1. `python handoff_lint.py PATH` on a LiveKit codebase: lists tools a caller can cancel by speaking. Reads files only. Give it the whole project.
2. `handoff_check.py` on whatever it flags: runs your own agent class and talks over the tool.
3. `python handoff_repro.py`: the handoff fault in 10 seconds.

4. `python lint_truth/compare.py`: the linter against 40 tools it was never tuned on, run for real. First run: 36 agree, 1 missed (fixed since), 3 over-cautious.

**Findings**
- A caller who says "okay, thanks" during the transfer announcement cancels a handoff that returns the next agent (0 of 6 went through in real time). `session.update_agent()` in the tool fixes it.
  `switch()` in `handoff_listen.py` also keeps a correction like "wait, not billing". `WarmTransferTask` fails the same way when the tool waits for something first; there the fix is `ctx.disallow_interruptions()` as the first line.
- A tool that awaits `ctx.update()` and then returns the next agent never hands over, even in silence (1.9.7). Again `session.update_agent()` works.
- State saved in the reply after a tool is lost if the caller speaks first. Save it inside the tool.
- The usual checks (tool calls, final record, a model on the transcript) caught 21 of 30 planted bugs that a caller set off; comparing history with audio makes it 24, timing rules 26.
- 9 of the 39 bugs were never set off by my callers. Callers written by an agent that read the source found most of what was left.

Every caller, name, birth date and email here is made up. `blindspots/virtual_time.py` is copied from livekit/agents (Apache-2.0, see LICENSE-livekit-agents.txt).

Limits: scripted agent, synthetic voices, local sessions. Nothing here was tried on LiveKit Cloud, a real phone line or with a live model driving the agent.

**What each file does**

- **39 planted bugs** against six kinds of checks: `blindspots/checks.py`, `bugs/`, `sweep.py`, `grid.py`.
- **Eight versions of the agent** (`agent.py` to `agent8.py`; 5 offers a text link for a misheard email, 6 guesses it from the name, 7 reads the name back, 8 fixes the slow look-up) against nine sets of callers (`*calls.py`): `compare.py`.
- **The same callers with real speech** (Piper, LiveKit's Silero VAD, Parakeet or Whisper, still on the virtual clock): `blindspots/realaudio.py`, `real_records.py`, `real_bugs.py`.
- **LiveKit faults to check in your own agent:** `speaks_during_tool.py` (lost state, needs only livekit-agents), `handoff_repro.py` (cancelled handoff, needs only livekit-agents), `handoff_with_audio.py`, `handoff_variants.py`, `handoff_real_voice.py` (its measurements), `task_during_announcement.py` (AgentTask), `late.py`, `late_real.py`, `v2_beta.py` (both on the 2.0 beta, own venv); `handoff_correction.py` (who hears "wait, not billing"), `handoff_adaptive.py` (stand-in interruption detector), `transfer_task.py` with `livekit_example.py` (WarmTransferTask and LiveKit's own example, needs the speech models and a clone of livekit/agents), `retry/` (what a model says next); notes in livekit-notes.md.
- **The caller prompt on the page, tried on version 8:** `prompt_test.py`, `prompt_test/`.
- **For your own agent:** `python handoff_lint.py PATH` finds unprotected handoffs, tasks and lost state in source code (standard library only). `handoff_check.py` then runs your own agent class and talks over the tool, no keys or models (`check_livekit_triage.py` does it on LiveKit's medical triage example). `handoff_listen.py` is a tool body that lets "okay, thanks" through and keeps the first agent for anything else (`handoff_listen_test.py`, listen/; `REMARKS=ordinary` or `fresh_us` for the others, about 5 min each; `listen_words.py` scores the word list alone); `task_check.py` does LiveKit's GetEmailTask, GetNameTask and TaskGroup. `voicechecks.py`, one file, standard library only: `clock` (talk-over, dead air) and `mirror` (history against a transcript
  of the recording). `python example_other_agent.py` shows both on a different agent.

```
uv venv -p 3.12 v && . v/bin/activate && uv pip install "livekit-agents==1.9.7" pytest numpy
python -m pytest -q tests                  # 575 tests, 1 to 3 min; 3 need the speech models below
python baseline.py 25                      # version 1, 16 calls x 25 timings
SEEDS=1 python sweep.py sweep1.json bugs/real.json bugs/invented.json bugs/organic.json   # 40 s
python grid.py && python sweep_more.py     # results.json, more.json
python compare.py                          # compare_all.json, about 1 min
# real speech: models from github.com/k2-fsa/sherpa-onnx releases (tts-models, asr-models), unpacked in SPEECH_MODELS
uv pip install "livekit-plugins-silero==1.9.7" sherpa-onnx==1.13.8
SPEECH_MODELS=... SPEECH_CACHE=... python real_records.py real_records.json 1 2 3 4       # about 6 min on 4 cores
python real_records.py real_seventh_v34.json seventh 3 4   # the held-out callers; then real_seventh_v56.json seventh 5 6
CAREFUL=1 python real_records.py real_seventh_careful.json seventh 4 5 6   # callers who check the email read back
python real_records.py real_old_v56.json 5 6
python voices_clean.py 75 100 250 400 && python real_bugs.py real_bugs.json   # turn-taking bugs, about 6 min
python late.py 1 7 8 && python late_real.py && python handoff_with_audio.py && python handoff_with_audio.py real && python prompt_test.py
python check_livekit_triage.py python-agents-examples/complex-agents/medical_office_triage   # from a clone of livekit-examples/python-agents-examples
python handoff_adaptive.py && python handoff_adaptive.py real && python handoff_variants.py
git clone --depth 1 -b livekit-agents@1.9.7 https://github.com/livekit/agents.git && python transfer_task.py agents/examples/warm-transfer/support_agent.py   # 45 s
NV=3 python real_records.py real_ninth.json 5 7 ninth       # three voices a caller, about 3 min
python build_page.py                                # data.json
```

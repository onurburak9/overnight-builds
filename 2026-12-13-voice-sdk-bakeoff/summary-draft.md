# Night of Dec 13: Voice SDK bake-off

**What was made.** An offline, side-by-side benchmark of Pipecat 1.18.0 and LiveKit Agents 1.9.2
running the same scripted fake STT, LLM and TTS, plus an interactive results page. GitHub was
read-only all night (no add_repo tool in scheduled runs), so everything lives in the private
artifact "Overnight 2026-12-13: Voice SDK bake-off": https://claude.ai/artifact/VcAJcqMvh66KaaC2jkwdNV
(page, code, results, tests, README). Planned folder for a PR: `2026-12-13-voice-sdk-bakeoff`.

**Key findings (50 runs x 5 turns).**
- Framework cost is small in both: about 4 to 10 ms a turn over the ideal, of which 2 to 3 ms is
  plain asyncio with the same fakes, so roughly 2 to 7 ms is the SDK itself.
- The real gaps are text chunking rules. Pipecat's sentence aggregation and LiveKit's text filters
  each wait about one token (+20 ms here).
- LiveKit's default sentence tokenizer merges a first sentence under 20 characters into the next,
  so a non-streaming TTS waits a whole extra sentence: +20 ms median, +61 ms p90.
- Pipecat's output transport holds audio until a full 40 ms chunk. With per-token TTS and short
  first words that added ~151 ms with these fakes (size specific to this setup); `audio_out_10ms_chunks=1` removes it.
- Barge-in with default VAD timings scripted in (no real VAD model run): Pipecat goes quiet ~231 ms
  after speech starts (start frame delayed by start_secs 0.2 s), LiveKit pauses at ~505 ms (scripted
  VAD, min_duration 0.5 s), about a 274 ms gap. On a false interruption LiveKit resumes the same
  reply 2 s after speech ends; Pipecat (no VAD delay in that run) cuts and replies again, so that
  contrast is partly setup.

**Look at first.** The page's stage bars and the barge-in table, then the "what to take from this"
list. tests: 27 pytest including the page check (desktop + phone, light + dark).

**Decisions only Onur can make.**
- Whether to open a PR with this folder in overnight-builds (needs a run that can push).
- Whether to share any of it (for example a note to LiveKit or Pipecat about the 20-character merge
  or the 40 ms hold). Nothing has been sent or published.
- Whether a follow-up night should add a real VAD (Silero) and a LiveKit TTS-first-audio stamp.

**Index bullet.**
- Dec 13: **Voice SDK bake-off**: Pipecat vs LiveKit Agents on identical offline fakes; framework
  cost is 4 to 10 ms a turn, the gaps are text chunking and Pipecat's 40 ms output hold.
  Private artifact https://claude.ai/artifact/VcAJcqMvh66KaaC2jkwdNV (no PR yet, GitHub read-only).

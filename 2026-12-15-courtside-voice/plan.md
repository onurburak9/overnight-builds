# Overnight 2026-12-15: Courtside Voice

GitHub was read-only during the night, so this folder was committed afterwards from the night's working copy.

## Candidates (scored 1-5: value / fit with feedback / ambition / checkable)

| # | Candidate | Source (evidence) | V | F | A | C | Total |
|---|---|---|---|---|---|---|---|
| 1 | **Courtside Voice**: hands-free voice stat keeper for pickup/rec basketball; spoken calls ("Mike three, good", "board Sam", "scratch that") become a live box score and a shot log | Ideas Doc: "A new product surface for basketball, hobbies or voice agents" (unpicked); Dec 11 feedback asks for new product surfaces for basketball + voice agents; nine-cat-shots-poc repo; voice agent work | 4 | 5 | 4 | 5 | 18 |
| 2 | AI "software factory": planner/builder/tester agents that build a small app unattended | Ideas Doc (unpicked); Dec 11 feedback | 4 | 5 | 5 | 2 | 16 (no LLM key in runs, so the factory cannot be re-run or measured honestly) |
| 3 | Walzr-style interactive NBA data story from the nine-cat shot feed | Ideas Doc Walzr line; brief "Inspirations" | 4 | 4 | 3 | 3 | 14 (Heat Atlas already did "Walzr-style" Dec 12; stats.nba.com likely blocked here) |
| 4 | Hot sauce: ferment pH logger | Hot Sauce Tracker / Heat Atlas | 3 | 2 | 2 | 3 | 10 (hot sauce done twice) |

Rotation: last night (Clip Factory) was media/audio tooling; tonight is basketball + a new voice product surface.
It reuses the offline speech stack proven last night (sherpa-onnx, Whisper base.en, Silero VAD, Piper), which lowers risk.
Extends nothing already built; nearest is Nine Cat hot zones (Dec 10, a viewer of NBA data, not data capture).

## Pick: Courtside Voice

### Problem
Rec/pickup games and kids' leagues have no stats, because nobody can hold a clipboard and play/coach.
A voice-first keeper on a phone at the sideline could log events from short spoken calls.
The hard parts are product + speech problems familiar from voice agent work: short utterances, roster names ASR
has never seen, a loud gym, corrections ("no, that was Sam"), and confirming without slowing play.

### Who uses it
A coach, parent or player on the bench, phone in hand or in a pocket with earbuds.

### What "done" means (acceptance criteria)
1. A parser turns call text into typed events (shot made/missed with 2/3/FT, rebound, assist, steal,
   block, turnover, foul, sub, undo/correct) against a roster, with >= 60 unit tests, including
   corrections and ambiguous names. Parser exact-event accuracy on the held-out text test set >= 90%.
2. A blind spoken benchmark: >= 150 calls written by a sub-agent that never saw the parser, rendered
   with >= 2 Piper voices, in clean and gym noise (crowd babble + ball/sneaker impulses) at 2 SNRs.
   Reported: event accuracy end to end, ASR WER, and the split of errors (ASR vs parser).
3. Roster-name handling measured: plain ASR vs ASR + name biasing/fuzzy match (phonetic) vs
   hotword/contextual biasing where the model allows; a table with numbers, not claims.
4. A box score + shot log builder (game state with undo) whose totals are checked by tests against
   a scripted game; export to a JSON close to Nine Cat's shot fields where it fits.
5. An interactive private page: play a recorded game script (audio), see the transcript, parsed
   events with confidence, the live box score and the "confirm or fix" chips; switch noise levels and
   biasing on/off from precomputed results. Checked headless at desktop and phone width.
6. A LiveKit Agents seam: an agent entrypoint that runs the parser on final transcripts and speaks a
   short confirmation ("Mike, three. 12 to 9."), runnable offline with fake STT/TTS in a test.

### Demo for the morning
Open the page, press Play on "Game 1 (gym noise)", watch calls turn into a box score; flip
"name biasing" off to see names break; open the error table.

### Out of scope
Real-time on-device app, real recordings of a gym (none reachable here), multi-speaker diarization,
shot location from voice (maybe a "left corner three" zone word only).

### Milestones (one run each)
- M1 (11:23 run): plan, challenge, research, call grammar + parser skeleton + tests.
- M2 (12:17): parser complete (corrections, ambiguity, confidence), game state/box score, blind text set.
- M3 (1:17): speech benchmark: render calls with Piper, noise mix, ASR (Whisper + a transducer with hotwords), end-to-end scoring.
- M4 (2:17): name biasing study + error split; LiveKit seam test.
- M5 (3:17): REVIEW by a sub-agent; page build.
- M6 (4:17): FIX + deepen; (5:17) FINISH.

### Test plan
pytest for parser, game state, scoring, noise mixer; benchmark scripts deterministic with seeds;
page checked with puppeteer screenshots (puppeteer@23 Chrome worked on Dec 12).

### Risks
- Model downloads: HF blocked; GitHub release assets worked (sherpa-onnx 1.13.8). A transducer with
  hotwords may not be available on GitHub releases -> fall back to Whisper initial prompt + fuzzy names.
- Synthetic voices are cleaner than real people: say so; report it as a lower bound on difficulty.
- Parser tuned on its own test set: keep the blind sub-agent set held out, never edit the parser after
  looking at its failures without saying so (log a v1 frozen score first).

## Challenge (sub-agent, 11:27 PM) and what changed
Critique: pre-cut clean clips skip the real failure (an open mic, bench chatter, Whisper inventing text on noise);
"60 tests" counts effort; the blind writer is the same model, so freeze a call spec and parser v1 first;
Piper babble correlates with the speech; the LiveKit fake seam proves nothing; constrained/hotword decoding
should be the main experiment; missing metrics: false triggers per minute, latency, confirm cost, similar names,
calibration. Demo should be one continuous game with chatter.

Changes:
- AC1 now: the parser is frozen as v1 (git-style copy `parser_v1.py`) BEFORE the blind set exists; the writer gets only
  `CALLSPEC.md` (one page). "Exact event" = same player, type, points/result, and undo/correct applied; report v1 and any later version side by side. No test-count target.
- AC2 now: continuous game streams (several minutes each) with calls AND non-call chatter ("box out", "let's go",
  "nice pass", ref talk) and gaps, through Silero VAD -> ASR -> parser. Metrics: box-score match, event precision/recall,
  false events per minute of chatter/noise, end-of-speech-to-event latency, share of events flagged for confirm, and
  how many errors the confirm step would catch.
- Noise is NOT Piper: MS-SNSD Babble/Cafe (16 kHz, raw.githubusercontent.com) + synthetic ball/sneaker impulses. Results
  stay labeled synthetic voice: an upper bound; caveat at the top of the page.
- AC3 is the main experiment: Whisper base.en + fuzzy/phonetic roster match vs zipformer transducer (streaming 20M,
  offline small) with hotwords (roster + keywords) vs transducer without hotwords. Roster includes two similar names.
- AC6 (LiveKit fake seam) cut. Replaced by: confidence calibration (reliability bins) + confirm cost, and an
  own-voice kit (a script: record N calls from a printed card, score them) so the owner can get a real-voice number.
- One-command reproduction: `python -m courtside.bench --all`.

Research (sub-agent, verified by download): sherpa-onnx 1.13.8 hotwords work on English zipformer transducers with
modified_beam_search, modeling_unit="bpe" and a bpe.vocab built as `awk '{print $1"\t-1"}' tokens.txt`; scores 1.5-4
(>=20 garbles); streaming 20M drops the first word without ~0.5 s leading silence; Whisper in sherpa-onnx takes no prompt.
GitHub API, k2-fsa.github.io, openslr, zenodo, freesound blocked; release assets and raw.githubusercontent.com work.

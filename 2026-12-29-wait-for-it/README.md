# Wait For It: when should a phone agent start talking?

LiveKit's local turn detector decides from the caller's sound alone. On 5,812 answers from real recorded (role-played) bank calls this folder measures how
often that starts a reply before the caller has finished, how long it leaves them waiting, and what helps. The page lets you play calls and try every setting.

- With LiveKit's defaults (0.3 / 2.5 s) the agent starts before the caller has finished in 7.0 of 100 answers, and in 46 of 100 when the question was
  "what is your address". More than half of those are callers who paused for over 2 s and then went on; without such answers it is 3.2.
- `waitfor/patience.py` holds on from the caller's first digit until the whole number has been heard, 2.5 s when the detector is sure and 4 s when it isn't:
  4.1 of 100, addresses 15 of 100 (difference -2.9, 95% interval -3.4 to -2.3; 1.7 without the long pauses). A flat 4 s gives 3.7 but more dead air.
- What it costs: after address and phone questions the average wait goes from 0.8 to 1.4 s. Half still wait 0.5 s; 39% wait 2.5 s or more, against 13% now. Other
  answers are untouched, and no answer ever comes sooner than with your own settings, whatever it misreads.
- The two delays were picked on these same calls (`evals/two_holds.py`). The held-out result is the comparison at the same average wait (0.8 s), tuned on some callers and scored on others:
  LiveKit's detector 6.3 of 100 (5.7 with its threshold tuned too), with what was asked 3.7; difference -2.6 [-3.2, -1.8]. It holds with a first sound 0 or 1 s
  after the decision (-3.9, -1.8), with word times instead of a voice detector (-2.2) and without pauses over 2 s (-1.3).
- One setting and no code: threshold 0.5 gives 4.8 of 100, and one caller in five then waits over 1.5 s, whatever they were asked.
- It isn't a few people: all 31 callers who gave five or more addresses paused longer there than in their other answers.
- Live, 24 of those answers (19 addresses, 5 phone numbers) played into a real AgentSession with scripted speech-to-text: the defaults jumped in early on 15, the
  drop-in on 2, both when told what was asked and when it read that from the agent's line; these callers' average wait went from 0.8 to 2.0 s, longer than usual because many of the 24 numbers are never recognised as whole. With what Parakeet really wrote: 16 and 2.
- **With real speech-to-text it holds.** Three free recognisers (Kroko and Nemotron, streaming; Parakeet, cut at each pause) heard the same 648 address and phone answers: addresses jumped in
  early on 46% with the defaults, 15 to 17% with the drop-in, as with words typed by a person (15%). The wait after these questions is 1.5 to 1.6 s, not 1.4, because 20 to 27% of the whole numbers never look whole (`results/real_words.txt`).
- **Streaming recognisers swallow double digits.** "Seven four four three" comes back as "seven four three". Half of the numbers hold such a pair; Kroko lost one of the two in 28% of those, Nemotron in 26%, Parakeet in 4%.
  Of the answers that came back one digit short, about three in four had lost one of a pair, if the caller had given the whole number (`results/digits.txt`). An agent can't know that, so counted over every answer that stops
  one digit short: a lost double in 64 to 65% with the streaming recognisers, in a fifth of them the caller had really said one digit too few (`results/one_short.txt`). `one_short("phone number", text)` in `waitfor/enough.py`
  says when to ask "is one of those a double?". Not worth asking when the audio is cut at pauses: a lost double is behind 14% of those.
- **Two recognisers that write the same whole number are right 96 to 99% of the time** (that happens on 50 to 66% of the answers); Say It Back (Dec 27) skips the read-back on that, and here it is checked on recorded phone calls. "Right" is measured against what a person typed.
- **Don't cut the audio where people pause.** Same model, same 506 whole numbers: Parakeet had every digit right in 70% when given each stretch of speech alone (what LiveKit's StreamAdapter does with a recogniser that can't stream) and in 89%
  when given everything since the answer began (+19 points, 95% interval 14 to 25). The drop-in then waits 1.2 s on average instead of 1.5. Computing time is left out: it hears the audio again at every pause.
- **`waitfor/whole.py` does that inside LiveKit.** Live, 80 answers with a pause inside (31 callers, under 16 s each), Parakeet as the recogniser: every digit right in 70, against 56 when LiveKit's
  StreamAdapter cuts the audio (+18 per 100, 95% interval 5 to 33). Run again on the same 80 with the final code, by itself: 69. An earlier revision on another draw: 74 against 48. Eight answers came out right only when cut: in seven of them the recogniser needed longer than the hold and the rest of the
  number had not arrived when the recording ended. It ran at 1.8 s a recognition, six calls at once on 4 cores, so **set `hold` well above your recogniser's slowest answer**. It jumped in early on 1 of 80 (`Patience` 5, the defaults 26). The price is waiting: a median of
  2.8 s after the last word against 1.1 with `Patience`; with a recogniser that needs 0.25 s the replay of all 648 answers gives a mean of 1.2 s for both (`results/live_whole.txt`, `whole_replay.txt`). It sent 1.2 to 1.3 times the audio; at most 3.9 times if every pause were sent.
- The replay against a live session: same number of decisions in 24 of 24 turns, the detector on the same side of its threshold 36 of 36 times. Decisions are 9 ms
  apart in the middle but 180 ms at the 95th percentile, and probabilities 0.02 (0.16), so the 0.02 / 50 ms aimed for at the start was not met.

## Try it
- Page: serve `page/` (`python3 -m http.server -d page`), then open http://localhost:8000.
- In your agent (LiveKit Agents 1.8+; tests pass on 1.8.0 and 1.9.7): copy the `waitfor/` folder, nothing else is needed.
  ```python
  patience = Patience(session)               # logs what it would change; live=True changes it
  with patience.asking("address"):           # or leave this out: it reads the question from the agent's own line
      address = await GetAddressTask()
  ```
  It covers a private object of LiveKit's (`_endpointing`); if a later version moves it, it logs one warning and does nothing. US and Canadian phone numbers and US
  zip codes; elsewhere pass `done={}` and it always waits the full time. Agents that speak other languages than English need their own `classify` and digit words. Two `asking` blocks can sit inside each other; one `Patience` per session.
- If your speech-to-text can't stream, use this instead (public LiveKit API only, not together with `Patience`):
  ```python
  ears = WholeAnswer(stt=my_stt, vad=vad)     # in place of stt.StreamAdapter(stt=my_stt, vad=vad)
  session = AgentSession(stt=ears, ...); ears.follow(session)
  ```
  After those questions it sends the whole answer so far at each pause and hands the text over once: when the number is whole, or after 3 s of silence. "Why do you need it?" waits 0.8 s.
- On your own calls: `python evals/own_calls.py recordings/` (two channels, caller on the first; stays on your machine; about 2 s a call on 4 cores). With who said what
  in a .json beside each recording it also finds the questions your callers pause after, and what each pair of delays would do there.

## Files
| Where | What |
| --- | --- |
| `waitfor/patience.py`, `enough.py`, `questions.py` | the drop-in; "is the whole number there yet?"; which number the agent asked for |
| `waitfor/whole.py` | for speech-to-text that can't stream: it hears the whole answer, and the wait comes with it |
| `lib/turns.py`, `lib/policy.py` | recordings to caller turns and pauses; replaying a setting over a turn |
| `evals/compare.py` | every method at the same average wait, on callers it wasn't tuned on, with 95% intervals |
| `evals/simple.py`, `two_holds.py`, `callers.py`, `dynamic.py` | settings a person can type in; where 2.5 / 4 s comes from; is it a few callers; LiveKit's dynamic mode |
| `evals/parity.py`, `live.py` | the replay against a real AgentSession; the drop-in against the defaults in a real AgentSession |
| `evals/real_stt.py`, `real_words.py`, `digits.py` | real recognisers on the address and phone answers; the drop-in on what they wrote; which digits they lose (`setup_stt.sh` runs all three) |
| `evals/one_short.py` | one digit short: a lost double, or did the caller say too few? Same arguments as `digits.py` |
| `evals/live_whole.py`, `whole_replay.py` | WholeAnswer against LiveKit's StreamAdapter with a real recogniser in a real AgentSession; its two waits on all 648 answers. The live one needs Parakeet's files (see `setup_stt.sh`) and sherpa-onnx |
| `evals/own_calls.py` | the same report for your recordings |
| `page/` | the page; `page/export.py` and `clips.py` make its data |
| `results/` | what the runs printed; `p.json.gz` and `turns.json.gz` hold the detectors' answers and the turns |

## Run it all
`sh setup.sh` downloads the recordings (680 MB, CC BY 4.0) and rebuilds the data in about 4 minutes; without `results/` it asks the detectors again (about 40 minutes on 4 cores).
Tests: `/tmp/lk/bin/python -m pytest -q -n 8 tests` (test_whole plays in real time, a minute); page against replay: `tests/parity_expected.py /tmp/w exp.json`, then `node tests/parity.js exp.json`; page in a browser: `node tests/browser.js PUPPETEER_DIR page SHOTS_DIR`.

## How far to trust it
Callers played a part and read made-up details; the sizes will differ on your calls, so measure there first. Only LiveKit's local detector was run, not the
cloud one, which also reads the agent's last line. The three recognisers are free models run on this machine at 16 kHz from 8 kHz
recordings, with no network time; hosted ones may keep double digits, so test yours. Recordings: Gridspace-Stanford Harper Valley, CC BY 4.0.

## Credits and licences
- **Recordings and transcripts:** [Gridspace-Stanford Harper Valley](https://github.com/cricketclub/gridspace-stanford-harper-valley) by Mike Wu, Jonathan Nafziger, Anthony Scodary and Andrew Maas
  ([paper](https://arxiv.org/abs/2010.13929)), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changed here: nine clips cut, levelled, mixed to one track and saved as MP3; transcripts cut into caller turns (`results/turns.json.gz`).
  The callers' names, addresses and phone numbers were handed to them by the recording platform, as the dataset's own metadata shows. In two calls a caller who had been given no address made one up.
- **`evals/_whisper_features.py`:** copied unchanged from [Pipecat](https://github.com/pipecat-ai/pipecat), BSD 2-Clause (`LICENSE-pipecat.txt`), with parts from Hugging Face Transformers, Apache 2.0 (`LICENSE-Apache-2.0.txt`).
- **LiveKit's turn and voice detectors** are not in this folder; `setup.sh` installs them. They come under the [LiveKit Model License](https://github.com/livekit/agents/blob/main/MODEL_LICENSE): only together with LiveKit Agents, and
  their output may not be used to improve or develop other models. `results/p.json.gz` and `page/turns.json` hold such output, so don't train anything on them.
- **Speech-to-text models** are not in this folder either; `results/stt.json.gz` is what they wrote. Kroko ([CC BY-SA](https://huggingface.co/Banafo/Kroko-ASR)), Nemotron streaming 0.6b
  ([NVIDIA Open Model License](https://huggingface.co/nvidia/nemotron-speech-streaming-en-0.6b)), Parakeet TDT 0.6b v2 ([CC BY 4.0](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v2)).
- **Font:** the page loads Archivo from Google Fonts.

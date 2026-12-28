# Say It Back (night of 2026-12-27)

How a phone agent should get spelled names, codes and numbers right: a study on real recordings, a small library with fixed rules, and a page you can play with.

**In short**
1. **Run a second recogniser on the same audio while a value is collected.** Phone numbers: skip the read-back when both agree on the full length, about 1 second in place of 6. Names: ask about the letter they differ on, then read back: 8.5 saved wrong per 100 against 14.7, in the same time. Codes: no gain shown with sound; there, read blurred letters back with a word (`read_words=BLURRED`).
2. **Count how often the second one is late** (`result.second == "missed"`). The agent then just reads back, so the gain is lost with nothing to show for it.
3. **Get HD voice on the line, and look callers up in your own records.** Both help more than any wording.
4. **Check three things in any LiveKit agent:** a short "yes" that speech-to-text writes nothing for; "twice", which comes back as "why?" (ask "single or double?"); wrong read-backs copied into the main agent's history (`keep_history=False`).

**Measurements** (33 speakers kept apart from tuning unless a line says otherwise; simulated phone lines; caller behaviour assumed and adjustable; Parakeet first, Whisper base second, so other engines need their own check)
- **Whole calls, sound in and sound out.** Callers who miss one clear mistake in five, 129 names, each run both ways: 14.7 per 100 saved wrong with a read-back, 8.5 with two recognisers, about 12 seconds either way (gap 6.2, 95% interval 1.6 to 11.5). The simulator had said 16 and 9 (results/sound_vs_sim.txt). All 258 calls run again on the finished code: 15.5 against 9.3, the same gap; both runs together 6.2, interval 2.0 to 11.1 (`python -m evals.repeat`). Same people and same assumed caller, so this rules out a lucky run, not a lucky set of voices. The same with 44 codes: 13.6 against 11.4, which could be chance (interval from 9.8 fewer to 4.9 more), 0.7 s longer. Callers who notice everything, 144 calls: 142 right, 2 given up, none saved wrong; there the second one saves 5.1 s on numbers, nothing on names, and costs 2.7 s on codes.
- **A word for blurred letters** ("V as in Virginia", for B C D E G P T V Z F S M N). The same 44 codes with sound, one recogniser: 6 saved wrong with plain letters, 2 with words (gap 9.1 per 100, interval 2.1 to 17.5), given up 0 against 3, 3.7 s longer. With two recognisers: 5 against 3, not a clear gain. Simulated names: 17 to 12 with one recogniser, 10 to 7 with two, 3 to 5 s longer (results/words_back_held.txt). **All of it rests on one assumption**: a caller notices a wrong word as easily as any clear mistake, where a wrong letter that sounds alike is noticed 60% as often. Off by default.
- **Late second recogniser.** 12 calls at once on 4 cores: 13.2 wrong against 14.7, the gain gone. 4 at once: never late. One that streams (Kroko) had its text ready when the turn ended: 32 calls, longest wait 0.3 s, 31 right, 1 given up.
- **Numbers.** Agreed 107 of 117, all right; mostly short, so 82 of ten digits were joined from recordings of one person each, 36 of them held-out people: agreed on 66, all right (at least 94.5 in 100); on a noisy line 59, one wrong (results/ten_digits.txt). Over all speakers 256 of 256 agreed numbers were right.
- **Names, simulated callers.** 10 wrong per 100 against 17 (gap 6.4, interval 3.1 to 9.9). Holds on a noisy line (22 against 29), with another second recogniser and with the order swapped. On HD the gain is too small to call.
- **Codes, simulated callers.** 10 wrong per 100 against 20, about 1 second longer. Whole calls did not confirm it (first point), so treat it as open. A code with a letter that rhymes with B always gets a read-back: both write V as B or D, and 5 of 53 such agreed codes were wrong. That rule was chosen after seeing these speakers, so this is not a clean test.
- **HD.** Names right at the first hearing: 72% on a phone line, 87% on HD. With a plain read-back 6 wrong per 100 against 17.
- **Records.** 3 wrong per 100 in 3 seconds for callers among 1,000 records; 19 for callers who aren't.
- **One recogniser.** A read-back cuts wrong names from 28 to 17 per 100 for about 8 seconds, if callers notice 80% of mistakes. Asking about the letters it is unsure of, the idea I started with, did not beat that. With a common-name list and a read-back together: 10 per 100, 13 seconds, but only when callers repeat the word offered.
- **Words** (synthetic voices). "Twice" was understood 3 times in 10, "double" 9 in 10. Example words written right out of 104: the ones picked here 96, first names 83, NATO 78. The word has to do all the work: for B, D, E, P, V and Z the letter in "B as in ..." was written right 20 times in 564. Z has no good word: zebra 10 of 20 on new voices, zipper 8; zero 15, but that is also a digit. Boston looked better than boy at first and was not on new voices (evals/better_words.py).
- **Silence.** Nothing was written for a short "yes" 2 times in about 100 answers. The first version waited for ever.

**Use**
```python
# other_stt: a second LiveKit STT; common_names: your list of surnames; llm: your agent's LLM
from sayback.livekit_task import SayItBackTask, read_with      # LiveKit Agents 1.8+, tested on 1.9.7; also passes its tests on 1.8.0 and 1.8.13
phone = await SayItBackTask(kind="digits", length=10, policy="second+ask", second=other_stt)      # a second livekit STT, streaming or not
name = await SayItBackTask(kind="name", known=common_names, policy="second+ask", second=other_stt, reader=read_with(llm))
```
`known` can be a plain list. A name counts as agreed only when it was spelled, and a number put right halfway, or with its area code last, is always read back. `read_words=BLURRED` needs `from sayback.flow import BLURRED`.
Set `length`: when a caller pauses halfway, both recognisers agree on half a number, so without it the agent always reads back.
Silence: `quiet_wait=7.0`, `max_quiet=2` (0 turns it off). After a sound without words it asks again after 2 s.
`result.status`: confirmed (after a plain yes), agreed (two recognisers, complete value), matched, accepted or unresolved. It doesn't listen for key presses; LiveKit's GetDtmfTask does.

**A whole agent**: `example/agent.py` takes a callback number and a surname on LiveKit Inference (Deepgram Nova-3 first, AssemblyAI second) with Prometheus counters: `python -m example.agent console`. Run here only with scripted models and recognisers; it needs a LiveKit test project. The second recogniser costs about a tenth of a cent per value at list prices.

**Your own calls**: `python -m evals.my_calls calls.csv` scores your speech-to-text from a file with the columns truth and text (add a line column, G722 or PCMU, to compare HD with ordinary calls). Add a column text2 with what a second speech-to-text wrote and it shows how often the two agree and how often that was right; rows without truth then still count. That is the check to run before dropping a read-back. Nothing leaves the machine.

**Live**: `python -m evals.live 5` streams real recordings into an AgentSession with both recognisers listening (results/live.txt): 11 of 15 values taken without a read-back, all right; second recogniser 0.39 s at the median, 1.13 s at worst.

**Whole calls**: `python -m evals.calls run held second+ask digits 20`, `... report held` (prints results/calls_held.txt from the calls kept here, or from your own new ones once there are any; how each call ended is in results/calls_held.json), `... tape ID` records one to listen to. `NOTICE=0.8` makes a caller who misses mistakes, `READ_WORDS=1` reads blurred letters back with a word, `SECOND=kroko` a second recogniser that streams. Keep SLOTS low: a busy machine makes the second one late. results/calls_held_before_review.json, calls_held_ninth.json and calls_dev.json are from earlier versions of the rules. The kept calls leave out the words, because the speakers spell names, streets and phone numbers in them; your own runs keep everything.

**Rebuild the transcripts** (needed by the simulator, the held-out tables and `page.build`; left out here for the same reason, and git ignores them). After `setup.sh`, in this folder:
```bash
for c in studio hd phone phone2 poor; do for s in parakeet whisper; do python -m evals.transcribe $s $c; done; done
python -m evals.transcribe kroko phone; python -m evals.transcribe nemotron phone all 0 2      # nemotron on half the recordings
for l in hd phone poor; do for s in parakeet whisper; do python -m evals.ten_digits make $s $l; done; done
```

**Files**: `sayback/` spoken.py (words to characters), doubt.py (which character is likely wrong), flow.py (the conversation rules), livekit_task.py. `evals/` recordings, phone line, recognisers, simulator, held-out runs. `page/` builds index.html's data and clips. `results/` what each run printed. `research.md` sources, `review.md` what the reviews found. `tests/`.

**Run**: `bash setup.sh`, `. /tmp/work/v/bin/activate`, `python -m pytest -q -n 6`. `setup.sh` downloads speech models and AN4 to /tmp. Page: `python -m http.server` in this folder, then http://localhost:8000.

**Credits**
- Recordings in `clips/`: AN4, copyright Carnegie Mellon University, trimmed, joined and put through a simulated line. Free for any use with the notice in LICENSE-AN4.txt.
- Synthetic voices in `clips/live-*.mp3`: the Piper voice `en_US-libritts_r-medium`, made from [LibriTTS-R](https://openslr.org/141/), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

Private page, not shared: https://claude.ai/artifact/J1Gi8fiiNJvquZWF44MSHr

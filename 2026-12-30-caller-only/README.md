# Caller Only

An add-on for LiveKit Agents that stops a TV, a second voice or a speakerphone echo from silencing a phone agent, and the tests behind it. Built overnight, Dec 30 2026.

**Hear it.** `python3 -m http.server` in this folder, then open http://localhost:8000, press play on "Ordering a checkbook" and switch to "With the add-on".

**What was found.** In whole conversations over real LiveKit sessions with a TV on behind the caller, **none of the 18 things callers said was followed by a reply they could hear**. With the best LiveKit settings tried (voice threshold 0.95, resume after 0.5 s, a greeting that can't be stopped) 8 of 24 were, with this add-on 61 of 66 (63 and 65 of 68 in runs of earlier versions);
each side had 18 calls of up to 50 s from the same 12 callers. LiveKit's automatic gain was on, as it is by default (`results/talk-test-now.txt` for the add-on, with the final code, `results/talk-test-gain.txt` for the rest; without it 1 of 19, 11 of 27, 69 of 74: `results/talk-test.txt`). The other rooms are the same with and without the add-on, within chance: someone else talking 41 of 45 (32 of 37 as it comes), noise 43 of 45 (42 of 45), a quiet room 45 of 47 (45 of 46).
LiveKit Agents 1.8.13 gives the same picture on the same calls: 0 of 18 as it comes, 6 of 23 with its best settings, 59 of 60 with the add-on, and 45 of 46 in a quiet room (46 of 46 as it comes): `results/talk-test-1.8.13.txt`. Everything else here was run on 1.9.7.
The reply is a 3 s stand-in: this says that replies get through, not that they are right. Two things go wrong as it comes. The voice detector takes the TV for the caller, so replies are held back, or paused before their first word. And LiveKit
stops the agent for any finished line of speech-to-text, so the TV's sentences end every reply after about a second, and are taken for the caller's.
On a replay of 97 recorded calls the agent was silent for 92 to 95% of its speaking time as it comes, and 4 to 10% with the add-on, which then stopped for 56 to 61% of real interruptions (3 to 11% as it comes). On quiet calls it kept 96 to 98% of the interruptions LiveKit keeps.
Real sessions on 53 of those calls agree, with a real recogniser running: silent 15% with the add-on on calls made, 8% on calls received (`results/ears-test.txt`; 94 and 89% as it comes, `results/live-test.txt`).

## Use it
Copy `calleronly/`. Needs `livekit-agents` (1.8.0 or later: the tests pass on 1.8.0, 1.8.13 and 1.9.7) and numpy. It extends LiveKit's `VAD` and `VADStream` as LiveKit's own plugins do, which touches a few underscore names: run `tests/` again after an upgrade.

    vad = LoudVAD(inference.VAD(), live=True)            # leave live and turn_handling out first: it then changes nothing and counts in vad.held
    session = AgentSession(vad=vad, turn_handling={"interruption": {"false_interruption_timeout": 1.0}})
    vad.follow(session)                                  # and session.start(...) before vad.say
    class MyAgent(Agent):
        def stt_node(self, audio, settings): return vad.words(Agent.default.stt_node(self, vad.hush(audio), settings))
    await vad.say(session, "Hi, how can I help?")        # for anything said outright, instead of session.say

One `LoudVAD` per call. It works with the local turn detector: that one still decides when a turn is over, it just no longer waits for the TV to stop.

## How it works
While the agent speaks, what the line carries most of the time is the room. `Bar` keeps the 80th percentile of that loudness and lets a sound count only when it is 9 dB over it. It knows after 0.6 s. Sounds under the bar reach
the voice detector as silence. Speech-to-text gets silence while the agent speaks, and the last 1.2 s handed over when someone stops it. In the caller's own turn it gets the untouched line, and the door opens by itself after 4 s of voice held back.
Once someone over the bar has stopped the agent and said a word, its old sentence is over for good; otherwise LiveKit would go on with it a second later, just before the recogniser is done.
The other way round, words of theirs that the recogniser finishes in the first 2.5 s of a reply stop it, as LiveKit has it, and the whole is answered. Before that rule the add-on answered half a statement and then the other half: 9 such replies in 12 quiet calls on the callers used for choosing, now none in 36 calls without a TV (`results/again-test.txt`, `again-choose.txt`).
A finished line counts, while the agent speaks or has something to say, only if a voice was over the bar since; otherwise it goes to `vad.dropped`, or is kept for the caller's next turn if they were in it.
No voice is recognised or stored.

## Try it on your own calls
`python evals/own_calls.py CALL.wav ...` on two-channel recordings (caller left, agent right; `--swap`, `--outbound`). It lists the moments the agent would have been silent, with and without the add-on. Time it falls silent for a
real interruption is in there too.

## Known limits
- **The TV's words still get into the caller's own turn.** For 100 words the caller said, 111 of the room's were written down too (311 as it comes), and 36 of theirs were lost (27).
- **A TV can keep them waiting there.** The recogniser hears it after they stop, and doesn't finish their line: 15 times in 18 calls a caller said something again. `vad.hush(audio, turn='end')` leaves the line alone until a second after the caller was last over the bar, then goes silent: 7 repeats, 67 of 70 answered, 80 of the room's words, but 43 of theirs lost.
  The limit set beforehand was 3 more than the default, so it is off (`results/talk-test-end.txt`). `turn=True` is silent for everything under the bar: 59 of the room's, 45 lost, scored with an earlier version (`results/talk-test-gain.txt`, `results/own-turn-choose.txt`). With a TV-heavy clientele and an LLM that asks back, `'end'` is worth a try.
- **It answers the TV now and then.** 2 replies nobody asked for in 18 TV calls, none in 36 others. It was 23 before `vad.words(..., own=True)`, the default: a line in which no voice was over the bar is the room's, not a turn. The price: in 3 of 54 calls a line of the caller's own was thrown away. All got their answer in the end, since a line said twice counts as the caller's (`results/ignored-test-2.txt`, `evals/ignored.py`). That rule was added after a fault seen on these same callers (3 of 30 calls never answered, `results/talk-test-own.txt`), so it was run once more, unchanged, on other callers that no rule on words had met: 60 of 65 answered with a TV (1 of 18 as it comes), a line of the caller's own thrown away in 4 of 42 calls, all answered in the end, but 3 replies nobody asked for in 12 calls with someone on the phone nearby (`results/talk-new-callers.txt`). `own=False` gives the extra replies back.
- Taking the room's words out one by one, by the time the recogniser gives each, is no better than silencing the line (`results/single-words-choose.txt`).
- Not for `turn_detection="stt"` or realtime models: there the recogniser or the model hears the untouched line and decides. It logs a warning.
- A speech-to-text that doesn't stream needs a detector of its own: `StreamAdapter(stt=..., vad=inference.VAD())`.
- `turn=True` sends a third of a second again each time the caller speaks up, so the recogniser's own timestamps run ahead.
- **Over a loud TV the caller can't cut in at once.** With a TV 18 dB or more under them the agent stopped within a second, 12 of 12 times; at 6 dB or less 3 of 10 times, otherwise it finished its sentence first. What they had said was mostly answered either way (21 of 24; with LiveKit's best settings the TV itself ends most replies: `results/talk-more.txt`).
- After hold music or a loud TV stops, it takes about 8 s of the agent speaking until a caller at normal level can stop it.
- A TV switched on in the middle of a call (15 s in): 11 of 17 with the add-on, 4 of 13 with LiveKit's best settings and 0 of 4 as it comes of the things said after that got a reply (`results/talk-more.txt`). In the replay the agent is silent 21 to 22% of the time, as with LiveKit's own settings (33% as it comes).
- With noise it keeps 47 to 59% of real interruptions against 61 to 68%.
- A caller who talks over the very first sentence can be taken for the room, for about 5 s of the agent speaking (`tests/test_session.py` holds this down as a known hole).
- A TV as loud as the caller can't be told apart by loudness: replies still get through (36 of 39), but the caller can't cut in and the TV's words fill their turn.
- Mixed recordings, 17 test callers (and the 11 others mentioned above), no real call with a real TV. The echo test has no echo canceller in it.

## Files
- `calleronly/gate.py` the add-on. `tests/` 62 tests, two of them on recorded calls after setup; `tests/page.mjs` checks the page in a browser.
- `setup.sh` fetches recordings and models and makes the calls (about 8 min). `evals/mix.py`, `evals/hard.py` make them.
- `evals/talk.py` whole conversations in real sessions, `talks.py` adds them up, `line.py` prints one, `demo.py` makes the ones on the page. `again.py` counts what callers had to say twice. `more.py` adds up the interruptions, levels and the TV switched on, `talk_more.sh` runs them all (16 min), `ignored.py` lists the caller's lines that were thrown away. `talk_test.sh` is the shell line for one batch: six calls, about a minute; two batches at a time on 4 cores.
- `evals/own_turn.py`, `single_words.py` the caller's own turn. `evals/why.py` what still stops the agent.
- `evals/sim.py` the replay: LiveKit's rules in a loop with the gate. `evals/whole.py`, `live_test.sh`, `agree.py` the same calls in real sessions, and how far the two agree.
- `evals/final.py` the held-out callers, with intervals. `evals/lost.py` whose words the recogniser writes down.
- `evals/replay.py`, `stops.py`, `hear.py`, `words.py`, `prints.py`, `chunks.py`, `learn.py`, `plumbing.py`, `live.py`: earlier questions (filters, voice prints, lost samples); some of their results come from a first set of scenes that can't be rebuilt.
- `results/` all numbers. `final-test.*` is the first scoring; `final-test-2.*` the same calls after two small changes (floor 12 to 18 dB, memory 600 to 300 steps) made for a phone handed to a quieter person; `final-test-3.*` and `hard-test-2.*` after bug fixes, nothing tuned: what the page shows.

## Credits
- **Callers and bank employees**, in `page/*.mp3` and every test: the [Gridspace-Stanford Harper Valley speech dataset](https://github.com/cricketclub/gridspace-stanford-harper-valley) ([paper](https://arxiv.org/abs/2010.13929)), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changed here: cut, mixed over each other, put through a made-up room and a phone line, and the agent's side replaced. The same terms cover the words of theirs in `page/talk.json` and `results/`. The calls were acted for the dataset, with names and tasks handed out to the speakers.
- **The agent's voice** in `page/*.mp3`: Piper's `en_US-ljspeech-medium`, made from the public-domain [LJ Speech](https://keithito.com/LJ-Speech-Dataset/) recordings.
- **Background voices and noise in the tests**: [MS-SNSD](https://github.com/microsoft/MS-SNSD), a collection whose parts keep their own licences (ODbL, CC0, CC BY-SA and others). `setup.sh` fetches it. None of its audio is in this folder or on the page.

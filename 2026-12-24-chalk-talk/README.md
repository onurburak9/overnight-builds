# Chalk Talk (night of Dec 24, 2026)

Talk while you touch a basketball court ("he screens here, then rolls to there") and the play draws itself and runs. Behind it is a
question for any voice agent with a screen: which touch belongs to which "this", "him" and "there"?

**Answer: list the touches in order inside the user's turn and let the model sort it out. Matching them by time isn't worth building.**

## In short, for any LiveKit agent
| What I found | What to do | File |
| --- | --- | --- |
| Words said over the agent's first 3 s of speech are lost by default | count how often it happens (`TalkOver`), then try `greet()` on staging | `agent/greeting.py` |
| A tool may fire on half a sentence and keeps running when the user speaks on | wait for real quiet in tools that can't be undone | `agent/settle.py` |
| Raising `StopResponse` in a tool is recorded as an empty success | return a `ToolResult` that says it wasn't done | `agent/settle.py` |
| How often an agent answers too early in real calls is unknown | count it, for Prometheus | `agent/cutins.py` |

The quickest one to try, two lines in any agent, changes nothing in the call:
```python
from greeting import TalkOver
TalkOver(on_case=lambda c: logger.info("talked over the greeting: %s", c)).attach(session)   # before session.start
```
It needs `prometheus_port` and `prometheus_multiproc_dir` on the worker, like `CutIns` below; the log line works without them.

**With a screen:** list the touches in the turn (`agent/touches.py`), keep the turn open when someone pauses to point (`agent/hold.py`), and leave marks on the screen if the model watches it (`agent/sampler.py`).

## Try it
- The page: needs a web server (`python3 -m http.server`), then open localhost:8000. Pick a play, or touch the court and type or say your own. Published as a Claude artifact, the page can also ask Claude, only after you press the button.
- The LiveKit part: `agent/touches.py`.

```python
from touches import TouchAgent

class Coach(TouchAgent):
    pass

agent = Coach(instructions="...", describe=lambda d: f"({d['x']:.0f},{d['y']:.0f}) near {d['near']}")
agent.touches.attach(ctx.room)          # before session.start
await session.start(agent, room=ctx.room)
```
The client sends each touch as it lands, on the data topic `touch`: `{"id": "a1", "seq": 1, "t": 12.3, "x": 24, "y": 29, "near": "O5"}`.
The model then reads `he goes there [touches in order: #1 (33,17) near O5; #2 (25,8)]`. The saved transcript stays clean.

## Talk to it for real (live/)
```
pip install "livekit-agents==1.9.7" livekit-api aiohttp
export LIVEKIT_URL=... LIVEKIT_API_KEY=... LIVEKIT_API_SECRET=...
python live/run.py        # --hold 0 for LiveKit's own turn timing; open http://localhost:8090 in Chrome, press Start, touch and talk
```
One command runs the page and the agent: your microphone, LiveKit, a real speech-to-text and model through LiveKit Inference (`--stt`, `--llm`, `--tts` to change them). The model draws with a `draw_play` tool, and the next turn starts from where the play left everyone. It costs money on your LiveKit project while it is open, so the session and its room close after 10 minutes (`--minutes`), when you close the tab, or when the model keeps failing. Tested end to end in headless Chrome on a local LiveKit server with a scripted ear and a fake model (`live/test_live.py`); never with a real model.

## What was measured
| | right |
| --- | --- |
| Every "he" and "here" matched, 80 unseen sentences: last touch / nearest in time / k-th word to k-th touch | 21% / 39% / 66% |
| Same, timing engine (lib/fuse.js) | 81% |
| Same, Claude with touches in order / with exact times | 96% / 100% |
| Adding exact times over 240 pairs (these 80, plus 160 with lost, stray or badly timed touches) | -1.3 points (95% -4.2 to 1.3) |
| Whole play right, exact words: rules / Claude | 39 / 75 of 80 |
| Whole play right, words through Whisper base.en (11% word errors): rules / Claude | 20 / 73 of 80 |
| Second subject, a floor plan, 40 sentences: k-th to k-th / Claude in order | 31 / 40 of 40 |

## When the model sees the screen instead (bench/screen)
| Same 80 turns | whole plays right |
| --- | --- |
| Words alone, touches lost | 22 |
| Touches listed in order (second pass, with the prompt the page and live_llm.py use) | 75 (71) |
| One picture of the board at the end, touches numbered (second pass with clearer labels) | 73 (70) |
| Same picture, no numbers | 72 |

On 40 template plays where only the order settles it: list in order 40, numbered picture 40, list with the order lost 17, picture without numbers 14 (it asked every time, and 14 of the drawings it sent along were right).

List and picture are close: two passes each gave 75 and 71 against 73 and 70. That is too few runs to separate them, though the lower picture pass was clearly behind the better list pass (results/screen.txt). On ordinary plays the numbers made no difference; they matter when order is the only clue. The pictures were sharp stills; a live model gets a compressed video frame.

LiveKit's default video sampler takes 1 frame a second while the user speaks and 0.3 in silence. `TouchSampler` (agent/sampler.py) adds two frames just after each touch. Share of turns with every touch seen, from LiveKit's own sampler on simulated turns (results/glow.txt):

| | video in step | video 0.5 s behind |
| --- | --- | --- |
| Default sampler, marks flash for 0.6 s | 25% | 25% |
| Default sampler, marks stay until the turn ends | 93% | 80% |
| TouchSampler, marks flash for 0.6 s | 99% | 59% |
| TouchSampler, marks stay | 99% | 88% |

So do both. In a real room on one machine (`agent/video_room_test.py`): 6 of 24 touches seen with flashes on the default sampler, 24 of 24 with either fix. Gemini Live Duplex drops frames that come under a second apart: use `TouchSampler(min_gap=1.0)` there and let the marks stay (96%).

## Building a play over several turns (bench/follow)
"Add to it" on the page starts a new turn from where the play left everyone. On 30 follow-ups by a separate Claude (12 add, 12 change an earlier step, 6 do both; the touched player had moved in 23), Claude got all 30 plays right from the play so far plus the new words and touches. It also got all 30 when I left out where the players stand now and described touches without naming who was near, so a strong model works that out from the play itself. A fast model may not. The page's own rules can only add steps: 9 of 30. On the page, a player touched or named right before the first pass, shot or drive starts with the ball; the scores above are the rules without that help.

## When someone stops talking to point (agent/hold.py)
"He goes to... [touch] ...there." LiveKit 1.9.7 can end the turn 0.3 s after the voice stops (0.5 s without a turn detector), so the agent answers half a sentence. `patient(log)` keeps the turn open for 2 s after a touch made in the silence:

```python
log = TouchLog(describe); log.attach(ctx.room)
agent = Coach(instructions="...", touches=log, turn_handling=patient(log))
```
- Tested with audio (synthetic speech) through LiveKit's own voice detector and turn detector (`agent/test_hold.py`; the words and the model are scripted). Without the hold the agent answered "five sets a screen for him" and then "right here". With it, it got one sentence and the touch.
- 32 real-time calls with different timings (`bench/turn/grid.py`, results/grid.txt): by default all 16 were cut. With the hold, 9 of 16 came through whole: every one where the finger landed within 0.7 s and the word followed within 1.7 s. A finger at 1.1 s or a word after 2.5 s was still cut.
- Also in a real room over WebRTC with `live/run.py` as it ships, and with `--quick 0.3` (`live/test_hold_room.py`).
- A touch made while still talking holds only when there were more touches than pointing words, so a "there" is still owed (up to 1 s before the pause). Holding for every such touch would delay about 37% of finished sentences in simulation, this rule 8% (results/before.txt). Without a spare touch, someone who pauses after touching mid-sentence still gets cut.
- **It raises LiveKit's silence before answering from 0.3 to 0.8 s, for every turn**, because the finger needs time to land. That is the price.
- **`patient(log, quick=0.3)` avoids most of it.** Only a turn that stops on an open word ("to", "the", "give", "um") waits 0.8 s; the rest go at LiveKit's normal speed (in the tests about 0.5 s instead of 0.9 s after the voice stopped). English only, and as far as the transcript shows by then: it needs the final words within about 0.4 s, or a speech-to-text that sends interims. `node bench/turn/unsure.js`: of the 80 held-out sentences (I had seen this test's totals once before the word list was final) 4% wait when finished, and 62% of the places where someone could stop to point get the wait (floor plan 8% and 60%). It misses "he screens [touch] there". Default off: use it when most turns have nothing to do with the screen.
- **Real people, 36 recorded phone calls** (`bench/turn/calls.py`, Switchboard sample): 32% (95% 23 to 39) of the pauses after which the same person went on came after an open word, against 15% (13 to 18) of turns the other side took over. So the last word is a real sign on ordinary calls too, but a weak one. Four words were dropped from the list after a first look at these calls, and stretches where both talk are left out. The calls have no touches, their times are rough and pauses under half a second are mostly unmarked, so they don't say how long to wait.
- Someone who touches after their last word also waits out the hold.
- The bundled turn detector doesn't solve this. On two clips of real people reading aloud, cut mid-sentence, it said "finished" in 44 of 61 cuts. Those are abrupt cuts, not real hesitations, and the cloud detector wasn't tested. On synthetic voices it says "finished" to almost anything, even "I would like to um", so I draw nothing from those.
- `node bench/turn/pause.js` compares settings, but its rates follow from assumed timing. Don't quote them as how often this happens. Nobody has published how often people fall silent to point at a touchscreen, so your own calls are the test: count turns where a touch lands within 2 s after the turn ended.
- **Needs livekit-agents 1.8.13 or newer.** All 62 tests of touches.py, hold.py and cutins.py pass on 1.8.13, 1.9.0 and 1.9.7 (the newest on Dec 25). Up to 1.8.11 the hold adds about 3.5 s before every answer without any error, so hold.py now refuses anything older than 1.8.13. On those versions `TouchAgent` alone still works, but earlier turns lose their touches from the history.
- It uses names LiveKit doesn't export, also to read the words so far. Pin the version and run test_hold.py and test_hold_turns.py after an upgrade. The words are English; in another language only a touch in the silence holds. Call `turn_detection.release()` before closing the session or handing off, or closing waits for the hold.

### First, see if it happens in your calls (agent/cutins.py)
Works with any LiveKit agent, touches or not, and changes nothing in the call:

```python
CutIns(on_case=lambda c: logger.info("cut in: %s", c)).attach(session)   # touches=log if you have one
```
It counts turns that were closed and then continued within 2 s, for Prometheus:
`sum(rate(voice_cut_ins_total[1d])) / sum(rate(voice_user_turns_total[1d]))`, by `answer` (had the agent begun to speak?) and `touch`. LiveKit runs each call in its own process, so give the worker `prometheus_port` and `prometheus_multiproc_dir`; its /metrics then adds these up (checked in a real worker on a local server: `agent/worker_test.py`). It is an upper bound: afterthoughts, "mm-hm" and "hello?" count too, so read some cases. Tested on synthetic speech through the same detectors in `agent/test_cutins.py`.

## If the agent answers half a sentence anyway (bench/cut, agent/settle.py)
**The final answer survives.** 74 of the held-out sentences, cut before one touched "he / here / there" and answered by a blind Claude in two steps (results/cut.txt):

| | whole plays right |
| --- | --- |
| heard in one turn | 64 of 74 |
| two user messages, no reply between | 66 |
| first half, Claude's own reply to it, second half | 64 (0.0 points, 95% -6.8 to 6.8); cut somewhere else: 67 |

So joining a cut turn with the next one isn't worth building, as long as both halves stay in the history. This used one strong model with time to think, told that each answer redraws the whole board.

**The tools don't.** On the half sentence alone Claude asked 50 times and drew at once 24 times, 10 of those with a step that was wrong or incomplete (second round: 54, 20 and 5). A drawing can be redone, a booking can't. LiveKit keeps a tool running when the user speaks on.
```python
quiet = Quiet(session)            # once, before the first turn

@function_tool
async def book(ctx: RunContext, people: int):
    if held := await quiet.settled(ctx):   # None once the user has been quiet for 1.5 s
        return held
    ...
```
- `agent/test_settle.py` (17 tests, nearly all in real time through LiveKit's own voice and turn detectors, scripted words and model, on 1.9.7 and 1.8.13), in the timings tested: without it an eager agent books "a table for" and then "four". With it, "a table for four" once.
- The 1.5 s count from when the voice stopped. A model that takes 1.4 s to call the tool pays nothing extra; a fast one makes the booking about a second later.
- **Don't raise `StopResponse` in a tool to mean "not done".** LiveKit 1.9.7 records an empty result that isn't an error, so the model can take it for a success. `settled` returns a `ToolResult` that says nothing happened.
- **What a caller says over the agent's first 3 seconds of speech is lost, by default.** While the agent speaks in the 3 s after its first word, LiveKit sends silence to the speech-to-text (or realtime model) and ignores interruptions, so that echo can't stop the greeting (`aec_warmup_duration=3.0`; the docs mention only the interruptions). In `python agent/warmup_check.py` (results/warmup.txt; LiveKit's own voice detector, a 5 s greeting), 0% of the voice got through when the user began 0.5 or 1.3 s into the greeting, 100% at 3.1 s. A sentence that crosses the 3 s mark loses its beginning.
  - The same in a real local room over WebRTC: 0% with the default, 100% with either change.
  - **Which versions:** 1.4.4 and newer. Measured the same on 1.4.4, 1.6.5, 1.8.13 and 1.9.7 (results/warmup_versions.txt); 1.4.3 doesn't have it. Outbound phone calls are spared only from 1.6.8 on: 1.6.7 and older have no exception for them (read in the source, no phone call made).
  - Once per session; a handoff doesn't restart it. Outbound phone calls (from 1.6.8), text-only output and LiveKit's own simulations are exempt, so a simulation won't show it.
  - With `aec_warmup_duration=None`, 100% got through each time and the user could interrupt, but so can any sound, echo included. In `python agent/echo_check.py` (results/echo.txt; one synthetic voice, a very quiet room at -69 dBFS) an echo at about -64 dBFS, 40 dB under the agent's own voice, was enough to cut in within 1 s; at -50 dB it went unheard. In a real local room with the loop closed (`agent/greeting_room.py`, results/greeting_room.txt; one run per case) the greeting pauses, goes on after about 2.6 s, and pauses again: at 0.7, 4.2 and 8.0 s. The default does the same once its 3 s are over (3.0 and 6.6 s). `greet()` played its 5 s without a break. From -50 dB down nothing happened. No real echo or echo canceller was tested, and a noisier line will hide more, so don't read 40 dB as a threshold.
  - **`greet(session, text)` in agent/greeting.py keeps the words and lets no sound stop the greeting.** It needs `aec_warmup_duration=None` and `discard_audio_if_uninterruptible: False`. LiveKit by itself then keeps the words but leaves them unanswered until the caller speaks again; `greet` answers them once, right after the greeting. Nobody can cut it short, so keep it brief. **Use it only where echo is removed** (a phone network or a browser usually does that; check yours). Otherwise the agent hears its own greeting and answers it. How faint is safe depends on the recogniser (`bench/echo_words.py`, results/echo_words.txt; 12 synthetic greetings, quiet room; two runs, the voices differ a little each time): with an echo 30 dB down Whisper base.en still wrote down 95 and 97% of the words and a streaming Zipformer 8 and 12%; at 40 dB 71 and 86% against 1%; at 50 dB neither. In a noisier room (-50 dBFS) 22 to 23% and 2 to 3% at 30 dB, nothing at 40. More limits in the file. Not for speech-to-speech models that detect turns themselves.
  - **`TalkOver().attach(session)` counts it first,** with LiveKit's defaults left on: `sum(rate(voice_greeting_talk_over_total[1d])) / sum(rate(voice_greetings_total[1d]))`. It needs LiveKit's local voice detector (on by default). Any voice counts, also a radio or the agent's echo. If nearly every call counts, suspect echo rather than eager callers, and don't use `greet()` yet. Echo also shows up at the same moment every time, which callers don't: 0.2 to 0.3 s into the greeting in four runs in a local room (`python agent/greeting_room.py count`, results/talk_over.txt), plus your line's delay. `voice_greeting_talk_over_after_seconds` shows that.
  - `agent/test_greeting.py`: 19 tests in real time through LiveKit's voice detector, on 1.9.7 and 1.8.13, with scripted words and model: noise over the end, endless noise, a slow transcript, a second turn, hanging up.
  - `min_words: 2` on top keeps noises from stopping the greeting, but a lone "yes" or "stop" over the agent then neither interrupts nor gets a reply (nothing in the 10 s after the greeting, checked by the outside reviewer). Not for a greeting that asks a yes or no question.
  - The same silence is sent during any uninterruptible speech (`discard_audio_if_uninterruptible`). The voice detector still hears the user, so `settled` has the model ask instead of booking.
- When a noise stops the reply and no words follow, `settled` lets the model try again after 2.5 s, so the call doesn't end in silence. A cough at the wrong moment can cost one needless question.
- A pause longer than 1.5 s still gets through. For anything expensive, read it back and get a yes; this only stops the early call.

## Things to know in LiveKit Agents 1.9.7
- Early (preemptive) replies are on by default. Writing the touches into the message in `on_user_turn_completed` throws the early reply away on every turn.
- Reading the touches only in `llm_node` keeps it, but a touch that lands after the early reply began is lost with no error. `TouchAgent` redoes the reply only in that case.
- Holding the reply until every pointing word has a touch would wait for nothing in 32 of 80 turns. A late touch is rare (2.5 to 4.5% of simulated turns), so `TouchAgent` answers first and answers again if one arrives within 1 s. It first waits half a second, because people touch before they speak: if they start talking, the touch belongs to that sentence.
- A reply that already called a tool is never redone, so a booking can't happen twice. The late touch is only added to the history. Set `redo_tools = True` when every tool is harmless to repeat, like drawing; LiveKit otherwise tells the model not to repeat calls after an interruption.
- Typed messages skip `on_user_turn_completed`. Pass `RoomOptions(text_input=TextInputOptions(text_input_cb=agent.text_input))`, or a typed turn will show the same touches again next time.
- Handing off to another `TouchAgent`? Give it the same log: `TouchAgent(..., touches=old.touches)`. A new log isn't attached to the room.
- With a speech-to-speech model that detects turns itself, `on_user_turn_completed` never runs. `RealtimeTouchAgent` sends each touch into the model's conversation as it lands instead. Checked with a fake model only.
- **The newest full-duplex models can't be told about touches this way.** In 1.9.7, GPT-Live and Gemini Live Duplex say their chat context can't change during a call. Meta's says it can, but the change only reaches the next connection, so touches would vanish with no error. `RealtimeTouchAgent` spots all three, logs an error and sends nothing. Call `RealtimeTouchAgent.check(model)` before `start()` to stop early. OpenAI Realtime and the older Gemini Live models do take it. (Read from the source, not tried live.)
- `touch_tool(log)` works for every one of these: the model calls a tool when it hears "this" or "there" and gets the touches so far, in order. It costs one tool call per turn. Tested in a real `AgentSession` with a fake model.
- An early reply that gets used keeps its own message id, so finding the message by the id from the hook fails.

## Try your own model
The page has a button that runs ten plays on a small and a standard Claude model and times them (it uses your Claude plan). For any model on LiveKit Inference, with your keys:

`python bench/live_llm.py openai/gpt-4.1-mini --n 80` prints right, asked, time to first token and time to the end. One paid request per play. Its scoring matches the Node scorer on the recorded answers; it has never made a real request.

The page and this script now say "listed after the words, in order" in the prompt; the 75 of 80 was measured with an earlier wording (bench/llm/system.txt), and a pass with this one got 71 (bench/screen/out_list2.jsonl).

`node bench/own.js plays.jsonl` scores a log copied from the page with "Copy my plays".

## Limits
No person has used it: sentences by a separate Claude, simulated touches shaped by pen and in-air pointing studies (I found no lag figures for touchscreens, and one touch and speech study of 18 people saw touch come first in only 1 of 66 one-after-the-other cases, mostly not pointing words: research.md), synthetic
voices. "Claude" was one strong model with time to think, not a fast model in a live call. The adapter ran on a local LiveKit server with a scripted ear and a fake model.

## Files
index.html, app.js, style.css: the page. lib/: tagging, timing engine, resolver, play parser and runner, prompt text. live/: the real voice version. agent/: the LiveKit adapter, `sampler.py` for models that watch the screen, `hold.py` for pauses to point, `cutins.py` to count cut-ins, `settle.py` for tools that can't be undone, `greeting.py`, `warmup_check.py`, `echo_check.py` and `greeting_room.py` for words lost in the greeting, fakes, tests, `room_test.py`,
`video_room_test.py` and `worker_test.py` (all need `livekit-server --dev --bind 127.0.0.1`). bench/: sentences, simulated speakers, model inputs and answers, scorers. bench/room/: the floor plan set. bench/turn/: pauses, the turn detector, and which words people pause on. bench/cut/: sentences answered in two halves. bench/follow/: the follow-up turns. bench/screen/: the picture tests and the frame timing. live.json: ten plays for the page's live speed test. results/: the numbers above, except the word error (printed by bench/speak.py), the split of the follow-ups (bench/follow/follow.jsonl) and the test counts.

## Tests
Page checks: copy `scripts/*.cjs` to a folder with `npm i puppeteer@23`, then run them there with `ROOT=` this folder. `node try.cjs` (13 checks at two widths) replays a first-time visitor's steps on the page; `node swipe.cjs` checks that a finger can scroll past the court and still draw. `node --test tests/*.test.mjs` (22). `pip install livekit-agents==1.9.7 pytest pytest-xdist`, then `python -m pytest -q -n 4 agent bench` (114, about 2 min), and `python -m pytest -q -n 3 live` (8, about 30 s; needs a local LiveKit server, puppeteer@23 and livekit-client@2).

## Sending touches from the web client
```ts
let seq = 0;
board.addEventListener("pointerdown", (e) => {
  const [x, y] = toCourt(e);
  const touch = { id: crypto.randomUUID(), seq: ++seq, t: performance.now() / 1000, x, y, near: nearestPlayer(x, y) };
  room.localParticipant.publishData(new TextEncoder().encode(JSON.stringify(touch)), { reliable: true, topic: "touch" });
});
```
Checked with livekit-client in a headless browser against a local server (`scripts/browser_touch.py`): three clicks arrived in order, 2 to 3 ms each.

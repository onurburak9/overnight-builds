# Research (sources opened by a sub-agent through WebFetch on Dec 24; check a figure before quoting it publicly)
Sign: negative = touch before the word starts. **Nobody seems to have published touch-minus-word times for touchscreens or mouse.** Nearest data are pen strokes and in-air pointing.

| Source | What it measured | Figures |
| --- | --- | --- |
| Oviatt, DeAngeli, Kuhn 1997, 18 adults, pen + speech on maps (https://preview.aclanthology.org/moar-dois/W97-1401.pdf) | pen vs speech | Sequential: pen first 99%, pen end to speech mean 1.4 s. Pointing words: 43% sequential, mark first, mean 1.1 s, 97% within 3 s; 27% simultaneous, of which pen first 60%, speech first 5% |
| Xiao et al. 2002, 24 children (https://www.isca-archive.org/icslp_2002/xiao02_icslp.pdf) | pen vs speech | 77% simultaneous; adults cited there 64% sequential / 36% simultaneous, about 90% consistent |
| Levelt 1985 (https://pure.mpg.de/pubman/item/item_64602_3/component/file_64788/Levelt_1985_pointing.pdf) | finger apex vs voice, in air | +53 ms (SD 114) and -14 ms (SD 100) |
| Real-estate pointing, 11 users (https://arxiv.org/pdf/1109.6361) | order | gesture first 85%, speech first 15%, no gesture 6%, several gestures 19% |
| Touch + speech network charts, 18 users (https://arxiv.org/pdf/2004.14505) | order | counter-evidence: touch first in only 1 of 66 sequential interactions, mostly not pointing words |
| Word time error (https://arxiv.org/pdf/2609.32396) | mean absolute error, clean | forced alignment 22 ms, WhisperX 37-42, Parakeet 80, Whisper 148 (about 150 ms early); 7 of 8 commercial APIs late |

Simulation in bench/gen.js: touch first 55% (mean -1.1 s, SD 0.8 derived), together 30% (-0.135, SD 0.145 derived), after 15% of speakers (+0.7 s, SD 0.5, a **guess**). Shares are interpolated from the figures above. Stray touch 5% (guess).

## LiveKit Agents (read from the 1.9.7 wheel)
- Word times live in `SpeechEvent.alternatives[0].words` (`TimedString`: start_time, end_time, confidence, start_time_offset). `UserInputTranscribedEvent` has none: override `Agent.stt_node`.
- `stt.capabilities.aligned_transcript` is "word" for Deepgram, AssemblyAI, AWS, xAI, Gladia, NVIDIA, Google (streaming), ElevenLabs realtime, Cartesia ink-whisper; "chunk" for Azure, Soniox, Speechmatics; False for OpenAI and others.

## Real phone calls (bench/turn/calls.py)
Switchboard sample shipped by NLTK (https://raw.githubusercontent.com/nltk/nltk_data/gh-pages/packages/corpora/switchboard.zip, Open Content License): 36 calls, both sides, stretches of speech with times. Read by script, nothing copied here. Times are padded by up to about a second.

## News that made this timely (https://livetok.substack.com/p/weekly-updates-dec-21st-2026)
GPT-Live-1.2 and Gemini Live Duplex 1 see a shared screen while talking; Soniox Omnio reads app state; OpenAI Skydive acts while you talk. LiveKit Agents 1.9.6, Pipecat 1.19.0.

## Speech-to-speech models and mid-call context (read from livekit-agents 1.9.7 source on Dec 24, not run live)
| Model | `mutable_chat_context` | What update_chat_ctx does during a call |
| --- | --- | --- |
| OpenAI Realtime (llm/_realtime/openai.py) | True | sends conversation.item.create and waits for the receipt (up to 5 s); asks for no reply |
| Gemini Live before Live 1 (plugins google realtime_api.py) | True | send_client_content with turn_complete=False |
| Gemini Live 1 | False | new user messages are still sent as input; it "answers realtime text" |
| GPT-Live (gpt_live.py:260) | False | has append_instructions / append_commentary / append thinking events instead (500 token cap per append) |
| Gemini Live Duplex (gemini_live_duplex.py:174) | False | nothing; takes video frames and tools |
| Meta Muse (meta.py:269, 593) | True | local copy only: "The server takes no user or assistant text items"; reaches the next connection |

## Is the greeting finding known? (checked Dec 25, 5:24 AM)
- LiveKit's own docstring says only that interruptions are ignored for `aec_warmup_duration` (3.0 by default). A comment in agent_activity.py `push_audio` says the speech-to-text and realtime model get silence instead. So it is intended, but the effect on the caller's words isn't in the docstring.
- One forum post looks similar and is not the same thing: https://community.livekit.io/t/stt-via-livekit-inference-deepgram-two-issues-on-sip-phone-calls/1487 (June 2026, 1.5.8, outbound call, warm-up set to 1.5 s). There the speech-to-text went quiet for about 3.9 s, about 4 s after the greeting had ended. Don't cite it as proof. No fix was posted.
- I did not find anyone describing this one, after a single search. That is not proof that nobody has.

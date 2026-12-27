# Double Feature

A planner for a week of films in New York. It puts every screening at five cinemas on a day board, joined to the subway timetable for each date. Pick a film and the board shows what you can still reach after it. It can also fit a wish list into the week, or build bills around dinner.

The folder also holds `voice/`: two pieces for a LiveKit agent that came out of the same work. The main one, [`cut_guard.py`](#cut_guardpy-when-the-models-reply-is-cut-off), stops a call going silent when the model's reply is cut off inside a tool call.

**Every film and showtime here is made up.** `src/sample.py` invents them. The cinemas and the subway times are real.

## Try the page

Needs Python 3, nothing to install.

```
sh src/build.sh
python3 -m http.server -d out
```

Open http://localhost:8000/?now=2026-12-26T10:00. The timetable covers December 26, 2026 to January 3, 2027, and `?now=` (New York time) opens the page as if it were that moment. Without it, the page uses today's date and says the week is over from January 4.

"Ask in your own words" stays hidden outside a Claude artifact, because it needs Claude to read the question. Pasted listings fall back to the simple reader.

For your own listing, write a file in the shape of `data/sample.json` and run `sh src/build.sh data/screenings.json`. `data/` and `out/` are ignored by git, so a real listing stays on your machine.

## What is where

| Path | What it does |
|---|---|
| `src/engine.js` | which screenings can follow each other |
| `src/week.js` | fits a wish list into the week, exactly |
| `src/ask.js` | questions in plain words: Claude turns them into constraints, this checks them and finds the plans |
| `src/paste.js` | reads a pasted cinema listing |
| `src/app.js`, `index.html` | the page |
| `src/router.py` | earliest arrival by subway (connection scan) |
| `src/profiles.py`, `stations.py` | work out `timetable/` from the MTA feed |
| `src/sample.py`, `pack.py`, `build.sh` | the made-up week, and the build |
| `src/sturdy.js` | how many bills survive late trailers and a late train |
| `timetable/` | departures between cinemas for each date, and station to cinema times |

To work out `timetable/` again: unzip https://rrgtfsfeeds.s3.amazonaws.com/gtfs_supplemented.zip into `GTFS/`, then `python3 src/profiles.py GTFS` and `python3 src/stations.py GTFS` (about 6 minutes). The dates are fixed in the code, and the feed drops dates once they pass.

## Tests

Run `sh src/build.sh` first.

| Command | Checks | Needs |
|---|---|---|
| `node --test tests/*.test.js` | planner, wish list, questions and paste reader, most of them against a plain search | Node 22 |
| `python3 tests/check_router.py GTFS` | the router against a second, different one | the MTA feed |
| `python3 tests/check_chains.py GTFS` | every pair and triple, rebuilt from the timetable | the MTA feed |
| `python3 tests/check_week.py GTFS` | every change in 40 planned weeks | the MTA feed |
| `node tests/page.js`, `node tests/monkey.js` | the page in headless Chrome; random taps | puppeteer@23 |
| `node tests/blind.js [-2] [tests/blind_standin.json]` | paste reader on made-up listings it wasn't written for | Node 22 |
| `python3 -m pytest voice` | the two voice modules | livekit-agents 1.9.7, and livekit-plugins-openai, -anthropic and -google for their part |

## Limits

- Trailer lengths, and 25 minutes for a Q&A, are guesses. Walking is the map distance times 1.3.
- No live train delays.
- The simple paste reader got 32% of screenings right on 14 fresh listings (`blind.js -2`). It is only a fallback for Claude's reading, which was tested with a stand-in and never from the live page.

## Where the data comes from

- **Subway:** worked out from the MTA's `gtfs_supplemented.zip` of December 26, 2026, obtained from an MTA server. The [MTA's terms](https://www.mta.info/developers/terms-and-conditions) allow hosting the data on your own server. They give no warranty, so nothing here is claimed to be accurate, complete or up to date. This is not licensed or endorsed by the MTA.
- **Real listings:** none are included. Before you read a cinema's site by script, check its terms: when read in December 2026, those of IFC Center, Roxy Cinema, Metrograph and Film at Lincoln Center barred automated collection. The page has a paste box for them instead.

## voice/slots.py: a caller who changes one thing

`slots.py` has no dependencies. It keeps the details a caller changes in passing ("make it eight", "skip dinner"): the model names only what changes, so nothing else can move. `agent.py` gives a LiveKit agent one tool for it, `change_request`, and an undo.

With a large model standing in as the reader, naming only the change was about as accurate as rewriting everything (100 against 98 of 102 follow-ups) and 40 to 57% shorter. So the case for it is less to write, a change to say back and safe parallel calls, not accuracy. It has never run with a live model or on a real call.

## cut_guard.py: when the model's reply is cut off

`python3 voice/cut_off.py` streams replies from a stand-in model API on this machine into a real `AgentSession` (livekit-agents 1.9.7, text only). The caller asked for 12 people on Friday:

| The model's reply | LiveKit as it comes | with CutGuard |
|---|---|---|
| tool call cut by the token limit (`finish_reason` is `length`) | nothing runs, nothing is said, no error | a spoken line |
| the same after "Let me book that." | silence after those words | a spoken line (the limit is read from the LLM's options, or set `cut_max_tokens`) |
| the stream just ends | silence, no error | asked once more, then a spoken line |
| cut, but the provider says `stop` or `tool_calls` | the tool **runs with 1 person, today** | asked once more; never runs on half a number |
| OpenAI Responses API, cut by `max_output_tokens` | nothing runs, an `error` event, the caller hears nothing | a spoken line |
| Anthropic, cut by its limit (**1,024 tokens unless you set `max_tokens`**) | the plugin raises, the caller hears nothing | a spoken line |
| Anthropic, a whole call and then a cut one | the first runs, the second is lost | neither runs, a spoken line |
| Google, limit reached with nothing said, or a call it couldn't form | 4 tries over about 4 seconds, then nothing | the same tries, then a spoken line |
| four cut replies in a row (Anthropic) | **LiveKit closes the session on the fourth** (errors count until the agent speaks) | stays open |

LiveKit Inference gives the same results as the first four rows (`python3 voice/cut_off.py gateway`). For Anthropic and Google: `python3 voice/cut_off_more.py [guard] [hangup]`.

- **Use it:** `class MyAgent(CutGuard, Agent)`, with the guard first.
- **Cost:** a tool starts only when the reply's stream has ended.
- **Still silent with the guard:** words and then a dropped connection (Anthropic), words and then a call Google couldn't form, and words cut on Gemini 4 or where no limit is known. With OpenAI or Inference and no known limit, a whole call followed by a cut one runs alone.
- **Not tried:** a real provider, a real microphone, or how often this happens in real calls.
- **Upgrades:** a test fails if a LiveKit upgrade changes today's behaviour.

`python3 voice/bad_args.py` shows what malformed arguments become. Typed tools turn "4" into 4 and "false" into False and refuse the rest. `Field(strict=True, ge=, le=)` also refuses those and holds the limits. Raw-schema tools check nothing, so "false" arrives as text that counts as true.

Related upstream issues, both open when last read: [livekit/agents 8981](https://github.com/livekit/agents/issues/8981) (chat streams drop unfinished calls) and [7448](https://github.com/livekit/agents/issues/7448) (an empty reply ends in silence).

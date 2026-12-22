# Drop In

Two questions about watching NBA games, answered from six seasons of play-by-play (2021-22 to Dec 21, 2026): is this game still a game, and which replay is worth your hour?

- **The page** (index.html): how often a lead at a given time got close again, a rule for turning a game off, a round to test yourself, and this season's replays with the quarter to start from, scores hidden.
- **The program** (ring.py): one Python file that watches live scores and tells you when to turn a game on. It never shows a score.
- **The phone version** (call.py): the same ring as a short call from a LiveKit voice agent, with no language model. Never placed a real call yet.

## Try it
```
python3 ring.py --demo        # a real 29-point comeback in 20 seconds
python3 ring.py               # tonight's games
python3 ring.py LAL           # skip the Lakers until it matters
python3 ring.py LAL --save night.jsonl            # and keep what ESPN sent (holds scores)
python3 scripts/replay_saved.py night.jsonl       # afterwards: what it said, what it missed, what it couldn't read
```
To have it phone you, read the top of call.py: it needs a LiveKit project, an outbound SIP trunk and `python3 call.py start` running.

The page needs a web server: `python3 -m http.server`, then open localhost:8000.

## Findings, on seasons the settings were not chosen on
- From halftime on, once the lead is more than the minutes left plus 7, turn it off: 89 of 1,291 such games (7%) got close again, 13 were comeback wins.
- Never turning a game on until ring.py says so catches 565 of 571 close finishes. It rings in 55% of games, and about 4 in 10 of those never get close.
- For replays, choosing which game matters. Choosing where to start adds only about 2% more drama.
- No team is worth an exception to the rule.
- Building the phone version: a LiveKit room closes about 20 seconds after the last person leaves, even with an agent waiting inside, so "I'll call you back in five" never happens unless the room is created with a longer `departure_timeout` or its caller's token carries one (server 1.14.1; a longer `empty_timeout` doesn't help). LiveKit's blog documents the same 20-second default for Cloud: https://livekit.com/blog/keep-your-agent-in-the-room-on-reconnect. `scripts/room_closes.py` times five set-ups on your own server in about a minute; not run on Cloud yet. Use a test project: agents registered without an `agent_name` get sent into its rooms. And with its default settings nobody could interrupt the agent's first 3 seconds, which lost an early "okay, got it". 
- **An idle LiveKit agent can refuse calls that arrive together.** With production defaults and 2 warm processes it was sent 5 calls at once, 19 times, and lost 44 of the 95, with no error and no retry. A second agent makes it rare. As a rule of thumb, set `num_idle_processes` to at least the largest burst you expect: an idle agent held about as many pending calls as it had warm processes, and the rest was luck. Re-sending after a second also took all of them. Repeated on a second machine with the same result (21 of 40 taken). Numbers, reason and limits: livekit-notes.md; test it with scripts/burst.py.
- Fixed rules understood 73 of 90 fresh spoken-style phrases, with no false "stop" and no unwanted call-back among the misses. They were fixed afterwards, so that number is from before the last changes.

"Close" means within 3 points in the last 3 minutes or overtime.

## Limits
ring.py has never run on a live game: ESPN's scores can't be reached from where it was built. It reads scoreboard data that ESPN doesn't document, so it can change or stop. The pop-up has not been seen on a real Mac.

## Test
- Page: `node tests/<name>.test.js` for each of the five page tests. Nothing to install.
- ring.py: `python3 -m pytest -q tests/test_ring.py`. Needs only pytest.
- call.py: `python3 -m pytest -q tests/test_call.py`. Needs `pip install "livekit-agents~=1.9"`; one test is skipped, for a phrase set that was never made.
- Data and models: `python3 -m pytest -q tests/test_core.py`. Needs the rebuild below first, because it imports scripts that read its output.

scripts/call_e2e.py runs 19 pretend calls through a real local LiveKit server (needs livekit-server v1.14.1, sherpa-onnx 1.13.8 and scipy, plus the vits-piper-en_US-libritts_r-medium and sherpa-onnx-whisper-base.en models from the k2-fsa/sherpa-onnx releases). scripts/call_phrases.py scores a phrase file. scripts/ring_replay.py measures ring.py, scripts/one_night.py plays it a whole real night over HTTP.

## Rebuild
The data scripts were written to run from /tmp/night and to keep downloads in /tmp/data. From this folder:
```
ln -s "$PWD" /tmp/night
pip install pandas pyarrow scikit-learn pytest
bash scripts/update.sh        # downloads six seasons, rebuilds most of the JSON files, runs the tests
```
scripts/favourite.py, robust.py, trivial_rule.py, shipped_leak.py, rule_seasons.py and one_night.py refresh the files they are named after.

The data is ESPN play-by-play from the sportsdataverse releases on GitHub. The JSON files here hold numbers worked out from it, including the lead through each game. Its licence and ESPN's terms were not checked (research.md).

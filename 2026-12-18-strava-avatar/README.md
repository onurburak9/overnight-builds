# Strava Avatar (night of Dec 18, 2026)

A 3D character that grows from a workout log. Strength sessions build the chest, shoulders and back; rides, runs and
hikes build the legs (or only lifting, with a switch); cardio lights the aura; long sessions widen the ring at the feet;
trips away from home add badges to a sash; steady weeks keep the flame lit. Drag the timeline, or press Play, to watch
it change week by week.

**The log here is made up.** `tools/make_sample.mjs` writes `activities.csv` from a fixed seed. The page was first built
on a private log; that log, the pictures and the audio made from it, and the notes that quoted it are not in this repo.

## Try it
`python3 -m http.server` in this folder, then open localhost:8000.
- Tap a trait to see why it has its number, which activities moved it most, and what it would take to raise it.
- Add a what-if workout and watch the traits move. Tick "Show today as a ghost" to compare any week with today.
- Read the weekly nudge: the trait that fell most in 4 weeks and what gets it back.
- Open "Ask your avatar" and type a question as you'd say it ("what would it take to get my legs to seven").
- Open "Spoken recap" and press "Hear it": 40 to 60 words written for a speech voice.

**Use your own log:** replace `activities.csv` (columns: date, sport, name, min, km, elev, kcal, re, lb, place) and set
`END` in index.html to its last day. Trips count by country only for the codes in `region()` in stats.js. Several tests
describe the made-up log, so they fail on another one. Don't commit a real log to a public repo.

## How the numbers work
Each activity adds points to traits (a 50-minute strength session is 1 point, split by muscle group from its name).
Points lose half their weight every 6 weeks. 10 is the best week in the log for that trait, so it means "as high as
you've been", not a fitness standard. The figure shows a training mix, not a body.

## Files
| File | What it does |
| --- | --- |
| index.html | the page: three.js scene, timeline, traits, what-if form |
| stats.js | the engine (plain ES module): classifier, fading traits, explanations, nudge, recap, question router |
| activities.csv, tools/make_sample.mjs | the made-up log and the script that writes it |
| test/stats.test.mjs | 60 tests: `node --test test/*.test.mjs` (Node 22, no packages) |
| test/ask_*.json | labelled questions for the router, and what speech recognisers heard when synthetic voices read them |
| voice-notes.md | what was learned about routing spoken questions and writing for a speech voice |
| tools/ask_*.mjs, ask_voice*.py, didyoumean_voice.mjs, asr_latency.py, tts_latency.py, batch.py, say.py, spk.py, export_*.mjs | the router scores and the text to speech to text round trips (the Python ones need sherpa-onnx and its models) |
| tools/backtest_route.mjs | checks "what would it take" against 8-week windows of the log |
| tools/blender_portrait.py, export_plans.mjs | the same figure in Blender: `pip install bpy==5.3.1`, then `node tools/export_plans.mjs > plans.json && python -I tools/blender_portrait.py plans.json out.png 64` |
| tools/*.cjs, check_all.sh | page checks in headless Chrome (puppeteer@23); check_all.sh runs everything |
| vendor/ | three.js 0.186.1 (MIT, licence beside it) |

Not connected to or endorsed by Strava or Fitbod; the column names and some workout names follow their exports.

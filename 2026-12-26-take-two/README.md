# Take Two

Add a few recordings of one song. The page says which place to start with, lets you hear it in another take and loop it slower (or a little faster each time round), and when you record again it says what the new take did at the place you practised. Each take is a string; a mark is a place where it waits, goes back or slows down. Two songs in one pile are told apart, a take of only part of the song is put where it belongs, and the same recording added twice is counted once. Everything runs in the browser and stays on the device. It hears timing, not wrong notes.

Private preview: https://claude.ai/artifact/WSdbB4PoX86yLFWrkh776i (opens on made-up takes of Greensleeves; tap the mark at 0:45, then Practise this spot).

In short:
- Two takes of a song played the same way both times: about four marks in five are right. Where the chords or shapes change between takes, about half.
- With three takes, tested only on made-up songs, 85% and 93% of the marks it is sure about were right, on two batches.
- Not tried yet: two real phone recordings of one song, and an iPhone.
- What made it work: price a jump back by its distance, check that notes were struck before calling a long wait a jump, and compare a short take only with the stretch it covers.

Run: `python3 -m http.server -d src 8000`, then open http://localhost:8000. The four example takes are in `src/` (`python3 eval/demo.py DIR` makes them again; it needs the guitar samples, see `eval/render.py`).

The browser tests take the page's folder as their first argument, for example `node tests/files.js src`. They need Puppeteer (`PP` can point to it, otherwise `/tmp/pp/node_modules/puppeteer`), ffmpeg, a `/tmp/shots` folder and made-up test takes in `/tmp/t`, which `eval/pairs.py` and `eval/repeats.py` write.

- `src/engine.js`: the listening. Pitch and note starts every 20 ms, a line-up that may jump back or skip, then what differs. `worker.js` runs it off the page's thread, `app.js` and `index.html` are the page.
- `tests/`: `node --test tests/engine.test.js`; the rest drive the page in a browser (`files.js` first, then `races.js`, `keep.js`, `second.js`, `since.js`, `evening.js`, `formats.js`, `climb.js`, `third.js`, `fourth.js`, `odd.js`, `csp.js` (a sandboxed frame with a strict content policy), `memory.js`, `shot.js`). `webkit.py` runs the page in WebKitGTK, the open build of Safari's engine.
- `eval/`: two independent song generators (`blind.py`, `fresh.py`), takes cut from real acoustic guitar (`guitarset.py`, `acoustic.py`; GuitarSet and vocadito are CC BY 4.0, MAESTRO is CC BY-NC-SA; none is included), separate performances (`maestro.py`, `separate.py`), pairs of real players' timing (`pairs.py`), and the scoring.

How well it does, each on material it hadn't been tuned on:

| Takes | Holds found | Restarts of 1.5 s or more named | False marks per 3 min |
|---|---|---|---|
| Real acoustic guitar (GuitarSet), one performance heard by the mic and by the pickup, each with its own drift in pace, events cut in | 38/38 | 29/30 | under 0.1 |
| The same, one take squeezed by a phone's level control | 24/25 | 21/22 | 0.4 |
| The same, with the same singing in both takes | 24/26 | 18/18 | under 0.1 |
| Singing in one take only | 24/26 | 16/18 | 0.5 |
| A different sung line in each take | 24/26 | 13/18 | 0.9 |
| Separate real performances of one piece by different pianists (MAESTRO) | 12/14 | 13/16 | 1.7, partly real differences in how they play it |
| Made-up takes, two independent generators | 136/140 | 75/87 | 0.5 |
| The same tune by three different players (not what it's for) | 37/59 | 20/52 | 3 |

**The most realistic test** (`eval/repeats.py`): in GuitarSet a guitarist often goes round the same chords twice in one recording. Those two rounds, by one player, are two real takes; three or four pieces are joined to about a minute, with waits and restarts cut in. 47 pairs from 62 accompaniments by six players, 96 minutes; 16 of the pairs had nothing cut in, and 17 of the wrong marks come from those. It is harder than the first row above:

| | Marks on the main list that were right | "Less sure" marks that were right | Planted waits on the main list, less sure, missed | Planted restarts, any length, on the main list, missed |
|---|---|---|---|---|
| Three players looked at while changing things | 47 of 64 | 5 of 18 | 23, 5, 6 | 24, 10 |
| Three players kept for the end | 50 of 84 | 5 of 10 | 23, 3, 2 | 24, 4 |

So about two marks in three are right with two takes (97 of 148), against all of them when one performance is heard twice (33 of 33, new set). It depends on how alike the player's two rounds are, going by the notes written down for them (`eval/alike.js`, a split made after seeing the results):

| Likeness of the two rounds | Right | Wrong | Wrong per 3 min |
|---|---|---|---|
| 0.90 and up: the same thing twice | 43 | 9 | 0.7 |
| 0.82 to 0.90 | 16 | 11 | 2.0 |
| 0.72 to 0.82: other chord shapes or chords | 38 | 31 | 2.5 |

Someone playing a learned song should be near the first row. No setting tried fixed the last one. What helped a little: with two takes, a wait under 0.9 s now goes to "less sure". The comparisons above are as they were, but some short waits move off the main list.

**With three takes** (48 made-up songs that nothing was tuned on, apart from one small wording rule): of the marks the page is sure about, 214 were right and 38 wrong (85%). A mark that only one of two other takes shows goes to a separate "less sure" list; there 33 were right and 27 wrong. Of the planted waits, 116 of 128 are on the sure list and 8 more on the less sure one; of the restarts, 95 of 120 and 14. Someone who goes back at the same bar in two of three takes (33 songs): both takes named in 22, one in 7, "less sure" in 4. What the page says about a practised place after a new take was right in 62 of 69 cases; most of those were places the new take played cleanly. Of 13 times it said something was still there, 4 were wrong. Two songs in one pile: told apart in 46 of 46 tries (two more pairs shared a tune).

**The final engine on 36 more made-up songs**, three takes each (18 from each generator, made at the very end, scored once): of the sure marks 142 were right and 11 wrong (93%); less sure, 13 and 14. Planted waits: 74 of 79 on the sure list, 3 less sure, 2 missed. Restarts of any length: 64, 6 and 7 of 77. The higher share of right marks may be the songs as much as the engine.

With **two takes** of real acoustic guitar not used before (cut from GuitarSet, 18 pairs, an hour): 32 of 35 waits, 19 of 19 restarts of 1.5 s or more, 1 other mark. Made-up songs are the harder test, because they loop more exactly.

**A take of only part of the song** (`eval/part.js`: a quarter, 40% or 60% of the second take, from anywhere). The longer take is now compared only with the stretch the part covers:

| | Still known as the same song, before and now | Marks right and wrong, before | now | Another song let in |
|---|---|---|---|---|
| Two real rounds by one guitarist, new cuts of recordings seen before | 27 and 33 of 48 | 48 and 20 | 49 and 7 | 0 before, 1 of 48 now |
| Made-up songs not used before | 36 and 36 of 36 | 31 and 34 | 24 and 24 | 0 |

Made-up songs loop exactly, so a part often fits another verse just as well (placed right in 23 of 36). One limit was moved after seeing the first of these rows.

How long a part has to be, on the same recordings: 10 s was known in 22 of 47 tries, 20 s in 35, 30 s in 38, 45 s in 14 of 17.

A song practised in sections (`eval/sections.js`: one whole take, one of only the first half, one of only the second) is one song in 38 of 47 tries on real guitar, 5 before; on made-up songs always. A take of another song stayed apart in all 83.

The same recording under another name, quieter, or in another format is noticed by its loudness over time: 0.985 or more counts as the same; two different takes of one song never got above 0.56 (159 pairs).

A wait that every take has can't be found by comparing. It is listed apart, as something that may be how the song goes: about one in 3 to 4 minutes, and in tests nearly always the song itself.

The slowed loop keeps each pick sharp: at half speed, on 385 picks of real acoustic guitar, as much of a pick's snap stays in its own 12 ms as in the recording (46%; a plain overlap method gives 35%).

## Credits

The example takes (`src/take1.mp3` to `take4.mp3`) use the acoustic guitar samples from [tonejs-instruments](https://github.com/nbrosowsky/tonejs-instruments) by N. Brosowsky, [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/), changed in pitch, mixed and saved as mp3. That collection lists the University of Iowa as the source of its acoustic guitar. The tune is Greensleeves, traditional, in an arrangement written for this page. No other recordings are included.

# Heads Up

<a href="https://github.com/statsbomb/open-data"><img src="https://raw.githubusercontent.com/statsbomb/open-data/master/img/SB%20-%20Icon%20Lockup%20-%20Colour%20positive.png" alt="StatsBomb" height="48"></a>

Match data: StatsBomb open data. None of it is in this folder, see [Data terms](#data-terms).

## Play it
```
node model/made_up.js
cd sample && python3 -m http.server
```
Then open http://localhost:8000. This plays on 84 made-up moments with made-up players and teams. The machine is the real one, trained on real matches, and the sections about real players are left out.

## What it is

Real soccer matches frozen as a player is about to pass. In about half the moments the second or two before the pass plays first, in real time, and then freezes. You guess who gets the ball; so does a machine that knows where everyone stands, how the ball got there and how long the passer has had it. Then the attack plays out, and you can drag players around to see the odds change. Two people can play on one phone: a secret guess each, a point for a right one and two when the machine missed it. After a wrong first guess you can ask for a hint, which puts the rule below on the pitch (its best remaining bet is right about 4 times in 10 there, against 16% for a blind guess). Or race the clock: seven seconds a guess, and whoever is picked when the bar runs out is your guess. Below the game: twelve passes it never saw coming, dartboards of where each passer surprises it, and which players are bold and still accurate.

Rounds: all matches, today's eight (the same for everyone that day), clear or murky pictures, one tournament, one team, or one player (Kroos, Messi, Modrić, Rodri, Bellingham, Bonmatí, Güler, Çalhanoğlu).

## Findings
- A rule a viewer can use: leave out anyone behind the way the passer is running, then find the pass a defender would be last to reach. It names the receiver 50% of the time (49 to 51) on 45,618 passes from matches it wasn't chosen on. Roughly the same thing, and as good: the most space for the distance, nobody behind the run (50%). Most space at any distance: 23%, within 25 yards 41%. Nearest: 32%. In a simulation with every judgement 0.3 seconds out it still gets 47%, less if long passes are harder to judge; no person has tried it. Men and women alike. More cues added nothing. It is weak on passes over 25 yards (28%) and on the game's harder moments (34%, 7.5 points a round).
- A received ball is easiest to read when it is passed on within two seconds, first-time passes included: the machine names 65 to 68% of receivers then, 62% at two to three seconds, 59% at three to five and 57% beyond. Like for like (zone, crowd, pressure, length of pass), with intervals of one to three points. The drop also shows for a machine that only sees positions, inside each passer (9 points between half a second to two and more than three), and with position, score, play pattern and sex allowed for. Right after winning the ball it is 53%, not like for like. Easy passes may just be released sooner (`results/held.txt`).
- Toni Kroos passed forward 53% of the time where the machine expected 40% from the same pictures. It is the widest gap of 117 players and shows in all 11 matches, twice as big at Euro 2024 as elsewhere. With no angle chosen at all, a completed Kroos pass gains 2.7 yards more than expected, again the most (Modrić 2.2). It is diagonals: within 30 degrees of straight ahead Kroos is 9th, within 45 second to Daley Blind. Counting cut-out passes too, ter Stegen's long balls gain slightly more (`results/forward_free.txt`).
- Those forward passes arrive too: 89%, where the odds said 80%. Kroos, Blind, Verratti and ter Stegen are the only ones at least 5 points above the average player on both.
- On matches it never saw, the machine names 63% of completed open-play passes whose receiver was on camera, about 60% counting every completed pass. Nearest teammate: 32%. Safest: 43%.
- When the machine misses, a single defender sometimes explains it. Leaving one defender out makes the real pass its first pick in 60 of 194 misses; the page marks that defender. Asked of teammates who did not get the ball, the same trick works far less often (11% against 31%), though part of that is that the real receiver usually starts with better odds (`results/putoff.txt`). It says what the machine was counting, not what the player saw.
- No sign that hard-to-read teams make better chances. In 326 matches (one more was level on chances), the side that surprised the machine more in the first half (score level) had the better open-play chances after the break 48% of the time (42 to 53). Plain pass completion: 65%. Only about a fifth of the surprise gap between two sides in half a match is real, so a small effect either way could be hiding; a big advantage is ruled out.
- 63% is close to what these pictures can give. A small attention network that looks at every visible player at once names 64.5%, trees with more to learn from 63.6%, both together 64.7%. Adding how everyone moved in the second or two before the pass gives the trees half a point (0.3 to 0.8), the network nothing, and the two together 65.1%. The networks trained for ten minutes on four processor cores, so a bigger one might find a little more (`results/motion.txt`, `results/sees_all.txt`).
- How readable a player is looks like a trait: odd games against even games correlate 0.65 over 117 players.
- Rating a pass by what it is worth did not hold up, so the page doesn't.

## Run it on real matches
Read [StatsBomb's agreement](https://github.com/statsbomb/open-data) first. `sh setup.sh` then fetches their open data (about 4.3 GB) into /tmp, trains, exports and tests, in about five minutes. Serve `page/` with any static server. Private page with the real moments, not shared: https://claude.ai/artifact/ELNniPspbGXPA9QExhdyQN

- `model/data.py` passes to rows · `aim.py`, `prepare.py` who a failed pass was meant for, splits by match, weights · `train.py` odds of arriving · `check.py` the pass marks set in advance · `choose.py` whom the player picks
- `model/readable.py`, `readable_checks.py`, `readers_export.py` readability, five folds by match · `shape.py` direction and length boards · `forward.py`, `forward_free.py` who goes forward, and the checks on it · `payoff.py` do those passes arrive · `teams.py`, `teams_export.py` does it pay for teams · `thumb.py`, `thumb_checks.py` the search for a rule of thumb and the checks on it · `held.py` time on the ball, `held_players.py` the player ranking with that clock · `export.py` moments and models for the page · `runup.py` where everyone stood just before (`page/before.json`, also match data) · `sees_all.py`, `motion.py` the network and the test of movement; these need torch and aren't in `setup.sh`: `sees_all.py extract`, `motion.py`, then `sees_all.py train now 1 9`, `train before 2 10` and `report`
- `node model/made_up.js` writes `sample/`, a playable copy on invented players and moments, with the sections on real players left out. `tests/made_up.js` checks that no real name or pass is in it, when the real files are there to compare with
- `page/core.js` the same models in the browser · `page/app.js` the game and charts
- `tests/test_model.py` (17 tests) · `tests/runup.js` the run into the freeze · `tests/thumb.js` the page's rule is the tested one · `tests/hint.js` the hint gives nothing away about who got it · `tests/pair.js` two players on one phone · `tests/clock.js` rounds against the clock · `tests/sideways.js` a phone held sideways · `tests/putoff.js` how special the marked defender is · with puppeteer 23: `tests/edges.js` interruptions, reloads and the keyboard · `tests/drag.js` a real drag in every moment · `tests/desktop.js` the side-by-side view, the reasons given for each miss and the summary · `tests/browser.js` full rounds at three widths · `every_moment.js` all moments, played three ways · `board.js` your own board after 40 moments · `crowd.js` players on top of each other · `labels.js` numbers covering each other · `sheets.js` pictures for a blind guess

Most tests read the real moments in `page/`, so run `setup.sh` before them. `tests/made_up.js` needs only `sample/` and puppeteer.

## Data terms
[StatsBomb's agreement](https://github.com/statsbomb/open-data/blob/master/LICENSE.pdf) allows sharing analysis with credit and their logo. It forbids passing on the data (1.2.1) and using the data or analysis made from it commercially (1.2.2).

- **Left out, rebuilt by `setup.sh`:** the real moments (`page/moments.json`, `page/before.json`), the match table (`page/teams.json`), and the tables on named players (`page/readers.json`, `results/readable_adjusted.csv`, and `forward`, `shape`, `payoff`, `readable_checks` and `held_players` in `results/`). `.gitignore` keeps them from being committed by accident.
- **Kept:** the findings above, summary results, and `page/models.json`, the trained machine. It holds split points and averages over at least 100 cases each, and no passes, names or matches.

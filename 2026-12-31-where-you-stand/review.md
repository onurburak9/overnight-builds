# Reviews

Written during the night. `progress.md` and "the Queue" are the run notes, which are not in this repo.

## Blind test, 11:45 PM (two readers, pictures only, compass shown)
Middle miss 52 m over 20 rounds, 18 within 500 m. Drawing faults named there were fixed the same hour. Still to do: repeat without the compass.

## Clue sentences against pictures, 11:58 PM (one reader, 49 sentences)
39 true, 8 misleading, 2 false. Causes: "spur" and "draw" said too readily; "nothing rises above eye level" too absolute; "on a top" when the ground still rises a little; water named that can't be made out.

## Outside review, 11:59 PM
Strong, honest, not ready. High: 1 phone can't look up; 2 the answer is lost on reload or tab change; 3 second look opens off screen on a phone; 4 tilt carries into the next round;
5 contour interval and line key never stated; 6 declination missing; 7 directions given with no way to find them when the compass is off, map can't be turned without it; 8 water clue can name the wrong lake;
9 "Close enough to walk on" is bad advice at 300 m. Medium: 10 a chosen area loops between two rounds when used up; 11 last clue darkens the whole map, crossed-out squares stay on;
12 turned map loses its corners; 13 failed loads are dead ends; 14 slow on a slow phone (front view sharp at 5.8 s, clues 9.3 s after checking). Also: points worked out and never shown, compass use never shown.

## Blind test without a compass, 12:27 AM (two readers, pictures only, random starting direction)
20 rounds, middle miss 70 m, 14 within 300 m, 15 within 500 m (line: 800 m and half). Two cold rounds missed by more than 2 km. Said "within 100 m": right 9 of 11. Said "within 300 m": right 3 of 7.
Named there and fixed: big lakes left white on the map, ponds hanging on slopes, trees cut at strip edges, a contour line in the sea.

## Clue sentences, four different samples of 16 rounds, strict reader
Midnight: 39 of 49 true. 12:30: 33 of 47. 12:45: 38 of 46. 12:53: 37 of 49. Then the rules for crests, water, saddles and spurs were made stricter; see below for the last one.

## Newcomer plays two walks, 12:46 AM
Misses 19 to 66 m at all eight stops. Ten faults; fixed: dry streambeds never mentioned, leg text off screen on a phone, later pins lost when going back, stray Start label, cross-outs and compass lost on a tab change, walk not framed at the end,
flag over its own name, no cross for keyboard users, good stops not explained. Left: near peaks cut off above the view until you look up.

## Clue sentences after the stricter rules, 12:58 AM
39 of 47 true, 7 misleading, 0 false, 1 can't tell. Still misleading: a second open side not mentioned (01.2), water that is only slivers (02.2), a weak spur (03.1), directions on the edge between two of the eight (10.1, 10.4, 13.2).

## Code review, 1:00 AM
Eight confirmed bugs, all fixed. The big one: walking times were too long on about half the legs (rounding in clues.js walk), up to 1.9 times. Rounds and walks rebuilt; tests/walk_time.js now checks 20,808 times against a plain slow method.
All walk figures from before 1:02 AM came from the faulty times.

## Clue sentences after the new wording, 1:25 AM (two fresh readers, 32 rounds)
83 of 91 true, 7 misleading, 0 false, 1 can't tell (summit above the top of the picture). Misleading: five slope directions a little off what the eye picks as downhill, one draw that is really one wall of a valley, one pair of peaks within a degree named as one.

## Third set of clue sentences, 1:50 AM (one fresh reader, 47 sentences)
43 true, 3 misleading, 1 called false. The false one is a spur on Mount Diablo, drawn in cloud; the elevation says the ground drops 114 m and 94 m on its two sides within 240 m, so the sentence stays.

## Blind test without a compass, 1:45 AM (three readers, 29 rounds)
Middle miss 120 m, 21 within 300 m, 23 within 500 m. Nobody took a look-alike for the real place: small shapes and tree patches were enough. So the look-alike costs a program that sees only big shapes, not yet a careful person. Results in results/blind_bare_new.json.

## Newcomer and code reviews, 1:45 and 1:52 AM
See the 1:17 AM run in progress.md. tests/edges.js holds one check for each bug.

## Outside review and code review, 2:24 AM (two fresh reviewers)
Product: "not as it stands", four blockers: the answer can be off screen, routes over cliffs, a right answer told it is wrong, sun in cloud. All four fixed, and eleven lesser points except one: labels over lakes near the start flag.
Code: 3 high, 9 medium, 4 low, all reproduced. All fixed; tests/edges2.js has a check for most. Wording fixed: three AI readers did not "see through" every look-alike, 4 of 11 missed by over 500 m.

## Newcomer on a phone and clue sentences on the new rounds, 2:55 AM
Eight points, two high (a low tap also pressed the bar; the bar hid the pin). Fixed: 1, 2, 4, 5, 6, 7 and most of 3 and 8. Left: see the Queue.
Clue sentences: 39 of 49 true, 6 misleading, 1 false, 3 can't tell.

## Second newcomer on a phone, 3:30 AM
High: pin hidden after checking; decisive facts below the fold. Medium: scrolling trapped by two large canvases, old comparison after moving the pin, page jump, a clue's map out of sight, second round too hard. Fixed: all of these. Left: the compass goes off on each new place (on purpose), and a wrong warm-up answer explains itself only for the commonest mix-ups.

## Instructor on planned walks and code review, 3:44 AM
Instructor: 4 high, 2 medium, 2 low; verdict "a good idea and a sound map exercise, but I would not teach from it until 1 to 4 are fixed". Code: 2 medium, 4 low. All fixed the same run, with checks in tests/plan.js and tests/phone.js.

## Second instructor, 3:57 AM
Five walks. One high (an edge past the end not told), four medium, two low. Fixed all but the 5-minute rounding. Verdict: "good map practice, but fix the overshoot warning before anyone relies on it".

## Two instructors on walks by trail and a code review, 4:32 and 4:39 AM
First instructor: 7 high (missed junction, one compass word for bending trails, a start in a lake, a wrong too-far sign). Code: 7 bugs confirmed with counts, 2 smaller. Second instructor after the fixes: turn sides and directions agree with the maps; 4 high left (two trail bends called unmarked, a lake never mentioned, its shore not used as a stop line). All of these fixed; what is left is in progress.md. 
## Third instructor, six new walks, 4:55 AM
110 sentences checked on five walks (the sixth had no trail walk): 96 true, 11 misleading, 3 false. Turn sides, directions and minutes all held. The three false ones and most of the misleading ones were fixed straight after; not read again since.

## Three readers on planned walks, 5:30 to 5:45 AM
Eight walks: about 260 sentences, 238 true, 18 misleading, 4 false. Worst: climb far too low on two walks, a trail left that was called a trail crossed, other trails crossed without a word. Fixed.
Five other walks after those fixes: 145 sentences, 137 true, 4 misleading, 4 false. All crossings told. The two wrong "past the end" lines were fixed after it. Left: see progress.md.

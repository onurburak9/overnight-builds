# Review 1 (a sub-agent with only the plan and the code, 11:55 PM)
Fixed, each with a check in scripts/session.js or tests/read.test.js:
1. High: the first finished drawing could still be drawn on (`open` was 0). 2. High: upside-down poses got a false "the other way" (angles now wrap; no torso or lean note past 100 degrees). 3. High: a figure turned 20 degrees too far was called measured-clean (a push now has a limit and its own words).
4. High: saved drawings couldn't be reached after a reload ("Your drawings" button). 5. A second marking wiped the first. 6. "No clock" lost its time on pause. 7. Paper mode's timer outlived its session. 8. Changing the session, or Start over, lost work. 9. Notes below the fold on a phone.
10. The two notes could contradict each other. 11. Eraser stayed on. 12. Full storage was silent.
Its biggest wish, built: after a class, a wall of every drawing beside its pose, and you choose which to mark.
Not covered by it: pen pressure, real paper photos, resize during a stroke.

# Review 2 (a sub-agent with only the plan and the code, 12:50 AM, after photos, page sorting and offered dots)
Verdict: not accepted as it stood; four high findings. Fixed, each with a check in scripts/session.js unless noted:
1. High: "Wrong pose?" deleted the drawing first. Now every match is shown before anything is saved ("Keep these 5"), drawings swap by touch, and a removed drawing can be put back.
2. High: full storage lost a whole sorted class and said it worked. Drawings are saved first; the poses go on waiting if that fails.
3. High: every pose was filled even by drawings that didn't fit. Under a likeness of 1.0 a drawing is left unplaced, 1.0 to 1.1 is marked "Not sure" (71 right pairs, 284 wrong ones, development half: 1.0 keeps 99% of right, 8% of wrong; 1.1 keeps 92% and 0%).
4. High: on a phone, dragging dot 1 moved dot 2. The nearest dot is taken now.
5, 6, 7. The match step replaces the backwards question, an old page is dropped when a new session starts, drawings without a pose are shown and counted, limits raised to 30 waiting poses and 200 photos.
8. Cancelling a photo mid-class restarted the class. 9. A late message overwrote the instruction. 10. Phone on its side: the sheet was 45 px high while reading, now about 240 (scripts/land.js). 11. Dots stay on the sheet; the feet button is a toggle (not checked by a script). 12. "Use the whole picture" leads when no sheet is found; any brought-in picture can be removed.
Done after: photos moved to IndexedDB (200 before the oldest goes, still without a word). Not covered: a real camera photo, a touch device, a stylus.

# Review 3 (a sub-agent with only the plan and the code, 1:39 AM, real clicks and touches at three sizes)
Verdict: "Yes, I'd use it before a session", with three high findings to fix first. Fixed, each with a check in scripts/session.js (part 4) or tests/read.test.js unless noted:
1. High: a double tap on "Keep these" also pressed "Clear the poses" underneath. The second half of a double press is now ignored when another button has taken the first one's place, and clearing can be undone. 2. High: a double press on "Straighten it" cancelled the import. 3. High: opening "Your drawings" mid-class ended the class ("Back to the class" now leads there).
4. A double press on "I'm done" skipped the reading. 5. The squashed "First try" picture is gone: "See both tries" puts the last try and this one side by side at full size. 6. Leaving paper mode started the clock. 7. A drawing can be left out of a match. 8. An empty pose can be touched first. 9. A tablet held upright stacks the figure over the sheet (looked at, no check). 10. Phone notes open at the top, and a swipe over the finished drawing scrolls (swipe not checked).
11. "I don't see feet": a drawing that ends at the ankle, or a stick figure with short legs, was wrongly called footless 7 times in 112; now 1.
12. Notes: upside-down poses get no standing words, flat torsos are called flat, lean and torso are never praised and faulted side by side, limbs say which way to swing, shoulders touched in the other order are sorted out.
13. The screen is asked to stay on while the clock runs (a phone can't be tried here).
Its biggest wish, built: a second try says what became of last time's note ("Last time the lean was off. It's there now.").

# Review 4 (a sub-agent with only the plan and the code, 2:35 AM, after the spoken clock, drawing from memory, 16 poses and the clothes)
Verdict: "Yes for on-screen practice; for a paper class, only after 1 and 2 are fixed." Fixed, each with a check in scripts/review4.js unless noted:
1. High: a paper class ran on, talking and counting poses, behind "Your drawings". 2. Space after "Pencils down" added poses that were never drawn. 3. Drawing from memory on real paper with the sheet empty: another figure came back; now the same one stays, with "Same pose again".
4. Looking at a photo mid-drawing and then "Never mind" lost the drawing's place and the clock. 5. A file that wasn't a picture saved the drawing twice. 6. A removed memory photo came back as an ordinary pose. 7. Space after "I've seen enough" ended the pose. 8. A line begun just before the figure goes now carries on. 9. The voice can be switched while the clock runs.
10. Pits and broken facets at raised shoulders: bone weights evened out (build/dress.js) and the chest and shoulders smoothed after posing (figure.js). They were there before the clothes. The first version moved the landmarks and clean drawings left alone fell from 94 to 89%; the landmarks are now carried by the bare body and the numbers are back (tests/figure.test.js).
Left: small dark marks that are finger shadows; none of the new poses counts as held, so they show under Soccer, Basketball, Other sports and All.

# Real photos (3:20 AM run; not a sub-agent: 140 photos by other people, see bench/real.md)
1. Paper that curls was missed: its sides bow off the straight line by a spot or two. The edge check now follows a smooth bow (photo.js, sides). 2. Paper no brighter than its table was missed: the tint counts now, with the light taken out, so a shadow is no edge.
3. High: lined or squared paper broke everything after straightening. The printing is taken off when at least six long lines run across the page (unrule). 4. High: a close photo without a table in view went in uncleaned and unsorted (closeUp, whole). 5. A crease's shadow at the rim was boxed as a drawing. 6. The dark table at the rim of a single drawing got in the way of the dots: the drawing is now cut out with some air.
Each has a test in tests/photo.test.js except 6. Left: pale paper on a pale table; a graph pad's margin line taken for its edge once; flat scans of lined paper keep their lines.

# Review 5 (a sub-agent on the photo path only, 3:50 AM)
Fixed: 1. High: shading and solid darks were wiped as if they were shadows; a dark patch that never reaches the rim now stays (test). 2. Drawn hatching and steps were taken for printed lines; printing must reach both edges and be evenly spaced (test). 5. A page set aside with "Never mind" came back later (scripts/review5.js). 6. A single drawing on its side: "Turn it" beside the corners (scripts/review5.js). 3. With a table in view and no sheet found, the page asks for the corners by hand in place of suggesting the whole picture (Photo.fills, test).
Left: 2b. Six or more evenly spaced lines drawn from edge to edge, like floorboards, still go. (4, sketchbook spreads, was done in the 4:17 run.)

# Review 6 (a sub-agent on the sketchbook spread only, 4:47 AM)
Fixed: 1. High: taking the fold off also erased a floor line or an axis through the middle of a single sheet, and cut the figure on it. A line that any stroke touches now stays (test). 2. A thick band across one sheet passes for a fold: "It's one sheet" puts the dots on the whole of it (scripts/spread.js). 3. A double press skipped the second page: its button has its own words now. 4, 5. After a turn the pages had wrong names or the wrong order. The keyboard stays on the button for the second page.
Left: a lone axis line through the middle, touching nothing, still goes when the sheet is 1.2 times as long as the line. A figure drawn across the fold comes out in pieces ("Use the whole page" is there).

# Last look (5:17 AM run, own pass)
Fixed: 1. High: a drawing squeezed to a third of its width was praised, "You pushed the spread of the legs, and it works". Squeezing turns the lines, and that passed for a push: 99 to 104 of 248 such drawings at two minutes, 13 to 16 at one. No praise for a push now when the figure's box is too narrow, and when nothing else is said the note is "Make the whole figure wider" (read.js, shape; two tests). The limit, 4.5 degrees of the box's slope, was set on the even poses, where good and pushed drawings stay under 3.7. 2. scripts/shot.js read an old note because it didn't wait for the dots.
Left: drawings at three quarters of the width are still missed half the time. A figure drawn too wide gets no note of its own.

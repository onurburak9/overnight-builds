# Life Room

A life-drawing session in a web page. A clay figure holds a real pose taken from motion capture, a timer runs, and you draw it on the sheet beside it or on paper. Afterwards you touch a few points on your drawing and get one thing that held and one thing to try. Draw the same pose again and it says what became of last time's note.

## Try it
- Open `index.html` through any small web server (`python3 -m http.server` in this folder). It needs no network after loading, apart from one font.
- **On paper:** a phone starts this way; elsewhere press "I'm drawing on paper" and pick "Warm-up: 5 × 30 s", prop the phone up and draw all five on one sheet. At the end, add one photo of the page: it is straightened, cut into its drawings, and each is put beside its pose for you to agree to.
- **Eyes on the paper:** "Say the time aloud" calls the lengths, halfway, one minute left, ten seconds, and the change of pose.
- **From memory:** look for 30 seconds, then the figure goes and you draw what stayed. It comes back when you finish.
- **On screen:** a tablet or a laptop. Finger drawing on a phone works, but the sheet is small.

## Sources and thanks
The data used in this project was obtained from mocap.cs.cmu.edu. The database was created with funding from NSF EIA-0196217. BVH conversion by B. Hahne. The figure is built from MakeHuman's base mesh, targets and rig (CC0).

## Not tried
A real person's drawing, a real phone or tablet, a stylus, and the spoken clock heard aloud. The checks run in desktop Chrome at phone, tablet and desktop sizes, with touches made by a script. Drawings and photos stay in the browser they were made in: clearing it removes them.

## Files
| File | What it does |
| --- | --- |
| `index.html`, `app.js` | the page: session, sheet, wall, photos, matching |
| `pose.js`, `figure.js`, `view.js` | the figure: skeleton, skin, camera and light |
| `read.js` | the notes: marked points against the pose, and what changed since the last try |
| `auto.js` | dots placed by program, which drawing belongs to which pose, missing feet or legs |
| `calls.js` | what the spoken clock says, and when |
| `photo.js` | finds the paper in a photo, straightens it, cleans shadows and printed lines, finds each drawing |
| `data/` | 136 poses from the CMU motion capture database, and the figure (MakeHuman base mesh, CC0) |
| `bench/` | the measurements below, one script each, and the drawings they use |
| `build/` | how the poses were picked and packed |
| `review.md`, `research.md` | six reviews with what was fixed and what was left; the sources |
| `tests/`, `scripts/session.js`, `scripts/review4.js`, `scripts/review5.js`, `scripts/spread.js` | `node --test tests/*.test.js`; the page driven in a browser in four parts; `scripts/calls.js` and `scripts/recall.js` do the same for the spoken clock and drawing from memory (all need puppeteer@23: install it in any folder and set `PUPPETEER` to its path, or put it where node finds it) |

## What was measured
No drawing here was made by a person: they come from programs or from sub-agents. That is the main limit on every number.
- Planted faults: the main one is named in 88% of 145 held-out drawings; 97% of 75 clean or deliberately pushed drawings are left alone. That half was looked at more than once. The drawings were made from an earlier version of the figure; against today's figure it's 89% and 96% (`VIEWS=./views_now.js node bench/run.js test`).
- Short poses drawn too narrow (made-up marks, half the pose's width): something is said in 93% of 266 at one minute; it was 71% before the 5:17 AM run and 50% before the note about the legs' spread. At three quarters of the width it's 50%. The same poses at full width are faulted 2 times in 266 at one minute and 13 in 266 at two (`node bench/squeeze.js test`, the half of the poses not used for tuning, though looked at before).
- 16 clumsy drawings from memory, judged by a separate "teacher": the page names something the teacher would mention in 10 (1 minute) to 14 (5 minutes) of 16. In 3 more of the short ones it says that the figure is too narrow, which the teacher wasn't asked about.
- One photo of a page: the drawing lands beside the right pose 718 of 720 times when five are matched together.
- Real photos of paper, 140 from public scanner and drawing repositories (bench/real.md): on 34 whole flat sheets the code had never seen, the paper is found in 31, up from 28 before tonight's fix, with no wrong corners and nothing claimed on ten empty tables. On the 67 used while fixing it, 33 of 47 became 43, with one wrong edge. Crumpled till receipts are found 7 times in 20.
- Made-up photos: the sheet is found in 75 to 82% (pale tables about a third), wrong corners 5 in 288; you see the corners before anything is kept.
- Lined and squared paper: before, no dots and no separate drawings on any of 48 made-up photos. Now the dots are offered on 47 of 48, and four drawings on a page are found apart on 23 of 24 (bench/ruled.js). Seen working on three real notebook pages.
- A close photo with paper to the edges is now cleaned and sorted too. Shading and solid darks stay on the page (they were wiped before). Nobody's drawing of these poses has been tried yet: the real pictures are of other things.
- Second try: the same drawing marked twice by a slightly shaky hand is called a change 5 to 13% of the time, more with shakier marks; a try that is really better is told so about 8 times in 10.
- Missing legs are noticed 9 of 14 times, missing feet only 5 of 12 (there is a button for it). Whole drawings were never called unfinished in 131.
- An open sketchbook in one photo (made-up photos, bench/spread.js): a dark fold used to cost one of the two pages, without a word, in 61 of 96. On 192 fresh ones the page now gives both pages in 130, the whole spread as one sheet in 45, still loses one in 9 (mostly grey tables) and asks for the corners by hand in 8. In 72 close, wide photos: both pages 57, whole 7, one lost 7, by hand 1 (bench/spread_close.js; four of the misses were looked at and led to a fix, so these aren't untouched). The only real photo of an open book we could find (a curled one that fills the frame) wasn't found by itself; set by hand it works.
- When a spread goes in as one sheet, the fold is taken off so that it doesn't tie the drawings together: apart in 89 of 96 with a fold (bench/fold.js); with a dark fold it was 3 of 8 before. A floor line that a figure stands on stays.
- A page of drawings that belong to other poses: each drawing is put beside a wrong pose with confidence about 1 time in 20 (bench/gate.js). You see every pair before it's kept.

# Heat Atlas (night of 2026-12-12)

Finished Dec 13, 5:17 AM run. Tests: calc 38/38, page 74/74 (jsdom). Checked in headless Chrome (Puppeteer) at 1280 px and 390 px, light and dark: no console errors, no sideways scroll; screenshots in `shots/`.

An interactive Scoville map of 58 real chili peppers, plus a heat estimator for your own hot sauce
recipes. Paste or open a Hot Sauce Tracker file (the tracker from the 2026-12-08 night) and each
recipe lands on the map beside 23 bottled sauces, from Frank's RedHot to Da Bomb.

Private preview: https://claude.ai/artifact/6SuYMjWnB8v3Td9gdHpsSt

## Try it

1. Open the preview. Hover or tap peppers on the ladder; switch "As eaten" to see heat per gram.
2. In "How hot will your sauce be?", load "Red fresno and carrot", then "Swap habanero for ghost".
3. Pin the first one as A before the swap to see how many times hotter the ghost version is.
4. Paste your tracker's JSON export to see every recipe, hottest first.
5. Under "Swap a pepper, keep the heat", pick another pepper to see how many grams give the same heat.
6. Under "Aim for a bottle", pick a sauce: a milder recipe gets grams of pepper to add, a hotter one gets grams of no-heat base to blend in.

## How it works

`sauce SHU ≈ Σ (grams × factor × pepper SHU) ÷ total grams`, where the total counts every ingredient,
salt, vinegar and kept water (brine you pour off doesn't count). Dried pods use 0.9. Fresh pods use
0.6 by default, checked against thirteen bottles whose European labels give the pepper share:

| Bottle | Pepper share | Fit |
| --- | --- | --- |
| Huy Fong Sriracha | 82.3% red jalapeño | ×0.64 |
| Tabasco | 19% tabasco pepper | ×0.48 |
| Frank's RedHot | 35% aged cayenne | ×0.03 (doesn't fit) |
| Cholula | 5% árbol and pequin (split not given, read as half each) | ×0.63 |
| Tabasco Green Jalapeño | 30% jalapeño | ×0.63 |
| Tabasco Sriracha | 42.8% red jalapeño (1,000–3,000 SHU) | ×0.90 (×0.52 at the low end) |
| Tabasco Salsa Picante | 35% red jalapeño, plus a little chili sauce of unstated share (1,000–1,800 SHU, Swedish label) | ×0.86 |
| Tabasco Habanero | 28% habanero (rated over 7,000 SHU, a floor) | ×0.13 at the floor |
| El Yucateco red habanero | 30% habanero (7,600–9,500 SHU) | ×0.15 |
| El Yucateco green habanero | 30% habanero (7,700–8,800 SHU) | ×0.15 |
| El Yucateco Caribbean habanero | 28% habanero (6,300–7,700 SHU) | ×0.13 |
| El Yucateco jalapeño | 30% green jalapeño (1,500–1,900 SHU) | ×1.26 (same maker, reads twice the other jalapeño bottles) |
| Tabasco Scorpion | 40% Trinidad Scorpion, rated 23,000–33,000 SHU; pepper read as Moruga | ×0.04 |

The scale's dry-mass definition (×0.1) reads Sriracha and Tabasco about 3 to 12 times too low. Frank's reads 15 to 20 times below the others: its peppers are a salted mash and its 450 SHU isn't a lab figure we could find, so the page keeps 0.6 and says the estimate can run high. All four habanero bottles on sale here fit near ×0.14 (Tabasco Habanero ×0.13 at its "over 7,000" floor, El Yucateco red, green and Caribbean ×0.13 to ×0.15; three share a maker), about four times below the rest, so habanero-heavy recipes (like the starter) likely read a few times high. The page says so on the estimate line and offers a box to read fresh and dried habanero-type peppers (habanero, scotch bonnet, datil, fatalii, Devil's Tongue) at that fit.

A dot plot on the page shows every fit on one log scale. A leave-one-out check hides each bottle in turn. At the page's fixed ×0.6, 6 of 13 land within 1.5 times of their published middle. Fitting one factor on the other bottles, only 1 does, because nearly half the bottles (the habanero sauces, Tabasco Scorpion and Frank's) fit low and pull the median down. Giving habanero its own factor, 10 of 13 do; the worst apart from Frank's is Tabasco Scorpion, about 14 times high, since a superhot from the same family reads lower still and the box doesn't cover it. Grouping every C. chinense pepper (habanero's species, scorpion included) also lands 10 of 13, and brings the scorpion to 3.2 times. Frank's reads 17 to 19 times high in every column. The habanero evidence is weaker than four bottles sounds: three are El Yucateco sauces with one heat source between them, and Tabasco Habanero's figure is a floor. El Yucateco's jalapeño sauce fits high (×1.26), not low, which suggests the low habanero fit isn't the maker. A HortScience lab study (vol. 43) of Yucatán habanero, reported per gram of fresh weight, found mostly 405,000–893,000 SHU, above the published range, so why sauce-maker habanero fits so low stays open.

Superhot peppers (C. chinense with a published low of 400,000 SHU or more: Red Savina, chocolate habanero, ghost and up) get a note on the estimate line when they give a quarter of the heat or more (the habanero note uses the same threshold), with a second reading at the Tabasco Scorpion fit (×0.04). It's a note and not a setting because it rests on one bottle whose scorpion type isn't named. The ghost version of the starter reads 36,576–46,593 SHU at ×0.6 and about 3,383–6,162 at the Scorpion fit. The sauce strip draws that second reading as a hatched band labelled "at bottle fits". With the habanero box on, the line also gives the plain ×0.6 reading, and the box scales dried habanero-type pods the same way as fresh.

Dried pods read about 1.5 times a fresh gram, not nine or ten. That's on purpose: the fresh factor is fitted to bottles, and the dried evidence is mixed. Cholula would read high if its chiles went in dried at 0.9, and El Yucateco chipotle reads about 5 times above its bottle. Tabasco chipotle reads at least about 4 times below: its spec sheet's 16–20% total solids (5.5–6.5% salt) caps dry chipotle at about an eighth of the bottle, against 1,500–2,500 SHU. Valentina (red label) lands on it: its Dutch label gives 15% dried chili and puya, which at 0.9 and puya's 5,000–8,000 reads 675–1,080 against its 900, but that's one bottle with a press figure, so it's a note, not a back-test row. So 0.9 sits between them.

## Files

- `src/data.js`: peppers, reference sauces and 49 sources (every row cites at least one; most two).
- `src/calc.js`: pure math: name matching, estimate, tracker import, placement among sauces, grams of pepper to reach a bottle, grams of base to dilute down to one, grams of another pepper for a same-heat swap, the 1 to 5 level.
- `src/app.js`, `src/page.html`: the page. `build.py` inlines them into `index.html`.
- `test/calc.test.js` (node, no packages) and `test/page.test.js` (jsdom).
- `shots/`: full-page screenshots at desktop (desk.jpg) and phone (phone.jpg) width, and the estimator in dark mode.
- `plan.md`, `research.md`, `review.md`, `summary-draft.md`: the night's plan, sources read, reviews and summary. The run log (`progress.md`) stays in the private preview.

## Run the tests

```
python3 build.py
node test/calc.test.js
(mkdir -p /tmp/jsd && cd /tmp/jsd && npm i jsdom@24)
NODE_PATH=/tmp/jsd/node_modules node test/page.test.js
```

## Key findings

- Onur's starter recipe (fresno with 40 g habanero) estimates 4,926–17,607 SHU at ×0.6: in the range of
  Tabasco Habanero and the El Yucateco habanero sauces; with habanero at its own bottle fit it reads 1,710–6,354, beside Sriracha and original Tabasco (a 2 of 5, just under the 3 edge). At ×0.6 it matches the tracker's own "3 of 5". The page's bottle-based 1 to 5 scale
  (1 under 1,000 SHU, 2 to 3,300, 3 to 20,000, 4 to 100,000, 5 above) also reads it as a 3; the ghost version reads 4.
- Swapping the habanero for ghost pepper makes it about 4.4 times hotter (36,576–46,593 SHU at ×0.6): past Tabasco Scorpion and El Yucateco's ghost
  habanero, still under Dawson's. At the Tabasco Scorpion fit (×0.04) it reads nearer 3,383–6,162 SHU.
- In the starter recipe the habanero is 7% of the jar and about 84% of the heat.
- A teaspoon of the starter recipe has about the heat of 17 g of fresh jalapeño, roughly 1.5–5.9 mg of capsaicinoids.
- To bring the starter recipe down to Sriracha's level you'd blend in about 1.7 kg of no-heat base, 3 times
  the jar; using about 3.7 g of habanero instead of 40 g next batch gets there too.

## Online

The tracker's server also serves this page at `/atlas` (https://hotsauce.onurburak.com/atlas and https://hotsauce.maite.dev/atlas, same login). Served there, it loads the recipes saved in the tracker on its own; opened as a file, it starts with the starter recipe and the open and paste boxes as before. After a change here, run `python3 build.py` and then `./deploy.sh` in `../2026-12-08-hot-sauce-tracker/`.

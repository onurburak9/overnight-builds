# Summary draft (night of 2026-12-12): Heat Atlas

Finished in the 5:17 AM run (Dec 13). Every number below was checked against the rendered page; tests pass (calc 38/38, page 74/74 in jsdom), and the page was checked in headless Chrome at desktop and phone width, light and dark (three layout fixes, review 12).

## What was made, and where
- Heat Atlas, a private page: https://claude.ai/artifact/6SuYMjWnB8v3Td9gdHpsSt
- 58 real chili peppers on a log Scoville ladder, filterable by species, with sourced cards.
- A heat estimator for hot sauce recipes that reads Hot Sauce Tracker files and places every recipe among 23 bottled sauces.
- GitHub couldn't take pushes in scheduled runs, so the code, tests and notes live in the artifact's files.

## Key findings
- Fresh peppers in a sauce act like about 0.6 of their listed SHU, not the 0.1 the dry-mass definition implies: Sriracha fits at ×0.64, Cholula and Tabasco Green at ×0.63, Tabasco at ×0.48, Tabasco Sriracha at ×0.90 and Tabasco Salsa Picante at ×0.86, from their European labels. Habanero doesn't: four habanero bottles (Tabasco Habanero and El Yucateco red, green and Caribbean) all fit near ×0.14, about four times lower, while the same maker's jalapeño sauce fits ×1.26, which suggests it's the habanero, not the maker, though three of the four habanero bottles share a maker and one heat source and the fourth is a floor. Tabasco Scorpion (40% Trinidad Scorpion) fits ×0.04, so superhot recipes may read many times high too. Hiding each bottle in turn: the page's ×0.6 lands 6 of 13 within 1.5 times; habanero with its own factor lands 10 of 13. Frank's RedHot reads 17 to 19 times high whichever way it's fitted.
- The starter recipe estimates 4,926–17,607 SHU at ×0.6, with Tabasco Habanero and the El Yucateco habanero sauces, which matches the tracker's own 3 of 5 (the page's bottle-based 1 to 5 scale reads it as a 3 too). The habanero is 7% of the jar and about 84% of the heat, so with habanero at its own fit it reads 1,710–6,354, beside Sriracha and original Tabasco.
- Swapping in ghost pepper makes it about 4.4 times hotter at ×0.6 (36,576–46,593 SHU, a 4 of 5), still under Dawson's. The page now warns that superhots likely read many times high: at the one superhot bottle's fit (Tabasco Scorpion, ×0.04) the ghost version sits nearer 3,383–6,162 SHU.
- To bring the starter down to Sriracha's level you'd blend in about 1.7 kg of no-heat base, or use about 3.7 g of habanero instead of 40 g next batch.

- Dried pods stay uncertain both ways: one chipotle bottle reads about 5 times high at the dried factor, another about 4 times low, and Valentina (15% dried chili and puya) lands right on its 900 SHU.

## Look at first
Load the starter recipe, pin it as A, swap to ghost, then paste a real tracker export to see every batch ranked with its 1 to 5 level. Under the result, try "Swap a pepper, keep the heat" (about 7 g of ghost replaces 40 g of habanero) and pick a milder bottle in "Aim for a bottle" to see the dilution and next-batch fix.

Then open How it works: the In short box and the dot plot show the habanero gap at a glance, and the habanero box under the estimator shows what your recipe reads at the habanero fit. When a recipe leans on habanero or superhots, the sauce strip also shows a hatched band for that reading.

## Decisions for Onur
- Whether to open a pull request with this folder in overnight-builds (needs a run that can push).
- Whether the 0.6 factor feels right against batches you've tasted, and whether habanero at its own fit (×0.14) should be the default. It's off for now. One outside review (review 8) leaned toward on: all four habanero bottles (two makers, one only a floor) read 4 to 5 times high at ×0.6. With the box on, the starter's middle (geometric, as the 1 to 5 scale reads it) is about 3,296 SHU, just under the 3-of-5 edge (3,300), so it reads 2 of 5 against your own 3, and the line also gives the plain ×0.6 reading.
- Superhots are handled as a note rather than a setting: the one superhot bottle (Tabasco Scorpion, ×0.04) is too little to change the number by default. A species-wide factor for every C. chinense pepper did as well in the leave-one-out test (10 of 13, worst 3.2 times) if you'd rather have one box for both.

## Index bullet
- Dec 12: **Heat Atlas**: a sourced Scoville map of 58 peppers with a heat estimator for Hot Sauce Tracker recipes, checked against thirteen bottles. Private artifact https://claude.ai/artifact/6SuYMjWnB8v3Td9gdHpsSt

# Batch 4 Planner (Dec 8, 2026)

A planner for the fourth batch of home lacto-fermented hot sauce. Set the pepper weight, salt
percentage and a bottle-by date, and a live bottle label works out the salt in grams, the
start-by and blend dates, the expected yield and how many 5 ml bottles it fills. Below it: a
schedule worked back from the bottle-by date, a pH safety gate, a winter recipe, a batch log
and the sources behind the numbers.

Original private artifact: https://claude.ai/artifact/NngncimBigcUpXUtq5C7Pw

## Onur's note (Dec 9)

> i am planning to do have hot sauce as a side hobby/project already did 3 times.

## Why this was picked

Hot sauce was one of Onur's three picks for a free evening (Dec 8), with three batches made so
far and the last one in October. It also rotated the shift away from voice agents (Dec 6) and
career prep (Dec 7), and could be finished by morning.

## Open it

Open `index.html` in a browser. No build step and no server; inputs and the batch log are kept
in the browser's `localStorage` only.

## What's in it

| Section | What it does |
|---|---|
| Bottle label | Salt grams for a mash (% of produce) or a brine (% of produce plus water), yield at about 85% of produce plus vinegar, 5 ml bottle count, optional xanthan at about 0.15%, start-by and blend dates |
| Schedule | Shop, start, bubbles check, taste and smell, blend and test pH, bottle and chill, worked back from the bottle-by date (default Dec 23 with a 10-day ferment, so a Dec 12 start) |
| Warnings | Flags a start date already past, a ferment shorter than the usual 3 to 4 weeks, and salt under 2% |
| pH gate | Reading at or above 4.6: not safe, add vinegar and retest. Above 3.7: add a little vinegar. 3.7 or lower: bottle and refrigerate |
| Winter recipe | 500 g total: red fresno 280, habanero 40, carrot 120, garlic 30, shallot 30, plus 12.5 g non-iodized salt |
| Batch log | Rows for batches 1 to 3 (and 4) with start date, salt %, final pH and notes, with undo on delete |

## Sources

- [SDSU Extension, How to make safe hot sauce](https://extension.sdstate.edu/how-make-safe-hot-sauce): pH must be under 4.6; test it; vinegar or lime lowers it.
- [PepperGeek, Fermented hot sauce](https://peppergeek.com/fermented-hot-sauce/): 2 to 3% salt, 3 to 4 weeks at 65 to 70°F, aim for pH 3.7 or lower, refrigerate unless under 3.3, keeps 2 to 3 months.
- [Chili Pepper Madness, Xanthan gum](https://www.chilipeppermadness.com/ingredients/xanthan-gum/): about 1/8 teaspoon per cup of sauce, roughly 0.15% by weight.

## Notes from the night

- GitHub and the shared project folder were unreachable all night, so the page shipped as a
  private artifact only. This folder is a copy of its current version, added on Dec 9.
- Not checked: how the page looks on a phone screen; the layout code has phone breakpoints but
  wasn't viewed on one.

# Hot Sauce Tracker (Dec 8, 2026)

A tracker for home lacto-fermented hot sauce. It keeps your recipes and a log of every batch in
one JSON file on your computer. Pick a recipe and a batch size, and a live bottle label works
out the salt, brine water, vinegar, expected yield and bottle count. Below it: a ferment timeline
in days from the start, a pH safety gate, the recipe list and the batch log.

The first version (on Dec 8) was a one-off planner for a fourth batch with a bottle-by date.
On Dec 10 it became a generic tracker: no batch number baked in, no calendar dates on the
page, recipes and batches you can add, edit and save to a file, and an In progress view that
follows each batch from salting to bottling.

Original private artifact (the Dec 8 planner): https://claude.ai/artifact/NngncimBigcUpXUtq5C7Pw

## Onur's notes

> i am planning to do have hot sauce as a side hobby/project already did 3 times. (Dec 9)

> It shouldnt start with Batch 4, this should be generic hot sauce batch tracker. I should have
> a way to add recipes and batch logs. It should save it as a JSON locally. It shouldn't
> mention any actual dates but just the timeline for the schedule. (Dec 10)

> SO AFTER we log a batch, how are we going to keep track when should we bottle etc? (Dec 10;
> picked in-page tracking only, no calendar file or notifications)

## Why this was picked

Hot sauce was one of Onur's three picks for a free evening (Dec 8), with three batches made so
far. It also moved the shift away from voice agents (Dec 6) and career prep (Dec 7), and could
be finished by morning.

## Open it

- **Hosted:** https://hotsauce.onurburak.com, behind a login. Data is saved on the server, so
  your phone and laptop see the same recipes and batches. `server.py` serves the page and the
  data, and `DEPLOY.md` covers the setup, deploys and the API.
- **Local:** open `index.html` in a browser. It needs no build step and no server, and saves to a
  JSON file as described below.

## Where the data lives (opened locally)

When the page is served by `server.py`, it saves to the server instead and ignores the file
options below (except Download JSON and Import JSON, which still work).

| Browser | How it saves |
|---|---|
| Chrome, Edge, other Chromium | **Save to a new JSON file** or **Open JSON file** connects the page to a file such as `hot-sauce.json`. Every change after that is written to the file. After a reload the browser asks for permission again with **Reconnect hot-sauce.json**. |
| Safari, Firefox | These can't write to a file from a page. **Download JSON** saves a copy and **Import JSON** loads one back. |

The page also keeps a working copy in the browser's `localStorage`, so a reload doesn't lose
anything before you've saved to a file. If the browser has changes that aren't in the file yet,
the page asks before it overwrites either one.

File format:

```json
{
  "app": "hot-sauce-tracker",
  "version": 1,
  "recipes": [
    {
      "id": "red-fresno-carrot", "name": "Red fresno and carrot", "method": "mash",
      "saltPct": 2.5, "waterG": 0, "vinegarMl": 60, "fermentDays": 21, "heat": 3,
      "ingredients": [{ "name": "Red fresno chiles", "grams": 280, "note": "Body and colour" }],
      "notes": "Stem, rough chop, pulse with the salt..."
    }
  ],
  "batches": [
    {
      "id": "k3j9...", "name": "Batch 1", "recipeId": "red-fresno-carrot",
      "recipeName": "Red fresno and carrot", "status": "fermenting",
      "started": "2026-12-10", "blended": "", "bottled": "",
      "sizeG": 500, "saltPct": 2.5, "fermentDays": 21, "ph": null, "notes": ""
    }
  ]
}
```

`method` is `mash` or `brine`. `waterG` only counts for brine. `status` is `fermenting`,
`blended` or `bottled`. `started`, `blended` and `bottled` are local dates (`YYYY-MM-DD`, or
`""` when not set). They exist only so the page can count days, and the page never shows them:
everything on screen is "day 9 of 21", "in 3 days" or "2 days overdue". Blank number fields are
`null`. A batch with no `status` (from an older file) is read as `bottled`. A batch keeps a copy of
`recipeName`, so it still reads correctly if the recipe is deleted later. Importing a file
checks every field, drops anything it doesn't recognise, and refuses files without a `recipes`
or `batches` list.

## What's in it

| Section | What it does |
|---|---|
| Bottle label | Scales the chosen recipe to a batch size. Shows salt (% of produce for a mash, of produce plus water for a brine), brine water, vinegar, yield at about 85% of produce plus vinegar, bottle count for any bottle size, optional xanthan at about 0.15%, and the scaled ingredient list. **Log a batch from this** fills in the batch form. |
| Schedule | Before: shop. Day 0: salt and jar. Day 3: bubbles. Ferment days minus 3: taste and smell. Ferment days: blend and test pH. The day after: bottle and chill. |
| Warnings | Flags a ferment shorter than the usual 3 to 4 weeks, salt under 2%, and a recipe with no weights |
| pH gate | 4.6 or higher: not safe, add vinegar and retest. Above 3.7: add a little vinegar. 3.7 or lower: bottle and refrigerate |
| Recipes | Add, edit, duplicate and delete (with undo). Ships with one example recipe, red fresno and carrot, which you can edit or delete. |
| In progress | One card per batch that isn't bottled yet: day N of the ferment with a progress bar, the next step and when it's due ("Taste and smell in 9 days", "Bottle and chill 2 days overdue"), the batch's own timeline with finished steps crossed out, and a pH box that runs the same safety check. **Mark blended** and **Mark bottled** move it along, with undo. Bottling without a pH reading, or at 4.6 or higher, asks first. The page only reminds you while it's open. |
| Batch log | Add, edit and delete (with undo): name, recipe, status, how many days ago it started (for one that's still going), size, salt %, ferment days, final pH, notes. Pick Bottled to record a past batch without tracking it. |

## Sources

- [SDSU Extension, How to make safe hot sauce](https://extension.sdstate.edu/how-make-safe-hot-sauce): pH must be under 4.6; test it; vinegar or lime lowers it.
- [PepperGeek, Fermented hot sauce](https://peppergeek.com/fermented-hot-sauce/): 2 to 3% salt, 3 to 4 weeks at 65 to 70°F, aim for pH 3.7 or lower, refrigerate unless under 3.3, keeps 2 to 3 months.
- [Chili Pepper Madness, Xanthan gum](https://www.chilipeppermadness.com/ingredients/xanthan-gum/): about 1/8 teaspoon per cup of sauce, roughly 0.15% by weight.

## Checked

- A second Playwright run against `server.py` on localhost (34 checks) covered: login required
  (401, with a one-second pause on a wrong password), 404 for `/.env`, `/data/...`, `/server.py`
  and `..` paths, 428/400/413/412 on bad saves with nothing written, the first run saving the
  starter recipe, quick follow-up edits saving without conflicting, the daily backup, a second
  device loading the same data, the conflict prompt and both of its choices, refresh when a tab
  comes back into view, Retry after a failed save, pushing an unsaved edit after a reload, and
  Import replacing the server data.

- A Playwright run in Chrome on `file://` covered: the seeded label numbers, scaling, brine
  salt, the day-based timeline, In progress due times (day 0, before the blend, overdue,
  after blending), mark blended, mark bottled with undo, recording a past batch, no calendar
  date anywhere in the page text, adding, editing, deleting and undoing recipes and batches, writes to a stubbed JSON file, Download, Import (and rejecting a file
  with the wrong shape), escaping of user text, persistence across a reload, and no horizontal
  scroll at 390 px.
- Not checked: the real Chrome file picker and permission prompt, which need a person to click.
  The test stubbed the picker.

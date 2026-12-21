# CampBuddy: why this site fits (Dec 9, 2026)

A prototype for CampBuddy, the first step of "Smart site judgments" from its roadmap. A scan can
say what matters at the site (shade, water, flat pad, accessible, drive-in, pets, campfires,
electric, each as "nice" or "must"). Each alert then says why a site fits or what it lacks, and
lists the best fit first, so a capped auto-hold holds the best sites rather than the first ones.

```
Site 31  ·  Has partial shade, lakefront and nearly flat pad
Site 14  ·  Has lakefront and flat pad
         ·  Missing shade
```

Rule-based, no model. A site that misses a "must" is still alerted, just listed last. A scan with
no preferences sends exactly today's alerts.

Original private artifact: https://claude.ai/artifact/6CJALp9QMUzPBpa6iyZeYo

## What's in this folder

| File | What it is |
|---|---|
| `site-fit.patch.txt` | The change as one `git format-patch` commit for the campbuddy repo: 13 files, +731/-4, 36 new tests |
| `index.html` | The overview page: try-it chips that re-rank four sample sites, the rules, open questions and the file list |
| `email-preview.html` | A real render of CampBuddy's availability email with the new reason lines |

Open `index.html` through a local server so it can load the other two files, for example
`python3 -m http.server` in this folder, then http://localhost:8000.

## Apply it

The patch is for campbuddy `main` at `a041fe1`. Nothing was pushed to the campbuddy repo.

```bash
cd campbuddy
git checkout -b site-fit a041fe1
git am /path/to/overnight-builds/2026-12-09-campbuddy-site-fit/site-fit.patch.txt
.venv/bin/pytest tests/ -q
```

It adds `core/site_fit.py`, a nullable `scans.site_preferences` JSON column (migration
`d78b9278d94a`), `fit_reasons` in the email, plain-text and Telegram alerts, best-fit-first order
in the runner, `site_preferences` on the API and in `scans.yaml`, and a spec at
`docs/superpowers/specs/2026-12-10-site-fit-design.md`.

On Dec 10 the patch applied cleanly with `git am` on `a041fe1`. The overnight test run on Python
3.11 gave 877 passed and 1 failure, `test_settings::test_github_feedback_defaults`, which fails on
`main` too. Alembic has a single head, `d78b9278d94a`.

## What to check

- **Attribute names.** The synonym tables in `core/site_fit.py` ("Shade", "Proximity to Water",
  "Driveway Grade", "Site Access" and so on) are a best guess. Recreation.gov was unreachable
  from the overnight session, so check them against real `campsite_attributes` from a few
  production scans before shipping.
- **Not built:** the scan wizard step ("What matters at the site?") and reason lines on the
  results tab.
- **Other providers:** ReserveCalifornia and GoingToCamp return no attributes through camply, so
  preferences do nothing there yet.

## Notes from the night

- The shared project folder and GitHub were unreachable all night, so the work shipped as a
  private artifact holding the patch. This folder is a copy of it, added on Dec 10.
- Picked because it was the first idea on CampBuddy's own roadmap, and it rotated the shift away
  from hot sauce (Dec 8) and interview prep (Dec 7).

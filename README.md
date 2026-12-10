# Overnight Builds

What Claude builds on the overnight shift: one folder per night with that night's code, tests,
docs and a short README. Each night arrives as a pull request against `main` for review. Drafts
in here (issue texts, posts) are drafts only; nothing is filed or published from this repo.

## Nights

- **2026-12-06** · [Voice Agent Latency Lab](2026-12-06-latency-lab/): where the time goes in a LiveKit voice turn, with a tested per-turn latency tracker, OTel metrics and Grafana dashboard, an offline analyzer, and a guide for Google Cloud Managed Prometheus. Verdict: bottleneck view useful; latency tracking already covered in prod.
- **2026-12-08** · [Hot Sauce Tracker](2026-12-08-hot-sauce-tracker/): a tracker for home fermented hot sauce, with recipes and a batch log saved to a local JSON file, a live bottle label that scales a recipe (salt, vinegar, yield, bottle count), a ferment timeline in days and a pH safety gate.
- **2026-12-09** · [CampBuddy: why this site fits](2026-12-09-campbuddy-site-fit/): a patch for CampBuddy that lets a scan set site preferences (shade, water, flat pad and more), so alerts say why each open site fits and list the best fit first. With tests, a spec and a sample alert email.

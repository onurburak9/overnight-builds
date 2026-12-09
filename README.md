# Overnight Builds

What Claude builds on the overnight shift: one folder per night with that night's code, tests,
docs and a short README. Each night arrives as a pull request against `main` for review. Drafts
in here (issue texts, posts) are drafts only; nothing is filed or published from this repo.

## Nights

- **2026-12-06** · [Voice Agent Latency Lab](2026-12-06-latency-lab/): where the time goes in a LiveKit voice turn, with a tested per-turn latency tracker, OTel metrics and Grafana dashboard, an offline analyzer, and a guide for Google Cloud Managed Prometheus. Verdict: bottleneck view useful; latency tracking already covered in prod.
- **2026-12-08** · [Batch 4 Planner](2026-12-08-batch-4-planner/): a planner for the next home hot sauce batch, with a live bottle label (salt, yield, 5 ml bottle count), a schedule worked back from a bottle-by date, a pH safety gate, a winter recipe and a batch log.

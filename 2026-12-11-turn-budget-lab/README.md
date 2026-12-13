# Turn budget lab (Dec 11, 2026)

An interactive page for the latency and cost of one voice agent turn, from the moment a person
stops talking to the moment the agent's voice starts. Set each stage with a slider (silence
detection, end of turn wait, speech to text, turn detector, model first token, first phrase,
speech first byte, network), and the page draws the turn as a timeline, simulates 2,000 turns
with jitter, and shows p50, p90 and p99.

Every number on the page is a sample assumption you can edit, not a measurement. The "Filling it
with real numbers" section shows how to load your own stage numbers (JSON or "stage value" lines)
and a PromQL example for pulling them from Prometheus.

Night 6 couldn't reach GitHub, so the work was done in a private Claude artifact and copied here
afterwards: https://claude.ai/artifact/23bVisz55ZybDY36cqhtWs

## How it relates to the Voice Agent Latency Lab (Dec 6)

[2026-12-06-latency-lab](../2026-12-06-latency-lab/) also has stage sliders and a waterfall, and
its real value is the code: a tested per-turn tracker, OTel metrics, a Grafana dashboard and an
offline analyzer. This page is page only, and goes further on the "what if" side:

- **The spread, not just one turn:** a seeded simulation with p50, p90, p99 and a histogram, and a
  presets compare strip with p50 and p90.
- **Where cutting 100 ms helps most:** cuts each stage by 100 ms and ranks the p90 gain. With
  preemptive generation on, cutting the end of turn wait barely moves p90; the model is the
  bottleneck.
- **Held turns:** a max end of turn wait and a % of turns held to it. With the sample numbers, 5%
  held turns moves p99 from about 3.2 s to about 5.0 s, so the tail is set by endpointing, not model
  speed.
- **Long calls:** the wait and the cost as the history grows (minute 1 to 30), with prompt caching.
  Sample result: without caching about $0.053 a minute at 1 minute against $0.087 at 30 minutes.
- **Cost per minute:** speech to text, model, text to speech and thrown away preemptive calls, with
  editable sample prices.
- **When the person cuts in:** barge-in detection time and how much agent audio is wasted.
- **Before and after:** "Pin this setup as A" shows the change in ms as sliders move.
- **Your settings in LiveKit:** a live `turn_handling` snippet built from the sliders, based on
  LiveKit's turn handling docs as read on Dec 12, 2026.

## Run it

Open `index.html` in a browser. No build step; settings are remembered in the browser's local
storage.

Smoke test (loads the page in jsdom, checks for script errors, p50 <= p90 <= p99, presets, the
pin A compare and the jump links):

```bash
cd test && npm install && npm test
```

## Files

| File | What |
| --- | --- |
| `index.html` | The whole lab, one file of HTML, CSS and plain JavaScript |
| `plan.md` | The night's plan, as written in the artifact |
| `progress.md` | Run by run log of the night (7 runs, 11:23 PM to 5:17 AM) |
| `test/smoke.mjs` | jsdom smoke test, added when the lab moved into this repo |

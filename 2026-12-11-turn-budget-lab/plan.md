# Overnight 2026-12-11: Turn budget lab

GITHUB UNREACHABLE tonight (no add_repo tool, gh 403). This artifact is the fallback.

## Why this project
Onur (senior SWE, voice agents on LiveKit) asked on Dec 11 for more curiosity: new tech,
voice agent POCs, and interactive data with good visualization (Walzr as inspiration).
This combines both: an interactive lab for the latency of one voice agent turn.

## What it is
A single page where you set each stage of a voice turn (endpointing silence, turn detector,
STT final, LLM time to first token, TTS time to first byte, network) and see:
1. A timeline of one turn from "user stops talking" to "agent audio starts".
2. Presets (cloud pipeline, fast pipeline, realtime speech-to-speech model).
3. Toggles: preemptive generation (start LLM on interim transcript), streaming TTS.
4. A simulated distribution (jitter per stage, 2,000 turns) with p50 / p90 / p99 and a histogram.
5. A compare strip of all presets side by side.

All numbers are sample assumptions, editable, not measurements.

## Phases
1. Plan + first working page (timeline, presets, sliders, distribution). <- run 1
2. Polish: compare strip, URL-hash presets, remember inputs, mobile check.
3. Add "interruption" view: barge-in detection time, how much agent audio is wasted.
4. Add cost-per-minute estimate beside latency (sample prices, editable).
5. Write-up section: what to measure in Prometheus to fill this with real numbers.

"""No-framework baseline: the same fakes chained with plain asyncio queues (noise floor).

Usage: python baseline_asyncio.py --mode sentence|stream --runs N [--scale K]
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import SCRIPT, Delays, Turn, block_network, ideal_first_audio_ms, ms, now, write_results  # noqa: E402


async def one_turn(d: Delays, i: int, sentence: bool) -> Turn:
    t = Turn(index=i)
    t0 = now()
    q: asyncio.Queue = asyncio.Queue()
    await asyncio.sleep(d.stt)
    t.transcript_ms = ms(now(), t0)

    async def llm():
        await asyncio.sleep(d.llm_ttft)
        for k, tok in enumerate(SCRIPT[i][1]):
            if k:
                await asyncio.sleep(d.token_gap)
            else:
                t.llm_first_token_ms = ms(now(), t0)
            await q.put(tok)
        await q.put(None)

    async def tts():
        buf = ""
        while True:
            tok = await q.get()
            if tok is not None:
                buf += tok
            if tok is None or not sentence or buf.strip()[-1:] in ".!?":
                t.tts_first_text_ms = ms(now(), t0)
                t.extra["tts_first_text"] = buf
                await asyncio.sleep(d.tts_ttfb)
                t.first_audio_ms = ms(now(), t0)
                return

    lt = asyncio.create_task(llm())
    await tts()
    await lt
    return t


async def one_run(d: Delays, sentence: bool) -> list[Turn]:
    return [await one_turn(d, i, sentence) for i in range(len(SCRIPT))]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", default="sentence", choices=["sentence", "stream"])
    ap.add_argument("--runs", type=int, default=10)
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--out")
    a = ap.parse_args()
    block_network()
    d = Delays().scaled(a.scale)
    sentence = a.mode == "sentence"
    runs = [asyncio.run(one_run(d, sentence)) for _ in range(a.runs)]
    ideal = lambda i: ideal_first_audio_ms(d, SCRIPT[i][1], wait_for_sentence=sentence)  # noqa: E731
    r = write_results(a.out or f"results/baseline_{a.mode}.json", "baseline-asyncio", "n/a", a.mode, d, runs, ideal)
    print(f"baseline {a.mode}: first audio median {r['first_audio_ms']['median']} overhead median "
          f"{r['overhead_ms']['median']} p90 {r['overhead_ms']['p90']}")


if __name__ == "__main__":
    main()

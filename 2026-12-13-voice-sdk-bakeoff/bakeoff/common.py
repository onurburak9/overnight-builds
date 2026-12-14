"""Shared script, delays, timing math and a no-network guard for the bake-off harnesses.

Pure standard library so each SDK's venv can import it.
"""
from __future__ import annotations

import json
import math
import os
import platform
import socket
import statistics
import time
from dataclasses import asdict, dataclass, field

# Five scripted user turns. Each reply is a token list; the first sentence ends early so
# "wait for a sentence" vs "stream tokens" shows up in the numbers.
SCRIPT: list[tuple[str, list[str]]] = [
    ("hi, can you hear me", ["Yes", ",", " loud", " and", " clear", ".", " How", " can", " I", " help", "?"]),
    ("what's the weather tomorrow", ["Sunny", " and", " mild", ".", " Highs", " near", " 70", "."]),
    ("should I bring a jacket", ["Maybe", " a", " light", " one", ".", " Evenings", " get", " cool", "."]),
    ("book a table for two at seven", ["Done", ",", " seven", " for", " two", ".", " Anything", " else", "?"]),
    ("no that's all thanks", ["You're", " welcome", ".", " Bye", "!"]),
]


@dataclass
class Delays:
    stt: float = 0.100        # speech end -> final transcript
    llm_ttft: float = 0.200   # request -> first token
    token_gap: float = 0.020  # between tokens
    tts_ttfb: float = 0.150   # text in -> first audio
    audio_per_token: float = 0.030  # seconds of fake audio per text token (keeps runs short)

    def scaled(self, k: float) -> "Delays":
        return Delays(*(v * k for v in asdict(self).values()))


@dataclass
class Turn:
    """Times in ms relative to t0 = scripted end of user speech."""
    index: int
    transcript_ms: float | None = None
    llm_first_token_ms: float | None = None
    tts_first_text_ms: float | None = None
    first_audio_ms: float | None = None
    extra: dict = field(default_factory=dict)


def now() -> float:
    return time.perf_counter()


def ms(t: float, t0: float) -> float:
    return round((t - t0) * 1000.0, 3)


def ideal_first_audio_ms(d: Delays, tokens: list[str], wait_for_sentence: bool, hold_tokens: int = 0) -> float:
    """What first audio would be with zero framework cost.

    wait_for_sentence: TTS starts only once the first sentence (token ending in . ! ?) is out.
    hold_tokens: extra tokens a text filter holds back before passing text on.
    """
    if wait_for_sentence:
        n = next((i for i, t in enumerate(tokens) if t.strip()[-1:] in ".!?"), len(tokens) - 1)
    else:
        n = min(hold_tokens, len(tokens) - 1)
    return round((d.stt + d.llm_ttft + n * d.token_gap + d.tts_ttfb) * 1000.0, 3)


def chunk_end_index(tokens: list[str], text: str) -> int:
    """Index of the last token of the first text chunk a TTS got (whitespace ignored).

    Used to work out how many LLM tokens a mode really waited for before the first TTS request,
    e.g. LiveKit's 20-char sentence merge sends "Sunny and mild. Highs near 70." as one chunk.
    """
    want = "".join(text.split())
    acc = ""
    for i, t in enumerate(tokens):
        acc += "".join(t.split())
        if len(acc) >= len(want):
            return i
    return len(tokens) - 1


def mode_ideal_ms(d: Delays, tokens: list[str], first_text: str | None, lookahead_tokens: int,
                  fallback: float) -> float:
    """Ideal first audio for what the mode actually did: the tokens in the first chunk TTS got,
    plus the lookahead the mode needs to confirm the chunk ended (Pipecat SENTENCE checks the next
    character; LiveKit BufferedSentenceStream waits for the next sentence to start). No lookahead
    past the last token: end of reply flushes. Zero framework cost."""
    if not first_text:
        return fallback
    n = chunk_end_index(tokens, first_text)
    if n < len(tokens) - 1:
        n = min(n + lookahead_tokens, len(tokens) - 1)
    return round((d.stt + d.llm_ttft + n * d.token_gap + d.tts_ttfb) * 1000.0, 3)


def pct(xs: list[float], p: float) -> float:
    """Nearest-rank percentile (p in 0..100)."""
    if not xs:
        raise ValueError("empty")
    s = sorted(xs)
    k = max(0, min(len(s) - 1, math.ceil(p / 100.0 * len(s)) - 1))
    return s[k]


def summarize(values: list[float]) -> dict:
    return {
        "n": len(values),
        "median": round(statistics.median(values), 3),
        "p90": round(pct(values, 90), 3),
        "min": round(min(values), 3),
        "max": round(max(values), 3),
    }


def overhead(first_audio: list[float], ideal: list[float]) -> list[float]:
    if len(first_audio) != len(ideal):
        raise ValueError("length mismatch")
    return [round(a - i, 3) for a, i in zip(first_audio, ideal)]


class NetworkBlocked(RuntimeError):
    pass


_real_connect = socket.socket.connect
_real_create = socket.create_connection


def _is_local(addr) -> bool:
    if isinstance(addr, tuple) and addr:
        host = str(addr[0])
        return host in ("127.0.0.1", "::1", "localhost") or host.startswith("127.")
    return True  # unix sockets


def block_network() -> None:
    """Fail on any outbound (non-loopback) connection: proves runs are fully offline."""
    def connect(self, addr):
        if not _is_local(addr):
            raise NetworkBlocked(f"outbound connection attempted: {addr!r}")
        return _real_connect(self, addr)

    def create_connection(addr, *a, **kw):
        if not _is_local(addr):
            raise NetworkBlocked(f"outbound connection attempted: {addr!r}")
        return _real_create(addr, *a, **kw)

    socket.socket.connect = connect  # type: ignore[method-assign]
    socket.create_connection = create_connection  # type: ignore[assignment]
    for k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY"):
        os.environ.pop(k, None)


STAGES = ("transcript_ms", "llm_first_token_ms", "tts_first_text_ms", "first_audio_ms")


def stage_summary(turns: list[Turn]) -> dict:
    """Median/p90 of each stage time (ms from speech end) across all turns of all runs."""
    out = {}
    for k in STAGES:
        xs = [getattr(t, k) for t in turns if getattr(t, k) is not None]
        if xs:
            out[k] = summarize(xs)
    return out


def write_results(path: str, sdk: str, version: str, profile: str, delays: Delays,
                  runs: list[list[Turn]], ideal_fn, notes: str = "", lookahead_tokens: int = 0) -> dict:
    turns = [t for run in runs for t in run]
    done = [t for t in turns if t.first_audio_ms is not None]
    fa = [t.first_audio_ms for t in done]
    ideal = [ideal_fn(t.index) for t in done]
    oh = overhead(fa, ideal)
    mideal = [mode_ideal_ms(delays, SCRIPT[t.index][1], t.extra.get("tts_first_text"), lookahead_tokens,
                            ideal_fn(t.index)) for t in done]
    mode_wait = overhead(mideal, ideal)
    framework = overhead(fa, mideal)
    # Pipecat only: time between the TTS service's first audio frame and the output transport
    # writing it (the audio_out_10ms_chunks buffer). Part of framework_ms, reported on its own.
    hold = [round(t.first_audio_ms - t.extra["tts_audio_out_ms"], 3) for t in done
            if t.extra.get("tts_audio_out_ms") is not None]
    out = {
        "sdk": sdk, "version": version, "profile": profile, "notes": notes,
        "python": platform.python_version(),
        "delays_ms": {k: round(v * 1000, 3) for k, v in asdict(delays).items()},
        "runs": len(runs), "turns_per_run": len(SCRIPT),
        "first_audio_ms": summarize(fa),
        "ideal_first_audio_ms": summarize(ideal),
        "overhead_ms": summarize(oh),
        "lookahead_tokens": lookahead_tokens,
        "mode_ideal_ms": summarize(mideal),
        "mode_wait_ms": summarize(mode_wait),
        "framework_ms": summarize(framework),
        **({"output_hold_ms": summarize(hold)} if len(hold) == len(done) and hold else {}),
        "stages_ms": stage_summary(turns),
        "per_turn": [
            {"turn": i, "first_audio_ms": summarize(xs), "ideal_ms": ideal_fn(i)}
            for i in range(len(SCRIPT))
            if (xs := [t.first_audio_ms for t in turns if t.index == i and t.first_audio_ms is not None])
        ],
        "sample_run": [asdict(t) for t in runs[0]],
    }
    with open(path, "w") as f:
        json.dump(out, f, indent=1)
    return out

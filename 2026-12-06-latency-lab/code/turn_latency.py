"""Per-turn latency budget tracker for LiveKit Agents (livekit-agents >= 1.5, checked on 1.9.1).

Drop-in: call ``LatencyTracker(budget).attach(session)`` before ``session.start(...)``.

It listens to ``conversation_item_added`` (the replacement for the deprecated
``metrics_collected``), pairs each assistant reply with the user turn it answers, and
produces one ``TurnReport`` per reply:

    user stops ──▶ end_of_turn_delay ──▶ on_user_turn_completed ──▶ llm ttft ──▶ tts ttfb ──▶ playback
                   (transcription_delay runs in parallel with endpointing)

``e2e_latency`` is what the caller hears: assistant started_speaking_at minus user
stopped_speaking_at. The stage sum is an estimate of the critical path; with preemptive
generation the LLM starts before the turn is confirmed, so ``overlap`` (sum - e2e) is
positive and tells you how much preemptive generation saved.

Outputs: a JSON line per turn (logger or file), budget breaches with the guilty stage,
and a p50/p90/p95 summary for the session (call ``tracker.summary()`` on shutdown).
"""

from __future__ import annotations

import json
import logging
import math
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Callable, Mapping

logger = logging.getLogger("turn_latency")

# Stage order on the critical path, with the MetricsReport key each one comes from.
STAGES: list[tuple[str, str, str]] = [
    # (stage name, source message role, MetricsReport key)
    ("endpointing", "user", "end_of_turn_delay"),
    ("transcription", "user", "transcription_delay"),  # parallel with endpointing
    ("on_user_turn_completed", "user", "on_user_turn_completed_delay"),
    ("llm_ttft", "assistant", "llm_node_ttft"),
    ("tts_ttfb", "assistant", "tts_node_ttfb"),
    ("playback", "assistant", "playback_latency"),
]


@dataclass
class Budget:
    """Target per stage, in seconds. Defaults are a reasonable cascaded-pipeline goal
    for a ~1.0 s perceived response; tune per product."""

    e2e: float = 1.0
    endpointing: float = 0.5
    transcription: float = 0.35
    on_user_turn_completed: float = 0.05
    llm_ttft: float = 0.35
    tts_ttfb: float = 0.2
    playback: float = 0.05

    def for_stage(self, stage: str) -> float | None:
        return getattr(self, stage, None)


@dataclass
class TurnReport:
    turn: int
    user_text: str | None
    reply_text: str | None
    interrupted: bool
    stages: dict[str, float]
    e2e: float | None
    critical_path: float | None
    overlap: float | None
    llm_tps: float | None
    llm_ttfs: float | None
    models: dict[str, str]
    request_ids: list[str]
    breaches: list[str] = field(default_factory=list)
    worst_stage: str | None = None
    at: float = field(default_factory=time.time)

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, default=str)


def _get(obj: Any, key: str, default: Any = None) -> Any:
    if isinstance(obj, Mapping):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _text(msg: Any) -> str | None:
    t = _get(msg, "text_content")
    if t is not None:
        return t
    content = _get(msg, "content") or []
    parts = [c for c in content if isinstance(c, str)]
    return "\n".join(parts) if parts else None


def percentile(values: list[float], p: float) -> float | None:
    vals = sorted(v for v in values if v is not None and not math.isnan(v))
    if not vals:
        return None
    k = (len(vals) - 1) * p / 100.0
    lo, hi = math.floor(k), math.ceil(k)
    if lo == hi:
        return vals[int(k)]
    return vals[lo] + (vals[hi] - vals[lo]) * (k - lo)


class LatencyTracker:
    def __init__(
        self,
        budget: Budget | None = None,
        *,
        sink: Callable[[TurnReport], None] | None = None,
        jsonl_path: str | None = None,
    ) -> None:
        self.budget = budget or Budget()
        self.reports: list[TurnReport] = []
        self._last_user: Any | None = None
        self._sink = sink
        self._jsonl_path = jsonl_path

    # -- wiring -------------------------------------------------------------
    def attach(self, session: Any) -> "LatencyTracker":
        """Subscribe to an ``AgentSession`` (anything with ``.on(event, cb)``)."""
        session.on("conversation_item_added", self.on_conversation_item_added)
        return self

    def on_conversation_item_added(self, ev: Any) -> None:
        item = _get(ev, "item")
        role = _get(item, "role")
        if role == "user":
            self._last_user = item
        elif role == "assistant":
            metrics = _get(item, "metrics") or {}
            if not metrics:
                return  # e.g. a message added to the context by hand
            self.add_turn(self._last_user, item)

    # -- core ---------------------------------------------------------------
    def add_turn(self, user_msg: Any | None, assistant_msg: Any) -> TurnReport:
        um = (_get(user_msg, "metrics") or {}) if user_msg is not None else {}
        am = _get(assistant_msg, "metrics") or {}
        src = {"user": um, "assistant": am}

        stages: dict[str, float] = {}
        for name, role, key in STAGES:
            v = src[role].get(key)
            if v is not None:
                stages[name] = float(v)

        # Critical path: endpointing and transcription overlap, take the longer one.
        front = max(stages.get("endpointing", 0.0), stages.get("transcription", 0.0))
        cp_parts = [front] + [
            stages.get(s, 0.0) for s in ("on_user_turn_completed", "llm_ttft", "tts_ttfb", "playback")
        ]
        critical_path = sum(cp_parts) if stages else None
        e2e = am.get("e2e_latency")
        overlap = (critical_path - e2e) if (critical_path is not None and e2e is not None) else None

        breaches = []
        if e2e is not None and e2e > self.budget.e2e:
            breaches.append("e2e")
        for name, v in stages.items():
            b = self.budget.for_stage(name)
            if b is not None and v > b:
                breaches.append(name)
        # The stage that went most over its own budget, as a share of the budget.
        over = {
            n: stages[n] / self.budget.for_stage(n)
            for n in stages
            if self.budget.for_stage(n)
        }
        worst = max(over, key=over.get) if over else None

        models = {}
        for k in ("stt", "llm", "tts"):
            md = am.get(f"{k}_metadata") or um.get(f"{k}_metadata") or {}
            if md:
                models[k] = "/".join(x for x in (md.get("model_provider"), md.get("model_name")) if x)

        report = TurnReport(
            turn=len(self.reports) + 1,
            user_text=_text(user_msg) if user_msg is not None else None,
            reply_text=_text(assistant_msg),
            interrupted=bool(_get(assistant_msg, "interrupted", False)),
            stages=stages,
            e2e=e2e,
            critical_path=critical_path,
            overlap=overlap,
            llm_tps=am.get("llm_node_tps"),
            llm_ttfs=am.get("llm_node_ttfs"),
            models=models,
            request_ids=list(am.get("provider_request_ids") or []),
            breaches=breaches,
            worst_stage=worst,
        )
        self.reports.append(report)
        self._emit(report)
        return report

    def _emit(self, r: TurnReport) -> None:
        line = r.to_json()
        if r.breaches:
            # WARNING only when the caller actually waited too long (e2e over budget).
            # A stage over its own budget on a turn that still met e2e is INFO: in a
            # 400-turn smoke test, stage-only warnings fired on ~70% of turns and drowned
            # the turns that mattered.
            e2e_ms = "?" if r.e2e is None else f"{r.e2e * 1000:.0f} ms"
            level = logging.WARNING if "e2e" in r.breaches else logging.INFO
            logger.log(level, "turn %d over budget (%s), e2e %s, worst stage %s",
                       r.turn, ",".join(r.breaches), e2e_ms, r.worst_stage)
            logger.debug("turn %d: %s", r.turn, line)
        else:
            logger.info("turn %d: %s", r.turn, line)
        if self._jsonl_path:
            with open(self._jsonl_path, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        if self._sink:
            self._sink(r)

    # -- summary ------------------------------------------------------------
    def summary(self) -> dict[str, Any]:
        out: dict[str, Any] = {"turns": len(self.reports)}
        series: dict[str, list[float]] = {"e2e": [r.e2e for r in self.reports if r.e2e is not None]}
        for name, _, _ in STAGES:
            series[name] = [r.stages[name] for r in self.reports if name in r.stages]
        for name, vals in series.items():
            if vals:
                out[name] = {
                    "n": len(vals),
                    "p50": percentile(vals, 50),
                    "p90": percentile(vals, 90),
                    "p95": percentile(vals, 95),
                    "budget": self.budget.for_stage(name),
                    "over_budget_pct": round(
                        100 * sum(v > (self.budget.for_stage(name) or math.inf) for v in vals) / len(vals), 1
                    ),
                }
        worst_counts: dict[str, int] = {}
        for r in self.reports:
            if r.breaches and r.worst_stage:
                worst_counts[r.worst_stage] = worst_counts.get(r.worst_stage, 0) + 1
        out["top_offenders"] = sorted(worst_counts.items(), key=lambda kv: -kv[1])
        out["interrupted_pct"] = round(
            100 * sum(r.interrupted for r in self.reports) / len(self.reports), 1
        ) if self.reports else None
        return out


def format_summary(s: Mapping[str, Any]) -> str:
    """Human-readable table for logs or a Slack paste."""
    lines = [f"turns: {s.get('turns')}  interrupted: {s.get('interrupted_pct')}%"]
    lines.append(f"{'stage':<24}{'p50':>8}{'p90':>8}{'p95':>8}{'budget':>8}{'over%':>8}")
    for name in ["e2e"] + [n for n, _, _ in STAGES]:
        row = s.get(name)
        if not row:
            continue
        def ms(x: float | None) -> str:
            return "-" if x is None else f"{x * 1000:.0f}"
        lines.append(
            f"{name:<24}{ms(row['p50']):>8}{ms(row['p90']):>8}{ms(row['p95']):>8}"
            f"{ms(row['budget']):>8}{row['over_budget_pct']:>8}"
        )
    if s.get("top_offenders"):
        lines.append("top offenders: " + ", ".join(f"{k} x{v}" for k, v in s["top_offenders"]))
    return "\n".join(lines)

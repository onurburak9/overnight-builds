"""Smoke tests: each harness runs once offline (socket guard inside) and writes the expected JSON.

Venvs: PC (default /tmp/pc/bin/python) and LK (default /tmp/lk/bin/python).
A test is skipped when its venv is missing.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

BAKE = Path(__file__).resolve().parents[1] / "bakeoff"
PC = os.environ.get("PC", "/tmp/pc/bin/python")
LK = os.environ.get("LK", "/tmp/lk/bin/python")
KEYS = {"sdk", "version", "profile", "delays_ms", "runs", "first_audio_ms",
        "ideal_first_audio_ms", "overhead_ms", "per_turn", "mode_wait_ms", "framework_ms", "stages_ms"}


def run(py, args, out, timeout=180):
    if py != sys.executable and not Path(py).exists():
        pytest.skip(f"venv missing: {py}")
    r = subprocess.run([py, *args, "--out", str(out)], cwd=BAKE, capture_output=True,
                       text=True, timeout=timeout)
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(Path(out).read_text())


def check_turns(d):
    assert KEYS <= d.keys()
    assert d["first_audio_ms"]["n"] == d["runs"] * d["turns_per_run"]
    # orchestration can't beat the fake delays (small negative = clock jitter only)
    assert d["overhead_ms"]["min"] > -2.0
    # token profile with Pipecat's default 40 ms output chunks holds ~one TTS ttfb (150 ms)
    assert d["overhead_ms"]["median"] < 200.0
    assert d["framework_ms"]["min"] > -2.0 and d["mode_wait_ms"]["min"] >= 0.0


@pytest.mark.parametrize("mode", ["sentence", "stream"])
def test_baseline(tmp_path, mode):
    check_turns(run(sys.executable, ["baseline_asyncio.py", "--mode", mode, "--runs", "1"],
                    tmp_path / "b.json"))


@pytest.mark.parametrize("profile", ["defaults", "token", "token_10ms"])
def test_pipecat(tmp_path, profile):
    d = run(PC, ["harness_pipecat.py", "--profile", profile, "--runs", "1"], tmp_path / "p.json")
    assert d["sdk"] == "pipecat"
    check_turns(d)
    if profile == "token_10ms":
        assert d["overhead_ms"]["median"] < 30.0


@pytest.mark.parametrize("profile", ["defaults", "matched", "matched_short", "stream"])
def test_livekit(tmp_path, profile):
    d = run(LK, ["harness_livekit.py", "--profile", profile, "--runs", "1"], tmp_path / "l.json")
    assert d["sdk"].startswith("livekit")
    check_turns(d)


def test_bargein_pipecat(tmp_path):
    d = run(PC, ["bargein_pipecat.py", "--runs", "1"], tmp_path / "bp.json")
    b = d["scenarios"]["bargein"]["summary"]
    assert b["outcomes"] == ["stopped"] and b["t_audio_stopped_ms_median"] < 80
    # acts on the start-of-turn signal; decides fast, last sample within one 40 ms chunk + slack
    assert b["t_signal_ms_median"] == 0.0 and b["t_decision_ms_median"] < 15
    assert b["t_decision_ms_median"] <= b["t_from_signal_ms_median"] < 60
    assert d["scenarios"]["false"]["summary"]["outcomes"] == ["stopped"]


def test_bargein_livekit(tmp_path):
    d = run(LK, ["bargein_livekit.py", "--runs", "1"], tmp_path / "bl.json")
    b = d["scenarios"]["bargein"]["summary"]
    assert b["outcomes"] == ["stopped"] and b["t_audio_stopped_ms_median"] < 200
    # acts on the scripted final transcript (100 ms after speech start), then stops at once
    assert 95 <= b["t_signal_ms_median"] < 130 and b["t_from_signal_ms_median"] < 20
    assert d["scenarios"]["false"]["summary"]["outcomes"] == ["kept_talking"]


def test_bargein_livekit_vad(tmp_path):
    d = run(LK, ["bargein_livekit.py", "--runs", "1", "--vad"], tmp_path / "blv.json")
    assert d["fake_vad"] is True
    b = d["scenarios"]["bargein"]["summary"]
    # pauses once VAD speech reaches min_duration (0.5 s), well before the transcript at 0.7 s
    assert b["outcomes"] == ["stopped"] and 495 <= b["t_audio_stopped_ms_median"] < 600
    f = d["scenarios"]["false"]
    assert f["summary"]["outcomes"] == ["paused_then_resumed"]
    resume = [e[1] for e in f["runs"][0]["speaker_events_ms"] if e[0] == "resume"]
    # resume_false_interruption: same reply resumes about false_interruption_timeout (2 s) after speech end (0.6 s)
    assert resume and 2400 <= resume[0] < 3000


def test_pipecat_chunk_hold_short_turn(tmp_path):
    """At half delays the last turn's first sentence ("You're welcome.") is 30 ms of fake audio,
    under the 40 ms output chunk, so it waits for the next sentence. 10 ms chunks remove the wait."""
    args = ["harness_pipecat.py", "--profile", "defaults", "--runs", "1", "--scale", "0.5"]
    held = run(PC, args + ["--chunks", "4"], tmp_path / "c4.json")
    free = run(PC, args + ["--chunks", "1"], tmp_path / "c1.json")
    t4 = lambda d: d["per_turn"][4]["first_audio_ms"]["median"] - d["per_turn"][4]["ideal_ms"]  # noqa: E731
    assert t4(held) > 50.0 and t4(free) < 30.0
    # the other turns' first bursts are >= 40 ms, so they barely move
    for i in range(4):
        assert abs(held["per_turn"][i]["first_audio_ms"]["median"] - free["per_turn"][i]["first_audio_ms"]["median"]) < 10.0


def test_bargein_pipecat_vad_start(tmp_path):
    d = run(PC, ["bargein_pipecat.py", "--runs", "1", "--vad-start-ms", "200"], tmp_path / "bpv.json")
    assert d["vad_start_ms"] == 200 and list(d["scenarios"]) == ["bargein"]
    b = d["scenarios"]["bargein"]["summary"]
    # start frame 200 ms after speech start, then about one 40 ms chunk in flight
    assert b["outcomes"] == ["stopped"] and 200 <= b["t_audio_stopped_ms_median"] < 300
    assert b["t_signal_ms_median"] == 200 and b["t_from_signal_ms_median"] < 60


from types import SimpleNamespace as NS
import pytest
import sampler as S
from livekit.agents.voice import agent_session as A


@pytest.fixture
def clock(monkeypatch):
    c = [100.0]
    fake = NS(time=lambda: c[0])
    monkeypatch.setattr(S, "time", fake)
    monkeypatch.setattr(A, "time", fake)
    return c


def run(s, clock, until, state="listening", touch=(), fps=15):
    out, touch = [], list(touch)
    while clock[0] < until:
        while touch and touch[0] <= clock[0]:
            s.touched(); touch.pop(0)
        if s(None, NS(user_state=state)):
            out.append(round(clock[0], 2))
        clock[0] += 1 / fps
    return out


def test_no_touch_is_the_stock_sampler(clock):
    a = run(S.TouchSampler(), clock, 110); clock[0] = 100.0
    assert a == run(A.VoiceActivityVideoSampler(), clock, 110)


def test_a_touch_in_silence_gets_its_own_frame(clock):
    got = run(S.TouchSampler(), clock, 104, touch=[101.0])
    assert any(101.1 <= t <= 101.3 for t in got)


def test_extra_frames_do_not_push_back_the_normal_ones(clock):
    stock = run(A.VoiceActivityVideoSampler(), clock, 110, state="speaking"); clock[0] = 100.0
    got = run(S.TouchSampler(), clock, 110, state="speaking", touch=[101.0, 101.1, 104.0])
    assert set(stock) <= set(got) and len(got) - len(stock) <= 6


def test_steady_touching_still_sends_frames(clock):
    got = run(S.TouchSampler(), clock, 106, touch=[101 + .1 * k for k in range(50)])
    assert max(b - a for a, b in zip(got, got[1:])) <= 3.6


def test_attach_listens_to_touches_only(clock):
    hooks = {}
    s = S.TouchSampler(); s.attach(NS(on=lambda name, f: hooks.update({name: f})))
    hooks["data_received"](NS(topic="chat")); assert s._due == []
    hooks["data_received"](NS(topic="touch")); assert len(s._due) == 2


def test_min_gap_waits_for_a_frame_the_model_accepts(clock):
    got = run(S.TouchSampler(min_gap=1.0), clock, 106, state="speaking", touch=[101.2, 102.9, 103.0])
    assert min(b - a for a, b in zip(got, got[1:])) >= 0.999
    assert any(103.15 <= t <= 104.2 for t in got)

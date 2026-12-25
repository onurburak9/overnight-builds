"""The greeting helpers with real audio through LiveKit's own voice detector. The words and the model are scripted."""
import asyncio, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import pytest
from livekit import rtc
from livekit.agents import AgentSession, inference
from fakes import RecordingLLM, ScriptedSTT
from greeting import TalkOver, greet
from test_hold import A, Mic
from warmup_check import EarStream, Greeter
from test_settle import Speaker

GREETING = "Hi, this is the clinic, thanks for calling. How can I help you today?"
KEEP = dict(aec_warmup_duration=None, turn_handling={"interruption": {"discard_audio_if_uninterruptible": False}})
LEN = len(A) / 16000

async def sound():
    for _ in range(50): yield rtc.AudioFrame(bytes(3200), 16000, 1, 1600)

async def call(at, *, words="I need to move my appointment", secs=8.0, use=True, opts=KEEP, more=(), lag=0.15, close=None, most=10.0, handoff=None):
    """A greeting of 5 s. The caller speaks from `at` for 1.2 s; the words come 0.15 s later."""
    clips, script = ([(at, A)], [(at + LEN + 0.15, "final", words)] if words else []) if at is not None else ([], [])
    clips += [(t, A) for t, _ in more]; script += [(t + LEN + lag, "final", w) for t, w in more if w]
    o = {**opts, "turn_handling": {"turn_detection": inference.TurnDetector(version="v1-mini"), **opts.get("turn_handling", {})}}
    model = RecordingLLM(0.1); s = AgentSession(stt=ScriptedSTT(script), llm=model, **o); cases, states = [], []
    TalkOver(on_case=cases.append).attach(s); s.on("agent_state_changed", lambda e: states.append((time.time() - t0, e.new_state)))
    t0 = time.time(); s.input.audio, s.output.audio = Mic(clips, secs), Speaker(); await s.start(Greeter(instructions=""))
    if close: g = asyncio.create_task(greet(s, GREETING, audio=sound())); await asyncio.sleep(close); t = time.time(); await s.aclose(); await asyncio.sleep(1); await g; return dict(asked=[w for _, w in model.asked], closing=time.time() - t - 1)
    if handoff: asyncio.get_running_loop().call_later(handoff, lambda: s.update_agent(Greeter(instructions="")))
    if use: await greet(s, GREETING, audio=sound(), most=most)
    else: s.say(GREETING, audio=sound(), allow_interruptions=False)
    await asyncio.sleep(max(0, secs - (time.time() - t0)))
    items = [(i.role, i.text_content) for i in s.current_agent.chat_ctx.items if i.type == "message"]; await s.aclose()
    began = next(t for t, x in states if x == "speaking"); ended = next((t for t, x in states if t > began and x != "speaking"), secs)
    return dict(at=[round(x - t0 - ended, 2) for x, _ in model.asked], asked=[w for _, w in model.asked], items=items, cases=cases, greeting=ended - began)

run = lambda *a, **k: asyncio.run(call(*a, **k))

def test_words_over_the_greeting_are_kept_and_answered_once():
    r = run(1.0); assert r["asked"] == ["I need to move my appointment"] and r["greeting"] > 4.7, r

def test_livekit_alone_keeps_them_but_never_answers():
    r = run(1.0, use=False); assert ("user", "I need to move my appointment") in r["items"] and r["asked"] == [], r

def test_speaking_past_the_end_gets_one_answer():
    r = run(4.7); assert r["asked"] == ["I need to move my appointment"], r

def test_a_turn_that_ends_right_with_the_greeting_gets_one_answer():
    rs = asyncio.run(_many([3.1, 3.25, 3.4, 3.5, 3.6, 3.7, 3.85])); assert all(r["asked"] == ["I need to move my appointment"] for r in rs), [r["asked"] for r in rs]
async def _many(ats): return await asyncio.gather(*(call(a) for a in ats))

def test_nothing_said_nothing_asked():
    r = run(None, secs=6.5); assert r["asked"] == [] and r["cases"] == [], r

def test_a_noise_without_words_is_not_answered():
    r = run(1.0, words=None); assert r["asked"] == [] and r["greeting"] > 4.7 and len(r["cases"]) == 1, r

def test_words_then_a_noise_over_the_end():
    r = run(0.8, more=[(4.3, None)], secs=10.0); assert r["asked"] == ["I need to move my appointment"], r

def test_endless_noise_still_gets_an_answer():
    r = run(0.8, more=[(4.3 + i * LEN, None) for i in range(5)], secs=11.5, most=3.0); assert r["asked"] == ["I need to move my appointment"], r

def test_a_slow_transcript_of_a_second_turn_gets_one_answer():
    r = run(0.8, more=[(3.3, "to Friday")], lag=1.2); assert r["asked"] == ["to Friday"], r

def test_picking_a_choice_from_the_greeting_is_answered():
    r = run(1.0, words="how can I help you"); assert r["asked"] == ["how can I help you"], r

def test_hanging_up_during_the_greeting_asks_nothing():
    r = run(0.8, close=3.5); assert r["asked"] == [] and r["closing"] < 3, r

def test_a_speech_to_speech_model_is_refused():
    from types import SimpleNamespace as N
    from livekit.agents.llm import RealtimeModel
    m = object.__new__(type("M", (RealtimeModel,), {"__abstractmethods__": frozenset()})); m._capabilities = N(turn_detection=True)
    with pytest.raises(ValueError): asyncio.run(greet(N(llm=m), GREETING))
    with pytest.raises(ValueError): asyncio.run(greet(N(llm=None, _activity=N(llm=m)), GREETING))

def test_no_dead_air_when_the_caller_finished_before_the_greeting_did():
    rs = asyncio.run(_many([2.6, 3.1, 3.3])); assert all(r["asked"] and r["at"][0] < 0.3 for r in rs), [r["at"] for r in rs]

def test_a_handoff_during_the_greeting_does_not_crash(caplog):
    r = run(1.0, handoff=3.0); assert len(r["asked"]) <= 1 and (r["asked"] or "stay unanswered" in caplog.text), r

def test_the_counter_says_when_it_cannot_hear(caplog):
    s = lambda **k: AgentSession(stt=ScriptedSTT([]), llm=RecordingLLM(), **k)
    async def go(): TalkOver().attach(s()); a = caplog.text; TalkOver().attach(s(vad=None)); return a, caplog.text
    a, b = asyncio.run(go()); assert "can't hear" not in a and "can't hear" in b

def test_wrong_settings_are_reported(caplog):
    import logging
    with caplog.at_level(logging.ERROR, "greeting"): run(None, secs=5.7, opts={})
    assert "loses the caller's words" in caplog.text

@pytest.mark.parametrize("at,n", [(0.05, 1), (1.0, 1), (4.0, 0)])
def test_the_counter_works_with_livekits_defaults(at, n):
    from prometheus_client import generate_latest
    r = run(at, opts={}, use=False); assert len(r["cases"]) == n, r
    assert not n or "voice_greeting_talk_over_after_seconds_count 0.0" not in generate_latest().decode()

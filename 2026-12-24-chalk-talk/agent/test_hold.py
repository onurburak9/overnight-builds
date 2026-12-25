"""Real audio through LiveKit's own VAD and bundled turn detector. Only the words and the model are scripted."""
import asyncio, logging, os, sys, time, wave
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np
from livekit import rtc
from livekit.agents import AgentSession, inference
from livekit.agents.voice import io
from fakes import RecordingLLM, ScriptedSTT
from hold import patient
from test_touches import pkt
from touches import TouchAgent, TouchLog
logging.getLogger("livekit").setLevel(logging.CRITICAL)
HERE = Path(__file__).parent / "clips"

def clip(n):
    with wave.open(str(HERE / f"{n}.wav")) as w: return np.frombuffer(w.readframes(w.getnframes()), np.int16)

class Mic(io.AudioInput):
    """Plays the clips at their times over a quiet room, in real time."""
    def __init__(self, clips, secs):
        super().__init__(label="mic"); x = np.random.default_rng(1).normal(0, 12, int(secs * 16000))
        for at, c in clips: x[int(at * 16000):int(at * 16000) + len(c)] += c
        self.x, self.i, self.t0 = x.astype(np.int16), 0, None
    async def __anext__(self):
        self.t0 = self.t0 or time.time(); await asyncio.sleep(max(0, self.t0 + (self.i + 1) * 0.02 - time.time()))
        y = self.x[self.i * 320:(self.i + 1) * 320]; self.i += 1; y = np.pad(y, (0, 320 - len(y)))
        return rtc.AudioFrame(y.tobytes(), 16000, 1, 320)

A, B = clip("he_goes"), clip("there"); STOP = 0.5 + len(A) / 16000  # when the voice stops

async def call(held, gap, touches, secs, early=False, close_at=None, delay=0.8, watch=None, lag=0.15, **opts):
    """Say the first half, stay silent for `gap`, say the rest (gap None: never). touches: seconds after the voice stopped."""
    clips, script = [(0.5, A)], [(0.6, "interim", "five sets"), (STOP + lag, "final", "five sets a screen for him")]
    if gap is not None:
        clips.append((STOP + gap, B)); script += [(STOP + gap + 0.2, "interim", "right"), (STOP + gap + len(B) / 16000 + 0.15, "final", "right here")]
    model = RecordingLLM(delay=0.1); log = TouchLog()
    how = patient(log, version="v1-mini", **opts) if held else {"turn_detection": inference.TurnDetector(version="v1-mini"), "endpointing": {"min_delay": delay}}
    agent = TouchAgent(instructions="", touches=log, turn_handling=how)
    s = AgentSession(stt=ScriptedSTT(script), llm=model, turn_handling={"preemptive_generation": {"enabled": early}})
    said = []; s.on("conversation_item_added", lambda e: said.append((time.time(), e.item.role, e.item.text_content)))
    if watch: watch.attach(s, touches=log)
    s.input.audio = Mic(clips, secs); await s.start(agent); t0 = time.time()
    async def feed():
        for i, at in enumerate(touches, 1): await asyncio.sleep(max(0, t0 + STOP + at - time.time())); agent.touches.receive(pkt(i, f"P{i}"))
    if close_at is not None:
        f = asyncio.create_task(feed()); await asyncio.sleep(STOP + close_at); how["turn_detection"].release(); t = time.time(); await s.aclose(); f.cancel(); return time.time() - t
    await asyncio.gather(feed(), asyncio.sleep(secs)); await s.aclose()
    return [(round(t - t0 - STOP, 2), x) for t, r, x in said if r == "user"], [x for _, x in model.asked]

def run(*a, **k): return asyncio.run(call(*a, **k))

def test_without_the_hold_the_agent_cuts_in():
    turns, _ = run(False, 1.9, [0.4], 6.0); assert [x for _, x in turns] == ["five sets a screen for him", "right here"], turns

def test_a_touch_in_the_silence_keeps_the_turn_open():
    turns, asked = run(True, 1.9, [0.4], 6.0); assert [x for _, x in turns] == ["five sets a screen for him right here"], turns
    assert asked == ["five sets a screen for him right here\n[touches in order: #1 P1]"]

def test_without_a_touch_only_min_delay_is_paid():
    a, b = (run(h, None, [], 4.0)[0] for h in (False, True)); assert len(a) == len(b) == 1 and abs(a[0][0] - b[0][0]) < 0.15, (a, b)

def test_it_answers_when_nothing_more_is_said():
    turns, _ = run(True, None, [0.4], 5.0, hold=1.5); assert len(turns) == 1 and 1.8 < turns[0][0] < 2.2, turns

def test_touch_after_touch_cannot_hold_forever():
    turns, _ = run(True, None, [0.3, 1.0, 1.7, 2.4, 3.1], 5.0, most=2.5); assert len(turns) == 1 and 2.4 < turns[0][0] < 2.9, turns

def test_works_with_early_replies_on():
    turns, asked = run(True, 1.9, [0.4], 6.0, early=True); assert [x for _, x in turns] == ["five sets a screen for him right here"] and asked[-1].endswith("right here\n[touches in order: #1 P1]"), (turns, asked)

# --- found by the outside review on Dec 25, 1:31 AM: each failed before the fix ---
def test_a_touch_just_after_the_turn_ended_goes_with_the_words_that_follow():
    _, asked = run(True, 2.2, [1.1], 6.0); assert asked == ["five sets a screen for him", "right here\n[touches in order: #1 P1]"], asked

def test_a_late_touch_still_holds_when_the_detector_says_unfinished():
    turns, _ = run(True, 3.2, [2.2], 7.5, unlikely_threshold=1.01); assert [x for _, x in turns] == ["five sets a screen for him right here"], turns

def test_closing_during_a_hold_is_quick():
    assert run(True, None, [0.4], 5.0, close_at=0.6) < 0.5  # later on LiveKit itself waits 2 s for a transcript

def test_a_slow_transcript_keeps_watching_for_the_finger():
    turns, _ = run(True, 2.4, [1.1], 6.5, lag=1.4); assert [x for _, x in turns] == ["five sets a screen for him right here"], turns

def test_a_slow_transcript_without_a_touch_is_answered_at_once():
    turns, _ = run(True, None, [], 4.0, lag=1.4); assert len(turns) == 1 and turns[0][0] < 1.6, turns

# more touches than "he / here / there" so far: a word is still owed, even when the finger landed while they were speaking
def test_a_touch_while_speaking_holds_when_a_word_is_owed():
    turns, asked = run(True, 1.2, [-0.9, -0.4], 5.0); assert [x for _, x in turns] == ["five sets a screen for him right here"], turns
    assert asked[-1].endswith("#1 P1; #2 P2]")

def test_a_touch_while_speaking_does_not_hold_when_its_word_was_said():
    turns, _ = run(True, None, [-0.6], 4.0); assert len(turns) == 1 and turns[0][0] < 1.2, turns

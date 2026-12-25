"""A booking tool, a sentence with a pause in it, LiveKit's own VAD and turn detector. The words and the model are scripted."""
import asyncio, json, sys, time, types
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import pytest
from livekit import rtc
from livekit.agents import Agent, AgentSession, RunContext, StopResponse, function_tool, inference, llm
from livekit.agents.voice import io
from fakes import RecordingLLM, ScriptedSTT, _Reply
from settle import Quiet
from test_hold import A, B, STOP, Mic

class Speaker(io.AudioOutput):
    """A loudspeaker that takes as long as the sound does."""
    def __init__(self): super().__init__(label="out", capabilities=io.AudioOutputCapabilities(pause=False), sample_rate=16000); self.d, self.stop, self.task = 0, asyncio.Event(), None
    async def capture_frame(self, f):
        await super().capture_frame(f)
        if not self.d: self.on_playback_started(created_at=time.time())
        self.d += f.duration
    def flush(self):
        super().flush()
        if self.d: d, self.d = self.d, 0; self.stop.clear(); self.task = asyncio.create_task(self._play(d))
    async def _play(self, d):
        t = time.time()
        while time.time() - t < d and not self.stop.is_set(): await asyncio.sleep(0.02)
        self.on_playback_finished(playback_position=min(time.time() - t, d), interrupted=time.time() - t < d)
    def clear_buffer(self): self.stop.set()

class Talker(Agent):
    async def tts_node(self, text, settings):
        async for _ in text: pass
        for _ in range(35): yield rtc.AudioFrame(bytes(3200), 16000, 1, 1600)

class Booker(RecordingLLM):
    preamble = False
    """Calls book() with every word the user said since the last booking it can see, as an eager model would."""
    def chat(self, *, chat_ctx, **k):
        r = super().chat(chat_ctx=chat_ctx, **k); r.__class__ = _Book; return r

class _Book(_Reply):
    async def _run(self):
        await asyncio.sleep(self._llm.delay); it = self._chat_ctx.items; last = max((i for i, x in enumerate(it) if x.type == "function_call_output" and not x.output.startswith("Not done")), default=-1)
        new = " ".join(x.text_content for x in it[last + 1:] if x.type == "message" and x.role == "user")
        outs = [x.output for x in it if x.type == "function_call_output"]; went = outs and "and said:" in outs[-1]
        if outs and "no words came through" in outs[-1] and it[-1].type == "function_call_output": self._event_ch.send_nowait(llm.ChatChunk(id="x", delta=llm.ChoiceDelta(role="assistant", content="is that right?"))); return
        if went and it[-1].type == "function_call_output": new += " " + outs[-1].split('"')[1]
        if self._llm.preamble: self._event_ch.send_nowait(llm.ChatChunk(id="x", delta=llm.ChoiceDelta(role="assistant", content="One moment. ")))
        d = llm.ChoiceDelta(role="assistant", tool_calls=[llm.FunctionToolCall(name="book", arguments=json.dumps({"what": new}), call_id=f"c{self.n}")]) if new else llm.ChoiceDelta(role="assistant", content="booked")
        self._event_ch.send_nowait(llm.ChatChunk(id="x", delta=d))

async def call(guard, gap, secs, *, think=0.3, noise=False, early=False, min_delay=0.5, stop=False, turn={}, preamble=False, late=0.0, q={}, endless=False, **opts):
    clips = [(0.5, A)]; script = [(0.6, "interim", "table for"), (STOP + 0.15, "final", "a table for")]
    if endless: clips += [(STOP + 0.9 + i * len(B) / 16000, B) for i in range(int((secs - STOP - 1.6) * 16000 / len(B)))]
    if gap is not None:
        clips.append((STOP + gap, B))
        script += [] if late or noise else [(STOP + gap + 0.2, "interim", "four")]; script += [] if noise else [(STOP + gap + len(B) / 16000 + (late or 0.15), "final", "four")]
    s = AgentSession(stt=ScriptedSTT(script), llm=Booker(delay=think), turn_handling={"turn_detection": inference.TurnDetector(version="v1-mini"), "endpointing": {"min_delay": min_delay}, "preemptive_generation": {"enabled": early}, **turn}, **opts)
    if preamble: s.output.audio, s.llm.preamble = Speaker(), True
    quiet, done = Quiet(s, **q), []
    @function_tool
    async def book(ctx: RunContext, what: str) -> str:
        """Book it."""
        if guard and (held := await quiet.settled(ctx)):
            if stop: raise StopResponse()
            return held
        done.append((round(time.time() - t0 - STOP, 2), what)); return "ok"
    s.input.audio = Mic(clips, secs); await s.start((Talker if preamble else Agent)(instructions="", tools=[book])); t0 = time.time(); await asyncio.sleep(secs); await s.aclose()
    return done, quiet.held, [i.output for i in s.history.items if i.type == "function_call_output"]

def run(*a, **k): return asyncio.run(call(*a, **k))

@pytest.mark.parametrize("early", [False, True])
def test_without_it_half_a_sentence_is_booked(early):
    done, _, _ = run(False, 1.2, 5.0, early=early); assert [w for _, w in done] == ["a table for", "four"], done

@pytest.mark.parametrize("early", [False, True])
def test_with_it_the_whole_sentence_is_booked_once(early):
    done, held, hist = run(True, 1.2, 6.5, early=early); assert [w for _, w in done] == ["a table for four"] and held == 1, (done, held)
    assert len(hist) == 2 and hist[0].startswith("Not done") and hist[1] == "ok", hist

def test_a_finished_sentence_waits_from_when_the_voice_stopped():
    done, held, _ = run(True, None, 4.0); assert len(done) == 1 and 1.4 < done[0][0] < 1.8 and held == 0, done

def test_a_slow_model_pays_nothing():
    a, b = (run(g, None, 4.5, think=1.4)[0][0][0] for g in (False, True)); assert abs(a - b) < 0.2, (a, b)

def test_a_noise_without_words_makes_it_ask():
    done, held, hist = run(True, 1.2, 6.0, noise=True); assert not done and held == 1 and "no words came through" in hist[-1], (done, hist)

# --- found by the outside review on Dec 25, 3:33 AM: each booked half a sentence before the fix ---
def test_words_lost_while_the_agent_says_one_moment():
    """In the agent's first 3 s of speech LiveKit feeds the speech-to-text silence (echo warm-up), so what the user adds then has a voice but no words."""
    done, _, hist = run(True, 1.2, 7.0, preamble=True, noise=True); assert not done and "no words came through" in hist[-1], (done, hist)

@pytest.mark.parametrize("turn", [{"interruption": {"min_words": 2}}, {"interruption": {"enabled": False}}])
def test_words_said_while_the_model_was_thinking_count(turn):
    done, _, hist = run(True, 0.9, 7.5, think=1.9, turn=turn); assert done and all("four" in w for _, w in done), (done, hist)

def test_a_late_transcript_does_not_let_it_through():
    done, _, hist = run(True, 1.2, 7.5, late=1.7); assert not [w for _, w in done if w == "a table for"], (done, hist)

def test_endless_noise_ends_in_a_question():
    done, _, hist = run(True, None, 6.0, endless=True, q={"most": 2}); assert not done and "no words came through" in hist[-1], (done, hist)

def test_a_longer_pause_still_gets_through():
    done, _, _ = run(True, 2.6, 7.0); assert [w for _, w in done] == ["a table for", "four"], done

def test_why_not_stopresponse():
    """LiveKit 1.9.7 records it as an empty success, so the model takes the first half for booked. If this fails, settle.py's advice is out of date."""
    done, _, hist = run(True, 1.2, 6.5, stop=True); assert hist[0] == "" and [w for _, w in done] == ["four"], (done, hist)

# --- found by the second outside review on Dec 25, 3:45 AM ---
def test_a_pause_too_short_for_the_voice_detector_with_a_late_transcript():
    done, _, hist = run(True, 0.25, 7.5, late=1.0, turn={"interruption": {"enabled": False}}); assert done and all("four" in w for _, w in done), (done, hist)

def test_a_noise_that_stops_the_reply_does_not_end_in_silence():
    done, held, hist = run(True, 1.2, 9.0, preamble=True, noise=True, aec_warmup_duration=None); assert held == 1 and [w for _, w in done] == ["a table for"], (done, hist)

def test_in_endless_noise_a_yes_gets_through():
    class S:
        user_state, agent_state, h = "speaking", "listening", {}
        def on(self, k, f): self.h[k] = f
    async def go():
        s = S(); q = Quiet(s, secs=0.2, most=0.4); NS = types.SimpleNamespace; ctx = lambda i: NS(speech_handle=NS(id=i, interrupted=False))
        s.h["user_state_changed"](NS(new_state="speaking", old_state="listening", created_at=time.time())); a = await q.settled(ctx("1")); b = await q.settled(ctx("1"))
        s.h["user_input_transcribed"](NS(transcript="yes that is right", is_final=True)); s.h["speech_created"](NS(speech_handle=NS(id="2"))); c = await q.settled(ctx("2")); d = await q.settled(ctx("3"))
        return a, b, c, d
    a, b, c, d = asyncio.run(go()); assert "no words" in a.output and "no words" in b.output and c is None and "no words" in d.output

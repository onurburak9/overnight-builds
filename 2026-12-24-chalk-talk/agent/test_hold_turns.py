"""The hold over several turns, handoffs and odd transcripts. Every case here failed before the review of Dec 25, 2:29 AM, or guards its control."""
import asyncio, time
import pytest
from livekit.agents import Agent, AgentSession, StopResponse, stt as S
from livekit.agents.types import DEFAULT_API_CONNECT_OPTIONS
from test_hold import A, B, Mic, RecordingLLM, inference, patient, pkt
from hold import OPEN, unfinished
from touches import TouchAgent, TouchLog, pointed
LA, LB = len(A) / 16000, len(B) / 16000; END = 0.5 + LA  # when the first clip stops
EX = [END - 0.9, END - 0.4]; TAIL = [(END + 1.4, "interim", "right"), (END + 1.2 + LB + 0.15, "final", "there")]

class Ear(S.STT):
    """Says the script at its times whatever it hears, and counts how often it was opened."""
    def __init__(self, script): super().__init__(capabilities=S.STTCapabilities(streaming=True, interim_results=True)); self.script, self.t0, self.opened = list(script), None, 0
    async def _recognize_impl(self, *a, **k): raise NotImplementedError
    def stream(self, *, language=None, conn_options=DEFAULT_API_CONNECT_OPTIONS, **k): self.opened += 1; return _Ear(stt=self, conn_options=conn_options)

class _Ear(S.RecognizeStream):
    async def _run(self):
        ear = self._stt; ear.t0 = ear.t0 or time.time()
        while ear.script:
            at, kind, text = ear.script[0]
            if (left := ear.t0 + at - time.time()) > 0: await asyncio.sleep(min(left, 0.02)); continue
            ear.script.pop(0); self._event_ch.send_nowait(S.SpeechEvent(type=S.SpeechEventType(f"{kind}_transcript"), alternatives=[S.SpeechData(language="en", text=text, confidence=1.0)]))
        async for _ in self._input_ch: pass

def go(clips, script, touches, secs, at=None, cls=TouchAgent, session=False, **opts):
    """touches: seconds from the start. at: (time, what to do). session: put the detector on the session, not the agent. Returns turns, streams opened."""
    async def main():
        log = TouchLog(); how = patient(log, version="v1-mini", **opts); ear, off = Ear(script), {"preemptive_generation": {"enabled": False}}
        make = lambda **kw: cls(instructions="", **({"touches": log} if issubclass(cls, TouchAgent) else {}), **kw)
        s = AgentSession(stt=ear, llm=RecordingLLM(delay=0.1), turn_handling={**off, **how} if session else off); said = []
        s.on("conversation_item_added", lambda e: said.append((time.time(), e.item.role, e.item.text_content)) if hasattr(e.item, "role") else None)
        s.input.audio = Mic(clips, secs); await s.start(make(**({} if session else {"turn_handling": how}))); t0 = time.time()
        async def feed():
            for i, t in enumerate(touches, 1): await asyncio.sleep(max(0, t0 + t - time.time())); log.receive(pkt(i, f"P{i}"))
        async def act():
            if at: await asyncio.sleep(at[0]); at[1](s, how, make)
        await asyncio.gather(feed(), act(), asyncio.sleep(secs)); n = ear.opened; await s.aclose()
        return [(round(t - t0, 2), x) for t, r, x in said if r == "user"], n
    return asyncio.run(main())

def words(r): return [x for _, x in r[0]]

def two(first, **kw):
    """One sentence, then another with two touches while speaking and a pause of 1.2 s before its last word."""
    t = 3.6; stop = t + LA
    return go([(0.5, A), (t, A), (stop + 1.2, B)], [(0.6, "interim", first), (END + 0.1, "final", first), (t + 0.2, "interim", "he goes"), (stop + 0.15, "final", "he goes to"),
        (stop + 1.4, "interim", "right"), (stop + 1.2 + LB + 0.15, "final", "right there")], [stop - 0.9, stop - 0.4], stop + 3.8, **kw)

def paused(script, touches=EX, **kw): return go([(0.5, A), (END + 1.2, B)], script + TAIL, touches, END + 3.6, **kw)

def test_words_of_a_cleared_turn_do_not_count_for_the_next():
    assert words(two("no wait this one here", at=(END + 0.4, lambda s, *_: s.clear_user_turn())))[-1] == "he goes to right there"

class Robot(TouchAgent):
    async def on_user_turn_completed(self, turn_ctx, new_message):
        if "robot" in new_message.text_content: raise StopResponse()
        await super().on_user_turn_completed(turn_ctx, new_message)

def test_words_of_a_skipped_turn_do_not_count_for_the_next(): assert words(two("robot is this there", cls=Robot))[-1] == "he goes to right there"

def swap(release): return lambda s, how, make: (release and how["turn_detection"].release(), s.update_agent(make()))

@pytest.mark.parametrize("release", [True, False])
def test_the_hold_still_works_after_a_handoff(release):
    r = go([(0.5, A), (END + 1.9, B)], [(0.6, "interim", "he"), (END + 0.15, "final", "he goes to"), (END + 2.1, "interim", "right"), (END + 1.9 + LB + 0.15, "final", "there")],
           [END + 0.4], END + 4.5, at=(0.05, swap(release)), session=True); assert words(r) == ["he goes to there"], r

def test_owed_words_are_known_after_a_handoff(): assert words(paused([(0.6, "interim", "he"), (END + 0.15, "final", "he goes to")], at=(0.05, swap(True)), session=True)) == ["he goes to there"]

def test_a_handoff_keeps_the_speech_to_text_open(): assert [go([], [], [], 1.5, at=(0.6, swap(False)), cls=c, session=True)[1] for c in (Agent, TouchAgent)] == [1, 1]

def test_a_stray_interim_does_not_delay_the_answer():
    r = go([(0.5, A)], [(0.6, "interim", "five"), (END + 0.15, "final", "five sets a screen for him"), (END + 0.4, "interim", "uh")], [], END + 3); assert r[0][0][0] - END < 1.2, r

class Own(TouchAgent):
    async def stt_node(self, audio, model_settings):
        async for ev in Agent.default.stt_node(self, audio, model_settings): yield ev

def test_an_agent_with_its_own_stt_node_knows_what_is_owed(): assert words(paused([(0.6, "interim", "he"), (END + 0.15, "final", "he goes to")], cls=Own)) == ["he goes to there"]

@pytest.mark.parametrize("script", [[(0.6, "interim", "he"), (1.0, "final", "he"), (1.2, "interim", "goes"), (END + 0.15, "final", "goes to")], [(END + 0.15, "final", "I think that he goes to")]])
def test_several_finals_none_before_and_a_that_that_points_at_nothing(script): assert len(words(paused(script))) == 1

@pytest.mark.parametrize("text,n", [("he goes there", 2), ("swap these two", 2), ("I think that he goes to", 1), ("that\u2019s it", 0), ("move that there", 2), ("no wait this one here", 2), ("", 0)])
def test_how_many_touches_the_words_ask_for(text, n): assert pointed(text) == n

# --- quick: only turns that stop mid-sentence pay for the longer silence ---
def said(text, *more, lag=0.15): return [(0.6, "interim", text.split()[0]), (END + lag, "final", text), *more]

def test_quick_answers_a_whole_sentence_as_fast_as_livekit_does():
    r = go([(0.5, A)], said("five sets a screen for him"), [], END + 2.5, quick=0.3); assert len(r[0]) == 1 and r[0][0][0] - END < 0.65, r

def test_quick_still_waits_for_the_finger_after_an_open_word():
    r = go([(0.5, A), (END + 1.9, B)], said("he goes to", (END + 2.1, "interim", "right"), (END + 1.9 + LB + 0.15, "final", "there")), [END + 0.6], END + 4.5, quick=0.3); assert words(r) == ["he goes to there"], r

def test_quick_waits_its_full_time_when_no_finger_comes():
    r = go([(0.5, A)], said("he goes to"), [], END + 2.5, quick=0.3); assert 0.7 < r[0][0][0] - END < 1.15, r

def test_quick_with_a_slow_transcript_still_looks_for_the_finger():
    r = go([(0.5, A), (END + 1.9, B)], said("he goes to", (END + 2.1, "interim", "right"), (END + 1.9 + LB + 0.15, "final", "there"), lag=0.6), [END + 0.7], END + 4.5, quick=0.3); assert words(r) == ["he goes to there"], r

def test_quick_misses_a_pause_after_a_word_that_could_end_the_sentence():  # the known gap
    r = go([(0.5, A), (END + 1.9, B)], said("he screens", (END + 2.1, "interim", "right"), (END + 1.9 + LB + 0.15, "final", "there")), [END + 0.6], END + 4.5, quick=0.3); assert len(r[0]) == 2, r

def test_the_word_list_is_the_one_that_was_measured():
    import re; from pathlib import Path
    js = re.search(r"const OPEN = /\^\((.*?)\)\$/;", (Path(__file__).parent.parent / "bench/turn/unsure.js").read_text())[1]
    assert OPEN == {w for x in js.split("|") for w in ([x[:-2], x[:-1]] if x.endswith("?") else [x])}; assert unfinished("He goes to\u2026") and not unfinished("he goes there.")

# --- found by the second review on Dec 25, 2:38 AM: each failed before the fix ---
@pytest.mark.parametrize("when", [-0.3, 0.02])
def test_a_release_before_the_detector_is_asked_still_counts(when):
    async def main():
        log = TouchLog(); how = patient(log, version="v1-mini"); s = AgentSession(stt=Ear(said("he goes to")), llm=RecordingLLM(delay=0.1), turn_handling={"preemptive_generation": {"enabled": False}})
        s.input.audio = Mic([(0.5, A)], END + 4); await s.start(TouchAgent(instructions="", touches=log, turn_handling=how)); t0 = time.time()
        await asyncio.sleep(END - 0.35); log.receive(pkt(1, "P1")); await asyncio.sleep(t0 + END + when - time.time()); how["turn_detection"].release(); t = time.time(); await s.aclose(); return time.time() - t
    assert asyncio.run(main()) < 1

def test_quick_waits_while_a_final_is_still_to_come():
    r = go([(0.5, A), (END + 1.9, B)], [(0.6, "interim", "five"), (1.0, "final", "five sets a screen"), (END - 0.3, "interim", "then he"), (END + 0.5, "final", "then he goes to"),
        (END + 2.1, "interim", "right"), (END + 1.9 + LB + 0.15, "final", "there")], [END + 0.7], END + 4.5, quick=0.3); assert words(r) == ["five sets a screen then he goes to there"], r

def test_an_agent_built_for_later_leaves_the_log_alone():
    keep = []; r = paused([(0.6, "interim", "he"), (END + 0.15, "final", "he goes to")], at=(0.05, lambda s, how, make: keep.append(make())), session=True); assert words(r) == ["he goes to there"], r

def test_old_versions_are_refused_because_they_would_be_slow():
    from hold import check_version
    for v in ("1.8.13", "1.9.0", "1.9.7", "1.10.0", "2.0.0rc1"): check_version(v)
    for v in ("1.7.1", "1.8.11", "1.8.12"):
        with pytest.raises(RuntimeError): check_version(v)

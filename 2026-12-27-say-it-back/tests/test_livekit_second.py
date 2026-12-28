"""A second speech-to-text on the same call, in a real AgentSession: streaming, not streaming, late, broken, in pieces."""
import asyncio, pytest, time
from livekit.agents import stt
from sayback.livekit_task import SayItBackTask
from tests.test_livekit import Ear, call

class Hears(Ear):
    """The main speech-to-text, counting the audio that reaches it."""
    n = 0
    def stream(self, **k):
        s = super().stream(**k); push = s.push_frame
        def count(f): Hears.n += 1; push(f)
        s.push_frame = count; return s
@pytest.fixture(autouse=True)
def main_ear(monkeypatch):
    import tests.test_livekit as T
    Hears.n = 0; monkeypatch.setattr(T, "Ear", Hears); yield; assert Hears.n > 5 or Hears.n == -1

class Late(Ear):
    """Streaming. Speaks each text the given seconds after its first audio; counts the frames it got."""
    def __init__(self, *script): super().__init__(); self.script, self.frames, self.streams = script, 0, 0
    def stream(self, **k):
        s = super().stream(**k); self.streams += 1; push = s.push_frame
        def count(f): self.frames += 1; push(f)
        s.push_frame = count
        async def talk():
            for wait, text in self.script: await asyncio.sleep(wait); self.hears(text)
        self.t = asyncio.create_task(talk()); return s

class Whole(stt.STT):
    """Not streaming: gets one buffer per turn."""
    def __init__(self, *texts, wait=0.0): super().__init__(capabilities=stt.STTCapabilities(streaming=False, interim_results=False)); self.texts, self.wait, self.got = list(texts), wait, []
    async def _recognize_impl(self, buffer, *, language=None, conn_options=None):
        self.got.append(buffer.duration); await asyncio.sleep(self.wait); t = self.texts.pop(0)
        if isinstance(t, Exception): raise t
        return stt.SpeechEvent(type=stt.SpeechEventType.FINAL_TRANSCRIPT, alternatives=[stt.SpeechData(language="en", text=t)])

NUMBER = "four one five oh two three one two three four"
def test_two_agree_and_the_readback_is_skipped():
    b = Whole("415-023-1234"); r, said = call([[0.4, NUMBER]], kind="digits", policy="second+ask", length=10, second=b)
    assert (r.value, r.status, r.second) == ("4150231234", "agreed", "heard") and len(said) == 1, said; assert b.got and b.got[0] > 0.2
def test_streaming_second_agrees():
    b = Late((0.3, NUMBER)); r, said = call([[0.2, NUMBER]], kind="digits", policy="second+ask", length=10, second=b)
    assert r.status == "agreed" and len(said) == 1, said; assert b.frames > 5 and b.streams == 1
def test_they_differ_and_the_agent_asks_about_that_letter():
    r, said = call(["T A B", "P as in Peter", "yes"], kind="name", policy="second+ask", second=Whole("P A B")); assert (r.value, r.status) == ("PAB", "confirmed"), said
    assert "first letter" in said[1] and "I have P, A, B" in said[2]
def test_second_comes_in_pieces():
    b = Late((0.1, "four one five"), (0.3, "oh two three one two three four")); r, said = call([[0.2, NUMBER]], kind="digits", policy="second+ask", length=10, second=b); assert r.status == "agreed", said
@pytest.mark.parametrize("b", [lambda: Whole("A B C", wait=9), lambda: Whole(ValueError("down")), lambda: Late((9, "A B C")), lambda: Late()], ids=["slow", "broken", "late stream", "silent stream"])
def test_a_bad_second_means_a_readback(b):
    t = time.time(); r, said = call(["A B C", "yes"], kind="name", policy="second+ask", second=b(), second_wait=0.4); assert (r.value, r.status) == ("ABC", "confirmed") and len(said) == 2, said; assert time.time() - t < 6 and r.second == "missed"
def test_streaming_second_that_dies_does_not_break_the_call():
    class Dead(Ear):
        def stream(self, *, conn_options=None, **k):
            class S(stt.RecognizeStream):
                async def _run(self): raise RuntimeError("no such key")
            from livekit.agents.types import APIConnectOptions
            return S(stt=self, conn_options=APIConnectOptions(max_retry=0, timeout=1))
    r, said = call([[0.3, "A B C"], "yes"], kind="name", policy="second+ask", second=Dead(), second_wait=0.3); assert (r.value, r.status) == ("ABC", "confirmed"), said
@pytest.mark.parametrize("how", ["stream", "push"])
def test_a_second_that_raises_does_not_deafen_the_first(how):
    class Bad(Ear):
        def stream(self, **k):
            if how == "stream": raise ValueError("no such model")
            s = super().stream(**k)
            def push(f): raise ValueError("sample rate changed")
            s.push_frame = push; return s
    r, said = call([[0.3, "A B C"], [0.2, "yes"]], kind="name", policy="second+ask", second=Bad(), second_wait=0.3); assert (r.value, r.status) == ("ABC", "confirmed"), said
def test_half_a_number_is_never_agreed():
    r, said = call(["four one five", "oh two three one two three four", "yes"], kind="digits", policy="second+ask", second=Whole("4 1 5")); assert r.value == "4150231234" and r.status == "confirmed", said
def test_second_is_required():
    Hears.n = -1
    async def main():
        with pytest.raises(ValueError): SayItBackTask(kind="name", policy="second+ask")
    asyncio.run(main())

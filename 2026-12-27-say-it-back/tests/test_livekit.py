"""The task inside a real AgentSession: scripted speech-to-text, no model, no cloud."""
import asyncio, pytest
from livekit import rtc
from livekit.agents import Agent, AgentSession, stt
from livekit.agents.types import DEFAULT_API_CONNECT_OPTIONS, TimedString
from livekit.agents.voice import io
from sayback.livekit_task import SayItBackTask

class Silence(io.AudioInput):
    def __init__(self): super().__init__(label="silence")
    async def __anext__(self):
        await asyncio.sleep(0.02); return rtc.AudioFrame(bytes(640), 16000, 1, 320)

class Ear(stt.STT):
    def __init__(self):
        super().__init__(capabilities=stt.STTCapabilities(streaming=True, interim_results=True)); self.q = asyncio.Queue()
    async def _recognize_impl(self, *a, **k): raise NotImplementedError
    def stream(self, *, language=None, conn_options=DEFAULT_API_CONNECT_OPTIONS, **k): return _Ear(stt=self, conn_options=conn_options)
    def hears(self, text, conf=None): self.q.put_nowait((text, conf))
    def starts(self): self.q.put_nowait((None, None))                  # speech has begun, words come later

class _Ear(stt.RecognizeStream):
    async def _run(self):
        E = stt.SpeechEventType
        while True:
            text, conf = await self._stt.q.get()
            if text is None: self._event_ch.send_nowait(stt.SpeechEvent(type=E.START_OF_SPEECH)); continue
            words = [TimedString(w, confidence=c) for w, c in zip(text.split(), conf)] if conf else None
            self._event_ch.send_nowait(stt.SpeechEvent(type=E.START_OF_SPEECH))
            self._event_ch.send_nowait(stt.SpeechEvent(type=E.FINAL_TRANSCRIPT, alternatives=[stt.SpeechData(language="en", text=text, confidence=0.9, words=words)]))
            self._event_ch.send_nowait(stt.SpeechEvent(type=E.END_OF_SPEECH))

def call(answers, **kw):
    """answers: text, (text, confidences) or a list said in pieces 0.8 s apart; each is said after the agent's next line. -> (result, agent's lines)"""
    async def main():
        ear = Ear(); lines = asyncio.Queue(); said = []; out = asyncio.get_running_loop().create_future()
        class Host(Agent):
            async def on_enter(self): out.set_result(await SayItBackTask(**kw))
        s = AgentSession(stt=ear, turn_handling={"turn_detection": "stt", "endpointing": {"min_delay": 0.1, "max_delay": 0.3}})
        @s.on("conversation_item_added")
        def _(e):
            if e.item.type == "message" and e.item.role == "assistant": said.append(e.item.text_content); lines.put_nowait(1)
        s.input.audio = Silence(); await s.start(Host(instructions=""))
        async def talk():
            for a in answers:
                await lines.get()
                for i, p in enumerate(a if isinstance(a, list) else [a]):
                    if isinstance(p, float): await asyncio.sleep(p); continue
                    if i: await asyncio.sleep(0.8)
                    ear.hears(*p) if isinstance(p, tuple) else ear.hears(p)
        t = asyncio.create_task(talk())
        try: r = await asyncio.wait_for(out, 12)
        finally: t.cancel(); await s.aclose()
        return r, said
    return asyncio.run(main())

def test_readback_and_fix():
    r, said = call(["T A B 4", "No, it's P as in Peter.", "yes"], policy="readback"); assert (r.value, r.status) == ("PAB4", "confirmed"), said
    assert len(said) == 3
def test_word_confidence_reaches_the_doubt_score():
    r, said = call([("S N I T H", [.99, .2, .99, .99, .99]), "M as in Mary", "yes"], kind="name"); assert (r.value, r.status) == ("SMITH", "confirmed"), said
    assert "second letter" in said[1]
def test_number_said_in_two_halves_is_one_number():
    r, said = call([["four one five", "oh two three one two three four"], "yes"], kind="digits", policy="readback", length=10); assert r.value == "4150231234" and len(said) == 2, said
def test_missing_digit_is_asked_again():
    r, said = call(["four one five oh two three one two three", "four one five oh two three one two three four", "yes"], kind="digits", policy="readback", length=10, late_wait=0.3)
    assert r.value == "4150231234" and "9" in said[1], said
def test_okay_is_not_a_yes():
    r, said = call(["A B C", "okay", "yes"], policy="readback"); assert len(said) == 3 and r.status == "confirmed"
def test_gives_up_openly():
    r, said = call(["A B C", "no", "A B C", "no"], policy="readback"); assert r.status == "unresolved"

def test_reader_failure_or_silence_falls_back_to_the_rules():
    async def broken(text): raise RuntimeError("model down")
    async def slow(text): await asyncio.sleep(30)
    for r_ in (broken, slow):
        r, said = call(["T A B", "no", "P as in Peter, A as in apple, B as in boy", "yes"], policy="readback", reader=r_, reader_timeout=0.3); assert (r.value, r.status) == ("PAB", "confirmed"), said
def test_reader_gets_only_the_transcript():
    seen = []
    async def model(text): seen.append(text); return "ZWS"
    r, said = call(["C W F", "no", "He is in zoo. W is in water. S isn't snake.", "yes"], policy="readback", reader=model); assert r.value == "ZWS" and seen == ["He is in zoo. W is in water. S isn't snake."], said

def test_read_with_a_scripted_model():
    from sayback.livekit_task import read_with
    from tests.test_livekit_builtin import Script
    async def ask(reply): return await read_with(Script([reply]))("He is in zoo.")
    assert [asyncio.run(ask(r)) for r in ("ZWS", "NONE", "Sure! The letters are ZWS!")] == ["ZWS", None, None]

def test_reader_helps_with_one_letter():
    seen = []
    async def model(text): seen.append(text); return "P"
    r, said = call([("T A B", [.4, .99, .99]), "He is impaper.", "yes"], reader=model, max_asks=1); assert r.value == "PAB" and seen[0].startswith("Question: Was the first letter"), (said, seen)

def test_rest_of_the_number_during_the_readback():
    r, said = call(["four one five", "oh two three one two three four", "yes"], kind="digits", policy="readback"); assert (r.value, r.status) == ("4150231234", "confirmed"), said

def test_a_slow_second_half_is_waited_for():
    """The caller starts the second half in time, but it takes them 2 seconds to say it."""
    async def main():
        ear, said = Ear(), []; out = asyncio.get_running_loop().create_future(); lines = asyncio.Queue()
        class Host(Agent):
            async def on_enter(self): out.set_result(await SayItBackTask(kind="digits", policy="readback", length=10, late_wait=1.0))
        s = AgentSession(stt=ear, turn_handling={"turn_detection": "stt", "endpointing": {"min_delay": 0.1, "max_delay": 0.3}})
        @s.on("conversation_item_added")
        def _(e):
            if e.item.type == "message" and e.item.role == "assistant": said.append(e.item.text_content); lines.put_nowait(1)
        s.input.audio = Silence(); await s.start(Host(instructions=""))
        async def talk():
            await lines.get(); ear.hears("four one five"); await asyncio.sleep(0.7); ear.starts(); await asyncio.sleep(2.0); ear.hears("oh two three one two three four", None)
            await lines.get(); ear.hears("yes")
        t = asyncio.create_task(talk())
        try: r = await asyncio.wait_for(out, 12)
        finally: t.cancel(); await s.aclose()
        return r, said
    r, said = asyncio.run(main()); assert (r.value, r.status) == ("4150231234", "confirmed") and len(said) == 2, said

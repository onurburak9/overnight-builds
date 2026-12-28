"""End to end with sound: real recordings streamed in real time into a LiveKit AgentSession, Parakeet and Whisper both listening, no script.
The caller says the number or name once; the run stops at the agent's next line or at the result. usage: live.py [how many of each kind]"""
import asyncio, sys, time, zlib, numpy as np
from livekit import rtc
from livekit.agents import Agent, AgentSession, stt
from livekit.agents.types import DEFAULT_API_CONNECT_OPTIONS
from livekit.agents.voice import io
from evals import an4, stt as S
from evals.name_list import load
from evals.transcribe import degrade
from sayback.livekit_task import SayItBackTask
RATE = 16000

class Line(io.AudioInput):
    """A phone line: quiet until play() is called; 20 ms frames in real time."""
    def __init__(self): super().__init__(label="line"); self.x = np.zeros(0, np.float32); self.t = None; self.end = None
    def play(self, x): self.x = x; self.end = None
    async def __anext__(self):
        self.t = max(time.perf_counter(), (self.t or 0) + 0.02) if self.t is None or self.t + 0.02 < time.perf_counter() - 0.2 else self.t + 0.02
        await asyncio.sleep(max(0, self.t - time.perf_counter())); f, self.x = self.x[:320], self.x[320:]
        if len(f) and not len(self.x): self.end = time.perf_counter()
        f = np.pad(f, (0, 320 - len(f))) + np.random.default_rng(int(self.t * 50)).standard_normal(320).astype(np.float32) * 5e-4
        return rtc.AudioFrame((np.clip(f, -1, 1) * 32767).astype("<i2").tobytes(), RATE, 1, 320)

def floats(frame): return np.frombuffer(frame.data, "<i2").astype(np.float32) / 32768
class First(stt.STT):
    """Streaming front for Parakeet: speech by loudness, written down after 0.6 s of quiet."""
    def __init__(self, rec): super().__init__(capabilities=stt.STTCapabilities(streaming=True, interim_results=False)); self.rec = rec
    async def _recognize_impl(self, *a, **k): raise NotImplementedError
    def stream(self, *, language=None, conn_options=DEFAULT_API_CONNECT_OPTIONS, **k): return _First(stt=self, conn_options=conn_options)
class _First(stt.RecognizeStream):
    async def _run(self):
        E = stt.SpeechEventType; buf, quiet, on = [], 0, False
        async for f in self._input_ch:
            if not isinstance(f, rtc.AudioFrame): continue
            x = floats(f); buf.append(x); loud = np.sqrt(np.mean(x**2)) > 0.012
            if loud and not on: on = True; buf = buf[-15:]; self._event_ch.send_nowait(stt.SpeechEvent(type=E.START_OF_SPEECH))
            quiet = 0 if loud else quiet + len(x) / RATE
            if on and quiet > 0.6:
                r = await asyncio.to_thread(S.run, self._stt.rec, np.concatenate(buf)); on = False; buf = []
                self._event_ch.send_nowait(stt.SpeechEvent(type=E.FINAL_TRANSCRIPT, alternatives=[stt.SpeechData(language="en", text=r["text"])])); self._event_ch.send_nowait(stt.SpeechEvent(type=E.END_OF_SPEECH))
            elif not on: buf = buf[-15:]
class Second(stt.STT):
    """Whisper, not streaming: gets the whole turn. A buffer with no speech at either end is trimmed, as a hosted one would do."""
    def __init__(self, rec): super().__init__(capabilities=stt.STTCapabilities(streaming=False, interim_results=False)); self.rec, self.took, self.text = rec, 0, ""
    async def _recognize_impl(self, buffer, *, language=None, conn_options=None):
        t = time.perf_counter(); x = floats(rtc.combine_audio_frames(buffer) if isinstance(buffer, list) else buffer); i = np.flatnonzero(np.abs(x) > 0.03)
        if len(i): x = x[max(0, i[0] - 3200):i[-1] + 3200]
        self.text = (await asyncio.to_thread(S.run, self.rec, x))["text"]; self.took = time.perf_counter() - t
        return stt.SpeechEvent(type=stt.SpeechEventType.FINAL_TRANSCRIPT, alternatives=[stt.SpeechData(language="en", text=self.text)])

class Streaming(stt.STT):
    """A second recogniser that really streams (Kroko): it decodes while the caller talks and hands over its text after 0.8 s of quiet or when flushed."""
    def __init__(self, rec): super().__init__(capabilities=stt.STTCapabilities(streaming=True, interim_results=False)); self.rec = rec
    async def _recognize_impl(self, *a, **k): raise NotImplementedError
    def stream(self, *, language=None, conn_options=DEFAULT_API_CONNECT_OPTIONS, **k): return _Streaming(stt=self, conn_options=conn_options)
class _Streaming(stt.RecognizeStream):
    async def _run(self):
        rec = self._stt.rec; pad = np.zeros(RATE // 3, np.float32)
        def fresh(): s = rec.create_stream(); s.accept_waveform(RATE, pad); return s
        def decode(s):
            while rec.is_ready(s): rec.decode_stream(s)
        s, n, spoke, quiet = fresh(), 0, False, 0
        async for f in self._input_ch:
            if isinstance(f, rtc.AudioFrame):
                x = floats(f); n += 1; s.accept_waveform(RATE, x); loud = np.sqrt(np.mean(x**2)) > 0.012; spoke |= loud; quiet = 0 if loud else quiet + len(x) / RATE
                if n % 16 == 0: await asyncio.to_thread(decode, s)
            if spoke and (quiet > 0.8 or not isinstance(f, rtc.AudioFrame)):        # its own end of speech, or the task asks for what there is
                s.accept_waveform(RATE, np.zeros(RATE, np.float32)); s.input_finished(); await asyncio.to_thread(decode, s); text = rec.get_result_all(s).text.strip(); s, spoke = fresh(), False
                if text: self._event_ch.send_nowait(stt.SpeechEvent(type=stt.SpeechEventType.FINAL_TRANSCRIPT, alternatives=[stt.SpeechData(language="en", text=text)]))

async def one(u, a, b, known):
    line, said, out, lines = Line(), [], asyncio.get_running_loop().create_future(), asyncio.Queue(); kind = {"digits": "digits", "letters": "name", "mixed": "code"}[u["kind"]]
    second = Second(b); kw = dict(known=known) if kind == "name" else dict(length=len(u["ref"]))
    class Host(Agent):
        async def on_enter(self): out.set_result(await SayItBackTask(kind=kind, policy="second+ask", second=second, second_wait=2.0, late_wait=0.5, **kw))
    s = AgentSession(stt=First(a), turn_handling={"turn_detection": "stt", "endpointing": {"min_delay": 0.1, "max_delay": 0.3}})
    @s.on("conversation_item_added")
    def _(e):
        if e.item.type == "message" and e.item.role == "assistant": said.append(e.item.text_content); lines.put_nowait(time.perf_counter())
    s.input.audio = line; await s.start(Host(instructions="")); await lines.get(); await asyncio.sleep(0.5); line.play(degrade(an4.audio(u["path"])[0], "phone", u["id"]))
    n = asyncio.create_task(lines.get()); await asyncio.wait([n, out], timeout=20, return_when=asyncio.FIRST_COMPLETED); t = time.perf_counter() - (line.end or 0)
    r = out.result() if out.done() else None; n.cancel(); await s.aclose(); return r, said, second, t
async def main(k):
    a, b, known = S.make("parakeet", 2), S.make("whisper", 2), load(); S.run(a, np.zeros(16000, np.float32)); S.run(b, np.zeros(16000, np.float32))
    U = [u for u in an4.load() if an4.held_out(u) and not u["cmd"] and len(u["ref"]) >= 3]; T = []
    for kind in ("digits", "letters", "mixed"):
        for u in sorted((u for u in U if u["kind"] == kind), key=lambda u: zlib.crc32(u["id"].encode()))[:k]:
            r, said, sec, t = await one(u, a, b, known); T.append(sec.took)
            print(f"{kind:8} said {u['ref']:12} second wrote {sec.text!r:38} -> " + (f"{r.status} {r.value} {'right' if r.value == u['ref'] else 'WRONG'}" if r else f"agent: {said[-1]!r}") + f"  ({t:.1f} s after the recording ended; second took {sec.took:.2f} s)", flush=True)
    print(f"second recogniser: median {np.median(T):.2f} s, slowest {max(T):.2f} s on this machine")
if __name__ == "__main__": asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 5))

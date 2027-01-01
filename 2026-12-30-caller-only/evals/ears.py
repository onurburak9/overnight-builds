"""A real streaming recogniser (Kroko, a small zipformer) as a LiveKit STT, so that live sessions are stopped by the words it writes too."""
import os
import numpy as np
from livekit.agents import DEFAULT_API_CONNECT_OPTIONS, stt
R = None
def model():
    global R
    if R is None:
        import sherpa_onnx as S; k = os.environ.get('MODELS', os.path.expanduser('~/m')) + '/sherpa-onnx-streaming-zipformer-en-kroko-2025-08-06/'
        R = S.OnlineRecognizer.from_transducer(encoder=k + 'encoder.onnx', decoder=k + 'decoder.onnx', joiner=k + 'joiner.onnx', tokens=k + 'tokens.txt', num_threads=1, enable_endpoint_detection=True, rule1_min_trailing_silence=2., rule2_min_trailing_silence=.5, rule3_min_utterance_length=8.)
    return R
class Kroko(stt.STT):
    def __init__(self): super().__init__(capabilities=stt.STTCapabilities(streaming=True, interim_results=True)); self.lines = []; model()
    async def _recognize_impl(self, *a, **k): raise NotImplementedError
    def stream(self, *, language=None, conn_options=DEFAULT_API_CONNECT_OPTIONS): return Stream(self, conn_options)
class Stream(stt.RecognizeStream):
    def __init__(self, s, c): super().__init__(stt=s, conn_options=c, sample_rate=16000); self.s = s
    async def _run(self):
        r = model(); q = r.create_stream(); old = ''; E = stt.SpeechEventType
        async for f in self._input_ch:
            if isinstance(f, self._FlushSentinel): continue
            q.accept_waveform(16000, np.frombuffer(f.data, np.int16).astype(np.float32) / 32768)
            while r.is_ready(q): r.decode_stream(q)
            t = r.get_result(q).strip(); end = r.is_endpoint(q)
            if t and (end or t != old): self._event_ch.send_nowait(stt.SpeechEvent(type=E.FINAL_TRANSCRIPT if end else E.INTERIM_TRANSCRIPT, alternatives=[stt.SpeechData(language='en', text=t)]))
            if end:
                if t: self.s.lines.append(t)
                r.reset(q); t = ''
            old = t

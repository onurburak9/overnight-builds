"""How quiet must an echo be before a speech recogniser stops turning it into words? Greetings by Piper voices at -24 dBFS, turned down, plus noise.
Two local recognisers: Whisper base.en and a streaming Zipformer. Models from k2-fsa/sherpa-onnx in /tmp/models. python bench/echo_words.py (about a minute)"""
import re, sys
from multiprocessing import Pool
import numpy as np
M = "/tmp/models/"; LEVELS = [0, -20, -30, -40, -45, -50, -60, None]; ROOMS = [-69, -50]
SAY = ["Hi, this is the clinic, thanks for calling. How can I help you today?", "Hello, you have reached the front desk. Who am I speaking with?", "Good morning, thank you for calling. Are you a new or an existing customer?",
       "Hi, I am the assistant for your account. What can I do for you?", "Thanks for waiting. Can you tell me your order number?", "Welcome back. Would you like to book a table or change a reservation?"]
words = lambda t: re.findall(r"[a-z']+", t.lower())
def common(a, b):
    L = [0] * (len(b) + 1)
    for x in a:
        p = 0
        for j, y in enumerate(b, 1): p, L[j] = L[j], p + 1 if x == y else max(L[j], L[j - 1])
    return L[-1]
def work(part):
    import sherpa_onnx as so
    P, W, Z = M + "vits-piper-en_US-libritts_r-medium/", M + "sherpa-onnx-whisper-base.en/base.en-", M + "sherpa-onnx-streaming-zipformer-en-2023-06-26/"; e = "-epoch-99-avg-1-chunk-16-left-128.int8.onnx"
    tts = so.OfflineTts(so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(vits=so.OfflineTtsVitsModelConfig(model=P + "en_US-libritts_r-medium.onnx", tokens=P + "tokens.txt", data_dir=P + "espeak-ng-data"), num_threads=1)))
    wh = so.OfflineRecognizer.from_whisper(encoder=W + "encoder.int8.onnx", decoder=W + "decoder.int8.onnx", tokens=W + "tokens.txt", num_threads=1)
    zi = so.OnlineRecognizer.from_transducer(tokens=Z + "tokens.txt", encoder=Z + "encoder" + e, decoder=Z + "decoder" + e, joiner=Z + "joiner" + e, num_threads=1)
    out = []
    for i, sid in part:
        g = tts.generate(SAY[i], sid=sid); x = np.array(g.samples, np.float32); x = np.interp(np.arange(0, len(x), g.sample_rate / 16000), np.arange(len(x)), x)
        x = x / np.sqrt(np.mean(x[np.abs(x) > 50 / 32768] ** 2)) * 10 ** (-24 / 20); x = np.concatenate([np.zeros(4800), x, np.zeros(12800)])
        for room in ROOMS:
            for db in LEVELS:
                y = (x * (0 if db is None else 10 ** (db / 20)) + np.random.default_rng(i).normal(0, 10 ** (room / 20), len(x))); y = (np.clip(np.round(y * 32768), -32768, 32767) / 32768).astype(np.float32)  # 16 bit, as on a call
                s = wh.create_stream(); s.accept_waveform(16000, y); wh.decode_stream(s); a = s.result.text
                s = zi.create_stream(); s.accept_waveform(16000, y); s.input_finished()
                while zi.is_ready(s): zi.decode_stream(s)
                for name, t in (("whisper", a), ("zipformer", zi.get_result(s))): out.append((room, db, name, common(words(SAY[i]), words(t)), len(words(SAY[i])), len(words(t)), t))
    return out
if __name__ == "__main__":
    todo = [(i, sid) for i in range(len(SAY)) for sid in (11, 304)]
    with Pool(4) as p: R = sum(p.map(work, [todo[k::4] for k in range(4)]), [])
    print(f"{len(todo)} greetings. Share of their words written down from the echo alone; in brackets, greetings with at least one right word")
    for room in ROOMS:
        for name in ("whisper", "zipformer"):
            row = []
            for db in LEVELS: q = [r for r in R if r[0] == room and r[1] == db and r[2] == name]; row.append(f"{'none' if db is None else db}: {100 * sum(r[3] for r in q) / sum(r[4] for r in q):.0f}% ({sum(r[3] > 0 for r in q)})")
            print(f"noise {room} dBFS  {name:10}" + "  ".join(row))
    if "-v" in sys.argv: [print(r) for r in R if r[1] in (None, -60, -50)]

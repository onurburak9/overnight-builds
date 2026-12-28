"""Builds data.json and the audio for the page. usage: python -m page.build held|dev   (needs AN4 and ffmpeg)"""
import sys, json, subprocess, numpy as np
from evals import an4
from evals.align import align
from evals.transcribe import degrade
from evals.alphabet import CAND
from evals.alphabet_check import best, hit, R as ALPHA, NATO
from evals.simulate import World, Caller
from sayback.flow import Capture, WORDS
from sayback.spoken import parse
which = sys.argv[1]
T = {(s, c): {r["id"]: r for r in map(json.loads, open(f"results/stt_{s}_{c}_all.jsonl"))} for s in ("parakeet", "whisper") for c in ("studio", "hd", "phone")}
A4 = {u["id"]: u for u in an4.load()}
def cells(ref, got):
    out, before = [None] * len(ref), ""
    for op, i, j in align(ref, got):
        if op == "extra":
            k = next((n for n in range(len(out) - 1, -1, -1) if out[n] is not None), None)
            if k is None: before += got[j]
            else: out[k] += got[j]
        else: out[i] = got[j] if j is not None else ""
    out[0] = before + out[0]; return out
def mp3(path, clips):
    x = np.concatenate(clips); subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "f32le", "-ar", "16000", "-ac", "1", "-i", "-", "-b:a", "32k", path], input=x.astype("<f4").tobytes(), check=True)
def trim(x):
    e = np.abs(x) > 0.03 * np.abs(x).max(); i = np.flatnonzero(e); return x[max(0, i[0] - 1600):i[-1] + 2400]
norm = lambda x: x / (np.sqrt(np.mean(x**2)) + 1e-6) * 0.08
P = [u for u in A4.values() if u["ref"] == "PITTSBURGH" and not u["cmd"]]
who, at, S = [], 0, {c: [] for c in ("studio", "hd", "phone")}
for u in P:
    x = trim(an4.audio(u["path"])[0]); n = len(x)
    for c in S: S[c] += [np.clip(norm(degrade(x, c, u["id"]))[:n], -1, 1), np.zeros(4000, np.float32)]
    who.append(dict(at=round(at / 16000, 3), len=round(n / 16000, 3), heard={f"{s}|{c}": cells(u["ref"], parse(T[s, c][u["id"]]["text"])) for s, c in T})); at += n + 4000
for c, L in S.items(): mp3(f"clips/pittsburgh-{c}.mp3", L)
QUIZ = ["an295-ffmm-b", "an111-mdcs2-b", "an242-mdcs-b", "an366-mtos-b", "an328-ftal-b", "an329-ftal-b"]
quiz = []
for i, uid in enumerate(QUIZ):
    u = A4[uid]; mp3(f"clips/quiz-{i}.mp3", [np.clip(norm(degrade(trim(an4.audio(u["path"])[0]), "phone", uid)), -1, 1)])
    quiz.append(dict(said=u["ref"], parakeet=parse(T["parakeet", "phone"][uid]["text"]), whisper=parse(T["whisper", "phone"][uid]["text"]), hd=parse(T["parakeet", "hd"][uid]["text"])))
# three calls through the real flow code
def talk(uid, policy, answers, second=None, **kw):
    c = Capture(kind="name" if A4[uid]["kind"] == "letters" else "code", policy=policy, **kw); s = c.start(); r = T["parakeet", "phone"][uid]
    L = [("agent", s.say), ("caller", " ".join(A4[uid]["ref"]), r["text"])]; other = T[second, "phone"][uid]["text"] if second else None
    if second: L[-1] = (*L[-1], other)
    s = c.on_answer(r["text"], r["tokens"], r["ts"], r["lp"], second=other); vals = [c.value]
    for said, wrote in answers: L += [("agent", s.say), ("caller", said, wrote)]; s = c.on_answer(wrote); vals.append(c.value)
    assert s.done, (uid, s); return dict(id=uid, lines=L, value=s.value, status=s.status, truth=A4[uid]["ref"], vals=vals)
calls = [talk("cen5-mrcb-b", "second+ask", [("P as in Peter", "He is in Peter."), ("B as in boy", "He isn't boy."), ("Yes", "Yes.")], second="whisper"),
         talk("cen5-mrcb-b", "doubt", [("P as in Peter", "He is in Peter."), ("B as in boy", "He isn't boy.")]),
         talk("cen5-mrcb-b", "readback", [("No, it's P as in Peter", "No, it's P as in Peter."), ("P as in Peter", "He is in Peter."), ("Yes", "Yes.")]),
         talk("cen5-mrcb-b", "readback", [("Yes", "Yes.")])]
mp3("clips/call.mp3", [np.clip(norm(degrade(trim(an4.audio(A4["cen5-mrcb-b"]["path"])[0]), "phone", "cen5-mrcb-b")), -1, 1)])
def rate(words): return {c: [sum(hit(p) for p in ALPHA if p["letter"] == c and p["word"] == w), sum(p["letter"] == c and p["word"] == w for p in ALPHA)] for c, w in words.items()}
first = {c: CAND[c][0] for c in CAND}
ADVICE = [
 ("Phone numbers: set the length, run two recognisers, and skip the read-back when they agree.", "On 82 ten-digit numbers Parakeet and Whisper agreed on 66, and all 66 were right, which still allows up to 5 wrong per 100. On a noisy line they agreed on 59 and one was wrong, so keep the read-back where a mistake is costly. The check takes about 1 second where a read-back takes 6. Set the length, because a caller who pauses halfway makes both recognisers agree on half a number."),
 ("Names: ask about the letter the two recognisers disagree on, then read back.", "In whole calls, names saved wrong fell from 14.7 to 8.5 per 100 for the same time. Skip the read-back only when both agree and the name is a common one. With one recogniser, just read back."),
 ("Codes: say a word for the letters a phone line blurs.", "\"V as in Virginia\", for B C D E G P T V Z F S M N only. If callers catch a wrong word as easily as any other clear mistake, codes saved wrong fall from 14 to 5 per 100, for about 4 more seconds and a few more given up. A second recogniser did little for codes, because both write V as B or D."),
 ("Count how often the second recogniser is late.", "When it misses its deadline the agent just reads back, so nothing looks broken and the gain is gone. The task reports it as result.second, and example/agent.py counts it for Prometheus. The second one costs about a tenth of a cent per value at LiveKit's list prices."),
 ("Handle silence and half-yeses.", "Speech-to-text wrote nothing for a short \"yes\" about 2 times in 100, and the first version of this task then waited for ever. Ask again after a few seconds. And \"Yes, it's P as in Peter\" is a correction: only a plain yes confirms."),
 ("Get HD voice on the line.", "It lifts names from 72% to 87% right before you ask anything. LiveKit already prefers the G.722 HD codec, so what's left is your carrier: LiveKit's own numbers have it, Telnyx offers it on US local numbers, and Twilio began rolling it out in the US in November 2026. Check the codec on your recent calls."),
 ("Look up callers you may already know.", "Take an exact match, and offer the one record that differs by a letter. With 1,000 surnames on file, 3 per 100 went wrong in 3 seconds. Ask for a second detail before you show an account: at 10,000 names, 2 in 100 strangers matched somebody."),
 ("Keep wrong read-backs out of the model's history.", "LiveKit copies a task's lines into the agent that called it: the wrong \"I have T, A, B\" too, and not the caller's \"no\". The model may repeat it later. Pass keep_history=False here, or clean the history yourself.")]
data = dict(advice=ADVICE, live=[json.load(open("results/calls/tapes.json"))[i] for i in (1, 0, 2)], two=json.load(open("results/second_held_parakeet_whisper_phone.json")), dir=json.load(open("results/directory_held.json")), hd=json.load(open("results/hd_flow.json")), pitt=who, quiz=quiz, calls=calls, alpha=[dict(l=c, w=[[W[c], *r[c]] for W, r in ((first, rate(first)), (NATO, rate(NATO)), (WORDS, rate(WORDS)))]) for c in CAND],
            grid=json.load(open(f"results/grid_{which}.json")), which=which, grid2=json.load(open("results/grid_held_whisper.json")), first=json.load(open(f"results/first_{which}.json")))
json.dump(data, open("data.json", "w"), separators=(",", ":"))
print(len(who), "callers", round(at / 16000), "s"); [print(c["policy"] if "policy" in c else "", *map(str, c["lines"]), c["value"], c["status"], sep="\n  ") for c in calls]

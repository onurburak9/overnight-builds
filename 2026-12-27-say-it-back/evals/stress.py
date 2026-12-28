"""What AN4 lacks: doubles, hesitations, self-corrections, teens, dashes. Synthetic voices over the phone line. usage: stress.py system voices"""
import sys, json, zlib, numpy as np
from evals import stt, phone
from evals.replies import tts
from sayback.spoken import cue_words, parse as rules
from sayback.flow import CUES
parse = lambda t: cue_words(t, CUES) or rules(t)
S = [("four one five, double five, one, two, triple zero.", "4155512000"), ("four one five, um, five five five, oh one, uh, two three.", "4155550123"),
     ("five one oh, five five five, nineteen eighty four.", "5105551984"), ("two one two, five five five, seven, no, sorry, nine, one oh one.", "2125559101"),
     ("eight hundred, five five five, twelve hundred.", "8005551200"), ("A B, dash, double four, X.", "AB44X"), ("S M I, double T, E N.", "SMITTEN"),
     ("K A, no wait, C A R L A.", "CARLA"), ("R Q Z, eight four, sorry, eight five.", "RQZ85"), ("It's M C, capital D, O N A L D.", "MCDONALD"),
     ("O apostrophe B R I E N.", "OBRIEN"), ("B for boy, A for apple, K for kite, E for Edward, R for Robert.", "BAKER"), ("My number is six one seven, five five five, oh one nine nine.", "6175550199"),
     ("Smith, S M I T H.", "SMITH"), ("Garcia. That's G A R C I A.", "GARCIA")]
if __name__ == "__main__":
    import os; F = f"results/stress_{sys.argv[1]}.json"; out = json.load(open(F)) if os.path.exists(F) and "again" not in sys.argv else []
    if not out: rec = stt.make(sys.argv[1], 2); T = tts()
    for v in (range(40, 40 + int(sys.argv[2])) if not out else ()):
        for i, (t, want) in enumerate(S):
            a = T.generate(t, sid=zlib.crc32(f"v{v}".encode()) % 904, speed=1.0); x = np.asarray(a.samples, np.float32); x = x / (np.sqrt(np.mean(x**2)) + 1e-6) * 0.06
            z = np.zeros(a.sample_rate // 2, np.float32)
            r = stt.run(rec, phone.channel(np.concatenate([z, x, z]), a.sample_rate, np.random.default_rng([v, i]), noise_db=-45))
            out.append(dict(i=i, said=t, want=want, text=r["text"], voice=v))
    json.dump(out, open(f"results/stress_{sys.argv[1]}.json", "w"))
    for i, (t, want) in enumerate(S):
        L = [o for o in out if o["i"] == i]; g = [parse(o["text"]) for o in L]
        print("; ".join(o["text"] for o, x in zip(L, g) if x != want)); print(f"{sum(x == want for x in g)}/{len(g)}  as typed: {parse(t) == want}  {want}  <- {L[0]['text']} -> {g[0]}")

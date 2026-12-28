"""Which example word survives the phone line? For each letter, several words, several synthetic voices, one or more recognisers.
Scored as the flow scores it when the caller spells a whole name that way: does the letter come out of `cue_words`?
usage: alphabet.py system nvoices first_voice"""
import sys, json, zlib, numpy as np
from evals import stt, phone
from evals.replies import tts
C = """A apple alpha Adam|B boy bravo banana Barbara|C Charlie cat Chicago|D David delta dog Denver|E Edward echo elephant Eric|F Frank foxtrot Florida
G George golf Georgia|H Harry hotel house Henry|I India igloo Ireland|J John Juliet Jennifer|K kite kilo kangaroo Kevin|L Larry Lima lemon London
M Mary Mike Michael Mexico|N Nancy November Nevada|O Oscar orange Oliver|P Peter papa Patrick pizza|Q queen Quebec|R Robert Romeo Richard
S Sam sierra Susan Seattle|T Tom tango Thomas Texas|U umbrella uniform uncle|V Victor Vincent Virginia|W William whiskey Washington Walter
X x-ray|Y yellow yankee Yolanda|Z zebra Zulu""".replace("\n", "|").split("|")
CAND = {l.split()[0]: l.split()[1:] for l in C}
OWN = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ", (["ant", "Andrea"], ["ball", "bear"], ["car", "cookie"], ["dad", "door"], ["egg", "Emily"], ["fish", "father"], ["girl", "green"],
    ["hat", "horse"], ["ice", "Isaac"], ["jam", "James"], ["kid", "king"], ["lion", "Laura"], ["moon", "mother"], ["nose", "nine"], ["onion", "Olivia"], ["pig", "Paul"], ["quiet", "quick"],
    ["rain", "red"], ["sun", "snake"], ["tiger", "Tina"], ["under", "up"], ["van", "violin"], ["water", "window"], ["xylophone"], ["yesterday", "young"], ["zoo", "zero"])))   # words the parser has never seen
if __name__ == "__main__":
    if sys.argv[4:] == ["own"]: CAND = OWN
    system, nv, v0 = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]); T = tts(); rec = stt.make(system); out = []
    for v in range(v0, v0 + nv):
        sid = zlib.crc32(f"v{v}".encode()) % 904
        for c, ws in CAND.items():
            for w in ws:
                a = T.generate(f"{c} as in {w}.", sid=sid, speed=1.0); x = np.asarray(a.samples, np.float32); sec = len(x) / a.sample_rate
                x = x / (np.sqrt(np.mean(x**2)) + 1e-6) * 0.06; z = np.zeros(a.sample_rate // 2, np.float32)
                y = phone.channel(np.concatenate([z, x, z]), a.sample_rate, np.random.default_rng([v, ord(c)]), noise_db=-45)
                out.append(dict(letter=c, word=w, voice=v, sec=round(sec, 2), text=stt.run(rec, y)["text"]))
        json.dump(out, open(f"results/{'own' if CAND is OWN else 'alphabet'}_{system}_{v0}.json", "w"))

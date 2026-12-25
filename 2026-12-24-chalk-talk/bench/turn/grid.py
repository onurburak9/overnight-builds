"""Does the page's formula (lib/turn.js) match LiveKit itself? 32 real-time calls, real audio, LiveKit's own detectors. About a minute.
python bench/turn/grid.py -> results/grid.txt"""
import asyncio, sys
from multiprocessing import Pool
sys.path.insert(0, "agent")
def ends(delay, hold, touches):
    end = delay
    for t in touches:
        if -0.15 < t < end: end = max(end, t + hold)
    return end
def one(a):
    from test_hold import call
    held, f, gap = a; word = f + gap
    turns, _ = asyncio.run(call(held, word, [f], 1.7 + word + 1.6, delay=0.8 if held else 0.3))
    e = ends(0.8, 2, [f]) if held else ends(0.3, 0, [f])
    return held, f, gap, len(turns) == 1, e >= word, round(e - word, 2)
if __name__ == "__main__":
    J = [(h, f, g) for h in (False, True) for f in (0.2, 0.5, 0.7, 1.1) for g in (0.6, 1.1, 1.7, 2.5)]
    with Pool(6) as p: R = p.map(one, J, chunksize=1)
    out = ["finger lands / then the word: one whole turn in LiveKit? (page's formula says)"]
    for h in (False, True):
        out.append("touches hold 2 s, 0.8 s of silence" if h else "LiveKit's default, 0.3 s")
        for f in (0.2, 0.5, 0.7, 1.1): out.append(f"  finger {f} s  " + "   ".join(f"+{g}: {'whole' if ok else 'cut'} ({'whole' if pr else 'cut'}{'' if ok == pr else ', DIFFERS, margin ' + str(m)})" for hh, ff, g, ok, pr, m in R if hh == h and ff == f))
    out.append(f"formula right in {sum(r[3] == r[4] for r in R)} of {len(R)}"); s = "\n".join(out); open("results/grid.txt", "w").write(s + "\n"); print(s)

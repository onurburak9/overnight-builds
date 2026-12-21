"""Fuzz the spec's 'replay never raises for bad log content' promise (turn_replay rung L/X).
Random logs mixing valid events, junk JSON, odd types, huge/negative/float-edge times, deep
nesting and unicode. Every line is a str (the API's contract). Counts exceptions per build.
Usage: python3 fuzz_turn_replay.py [n_logs] [--no-huge] (--no-huge: no ints too big for a float); deterministic (seed 7)."""
import glob, importlib.util, json, os, random, sys, traceback
HERE = os.path.dirname(os.path.abspath(__file__))

NO_HUGE = False

def rand_t(r, last):
    k = r.random()
    if k < 0.6: return round(last + r.choice([0, 0.1, 0.2, 0.3, 0.5, 1.0, r.random() * 3]), 3)
    if NO_HUGE: return r.choice([-1, 0, 1e308, 2**63, 0.1 + 0.2, True, None, "1", [1], {"a": 1}, 1e-320, -0.0])
    return r.choice([10**400, -1, 0, 1e308, 2**63, 0.1 + 0.2, True, None, "1", [1], {"a": 1}, 1e-320, -0.0])

def rand_val(r):
    return r.choice([True, False, 0, 1, "", "x", None, [], {}, 7 if NO_HUGE else 10**400, "wait stop", "Hi.", "ok"])

def event(r, last):
    ty = r.choice(["vad", "stt", "agent_audio", "tool", "config", "end", "vad", "stt", "agent_audio", "weird", 5, None])
    e = {"t": rand_t(r, last), "type": ty}
    if ty == "vad": e["speaking"] = r.choice([True, False, True, False, rand_val(r)])
    if ty == "agent_audio": e["playing"] = r.choice([True, False, True, False, rand_val(r)])
    if ty == "stt":
        e["text"] = r.choice(["Hi.", "wait stop now", "ok", "  ", "um so", "no, no", "a\nb", "\u00e9t\u00e9 \u2003 ok", rand_val(r)])
        e["final"] = r.choice([True, False, rand_val(r)])
    if ty == "tool":
        e["name"] = r.choice(["a", "b", "", 3, None]); e["phase"] = r.choice(["start", "end", "end", "x"])
    if ty == "config":
        for k in r.sample(["min_silence", "slow_silence", "max_wait", "interrupt_min", "bogus"], r.randint(0, 2)):
            e[k] = r.choice([0.5, 0, -1, 2 if NO_HUGE else 10**400, 1e308, True, "1", 1e-300])
    return e

def line(r, last):
    k = r.random()
    if k < 0.75:
        e = event(r, last)
        return json.dumps(e) if r.random() < 0.97 else json.dumps(e).replace('"t"', '"t", "t"', 0)
    return r.choice(["", "#c", "{", "[]", "null", "NaN", '{"t": NaN, "type": "end"}', '{"t": Infinity, "type":"vad","speaking":true}',
                     "[" * 3000 + "]" * 3000, '{"a":' * 2000 + "1" + "}" * 2000, "\ufeff{}", '{"t": 1, "type": "stt", "text": "\\ud800", "final": true}',
                     '{"t": 1e400, "type": "end"}'] + ([] if NO_HUGE else ['{"t": 12345678901234567890123456789, "type": "end"}']))

def logs(n, seed=7):
    r = random.Random(seed)
    for _ in range(n):
        last, out = 0.0, []
        for _ in range(r.randint(1, 25)):
            out.append(line(r, last))
            last += r.random()
        yield out

def load(path):
    spec = importlib.util.spec_from_file_location(f"m{abs(hash(path))}", path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m

def main(n):
    paths = [("reference", os.path.join(HERE, "reference", "turn_replay.py"))]
    paths += [(os.path.basename(os.path.dirname(p)), p) for p in sorted(glob.glob(os.path.join(HERE, "builds_saved", "turn_replay-*", "turn_replay.py")))]
    corpus = list(logs(n))
    out = {}
    for name, p in paths:
        m = load(p); fails = {}
        for lg in corpus:
            try:
                m.report(m.replay(lg))
            except Exception as e:
                key = f"{type(e).__name__} in {traceback.extract_tb(e.__traceback__)[-1].name}"
                fails[key] = fails.get(key, 0) + 1
        out[name] = {"logs": n, "raised": sum(fails.values()), "kinds": fails}
        print(f"{name:24s} raised on {sum(fails.values()):4d}/{n}  {fails}")
    fn = "fuzz_turn_replay_nohuge.json" if NO_HUGE else "fuzz_turn_replay.json"
    json.dump(out, open(os.path.join(HERE, "results", fn), "w"), indent=1)

if __name__ == "__main__":
    sys.setrecursionlimit(10000)
    args = [a for a in sys.argv[1:] if a != "--no-huge"]
    NO_HUGE = "--no-huge" in sys.argv
    main(int(args[0]) if args else 2000)

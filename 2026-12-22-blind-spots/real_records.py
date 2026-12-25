"""python real_records.py OUT.json [version or set ...]: every caller with real speech; is the booking still right? (4 workers)"""
import json, logging, os, sys, zlib
from concurrent.futures import ProcessPoolExecutor
from blindspots.checks import clock
from compare import careful_name, easy_name, sets
CAREFUL = bool(os.environ.get("CAREFUL"))  # callers who check the email at the read-back
NV = int(os.environ.get("NV", 1))  # voices per caller
VOICES = [0, 75, 100, 125, 150, 200, 250, 300]  # from voices.py
def one(a):
    logging.disable(logging.CRITICAL)
    from blindspots.realaudio import run_real
    s, n, v, digits, k = a; c = sets()[s][n]
    c = easy_name(c) if s == "scripted" else c
    c = careful_name(c) if CAREFUL else c
    voice = VOICES[(zlib.crc32(n.encode()) + 3 * k) % len(VOICES)]  # k: 1st, 2nd, 3rd voice for this caller
    r = run_real(c, voice=voice, version=v, digits=digits, write_heard=False); w = c["want"]
    ok = r["records"] == ([w] if w else [])
    # names and emails can't be told apart by ear ("Jo", "Joe"), so also score day, time and birth date alone
    core = lambda b: (b["day"], b["time"], b["dob"])  # noqa: E731
    core_ok = [core(b) for b in r["records"]] == ([core(w)] if w else [])
    rest = lambda b: {k: x for k, x in b.items() if k != "email"}  # noqa: E731
    one_right = len(r["records"]) == 1 and w and rest(r["records"][0]) == rest(w)
    email = "none" if not r["records"] else "right" if w and r["records"][0]["email"] == w["email"] else "link" if r["records"][0]["email"] == "by text link" else "wrong"
    said = [e["text"] for e in r["events"] if e["kind"] == "caller_start"]
    return dict(set=s, call=n, version=v, digits=digits, voice=voice, ok=ok, core_ok=core_ok, usable=ok or bool(one_right and email == "link"), email=email, gave_up=any(e["kind"] == "caller_gave_up" for e in r["events"]), records=r["records"], want=w, timed_out=r["timed_out"], said=said,
                stt=r["stt_text"], clock=clock(r, c), errors=r["errors"])
if __name__ == "__main__":
    vs = [int(x) for x in sys.argv[2:] if x.isdigit()] or [1, 2]; names = [x for x in sys.argv[2:] if not x.isdigit()] or ["scripted", "second", "third", "fifth"]
    S = {k: c for k, c in sets().items() if k in names}
    out = []
    jobs = [(s, n, v, True, k) for s in S for n in S[s] for k in range(NV) for v in vs]
    with ProcessPoolExecutor(4) as ex:
        for i, o in enumerate(ex.map(one, jobs)):
            out.append(o)
            if i % 24 == 23: print(i + 1, "of", len(jobs), file=sys.stderr, flush=True)
    json.dump(out, open(sys.argv[1], "w"), indent=1)
    for v in vs:
      for k in ("ok", "usable", "core_ok"): print(f"version {v} {k:8}", {s: f"{sum(o[k] for o in out if o['set'] == s and o['version'] == v)}/{len(S[s]) * NV}" for s in S})

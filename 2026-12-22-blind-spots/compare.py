"""python compare.py [-v] [set ...]: version 1 and version 2 of the agent on the same callers (sets: scripted, second, third)."""
import json, re, sys
from concurrent.futures import ProcessPoolExecutor
from blindspots.checks import LAYERS

def sets():
    from blindspots import calls, more_calls
    out = {"scripted": calls.CALLS, "second": more_calls.CALLS}
    try:
        from blindspots import third_calls, fourth_calls, fifth_calls, sixth_calls, seventh_calls, eighth_calls, ninth_calls; out["third"], out["fourth"], out["fifth"], out["sixth"], out["seventh"], out["eighth"], out["ninth"] = third_calls.CALLS, fourth_calls.CALLS, fifth_calls.CALLS, sixth_calls.CALLS, seventh_calls.CALLS, eighth_calls.CALLS, ninth_calls.CALLS
    except ImportError: pass
    return out

def easy_name(c):
    """The 16 scripted callers are all "Jo Lee", which recognisers write as "Jolie". With real speech they are Anna Parker."""
    t = json.dumps(c)
    for a, b in (("Jo Lee", "Anna Parker"), ("jo dot lee", "anna dot parker"), ("jo.lee", "anna.parker")): t = t.replace(a, b)
    return json.loads(t)

def careful_name(c):
    """careful(), and the same for the name: notices a wrong first name by ear or a wrong surname by its letters, and spells it back."""
    c, w = careful(c), c["want"]
    if not w: return c
    first, last = w["name"].split()[0], w["name"].split()[-1]
    rule = {"hear": rf"The visit is for (?!{first}\b[^.]*, {' '.join(last.upper())}\b(?! \w\b)).*all correct", "say": f"No, the name is {w['name']}, " + ", ".join(last.upper()) + "."}
    return dict(c, rules=[rule, *c["rules"]])

def careful(c):
    """The same caller, but listening: if the email read back isn't theirs, they say it again before agreeing. (A script that says yes
    to anything makes every misheard email look like the agent's fault alone.)"""
    from blindspots.pipeline import spell_email
    w = c["want"]
    if not w: return c
    local, domain = w["email"].split("@")
    own = re.escape(spell_email(w["email"]).rstrip(".")).replace(r"\ ", r"\s+")
    say = re.sub(r"([._+-])", lambda m: {".": " dot ", "_": " underscore ", "-": " dash ", "+": " plus "}[m[1]], f"{local} at {domain}")
    return dict(c, rules=[{"hear": rf"Your email is (?!{own}).*all correct", "say": f"No, the email is {say}.", "wait": 0.7}, *c["rules"]])

def clear_answers(c):
    """For the turn-taking bugs: the same calls with answers a recogniser gets right (a full year with no comma, a one-word email), so a miss is about timing."""
    t = json.dumps(easy_name(c))
    for a, b in (("anna dot parker", "parker"), ("anna.parker", "parker"), ("March 5th, 90", "March 5th 1990"), ('"90"', '"1990"')): t = t.replace(a, b)
    return json.loads(t)

def one(a):
    from blindspots.run import run_call, timeline
    s, n, v = a; c = sets()[s][n]
    r = run_call(c, version=v)
    w = c["want"]; ok = r["records"] == ([w] if w else [])
    use = LAYERS if w else ("clock", "mirror")  # with nothing to book there is no expected tool list
    f = {k: p for k in use if (p := LAYERS[k](r, c))}
    if not ok: f["record"] = f.get("record") or [f"booked {r['records']}, nobody agreed to it"]
    said = [f"{t:6.1f} {who:10} {x}" for t, who, x in timeline(r)]
    return s, n, v, ok, f, said, r["errors"] + [str(e) for e in r["events"] if e["kind"] in ("close_error",)] + (["timed out"] if r["timed_out"] else [])

if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a not in ("-v", "3")]; S = sets(); VERSIONS = (1, 2, 3, 4, 5, 6, 7, 8)
    jobs = [(s, n, v) for s in (args or S) for n in S[s] for v in VERSIONS]
    out = {}
    with ProcessPoolExecutor(4) as ex:
        for s, n, v, ok, f, said, err in ex.map(one, jobs):
            out.setdefault(s, {}).setdefault(n, {})[f"v{v}"] = dict(ok=ok, found=f, errors=err, said=said, empty=any(re.search(r"I have on \w+day", x) for x in said))
    for s, cs in out.items():
        print(s, len(cs), "callers; right record:", *(f"v{v} {sum(c[f'v{v}']['ok'] for c in cs.values())}" for v in VERSIONS))
        for n, c in cs.items():
            if c["v4"]["found"] or c["v5"]["ok"] != c["v4"]["ok"] or c["v6"]["ok"] != c["v4"]["ok"] or c["v7"]["ok"] != c["v5"]["ok"]:
                print(f"  {n:24}", *(f"{v} {'ok' if c[v]['ok'] else 'WRONG':5}" for v in c), {k: p[0][:200] for k, p in c["v4"]["found"].items()})
                if c["v7"]["empty"]: print("     offers no times")
                if "-v" in sys.argv and not c["v4"]["ok"]: print("\n".join("      " + x for x in c["v4"]["said"]))
    for cs in out.values():
        for c in cs.values():
            for v in c.values(): v.pop("said"); v["found"] = {k: p[:1] for k, p in v["found"].items()}
    json.dump(out, open("compare_" + "_".join(args or ["all"]) + ".json", "w"), indent=1)

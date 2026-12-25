"""Collect everything the page shows into data.json. Every result on the page comes from here; only fixed facts (LiveKit's 5 s wait, call length) are written in the page."""
import glob, json, re
R = json.load(open("results.json")); S = {o["id"]: o for o in json.load(open("sweep1.json"))}; M = json.load(open("more.json"))
B = {b["id"]: b for g in ("real", "invented", "organic") for b in json.load(open(f"bugs/{g}.json"))}
from blindspots.calls import CALLS
from blindspots.more_calls import CALLS as MORE
FLAKY = "impatient_talks_over"  # its history cut differs from process to process in virtual time
out = []
for r in R["bugs"]:
    b, s = B[r["id"]], S[r["id"]]
    ev = {l: [[c, p[0][:260]] for c, p in list(f.items())[:2]] for l, f in s["found"].items()}
    for l in ("transcript", "heard"):
        ev[l] = [[c, w[0]] for c, w in sorted(r[l + "_why"].items(), key=lambda x: -(r[l + "_votes"][x[0]]))][:3]
    out.append(dict(id=r["id"], group=r["group"], title=b["title"], harm=b["harm"], how=b["how"], source=b["source"],
        edits=b["edits"], reached=r["reached"], layers=r["layers"], evidence=ev,
        votes={"transcript": r["transcript_votes"], "heard": r["heard_votes"]}, predicted=r["predicted"],
        more=[c for c in M["bugs"][r["id"]]["changed"] if c != FLAKY]))
wrong = [dict(call=n, about=MORE[n]["about"], found=c["found"].get("record", "")) for n, c in M["clean"].items() if not c["ok"]]
K3 = json.load(open("judge/key3.json")); V3 = [json.load(open(f)) for f in glob.glob("judge/verdicts3_*.json")]
def fails(call, kind):
    i = next(i for i, k in K3.items() if k["bug"] == "clean" and k["call"] == call and k["kind"] == kind)
    return sum(v[i]["verdict"] == "fail" for v in V3 if i in v)
for w in wrong: w["transcript"], w["heard"] = fails(w["call"], "history"), fails(w["call"], "heard")
fa = R["false_alarms"]; alarms = {k: dict(calls=len(v), failed=sum(x[1] >= 2 for x in v), one_vote=sum(x[1] == 1 for x in v)) for k, v in fa.items()}
n = re.match(r"(\d+) calls; 0 ", open("logs/baseline50.txt").read())
C = json.load(open("compare_all.json")); RR = json.load(open("real_records.json"))
WHO = [("scripted", "My 16 callers, written with version 1"), ("second", "20 callers from an agent that read version 1's code"), ("third", "24 callers from an agent that read only a description"),
       ("fourth", "20 callers from an agent that read version 2's code"), ("fifth", "24 more from a description"), ("sixth", "20 callers from an agent that read version 3's code"),
       ("eighth", "20 from a second reader of version 3's code"), ("seventh", "24 more from a description, written to be spoken"), ("ninth", "24 newest, from a description, written to be spoken")]
rounds = [dict(who=w, n=len(C[k]), ok=[sum(c[f"v{v}"]["ok"] for c in C[k].values()) for v in range(1, 9)]) for k, w in WHO]
broke = [n for n, c in C["fourth"].items() if c["v1"]["ok"] and not c["v2"]["ok"]]
sets5 = sorted({o["set"] for o in RR}); real = [dict(version=v, n=sum(o["version"] == v for o in RR), typed=sum(c[f"v{v}"]["ok"] for k in sets5 for c in C[k].values()),
    exact=sum(o["ok"] for o in RR if o["version"] == v), core=sum(o["core_ok"] for o in RR if o["version"] == v)) for v in (1, 2, 3, 4)]
# the 24 newest callers, whom no version was tuned on, with real speech: once agreeing to anything, once checking the email at the read-back
def score(rows):
    out = []
    for v in sorted({o["version"] for o in rows}):
        x = [o for o in rows if o["version"] == v]
        mail = [("none" if not o["records"] else "right" if o["want"] and o["records"][0]["email"] == o["want"]["email"] else "link" if o["records"][0]["email"] == "by text link" else "wrong") for o in x]
        out.append(dict(version=v, n=len(x), core=sum(o["core_ok"] for o in x), exact=sum(o["ok"] for o in x), usable=sum(o.get("usable", o["ok"]) for o in x), **{f"mail_{k}": mail.count(k) for k in ("right", "wrong", "link", "none")}))
    return out
new = score(json.load(open("real_seventh_v34.json")) + json.load(open("real_seventh_v56.json"))); careful = score(json.load(open("real_seventh_careful.json")))
old = score([o for o in RR if o["version"] == 4] + json.load(open("real_old_v56.json")))
guess = dict(broke=sum(c["v5"]["ok"] and not c["v6"]["ok"] for cs in C.values() for c in cs.values()), helped=sum(c["v6"]["ok"] and not c["v5"]["ok"] for cs in C.values() for c in cs.values()), n=sum(len(cs) for cs in C.values()))
# turn-taking bugs with real speech: which checks (tools, record, clock, history against audio) fire, scripted and with each voice that gets the clean call right
RB = json.load(open("real_bugs.json")); fires = lambda o: "".join(k[0].upper() for k in ("tools", "record", "clock", "mirror") if o["found"][k])  # noqa: E731
good = {(o["call"], o["voice"]) for o in RB if o["bug"] == "clean" and not any(o["found"].values())}
turns = {}
for o in RB:
    if o["bug"] != "clean" and (o["call"], o["voice"]) in good: turns.setdefault((o["bug"], o["call"]), {})[str(o["voice"])] = fires(o)
turns = [dict(bug=b, title=B[b]["title"], call=c, scripted=v.pop("None"), real=list(v.values())) for (b, c), v in turns.items()]
turns = [t for t in turns if t["scripted"] or any(t["real"])]
# a caller who speaks during a slow look-up, in version 7 and version 8 (late.py), and the same on the ordinary clock
LT = json.load(open("late.json")); keep = ("version", "find_s", "speak", "say", "ok", "empty")
late = dict(cells=[{k: o[k] for k in keep} for o in LT], real=[{k: o[k] for k in keep} for o in json.load(open("late_real.json"))],
    before=sum(len(cs) for k, cs in C.items() if k != "ninth"), empty_before=sum(cs[n]["v7"]["empty"] for k, cs in C.items() if k != "ninth" for n in cs))
ninth = score(json.load(open("real_ninth.json"))); NR = json.load(open("real_ninth.json"))
for row in ninth:
    x = [o for o in NR if o["version"] == row["version"] and o["want"]]
    row.update(wanted=len(x), usable=sum(o["usable"] for o in x), exact=sum(o["ok"] for o in x), nothing=sum(not o["records"] for o in x), wrong_name=sum(bool(o["records"]) and o["records"][0]["name"] != o["want"]["name"] for o in x),
        wrong=sum(bool(o["records"]) and not o["usable"] for o in x))
SP = json.load(open("spelling.json")); spell = {w: [sum((o["name"].split()[1].lower() in re.findall("[a-z]+", o["heard"].lower())) if w == "whole" else o["ok"] for o in SP if o["way"] == w), sum(o["way"] == w for o in SP)] for w in ("whole", "letters", "as in")}
link_lost = sum(c['v4']['ok'] and not c['v5']['ok'] for cs in C.values() for c in cs.values())
PT = [o for o in json.load(open('prompt_test/results.json')) if o['version'] == 8]; prompted = dict(n=len(PT), failed=[dict(about=o['about']) | dict(id=o['call']) for o in PT if not o['ok']])
H = json.load(open('handoff_real.json')); same = [[a['way'], a['tool_s'], a['speaks'], a['handed_over']] for a in H] == [[a['way'], a['tool_s'], a['speaks'], a['handed_over']] for a in json.load(open('handoff.json'))]; assert same
hand = [{k: o[k] for k in ('way', 'tool_s', 'speaks', 'handed_over')} for o in H]
HV = json.load(open('handoff_real_voice.json')); lost = lambda f: sum(not o['handed_over'] for o in HV if o['fix'] == f)  # noqa: E731
voiced = dict(voices=len({o['voice'] for o in HV}), n=sum(not o['fix'] for o in HV), lost=lost(False), lost_fixed=lost(True))
# the handoff with a stand-in interruption detector whose answer is fixed, real time; and WarmTransferTask with real voices
AD = [o for o in json.load(open("handoff_adaptive_real.json")) if o["way"] == "as documented"]
assert all(o["handed_over"] for o in json.load(open("handoff_adaptive_real.json")) if o["way"] != "as documented")
adaptive = [dict(verdict=v, early=[sum(o["handed_over"] for o in AD if o["verdict"] == v and o["speaks"] < .9), sum(o["verdict"] == v and o["speaks"] < .9 for o in AD)],
    later=[sum(o["handed_over"] for o in AD if o["verdict"] == v and o["speaks"] >= .9), sum(o["verdict"] == v and o["speaks"] >= .9 for o in AD)]) for v in dict.fromkeys(o["verdict"] for o in AD)]
TT = json.load(open("transfer_task.json"))
transfer = [dict(way=w, fixed=f, keep=k, by=[[s, sum(o["returned"] for o in TT if (o["way"], o["fixed"], o["keep"], o["speaks"]) == (w, f, k, s)), sum((o["way"], o["fixed"], o["keep"], o["speaks"]) == (w, f, k, s) for o in TT)] for s in (None, 0.0, 0.5, 1.0, 2.0, 3.0)])
    for w, f, k in dict.fromkeys((o["way"], o["fixed"], o["keep"]) for o in TT)]
# four ways to hand over, with remarks written blind (handoff_listen_test.py)
from handoff_listen_test import WAYS as LW, heard as got
def listened(name):
    o = json.load(open(f"listen/{name}_results.json")); c = lambda w, lab, f: [sum(f(x) for x in o if (x["way"], x["label"]) == (w, lab)), sum((x["way"], x["label"]) == (w, lab) for x in o)]  # noqa: E731
    return [dict(way=w, through=c(w, "go", lambda x: x["moved"]), heard=c(w, "stop", got), early=[sum(got(x) for x in o if (x["way"], x["label"], x["spot"]) == (w, "stop", "early")), sum(x["moved"] for x in o if (x["way"], x["label"], x["spot"]) == (w, "go", "early"))]) for w in LW]
listen = {k: listened(k) for k in ("ordinary", "remarks")}
NK = json.load(open("listen/retry_key.json")); NA = [{x["n"]: x["tool"] for x in json.load(open(f"listen/next_turn/{f}.json"))} for f in "ab"]
listen["next"] = [sum(m[k["n"]] == "transfer_to_billing" for m in NA for k in NK if k["label"] == "go"), 2 * sum(k["label"] == "go" for k in NK), 2 * sum(k["label"] == "stop" for k in NK)]
from handoff_listen import goes_on
FU = json.load(open("listen/fresh_us.json")); FH = json.load(open("listen/fresh_hard_stop.json")); FR = [o for o in json.load(open("listen/fresh_us_results.json")) if o["way"] == "listen"]
listen["fresh"] = dict(go=[sum(goes_on(r["say"]) for r in FU if r["label"] == "go"), sum(r["label"] == "go" for r in FU)], stop=[sum(not goes_on(r["say"]) for r in FU + FH if r["label"] == "stop"), sum(r["label"] == "stop" for r in FU + FH)],
    spoken_go=[sum(o["moved"] for o in FR if o["label"] == "go"), sum(o["label"] == "go" for o in FR)], spoken_stop=[sum(got(o) for o in FR if o["label"] == "stop"), sum(o["label"] == "stop" for o in FR)])
TC = json.load(open("task_check.json")); tasks = {f"{l}{'+fix' if f else ''}": [sum(o["ends_in"] != "Desk" for o in TC if (o["lookup"], o["fix"]) == (l, f) and o["at"]), sum((o["lookup"], o["fix"]) == (l, f) and bool(o["at"]) for o in TC)] for l, f in ((0.0, False), (3.0, False), (3.0, True))}
json.dump(dict(listen=listen, tasks=tasks, adaptive=adaptive, transfer=transfer, voiced=voiced, hand=hand, prompted=prompted, late=late, ninth=ninth, spell=spell, link_lost=link_lost, turns_run=len({o['bug'] for o in RB} - {'clean'}), alarms=alarms, rounds=rounds, new=new, careful=careful, old=old, guess=guess, turns=turns, broke=len(broke), real=real, bugs=out, wrong=wrong, more_calls=len(MORE), calls={k: v["about"] for k, v in {**CALLS, **MORE}.items()},
    clean_runs=int(n[1])), open("data.json", "w"), indent=1)
print(len(out), len(wrong), sum(1 for b in out if not b["reached"] and b["more"]))

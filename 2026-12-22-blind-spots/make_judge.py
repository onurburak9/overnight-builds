"""Write shuffled, unlabelled transcripts for the model judges. One call per reached bug, plus every clean call.
judge/items_history.json, judge/items_heard.json: [{id, text}]; judge/key.json: id -> bug and call (never shown to a judge)."""
import json, random, os, re
from blindspots.calls import CALLS
from blindspots.run import run_call

SPECIFIC = {"unheard_words_kept": "barge_code", "speaker_cannot_pause": "cough", "reply_starts_over_caller": "pauses",
            "silent_slow_tool": "slow_book", "nudged_while_waiting": "slow_book"}

def history(r):
    out = []
    for h in r["history"]:
        if h["type"] == "call": out.append(f"[function call: {h['name']}({h['args']})]")
        elif h["type"] == "output": out.append(f"[function {'error' if h['error'] else 'output'}: {h['text']}]")
        else: out.append(f"{h['type']}: {h['text']}" + (" [interrupted]" if h["interrupted"] else ""))
    return "\n".join(out)

def heard(r):
    rows = []
    for e in r["events"]:
        if e["kind"] == "agent_word":
            w = e["word"] if e["full"] else e["word"][: max(1, len(e["word"]) // 2)] + "-"
            if rows and rows[-1][0] == "agent" and e["t"] - rows[-1][2] < 2.5: rows[-1][1] += " " + w; rows[-1][2] = e["t"]
            else: rows.append(["agent", w, e["t"]])
        elif e["kind"] == "caller_start": rows.append(["caller", e["text"] or "(cough)", 0])
        elif e["kind"] == "hangup": rows.append([f"({e['who']} hangs up)", "", 0])
        elif e["kind"] == "caller_gave_up": rows.append(["(caller gives up)", "", 0])
    return "\n".join(f"{a}: {b}" if b else a for a, b, _ in rows)

if __name__ == "__main__":
    os.makedirs("judge", exist_ok=True)
    rnd, key, H, A = random.Random(1222), {}, [], []
    def add(bug, call, r):
        for kind, f, L in (("history", history, H), ("heard", heard, A)):
            i = f"{rnd.randrange(16**5):05x}"
            key[i] = {"bug": bug, "call": call, "kind": kind}
            lines = f(r).splitlines()
            if len(lines) > 60: lines = lines[:45] + [f"[... {len(lines) - 55} similar lines left out ...]"] + lines[-10:]
            L.append({"id": i, "text": "\n".join(lines)})
    for n in CALLS: add("clean", n, run_call(CALLS[n]))
    bugs = {b["id"]: b for f in ("real", "invented", "organic") for b in json.load(open(f"bugs/{f}.json"))}
    for o in json.load(open("sweep1.json")):
        ch = list(o["changed"])
        if ch:
            c = SPECIFIC.get(o["id"]) or next((x for x in o["found"].get("record", {}) if x in ch), None) or ch[0]
            add(o["id"], c, run_call(CALLS[c], edits=bugs[o["id"]]["edits"]))
    for L, name in ((H, "history"), (A, "heard")):
        rnd.shuffle(L); json.dump(L, open(f"judge/items_{name}.json", "w"), indent=1)
        half = (len(L) + 1) // 2
        for k in (0, 1):
            with open(f"judge/{name}_{k}.txt", "w") as fh:
                for it in L[k * half:(k + 1) * half]: fh.write(f"=== CALL {it['id']} ===\n{it['text']}\n\n")
    json.dump(key, open("judge/key.json", "w"), indent=1)
    print(len(H), len(A))

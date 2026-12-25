"""python real_bugs.py OUT.json: the turn-taking bugs again with real speech. Does each check still see what it saw in the scripted call?
Whisper-style digits are turned back into words, so version 1 can finish its calls and only the planted bug differs."""
import json, logging, sys
from concurrent.futures import ProcessPoolExecutor
from blindspots.checks import HISTORY_SLACK, LAYERS, plain  # noqa: F401
from blindspots.calls import CALLS
from compare import clear_answers
PAIRS = {"unheard_words_kept": ["barge_in", "barge_code"], "paused_audio_counted_played": ["cough", "barge_in"],
         "reply_starts_over_caller": ["pauses", "slow_hello"], "resumes_too_early": ["pauses", "barge_in"],
         "speaker_cannot_pause": ["cough", "barge_in"], "split_answer_lost": ["pauses"], "last_words_lost_at_hangup": ["yes_and_gone"],
         "silent_slow_tool": ["slow_hello"], "reads_last_item": ["barge_in"], "last_sentence_never_voiced": ["plain"], "voice_dies_silently": ["voice_drops"]}
VOICES = (75, 100, 250, 400)  # voices_clean.py: with these the clean agent gets the calls right (75 and 250 not "pauses", so those cells are left out)
def one(a):
    logging.disable(logging.CRITICAL)
    from blindspots.realaudio import run_real
    from blindspots.run import run_call
    bug, n, voice = a
    edits = next((b["edits"] for g in ("real", "invented", "organic") for b in json.load(open(f"bugs/{g}.json")) if b["id"] == bug), None)
    c = clear_answers(CALLS[n])
    if voice is not None: r = run_real(c, edits, voice=voice, digits=False)
    else: r = run_call(c, edits)
    ev = [e for e in r["events"] if e["kind"] in ("cut", "false_interruption", "hangup")]
    return dict(bug=bug, call=n, voice=voice, found={k: f(r, c)[:2] for k, f in LAYERS.items()}, stt=r.get("stt_text"),
                heard=r.get("heard_text"), said=[h["text"] for h in r["history"] if h["type"] == "assistant"], marks=ev, records=r["records"])
if __name__ == "__main__":
    calls = sorted({n for v in PAIRS.values() for n in v})
    jobs = [(b, n, v) for b, ns in {"clean": calls, **PAIRS}.items() for n in ns for v in (None, *VOICES)]
    with ProcessPoolExecutor(4) as ex: out = list(ex.map(one, jobs))
    json.dump(out, open(sys.argv[1], "w"), indent=1, default=float)
    rows, clean = {}, {(o["call"], o["voice"]): not any(o["found"].values()) for o in out if o["bug"] == "clean"}
    for o in out: rows.setdefault((o["bug"], o["call"]), {})[o["voice"]] = "".join(k[0].upper() for k in LAYERS if o["found"][k]) or "-"
    for k, v in rows.items(): print(f"{k[0]:30}{k[1]:14} scripted {v[None]:5} real {[v[x] if clean[k[1], x] else 'n/a' for x in VOICES]}")

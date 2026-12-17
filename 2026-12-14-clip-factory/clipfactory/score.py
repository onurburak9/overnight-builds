"""Candidate windows, transparent features, a weighted score, and non-overlapping top-K.

Default weights were frozen at 11:40 PM on Dec 14, before any benchmark run (recorded in the night's run log).
"""
from __future__ import annotations

import math
import re
from collections import Counter

STOP = set("""a an the and or but so if then of to in on at by for with from as is are was were be been
being it its this that these those i you he she we they me him her us them my your our their mine
do does did have has had not no yes yeah just like really very can could would should will
what which who whom how when where why there here all any some more most such than too also
about into over out up down off only own same other again once um uh oh okay ok right well
gonna wanna kind sort thing things lot get got go going know mean think say said dont im its
thats youre were theyre ive id ill isnt wasnt arent""".split())

FILLER = re.compile(r"\b(um+|uh+|yeah|right|okay|ok|like|you know|i mean|kind of|sort of|anyway)\b", re.I)
WEAK_START = re.compile(r"^\s*(and|so|but|because|or|um+|uh+|yeah|right|okay|ok|also|then|which|plus)\b", re.I)
HOOK = re.compile(
    # v9 (review fix, Dec 15 3:30 AM): word boundaries, so "history", "bestseller", "Nevertheless" no longer fire
    r"(\?|\b(?:here'?s the thing|the (secret|truth|trick|problem|mistake|lesson) (is|was)|nobody|never|always|"
    r"biggest|worst|best|i remember|turns? out|the craziest|unpopular opinion|hot take|"
    r"let me tell you|stor(?:y|ies)|you won'?t believe|honestly|the real reason)\b)", re.I)
TURN = re.compile(r"\b(but then|turns? out|instead|it turned out|the problem (is|was)|so we|until|"
                  r"what actually|the lesson|we learned|that'?s when|which meant|realized)\b", re.I)
HOUSEKEEPING = re.compile(r"(share my screen|subscribe|can you (hear|see) me|we'?ll get to that|"
                          r"link (is )?in|in the chat|chat (is|says)|be right back|my mic|sponsor|"
                          r"let me (pull|bring) up|hold on|\bone sec\b|technical difficulties|welcome back|"
                          # v6 (12:50 AM Dec 15): ad reads. Found on held-out stream D in a CLI run, so it is
                          # a fix seen on held-out data; before/after on all 4 streams was in the run log.
                          r"promo code|discount code|with (our|my|the) code|use code|\d+ ?% off|percent off|"
                          r"brought to you by|sponsored by|today'?s sponsor|first order)", re.I)
NUMBER = re.compile(r"\b(\d+([.,]\d+)?%?|one|two|three|four|five|six|seven|eight|nine|ten|twenty|thirty|"
                    r"fifty|hundred|thousand|million|percent|half)\b", re.I)

# Context cues (v5, designed from the A+B error analysis at 12:20 AM Dec 15; C+D held out).
# A host inviting a story just before the window ("go ahead", "tell it"), and a short emotional reaction
# from someone just after it ("that's incredible", "oof"), are how conversations frame their best moments.
INVITE = re.compile(r"(\bgo ahead\b|\bgo for it\b|^\s*go[.!]|\btell (it|us|them|the|that|me|people)\b|"
                    r"\bthe story\b|\bwhich brings (up|us)\b|\bwhat happened\b|\?\s*$)", re.I)
# v9 (review fix): dropped phrases copied verbatim from the A/B tuning scripts ("we disagree", "you're going
# to anyway", "people need to hear", "i love this one", "mug", "i can live with"); only generic cues remain.
REACTION = re.compile(r"(\bwow\b|\bincredible\b|\bamazing\b|\boh no\b|\boof\b|^\s*ha\b|\bhaha\b|\bno way\b|"
                      r"\bhurt\b|\blesson\b|\bwild\b|\bhilarious\b|\bterrible\b|\bbrutal\b|"
                      r"\bthat'?s (so |the |a |literally )?(great|good|amazing|incredible|wild|insane|crazy|true|it|fair)\b|"
                      r"\bfair\b|!)", re.I)
FLAT_ACK = re.compile(r"^\s*(okay|ok|cool|got it|sure|right|yeah|alright|mm+|uh huh|cool, cool)[.!,]?\s*"
                      r"(okay|ok|cool|got it|sure)?[.!]?\s*$", re.I)
VAGUE = re.compile(r"\b(the thing|that thing|this thing|the other (one|set|thing)|basically|kind of|sort of|stuff|"
                   r"whatever|like i said|as i said|we talked about|same as last time|from before)\b", re.I)
NARRATIVE = re.compile(r"\b(we had|so we|i remember|my first|one (day|time|call|night)|every time|and then|finally|"
                       r"i went|i thought|she|he|they all|turned out|ended up|the moment)\b", re.I)

DEFAULT_WEIGHTS = {
    # text
    "hook": 0.15, "complete": 0.15, "novelty": 0.20, "density": 0.15, "specifics": 0.10,
    "turn": 0.10, "length": 0.10, "housekeeping": -0.20,
    # v5 context and structure features: 0 in the frozen default, set in TUNED_WEIGHTS
    "invite": 0.0, "reaction": 0.0, "vague": 0.0, "narrative": 0.0, "sustained": 0.0,
    # audio (off in text-only mode)
    "loudness": 0.10, "rate": 0.05,
}
# Tuned weights (v5, 12:40 AM Dec 15): unit weights whose signs were learned on streams A+B only
# (tune.unit_weights, AUC margin 0.1, resegmented transcripts). Held-out C+D: 9/16 at IoU .3 and .5.
TUNED_WEIGHTS = {"hook": -0.1, "complete": 0.0, "novelty": 0.1, "density": 0.1, "specifics": 0.0, "turn": 0.0, "length": 0.1, "housekeeping": -0.1, "invite": 0.1, "reaction": 0.1, "vague": -0.1, "narrative": 0.1, "sustained": 0.1, "loudness": 0.0, "rate": 0.0}
# Dec 15 4:17 AM: the two alternatives for the open default-weights decision (CLI --weights ab|structure).
# AB_WEIGHTS = TUNED_WEIGHTS without the hand-set housekeeping -0.1 (that rule was found on held-out D):
# exactly the signs tune.unit_weights learns on A+B alone (results/v9/unit_ab_v9.json; same signs on v10 renders).
AB_WEIGHTS = dict(TUNED_WEIGHTS, housekeeping=0.0)
# STRUCTURE_WEIGHTS: length near 35 s + share of long unbroken speech, no words (the structure_only baseline).
STRUCTURE_WEIGHTS = {k: (0.1 if k in ("length", "sustained") else 0.0) for k in TUNED_WEIGHTS}
NAMED_WEIGHTS = {"tuned": TUNED_WEIGHTS, "ab": AB_WEIGHTS, "structure": STRUCTURE_WEIGHTS}
# v6 (12:52 AM): housekeeping -0.1 added by hand (a design prior, as in the frozen default) after a CLI run on
# held-out D picked an ad read. With it: 22/30 (D 5/8, was 3/8); without: 20/30. The D gain is NOT a blind result.
NEW_FEATURES = ["invite", "reaction", "vague", "narrative", "sustained"]
TEXT_FEATURES = ["hook", "complete", "novelty", "density", "specifics", "turn", "length", "housekeeping",
                 "invite", "reaction", "vague", "narrative", "sustained"]
AUDIO_FEATURES = ["loudness", "rate"]


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", text.lower())


def content_words(text: str) -> list[str]:
    return [w.replace("'", "") for w in words(text) if w.replace("'", "") not in STOP and len(w) > 2]


_END = re.compile(r"[.!?][\"')\]]*\s*$")


def ends_sentence(text: str) -> bool:
    return bool(_END.search(text.strip()))


_SUBORD = re.compile(r"^(when|whenever|if|because|although|though|while|since|after|before|as|and|but|so|or|"
                     r"once|until|unless|whereas)\b", re.I)


def looks_like_fragment(text: str) -> bool:
    """A short last 'sentence' that opens with a subordinator ("when we designed the table.") is usually
    a clause that VAD cut off at a comma, with a full stop Whisper added."""
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    last = parts[-1] if parts else ""
    return len(last.split()) <= 8 and bool(_SUBORD.match(last))


_TITLE_END = re.compile(r"\b(?:Dr|Mr|Mrs|Ms|Prof|St|Jr|Sr|vs)\.$", re.I)


def is_boundary_after(segments, k: int) -> bool:
    """True if a clip may end after segment k (and the next may start at k+1).

    Whisper puts a full stop wherever VAD cut the audio, even mid-sentence, so a full stop alone is not
    enough: the next segment must not start in lower case (a continuation like "and one of them...").
    """
    if not ends_sentence(segments[k]["text"]):
        return False
    if looks_like_fragment(segments[k]["text"]):
        return False
    if _TITLE_END.search(segments[k]["text"].strip()):  # v9.1: "...I met Mr." is not a sentence end
        return False
    if k + 1 < len(segments):
        nxt = segments[k + 1]["text"].lstrip(" \"'(")
        if nxt[:1].islower():
            return False
    return True


def make_windows(segments, min_len=15.0, max_len=60.0, sentence_bounds=True):
    """All contiguous runs of segments lasting min_len..max_len seconds.

    A clip starts a little before its first segment and ends a little after its last, but never past
    the middle of the silence next to it, so it cannot cut into a neighbouring segment.
    """
    n = len(segments)
    out = []
    for i in range(n):
        if sentence_bounds and i > 0 and not is_boundary_after(segments, i - 1):
            continue  # previous segment stops mid-sentence: starting here would cut it
        for j in range(i, n):
            dur = segments[j]["end"] - segments[i]["start"]
            if dur > max_len:
                break
            if dur < min_len:
                continue
            if sentence_bounds and not is_boundary_after(segments, j):
                continue
            prev_end = segments[i - 1]["end"] if i > 0 else 0.0
            next_start = segments[j + 1]["start"] if j + 1 < n else segments[j]["end"] + 0.4
            pad_l = min(0.15, (segments[i]["start"] - prev_end) / 2)
            pad_r = min(0.15, (next_start - segments[j]["end"]) / 2)
            out.append({"i": i, "j": j, "start": round(segments[i]["start"] - max(pad_l, 0), 3),
                        "end": round(segments[j]["end"] + max(pad_r, 0), 3)})
    return out


def _idf(segments):
    df = Counter()
    for s in segments:
        df.update(set(content_words(s["text"])))
    n = max(len(segments), 1)
    return {w: math.log((n + 1) / (c + 0.5)) for w, c in df.items()}


def raw_features(win, segments, idf, stream_rms, stream_rate):
    segs = segments[win["i"]:win["j"] + 1]
    text = " ".join(s["text"] for s in segs)
    w = words(text)
    nw = max(len(w), 1)
    cw = content_words(text)
    first = " ".join(w[:14])
    first_text = segs[0]["text"]
    dur = win["end"] - win["start"]
    hook = len(HOOK.findall(first_text[:120])) + 0.3 * len(HOOK.findall(text))
    complete = (0.0 if WEAK_START.search(first_text) else 0.5) + (0.5 if re.search(r"[.!?]\s*$", segs[-1]["text"]) else 0.0)
    novelty = (sum(idf.get(x, 0) for x in cw) / max(len(cw), 1)) if cw else 0.0
    density = len(cw) / nw - len(FILLER.findall(text)) / nw
    caps = len(re.findall(r"(?<![.!?]\s)(?<!^)\b[A-Z][a-z]{2,}", text))
    specifics = (len(NUMBER.findall(text)) + caps) / nw * 10
    turn = len(TURN.findall(text))
    length = max(0.0, 1 - abs(dur - 35) / 25)
    housekeeping = len(HOUSEKEEPING.findall(text))
    secs = sum(s["end"] - s["start"] for s in segs) or 1
    rms = sum(s["rms"] * (s["end"] - s["start"]) for s in segs) / secs
    rate = sum(s["rate"] * (s["end"] - s["start"]) for s in segs) / secs
    _ = first
    # context: the talk just before the window (up to 8 s) and just after it (up to 6 s)
    before = [s for s in segments[max(0, win["i"] - 4):win["i"]] if s["end"] >= segments[win["i"]]["start"] - 8]
    after = [s for s in segments[win["j"] + 1:win["j"] + 4] if s["start"] <= segments[win["j"]]["end"] + 6]
    before_text = " ".join(s["text"] for s in before)
    # only the talk right before the start counts: an invite two turns back would reward mid-story starts
    invite = 1.0 if before and before[-1]["end"] >= segments[win["i"]]["start"] - 3 and INVITE.search(before[-1]["text"]) else 0.0
    _ = before_text
    reaction = 0.0
    if after:
        first_after = after[0]["text"]
        if REACTION.search(first_after) and len(words(first_after)) <= 12:
            reaction = 1.0
        elif len(after) > 1 and REACTION.search(after[1]["text"]) and len(words(after[1]["text"])) <= 12:
            reaction = 0.5
        if FLAT_ACK.match(first_after) and reaction < 1:
            reaction = -0.5
    vague = len(VAGUE.findall(text)) / nw * 100
    narrative = len(NARRATIVE.findall(text)) / nw * 100
    sustained = sum(s["end"] - s["start"] for s in segs if s["end"] - s["start"] >= 3.0) / max(dur, 1)
    return {"invite": invite, "reaction": reaction, "vague": vague, "narrative": narrative, "sustained": sustained,
            "hook": hook, "complete": complete, "novelty": novelty, "density": density,
            "specifics": specifics, "turn": turn, "length": length, "housekeeping": housekeeping,
            "loudness": rms / (stream_rms or 1), "rate": rate / (stream_rate or 1)}


def _percentile_norm(values):
    """Rank-normalise to 0..1 (ties share a rank); all-equal -> 0."""
    if not values:
        return []
    order = sorted(set(values))
    if len(order) == 1:
        return [0.0] * len(values)
    pos = {v: k / (len(order) - 1) for k, v in enumerate(order)}
    return [pos[v] for v in values]


def featurize(segments, windows):
    idf = _idf(segments)
    tot = sum(s["end"] - s["start"] for s in segments) or 1
    srms = sum(s["rms"] * (s["end"] - s["start"]) for s in segments) / tot
    srate = sum(s["rate"] * (s["end"] - s["start"]) for s in segments) / tot
    raws = [raw_features(w, segments, idf, srms, srate) for w in windows]
    keys = list(DEFAULT_WEIGHTS)
    norm = {k: _percentile_norm([r[k] for r in raws]) for k in keys}
    # complete, length and housekeeping keep their natural scale (0..1, 0..1, counts capped at 1)
    norm["complete"] = [r["complete"] for r in raws]
    norm["length"] = [r["length"] for r in raws]
    norm["housekeeping"] = [min(r["housekeeping"], 1) for r in raws]
    norm["invite"] = [r["invite"] for r in raws]
    norm["reaction"] = [r["reaction"] for r in raws]
    for idx, w in enumerate(windows):
        w["raw"] = {k: round(raws[idx][k], 4) for k in keys}
        w["f"] = {k: round(norm[k][idx], 4) for k in keys}
    return windows


def score(windows, weights=None, mode="text"):
    weights = dict(DEFAULT_WEIGHTS if weights is None else weights)
    use = TEXT_FEATURES + (AUDIO_FEATURES if mode == "all" else [])
    for w in windows:
        w["score"] = round(sum(weights.get(k, 0) * w["f"][k] for k in use), 5)
    return windows


def pick(windows, k, key="score", min_gap=3.0, edge_ok=None):
    """Greedy non-overlapping top-k: no two clips closer than min_gap seconds.
    edge_ok(k) -> bool, optional: may a clip edge sit between segments k and k+1 (edges.EdgeChecker)."""
    chosen = []
    for w in sorted(windows, key=lambda x: -x[key]):
        if edge_ok is not None and not all(edge_ok(e) for e in (w["i"] - 1, w["j"])):
            continue
        if all(w["end"] + min_gap <= c["start"] or w["start"] >= c["end"] + min_gap for c in chosen):
            chosen.append(w)
            if len(chosen) == k:
                break
    return sorted(chosen, key=lambda x: x["start"])


def rank(segments, k=8, weights=None, mode="text", min_len=15.0, max_len=60.0, edge_ok=None):
    """weights: None = TUNED_WEIGHTS, "frozen" = DEFAULT_WEIGHTS, a name in NAMED_WEIGHTS, or a dict."""
    if weights is None:
        weights = TUNED_WEIGHTS
    elif weights == "frozen":
        weights = DEFAULT_WEIGHTS
    elif isinstance(weights, str):
        weights = NAMED_WEIGHTS[weights]
    wins = featurize(segments, make_windows(segments, min_len, max_len))
    score(wins, weights, mode)
    return wins, pick(wins, k, edge_ok=edge_ok)

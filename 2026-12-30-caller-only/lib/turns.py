"""Turn a two-channel call into caller turns, each with its pauses.

Times are seconds on one shared clock. In this dataset the two recordings of a call end together but one
often starts about 2 s later, so a file position is NOT the shared time: add `shift(...)` first."""
import json, re
import numpy as np

FRAME = 0.032                       # one step of LiveKit's voice detector
MIN_SPEECH, MIN_SILENCE = 0.05, 0.25  # LiveKit Agents 1.9.7 defaults
ACK = set('okay ok mhm mm hmm mmhmm uh-huh uhhuh huh alright right um uh oh yeah yep sure ah er'.split())
CALLER_ACK = set('okay ok mhm mm hmm mmhmm uh-huh alright um uh oh ah'.split())

def words(t):
    return [w for w in re.sub(r'\[[^\]]*\]|<[^>]*>', lambda m: ' unk ' if 'un' in m.group() else ' ', t).split() if w]

def segments(p, on=0.5, off=0.35, min_speech=MIN_SPEECH, min_silence=MIN_SILENCE):
    """Speech segments exactly as LiveKit's stream opens and closes them: [(start, end)] in file time."""
    out, speaking, sp, si, start = [], False, 0, 0, 0
    for i, q in enumerate(p):
        if q >= on or (speaking and q > off):
            sp += 1; si = 0
            if not speaking and sp * FRAME >= min_speech:
                speaking, start = True, i + 1 - sp
        else:
            si += 1; sp = 0
            if speaking and si * FRAME >= min_silence:
                speaking = False; out.append((start * FRAME, (i + 1 - si) * FRAME))
    if speaking: out.append((start * FRAME, (len(p) - si) * FRAME))
    return out

def shift(dur_self, dur_other):
    return max(0.0, dur_other - dur_self)

def load_words(path):
    """Transcript segments that contain words, per role, in file time."""
    out = {'agent': [], 'caller': []}
    for s in json.load(open(path)):
        w = words(s['human_transcript'])
        if w: out[s['speaker_role']].append(dict(a=s['start_ms'] / 1000, b=(s['start_ms'] + s['duration_ms']) / 1000, w=w,
                                                 at=[(s['start_ms'] + o, s['start_ms'] + o + d) for o, d, x in zip(s['word_offsets_ms'], s['word_durations_ms'], s['transcript'].split()) if x[0] not in '[<']))
    return out

def machine(path, offset):
    """The dataset's speech-to-text output for the caller, errors and all: [(word, time it ended)] on the shared clock."""
    return sorted(((x, (s['start_ms'] + o + d) / 1000 + offset) for s in json.load(open(path)) if s['speaker_role'] == 'caller'
                   for x, o, d in zip(s['transcript'].split(), s['word_offsets_ms'], s['word_durations_ms']) if x[0] not in '[<'), key=lambda x: x[1])

def tag(segs, texts, offset):
    """Voice segments on the shared clock, each with the words the transcript puts there ([] is noise)."""
    out = [dict(a=a + offset, b=b + offset, w=[]) for a, b in segs]
    for t in texts:
        a, b = t['a'] + offset, t['b'] + offset
        hit = [s for s in out if min(b, s['b']) - max(a, s['a']) > min(0.1, (b - a) / 2)]
        if hit:
            total = sum(min(b, s['b']) - max(a, s['a']) for s in hit); k = 0
            for i, s in enumerate(hit):      # share the words out by time; only 'has words' is relied on
                n = len(t['w']) - k if i == len(hit) - 1 else max(1, round(len(t['w']) * (min(b, s['b']) - max(a, s['a'])) / total))
                s['w'] = s['w'] + t['w'][k:k + n] or ['…']; k = min(len(t['w']), k + n)
                if not s['w']: s['w'] = ['…']
    return out

def spoken(texts, offset, gap=0.25):
    """Second ruler: stretches of speech from the transcript's own word times, no voice detector involved."""
    w = sorted((a / 1000 + offset, b / 1000 + offset) for t in texts for a, b in t['at']); out = []
    for a, b in w:
        if out and a - out[-1][1] < gap: out[-1][1] = max(b, out[-1][1])
        else: out.append([a, b])
    return out

def build(caller, agent, drops=None):
    """caller, agent: tagged segments. Returns turns: dict(ask, segs, end, agent_next, human)."""
    drops = drops if drops is not None else {}
    def drop(k): drops[k] = drops.get(k, 0) + 1
    # agent utterances: join its segments when less than 1.5 s apart and no caller words between
    utt = []
    cw = [c for c in caller if c['w']]
    for s in agent:
        if not s['w']: continue
        if utt and s['a'] - utt[-1]['b'] < 1.5 and not any(utt[-1]['b'] < c['b'] and c['a'] < s['a'] for c in cw):
            utt[-1]['b'] = s['b']; utt[-1]['w'] = utt[-1]['w'] + s['w']
        else: utt.append(dict(a=s['a'], b=s['b'], w=list(s['w'])))
    main = [u for u in utt if not all(w in ACK for w in u['w'])]
    minor = [u for u in utt if all(w in ACK for w in u['w'])]
    turns = []
    for i, u in enumerate(main):
        nxt = main[i + 1] if i + 1 < len(main) else None
        lim = nxt['a'] if nxt else 1e9
        mine = [c for c in cw if u['a'] <= c['a'] < lim]
        inside = [c for c in mine if c['b'] <= u['b']]
        for _ in inside: drop('caller words wholly under the agent')
        mine = [c for c in mine if c['b'] > u['b']]
        if not mine: drop('agent spoke again, caller said nothing'); continue
        if nxt is None: drop('last turn of the call, nobody answers'); continue
        text = [w for c in mine for w in c['w']]
        if all(w in CALLER_ACK for w in text): drop('caller only said okay / mm-hm'); continue
        first, last = mine[0]['a'], mine[-1]
        segs = [c for c in caller if c['a'] >= first and c['a'] < lim]
        ov = [m for m in minor if m['a'] > first and m['a'] < lim]
        reply = min([m['a'] for m in ov if m['a'] >= last['b'] - 0.5] + [nxt['a']])
        turns.append(dict(ask=' '.join(u['w']), ask_end=u['b'], segs=segs, end=last['b'], agent_next=nxt['a'], human=reply - last['b'],
                          overlapped=nxt['a'] < last['b'], agent_mm=[m['a'] for m in ov]))
    return turns

ASKS = [('phone number', r'phone number|number.*reach|callback number'), ('address', r'address|zip code'), ('amount', r'amount|how much'),
        ('name', r'\bname\b(?!.*help you)|spell|who am i speaking'), ('day', r'what day|which day|what date'), ('time', r'what time|which time'),
        ('anything else', r'(anything|something|what) else[^?]*'), ('which one', r'which|what (kind|type)|source account|destination account|checking or savings'),
        ('how can I help', r'(how|what) (can|may|could) i')]
def ask_type(t):
    """What the agent asked, from its own words alone (the last question in them wins)."""
    best = (-1, 'other')
    if re.search(r'(anything|something) else', t): return 'anything else'
    for k, r in ASKS:
        for m in re.finditer(r, t):
            if m.end() > best[0]: best = (m.end(), k)
    return best[1]

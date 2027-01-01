"""Which number did the agent just ask for? Read from its own last line. None when it is something else: nothing is changed then."""
import re
KINDS = [('phone number', r'(phone|cell|mobile|callback|contact)( phone)? number|(what|which|a|best|good) number\b.{0,25}\b(reach|call)|what\'?s your number|area code'),
         ('zip code', r'zip( code)?|postal code'),
         ('address', r'address|where (do|are) you (live|located)|what\'?s your location|where (should|can|do|would).{0,20}\b(ship|send|deliver|delivered|pick you up)|street and city')]
NOT = r"(e ?mail|ip|web|mac|website|url or) address|address (you|your|that|this|of)\b|(at|to) (that|this) address|\bour (phone )?number|home address (is|has)"
OTHER = r"last (four|4|digits)|date of birth|birthday|(any|some)thing else|how (many|much|old|long)|(account|card|order|member|policy|social security|reference|confirmation|tracking) number|what (time|day|date)"
ASKING = r"\?|\bplease\b|^(okay|ok|and|alright|sure)?,? ?(and )?(your|the) |go ahead with|\b(what|where|which|can|could|may|would|give|tell|say|repeat|spell|provide|need|share|confirm)\b"
AGAIN = r"\b(repeat|(say|tell me|give me) (that|it) again|one more time|didn'?t (catch|get|hear)|missed that)\b"
MORE = r"take your time|go ahead|no rush|listening|still there|and then\??$|the rest\b|remaining digits"
def asked(line):
    """-> 'address', 'zip code', 'phone number'; 'again' (say it again), 'more' (go on with it) or None (something else)."""
    line = re.sub(r'\b(dr|mr|mrs|ms|st)\.', r'\1', line.lower().replace('-', ' ').replace('\u2019', "'")).strip(); found = None
    for part in re.split(r'(?<=[?!.])\s+|, (?=what|and what|could|can )', line):
        part = re.sub(NOT, ' ', part)
        if not re.search(ASKING, part): continue
        at = [(m.start(), -m.end(), k) for k, r in KINDS for m in re.finditer(r, part)]
        if not at: continue
        k = min(at)[2]; other = re.search(OTHER, part)
        if other and other.start() < min(at)[0]: continue
        found = 'address' if any(x[2] == 'address' for x in at) and k == 'zip code' else k
    if found: return found
    if re.search(AGAIN, line): return 'again'
    return 'more' if re.search(MORE, line) or re.fullmatch(r'(mm|hmm|uh|huh|okay|ok|yes|yeah|right|sure|alright|got it|[\s.,!])+', line) else None

"""What the words so far say about a number the caller is giving: nothing yet, some of it, or all of it.
Reads spoken ("four seven") and written ("47") digits. Calling a number complete too early gives up the longer wait, missing one costs the caller
that wait. A doubt here ends in "not yet". US and Canadian phone numbers and US zip codes only."""
import re
DIGIT = {w: str(i) for i, w in enumerate('zero one two three four five six seven eight nine'.split())} | {'oh': '0'}
TEEN = {w: str(10 + i) for i, w in enumerate('ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split())}
TENS = {w: str(10 * (i + 2)) for i, w in enumerate('twenty thirty forty fifty sixty seventy eighty ninety'.split())}
SOUND = {'to': '2', 'too': '2', 'for': '4', 'o': '0', 'ate': '8', 'won': '1'}      # what speech-to-text writes for a digit; read as one only right after a digit
FILLER = set('um uh uhm er ah hmm and is it its the zip code area dash hyphen space so then'.split())      # may sit inside a number
UNDO = set('no nope wait sorry actually correction scratch oops mean meant wrong rather'.split())      # what came before may be wrong
UNIT = set('apartment apt unit suite ste box highway hwy route road number floor room building bldg lot space trailer pmb mailbox fm'.split())      # digits after these aren't a zip code
CODES = set('AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC'.split())      # in capitals only: "or", "ok" and "in" are words
STATE = set('''alabama alaska arizona arkansas california colorado connecticut delaware florida georgia hawaii idaho illinois indiana iowa kansas kentucky louisiana maine maryland
 massachusetts michigan minnesota mississippi missouri montana nebraska nevada hampshire jersey mexico york carolina dakota ohio oklahoma oregon pennsylvania island
 tennessee texas utah vermont virginia washington wisconsin wyoming columbia zip code'''.split())

def runs(text):
    """[(digits, words since the run before)], in order."""
    out, run, since, half, times = [], '', [], None, 1      # half: a "forty" still waiting for its "two"; times: "double", "triple"
    for raw in re.findall(r"\+?\d+|[A-Za-z']+", text):
        raw = raw.replace("'", ''); w = raw.lower(); d = None
        if w.lstrip('+').isdigit(): d = w
        elif w in DIGIT: d = DIGIT[w]
        elif w in TEEN: d = TEEN[w]
        elif w in TENS: d = TENS[w]
        elif w == 'hundred' and run: d = '00'
        elif w == 'thousand' and run: d = '000'
        elif w in SOUND and run: d = SOUND[w]
        elif w in ('double', 'triple'): times = 2 if w == 'double' else 3; continue
        if d is None:
            times = 1
            if w in FILLER and run: continue
            if run: out.append((run, since)); run, since = '', []
            since.append(raw); half = None; continue
        if half and w in DIGIT and d != '0': run = run[:-1] + d      # forty two is 42
        else: run += d * times
        half = w in TENS and times == 1; times = 1
    if run: out.append((run, since))
    return out
def started(text):
    """A digit has been said. "One" alone doesn't count: "I gave you one", "one second"."""
    r = runs(text); return bool(r) and not (len(r) == 1 and r[0][0] == '1' and not re.search(r'\d', text))
def _after_undo(text):
    """The words after the caller last took something back."""
    w = text.split(); k = max((i for i, x in enumerate(w) if re.sub(r'\W', '', x.lower()) in UNDO), default=-1); return ' '.join(w[k + 1:])
def _open(text):
    """Ends in "twenty", which may still become twenty one."""
    w = re.findall(r'[a-z]+|\d+', text.lower()); return bool(w) and w[-1] in TENS
def phone(text):
    """Ten digits, or eleven when they start with 1. One stray word is allowed where people pause: after 3 or 6 digits. Starting over starts over."""
    text = _after_undo(text); n = ''
    for d, since in runs(text):
        if since and since[-1].lower() in ('extension', 'ext', 'x'): continue
        if d[0] == '+' and not d.startswith('+1'): return False
        d = d.replace('+', ''); k = len(n) - n.startswith('1')
        n = n + d if len(since) <= 1 and k in (3, 6) and not (k and d.startswith(n[:3])) else d
        m = len(n) - n.startswith('1')
        for at in (10, 6, 3):
            if n[at:at + 3] == n[:3] and len(n) > at + 3: n = n[at:]; m = len(n) - n.startswith('1'); break      # started over in one breath
        if n[0] != '0' and m == 10: return not _open(text)
    return False
def zip_code(text):
    """The zip code alone was asked for."""
    text = _after_undo(text); r = runs(text); return bool(r) and len(r[-1][0]) in (5, 9) and not _open(text)
def _place(since):
    """The last real word before the digits is a state, or "zip code"."""
    w = [x for x in since if x.lower() not in FILLER - {'zip', 'code'}]; return bool(w) and (w[-1].lower() in STATE or w[-1] in CODES)
def address(text):
    """A number, then a street and a place, then five (or nine) digits right after a state or the words "zip code"."""
    text = _after_undo(text); r = runs(text)
    return not (_open(text) and len(r[-1][0]) == 5) and any(len(d) in (5, 9) and len(s) >= 2 and _place(s) and not {x.lower() for x in s[-2:]} & UNIT for d, s in r[1:])
DONE = {'address': address, 'zip code': zip_code, 'phone number': phone}
def state(kind, text, done=DONE):
    """'normal' until the first digit, 'hold' until the number is whole, then 'complete'."""
    return 'normal' if not started(text) else 'complete' if kind in done and done[kind](text) else 'hold'
def one_short(kind, text, done=DONE):
    """True when saying one of the digits twice would make the number whole: nine digits of a phone number, four of a zip code. Streaming speech-to-text often writes
    "seven four four three" as "seven four three", so this is the moment to ask "is one of those a double?" rather than for the whole number again."""
    if state(kind, text, done) != 'hold': return False
    at = [m for m in re.finditer(r'\d|[A-Za-z]+', text) if m[0].isdigit() or m[0].lower() in DIGIT]
    return any(state(kind, text[:m.end()] + ('' if m[0].isdigit() else ' ') + m[0] + text[m.end():], done) == 'complete' for m in at)

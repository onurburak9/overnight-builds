"""Give the caller longer once they have started on an address or a phone number, until the whole number has been heard.
For LiveKit Agents 1.8+ (tests pass on 1.8.0 and 1.9.7).

    patience = Patience(session)                 # only logs what it would change
    patience = Patience(session, live=True)      # changes the wait

By default the question is read from the agent's own last line. When your code knows what it is asking for, say so:

    with patience.asking("address"):
        address = await GetAddressTask()

After such a question the wait depends on what the caller has said so far:
    no digit yet       LiveKit's ordinary wait, so "yes", "why do you need it?" and "the same as before" are answered as fast as now
    some of it         2.5 s when it sounds finished, 4 s when it doesn't
    all of it          LiveKit's ordinary wait again

So it can only lengthen a wait: whatever it misreads, the agent never answers sooner than with your own settings. It never writes to the session's settings. It stands in front of the object LiveKit reads its two delays from, so your own settings, a
task's own delays and what "dynamic" mode has learned all stay as they are. That object is private to LiveKit: if a later version moves
it, this logs one warning and does nothing. It also does nothing when you end turns yourself ("manual") or the model does.
"""
import contextlib, logging, weakref
from .enough import DONE, state
from .questions import asked

log = logging.getLogger('patience')
HOLD = {k: (2.5, 4.0) for k in ('address', 'zip code', 'phone number')}        # seconds when the detector is sure / isn't; one number does for both. evals/own_calls.py finds yours
_ACTIVE = weakref.WeakKeyDictionary()

class _Delays:
    """LiveKit's own endpointing object with two numbers covered while a wait is held."""
    def __init__(self, inner, owner): self.inner, self.owner = inner, owner
    def __getattr__(self, k):
        if k in ('inner', 'owner') or k.startswith('__'): raise AttributeError(k)
        return getattr(self.inner, k)
    @property
    def min_delay(self): h = self.owner._held(); return max(h[0], self.inner.min_delay) if h else self.inner.min_delay
    @property
    def max_delay(self): h = self.owner._held(); return max(h[1], self.inner.max_delay) if h else self.inner.max_delay

class Patience:
    def __init__(self, session, hold=None, done=None, live=False, classify=asked):
        """hold: seconds per question, one number or (sure, unsure). done: {question: f(text) -> bool}; pass {} to always wait the full time (numbers from outside the US)."""
        old = _ACTIVE.get(session)
        if old is not None: log.warning('a second Patience on one session: the first is closed'); old.close()
        _ACTIVE[session] = self
        self.session, self.live, self.classify = session, live, classify
        self.hold, self.done = {k: v if isinstance(v, (tuple, list)) else (v, v) for k, v in (HOLD if hold is None else hold).items()}, dict(DONE if done is None else done)
        self.kind, self.text, self.state, self._fixed, self._warned, self.changes = None, '', 'normal', False, False, []
        self._loose, self._where = '', None      # words since the agent's last line or the caller's last finished turn; which agent the question belongs to
        self._on = {'conversation_item_added': self._item, 'user_input_transcribed': self._heard, 'user_state_changed': self._look, 'close': self._closed}
        for k, f in self._on.items(): session.on(k, f)
    def close(self):
        for k, f in self._on.items(): self.session.off(k, f)
        self._on = {}; self._ask(None)
        if _ACTIVE.get(self.session) is self: del _ACTIVE[self.session]
    def _closed(self, _): self.close()
    def _held(self):
        """(sure, unsure) seconds to hold, or None for LiveKit's own delays."""
        return self.hold[self.kind] if self.live and self.state == 'hold' else None
    def _ask(self, kind, text=''):
        self._to('normal'); self.kind, self.text, self._where = kind, text, self._agent()
        if kind and text: self._to(state(kind, text, self.done))
    def _agent(self): a = getattr(self.session, '_activity', None); return a and weakref.ref(a)
    def _item(self, ev):
        m = ev.item
        if getattr(m, 'type', None) != 'message': return
        if m.role == 'user': self._loose = ''
        if m.role != 'assistant' or not m.text_content: return
        kind = self.classify(m.text_content); cut = getattr(m, 'interrupted', False); loose, self._loose = self._loose, ''
        if kind == 'more' or cut and kind is None: return      # "take your time", or a reply the caller talked past: still the same answer
        if self._fixed or kind == 'again': kind = self.kind
        self._ask(kind if kind in self.hold else None, loose if cut else '')      # cut short: what the caller said over the question is already an answer to it
    def _heard(self, ev):
        """LiveKit announces words before it starts the wait for them, so the wait that follows already has the new length."""
        if ev.is_final: self._loose += ' ' + ev.transcript
        if self.kind and not self._fixed and self._where != self._agent(): self._ask(None)      # another agent has taken over
        if self.kind is None: return
        text = f'{self.text} {ev.transcript}'; new = state(self.kind, text, self.done)
        if ev.is_final: self.text = text; self._to(new)
        elif new == 'hold': self._to('hold')      # words still coming in may start a hold, never end one
    def _look(self, _):
        if self.state == 'hold': self._stand_in()      # LiveKit may have replaced its delays since the last word
    def _to(self, new):
        if new == 'hold' and not self._stand_in(): return
        if new == self.state: return
        self.state = new; self.changes.append((self.kind, new)); log.info('%s %s: %s', 'now' if self.live else 'would be', self.kind, new)
    def _stand_in(self):
        """Put _Delays in front of the current agent's delays. A handoff, a task or update_options brings a new object, so look every time."""
        act = getattr(self.session, '_activity', None); rec = getattr(act, '_audio_recognition', None)
        if act is None or getattr(rec, '_turn_detection_mode', None) in ('manual', 'realtime_llm'): return False
        now = getattr(rec, '_endpointing', None)
        if not (hasattr(now, 'min_delay') and hasattr(now, 'max_delay')):
            if not self._warned: log.warning('this version of LiveKit keeps its delays somewhere else: nothing is changed'); self._warned = True
            return False
        if self.live and not (isinstance(now, _Delays) and now.owner is self): rec._endpointing = _Delays(now.inner if isinstance(now, _Delays) else now, self)
        return True
    @contextlib.contextmanager
    def asking(self, what):
        """Everything the caller says inside is an answer to this. Each new line from the agent (asking again, reading it back) starts afresh."""
        if what not in self.hold: raise KeyError(f'no hold set for {what!r}; known: {sorted(self.hold)}')
        before = (self.kind, self.text, self.state, self._fixed); self.kind, self.text, self._fixed = what, '', True; self._to('normal')
        try: yield self
        finally:
            if before[3]: self.kind, self.text, _, self._fixed = before; self._to(before[2])
            else: self._fixed = False; self._ask(None)

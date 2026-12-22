"""The two rules as a live watcher. Feed it scores as they come in; it answers 'off', 'ring' or None.
No network and no phone here: something else has to fetch scores and place the alert. Save `dump()` and pass it to `Watcher.load` after a restart."""
class Watcher:
    def __init__(self,add=7,ring_at=8): self.add,self.ring_at,self.state,self.last,self.odd,self.since=add,ring_at,'on',None,None,48.
    def dump(self): return dict(vars(self))
    def turn_off(self,left): self.state,self.since='off',left      # the viewer switched it off themselves, maybe ahead of a late feed
    @classmethod
    def load(cls,d):
        w=cls();vars(w).update({k:tuple(v) if isinstance(v,list) else v for k,v in d.items()});return w
    def _believable(self,now,ref): return abs(now[1]-ref[1])<=8+6*abs(ref[0]-now[0])       # a lead can't swing 20 points in a few seconds
    def update(self,left,lead,overtime=False):
        """left: minutes left in regulation (ignored in overtime). lead: home minus away."""
        left=0. if overtime else left;now=(left,lead)
        if self.last and not self._believable(now,self.last) and not(self.odd and self._believable(now,self.odd)):
            self.odd=now;return None                                                       # probably a typo in the feed: wait for a second reading
        self.last,self.odd=now,None;a=abs(lead)
        if self.state!='off' and 0<left<=24 and a>left+self.add: self.state,self.since='off',left;return 'off'   # also re-arms after a ring that came to nothing
        if self.state=='off' and left<self.since and (overtime or (left>.25 and a<=self.ring_at)): self.state='rung';return 'ring'
        return None

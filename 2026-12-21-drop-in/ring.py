#!/usr/bin/env python3
"""Ring me when the game is worth turning back on. One file, Python 3.9 or newer, nothing to install.

  python3 ring.py               tonight's games, no scores
  python3 ring.py LAL           you've turned the Lakers off, or won't watch: get told when to turn it on
  python3 ring.py LAL --watch   you're watching: get told when it's safe to turn it off, then as above
  python3 ring.py LAL --save night.jsonl   also keep what the scoreboard said (this file does hold scores), to check me afterwards
  python3 ring.py --demo        a real game from last season, played back in about 20 seconds (it does say who won)

It rings when the lead is 8 or less in the last 6 minutes (not the last 15 seconds), and when a game reaches overtime, unless
it rang in the last 3 minutes. If you start it that late and the game is already close, it says so at once. If you left after
halftime it also rings earlier, when a bigger lead comes back down to 8.
With --watch it only says "turn it off" between halftime and the last 2 minutes.
It never shows a score or who is ahead. Keep the window open and the computer awake: lid open, and on a Mac start it
with  caffeinate -i python3 ring.py LAL
Scores come from ESPN's public scoreboard data, which ESPN doesn't document or promise: it can change or stop.
"""
import argparse,http.client,json,math,os,re,shutil,subprocess,sys,time,urllib.request
from datetime import datetime,timedelta,timezone
URL=os.environ.get('RING_URL','https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard')

class Notebook:
    """The --save file: a first line with the settings and games, then one line per look with the raw entries of those games, as ESPN sent them."""
    def __init__(self,path,rings,games,**settings):
        self.path,self.ids,self.pages,self.t,self.grumbled=path,{r.id for r in rings},{},None,False
        self.write(dict(start=time.time(),games=games,**settings))
    def write(self,line):
        try:
            with open(self.path,'a') as f: f.write(json.dumps(line)+'\n')
        except (OSError,TypeError,ValueError) as e:
            if not self.grumbled: self.grumbled=True;print(f"(Can't save to {self.path}: {e}. The ring itself carries on.)",flush=True)
    def page(self,day,board):
        """day: None for the first page, or the date asked for. board: None when the request failed."""
        if day is None: self.t=time.time()
        p={} if board is None else dict(events=[])
        try:
            if board is not None: parse(board);p['events']=[self.slim(e) for e in board['events'] if isinstance(e,dict) and str(e.get('id')) in self.ids]
        except (FeedError,TypeError,AttributeError,ValueError,LookupError): p['raw']=json.dumps(board)[:20000]       # an unknown shape is exactly what we'd want to see
        self.pages[day or '']=p
    @staticmethod
    def slim(e): return dict(id=e.get('id'),date=e.get('date'),status=e.get('status'),competitions=[dict(status=c.get('status'),competitors=[dict(homeAway=x.get('homeAway'),score=x.get('score'),team=dict(abbreviation=x['team'].get('abbreviation'))) for x in c['competitors']]) for c in (e.get('competitions') or [])[:1]])
    def close_look(self):
        if self.pages: self.write(dict(t=self.t,pages=self.pages));self.pages={}
class Caller:
    """When to call someone back to a game they aren't watching. Feed it readings in order; it answers 'off' (watch mode only), 'ring' or None."""
    LATE,GAP,REARM,EARLY=6,8,5,24      # last 6 minutes; 8 game minutes between early calls; ready again once the lead is 5 above the ringing lead; left before halftime: only the finish counts
    def __init__(self,ring_at=8,add=7,watching=False,since=None): self.at,self.add,self.watching,self.since=ring_at,add,watching,since;self.armed=False;self.last=self.odd=None;self.rang=-99.;self.period=0
    def _believable(self,now,ref): return abs(now[1]-ref[1])<=8+6*abs(ref[0]-now[0])       # a lead can't swing 20 points in a few seconds
    def update(self,played,lead,period):
        """played: game minutes gone, 48 at the end of regulation. lead: either sign."""
        now=(played,lead);left=48-played;new_ot=period>4 and period!=self.period
        if self.last and not new_ot and not self._believable(now,self.last) and not(self.odd and self._believable(now,self.odd)): self.odd=now;return None   # maybe a typo: wait for a second reading
        self.last,self.odd,self.period=now,None,period;a=abs(lead)
        if self.watching:
            if not 2<=left<=24 or a<=max(left+self.add,self.at): return None
            self.watching=False;self.armed=True;self.since=played;return 'off'
        if self.since is None: self.since=played;self.armed=a>self.at
        if a>=self.at+self.REARM or(a>self.at and self.rang<0): self.armed=True
        start=48-self.LATE;close=a<=self.at and .25<left<24
        early=close and self.armed and self.since>=self.EARLY and played>self.since and played-self.rang>=self.GAP
        late=close and played>=start and self.rang<start and played-self.rang>=3      # one call for the finish, unless one just came
        if early or late or(new_ot and self.rang<45): self.armed=False;self.rang=played;return 'ring'
        return None

class FeedError(Exception): pass
def fetch(url=URL,date=None):
    try:
        r=urllib.request.Request(url+(f'?dates={date}' if date else ''),headers={'User-Agent':'ring.py'})
        with urllib.request.urlopen(r,timeout=20) as f: return json.load(f)
    except (OSError,ValueError,http.client.HTTPException) as e:
        raise FeedError(str(e)+(' (on a Mac, run Install Certificates.command from the Python folder once)' if 'CERTIFICATE' in str(e) else '')) from None
def seconds(st):
    """Seconds left in the period, from '1:38', '48.3' or the numeric clock."""
    s=str(st.get('displayClock') or '').strip()
    try:
        if ':' in s: m,x=s.split(':');v=int(m)*60+float(x)
        else: v=float(s) if s else float(st['clock'])
    except (ValueError,KeyError,TypeError): return None
    return v if math.isfinite(v) and 0<=v<=720 else None
def parse(board):
    """The scoreboard as {game id: dict}. A game whose numbers can't be read keeps played=None and is simply not used that time."""
    if not isinstance(board,dict) or not isinstance(board.get('events'),list): raise FeedError('the scoreboard has a new shape')
    out={}
    for e in board['events']:
        try:
            c=e['competitions'][0];st=c.get('status') or e['status'];t={x['homeAway']:x for x in c['competitors']};n={k:t[k]['team'] for k in('home','away')}
            g=dict(id=str(e['id']),home=n['home']['abbreviation'],away=n['away']['abbreviation'],start=e.get('date'),state=st['type']['state'],status=st['type'].get('name',''),played=None,lead=None,period=0,clock=None)
        except (KeyError,IndexError,TypeError,AttributeError): continue
        if not(isinstance(g['home'],str) and isinstance(g['away'],str)): continue
        out[g['id']]=g
        if g['state']!='in': continue
        try: p,s=int(st['period']),seconds(st);lead=int(t['home']['score'])-int(t['away']['score'])
        except (ValueError,KeyError,TypeError,OverflowError): continue
        if s is None or p<1: continue
        g.update(period=p,clock=s,lead=lead,played=(p*720-s)/60 if p<=4 else 48+((p-4)*300-min(s,300))/60)
    if board['events'] and not out: raise FeedError('the scoreboard has a new shape')
    return out
TEAMS={k:v.split('/') for k,v in dict(ATL='atlanta/hawks',BKN='brooklyn/nets/brk',BOS='boston/celtics',CHA='charlotte/hornets/cho',CHI='chicago/bulls',CLE='cleveland/cavaliers/cavs',DAL='dallas/mavericks/mavs',
 DEN='denver/nuggets',DET='detroit/pistons',GS='golden state/warriors/dubs/gsw',HOU='houston/rockets',IND='indiana/pacers',LAC='la clippers/clippers/los angeles clippers',LAL='la lakers/lakers/los angeles lakers',MEM='memphis/grizzlies',MIA='miami/heat',
 MIL='milwaukee/bucks',MIN='minnesota/timberwolves/wolves',NO='new orleans/pelicans/nop',NY='new york/knicks/nyk',OKC='oklahoma city/thunder/oklahoma',ORL='orlando/magic',PHI='philadelphia/76ers/sixers/philly',PHX='phoenix/suns/pho',
 POR='portland/trail blazers/blazers',SA='san antonio/spurs/sas',SAC='sacramento/kings',TOR='toronto/raptors',UTAH='jazz/uta',WSH='washington/wizards/was').items()}
NAMES={n:k for k,v in TEAMS.items() for n in [k.lower(),*v]}
def teams(words):
    """ESPN abbreviations for what was typed, longest names first, and the words that name no team."""
    w=' '.join(words).lower().replace(',',' ').split();got=[];odd=[]
    while w:
        n=next((n for n in(3,2,1) if ' '.join(w[:n]) in NAMES and len(w)>=n),0)
        if n: k=NAMES[' '.join(w[:n])];got+=[k]*(k not in got);w=w[n:]
        else: odd.append(w.pop(0))
    return got,odd
def find(games,team): return [g for g in games.values() if team in(g['home'],g['away'])]
def eastern_date(start):
    """The day ESPN files a game under. Five hours behind UTC is close enough: no game tips near midnight Eastern."""
    try: return (datetime.fromisoformat(start.replace('Z','+00:00'))-timedelta(hours=5)).strftime('%Y%m%d')
    except (ValueError,AttributeError): return None
def when(g):
    if g['period']>4: return 'overtime'
    q={1:'1st',2:'2nd',3:'3rd',4:'4th'}[g['period']]+' quarter';s=int(g['clock'])
    return f'start of the {q}' if s>=720 else f'end of the {q}' if s<1 else f'{s//60}:{s%60:02d} left in the {q}'
def tip(g):
    try: return datetime.fromisoformat(g['start'].replace('Z','+00:00')).astimezone().strftime('%a %H:%M' if os.name=='nt' else '%a %-I:%M %p')
    except (ValueError,AttributeError): return 'later'
def alert(text,cmd=None):
    print(f'\a{datetime.now():%-I:%M %p}  {text}' if os.name!='nt' else f'\a{datetime.now():%H:%M}  {text}',flush=True)
    c=None
    if cmd: c=[cmd,text]
    elif sys.platform=='darwin': c=['osascript','-e','on run a','-e','display notification (item 1 of a) with title "Drop In" sound name "Glass"','-e','end run',text]
    elif shutil.which('notify-send'): c=['notify-send','-u','critical','Drop In',text]
    if c:
        try: ok=subprocess.run(c,timeout=30,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0
        except (OSError,subprocess.TimeoutExpired): ok=False
        if not ok: print('  (the pop-up failed, so only this window will tell you)',flush=True)
        return ok
class Ring:
    """Follows one game. step(games) takes a parsed scoreboard, or None when it couldn't be read, and returns a message to alert with, or None."""
    LOST,STUCK,BREAK=5,12,35      # failed looks; looks with nothing moving, in play and between quarters
    def __init__(self,g,watching=False,ring_at=8):
        self.id,self.name,self.date=g['id'],f"{g['away']} at {g['home']}",eastern_date(g['start']);self.w=Caller(ring_at,watching=watching,since=0 if g['state']=='pre' else None);self.bad=self.same=self.posts=self.slept=0;self.seen=None;self.warned=self.done=False;self.end=None
    def step(self,games,slept=0):
        g=(games or {}).get(self.id)
        self.slept+=slept
        if g and g['state']=='post':
            self.posts+=1
            if self.posts<2: return None                                      # believe the end only when it's said twice
            self.done=True;self.end='was postponed or called off' if g['status'] in('STATUS_POSTPONED','STATUS_CANCELED','STATUS_SUSPENDED') else 'is over'
            if self.slept: return f"This computer slept for {self.slept} minutes, and {self.name} has since finished."
            return f"I lost the scores for a while, and {self.name} has since finished." if self.warned else None
        self.posts=0;ok=g is not None and not(g['state']=='in' and g['played'] is None)
        if ok and g['state']=='in': k=(g['period'],g['clock'],g['lead']);self.same=self.same+1 if k==self.seen else 0;self.seen=k
        stuck=self.same>=(self.STUCK if ok and g['clock'] and g['clock'] not in(300,720) else self.BREAK)
        if not ok or stuck:
            self.bad+=1
            if (self.bad>=self.LOST or stuck) and not self.warned: self.warned=True;return f"I can't see the score of {self.name} any more. Check on it yourself; I'll keep trying."
            return None
        back=self.warned;self.bad=self.slept=0;self.warned=False
        if g['state']!='in': return f"I can see {self.name} again." if back else None
        r=self.w.update(g['played'],g['lead'],g['period'])
        if r=='ring': return f"{self.name} is worth turning on: {when(g)}."
        if r=='off': return f"You can turn {self.name} off. I'll tell you if it gets closer."
        return f"I can see {self.name} again." if back else None
def follow(rings,get,sleep,say,every=60,clock=time.time):
    """Ask once a minute until every game is over. get(date) returns a parsed scoreboard or raises FeedError."""
    last=clock()
    while True:
        try: games=get(None)
        except FeedError: games=None
        now=clock();slept=round((now-last)/60) if now-last>300+every else 0;last=now
        for r in rings:
            if r.done: continue
            mine=games
            if games is not None and r.id not in games and r.date:           # the page has moved on to the next day: ask for this game's own day
                try: mine=get(r.date)
                except FeedError: mine=None
            m=r.step(mine,slept)
            if m: say(m)
            if r.done: print(f'{r.name} {r.end}.',flush=True)
        if all(r.done for r in rings): return
        sleep(every)
DEMO=('SA at NY, June 10, 2026','NY','SA',[[0.0,0,1],[0.3,-2,1],[0.85,-3,1],[1.03,-3,1],[1.03,-3,1],[1.03,-3,1],[1.03,-3,1],[1.9,-5,1],[2.73,-10,1],[2.73,-10,1],[2.73,-10,1],[2.73,-10,1],[2.73,-10,1],[3.45,-9,1],[3.57,-8,1],[3.97,-5,1],[4.15,-4,1],[4.77,-6,1],[5.65,-12,1],[5.92,-11,1],[6.55,-11,1],[7.33,-10,1],[7.62,-10,1],[8.02,-13,1],[8.3,-13,1],[8.45,-13,1],[9.12,-15,1],[9.12,-14,1],[9.75,-15,1],[9.97,-14,1],[10.17,-15,1],[10.97,-15,1],[11.3,-17,1],[11.3,-17,1],[11.3,-17,1],[11.3,-19,1],[11.54,-21,1],[11.67,-20,1],[12.0,-19,1],[12.0,-19,1],[12.0,-19,1],[12.0,-19,1],[12.65,-19,2],[13.25,-22,2],[13.25,-22,2],[13.25,-22,2],[13.25,-22,2],[13.52,-23,2],[13.58,-20,2],[14.73,-24,2],[15.57,-25,2],[15.57,-25,2],[16.48,-25,2],[17.0,-25,2],[17.07,-25,2],[17.07,-25,2],[17.07,-25,2],[17.07,-25,2],[17.07,-25,2],[17.1,-25,2],[17.77,-23,2],[17.83,-21,2],[17.83,-21,2],[17.83,-21,2],[17.83,-21,2],[18.53,-24,2],[18.85,-23,2],[19.02,-24,2],[19.9,-24,2],[20.58,-27,2],[21.15,-29,2],[21.18,-28,2],[21.57,-28,2],[21.65,-25,2],[22.25,-25,2],[22.73,-24,2],[23.6,-27,2],[24.0,-27,2],[24.0,-27,2],[24.0,-27,2],[24.0,-27,2],[24.0,-27,2],[24.0,-27,2],[24.0,-27,2],[24.0,-27,2],[24.0,-27,2],[24.0,-27,2],[24.0,-27,2],[24.0,-27,2],[24.0,-27,2],[24.0,-27,2],[24.0,-27,2],[24.0,-27,2],[24.0,-27,2],[24.0,-27,3],[24.68,-27,3],[25.38,-27,3],[25.85,-27,3],[26.55,-29,3],[26.55,-29,3],[26.55,-29,3],[26.55,-29,3],[26.55,-27,3],[27.35,-25,3],[27.62,-22,3],[27.62,-22,3],[27.62,-22,3],[27.62,-22,3],[28.55,-22,3],[29.0,-22,3],[29.67,-19,3],[30.45,-19,3],[30.93,-16,3],[31.2,-16,3],[31.42,-17,3],[31.83,-19,3],[32.13,-18,3],[32.4,-19,3],[33.03,-17,3],[33.03,-17,3],[33.03,-17,3],[33.03,-17,3],[33.03,-17,3],[34.05,-15,3],[34.75,-18,3],[35.45,-15,3],[35.82,-15,3],[36.0,-15,3],[36.0,-15,3],[36.0,-15,3],[36.0,-15,4],[36.23,-15,4],[36.23,-15,4],[36.23,-15,4],[36.23,-15,4],[36.5,-15,4],[37.38,-17,4],[37.42,-18,4],[38.23,-18,4],[38.73,-17,4],[39.28,-15,4],[39.28,-15,4],[39.28,-15,4],[39.28,-15,4],[39.68,-15,4],[40.12,-15,4],[40.77,-12,4],[40.77,-13,4],[41.42,-9,4],[41.6,-10,4],[41.85,-10,4],[42.32,-9,4],[43.1,-7,4],[43.47,-4,4],[43.47,-4,4],[44.48,-7,4],[45.3,-4,4],[46.1,-1,4],[46.25,-1,4],[46.63,1,4],[47.35,1,4],[47.35,1,4],[47.35,1,4],[47.49,1,4],[47.49,-1,4],[47.49,-1,4],[47.83,-1,4],[47.83,-1,4],[47.91,-1,4],[47.98,1,4],[47.98,1,4],[47.98,1,4],[47.98,1,4],[47.98,1,4],[48.0,1,4]])
def demo(say):
    name,home,away,pts=DEMO;print(f'{name}. You start out watching, and it runs about 500 times faster than it did.')
    r=Ring(dict(id='1',home=home,away=away,start=None,state='in'),watching=True)
    for played,lead,p in pts:
        m=r.step({'1':dict(state='in',status='',played=played,lead=lead,period=p,clock=p*720-played*60)})
        if m: say(m)
        time.sleep(float(os.environ.get('RING_DEMO_PAUSE','.12')))
    print('Over. The team that was behind when you turned it off won by '+str(abs(pts[-1][1]))+'.')
def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('team',nargs='*',help='team name, city or abbreviation; more than one is fine');p.add_argument('--watch',action='store_true',help="you're still watching: say when it's safe to turn it off");p.add_argument('--at',type=int,default=8,help='ring when the lead is this small (default 8)')
    p.add_argument('--cmd',help='run this program with the message, in place of the pop-up. On a Mac, --cmd say speaks it');p.add_argument('--save',metavar='FILE',help='also keep every scoreboard reading of your games in this file. It holds scores');p.add_argument('--every',type=float,default=60,help=argparse.SUPPRESS);p.add_argument('--demo',action='store_true')
    a=p.parse_args(argv);say=lambda m:alert(m,a.cmd)
    if a.demo: return demo(say)
    if not 1<=a.at<=20: p.error('--at should be between 1 and 20')
    if a.cmd and not shutil.which(a.cmd): p.error(f'cannot find a program called {a.cmd}')
    if a.save and not a.team: p.error('--save needs a team to follow')
    if a.save and os.path.exists(a.save) and not os.path.isfile(a.save): p.error(f'{a.save} is not an ordinary file')
    if 'RING_URL' not in os.environ: a.every=max(30,a.every)
    got,odd=teams(a.team)
    if odd: p.error(('Lakers or Clippers?' if set(odd)<={'la','los','angeles'} else 'not a team I know: '+' '.join(odd))+' Use a name, a city or an abbreviation.')
    try: games=parse(fetch())
    except FeedError as e: sys.exit(f"Couldn't read tonight's scores: {e}")
    if not a.team:
        for g in games.values(): print(f"{g['away']:>4} at {g['home']:<4} {dict(pre='not started',post='over').get(g['state'],'on now')}")
        if not games: print('No games listed today.')
        return
    rings=[];kept=[];seen=set();days={}
    def other(back):                                                         # another day's page: after midnight the first page may be a day ahead or behind
        if back not in days:
            try: days[back]=parse(fetch(date=(datetime.now(timezone.utc)-timedelta(hours=5+24*back)).strftime('%Y%m%d')))
            except FeedError: days[back]={};print("(Couldn't check "+('yesterday' if back else 'today')+"'s page as well, so make sure this is the right game.)")
        return days[back]
    for t in got:
        f=find(games,t)
        if not any(g['state']=='in' for g in f):
            live={g['id']:g for b in(1,0) for g in find(other(b),t) if g['state']=='in'}
            f=list(live.values()) or [g for g in f if g['state']!='post'] or [g for g in find(other(0),t) if g['state']!='post'] or f
        if len(f)!=1: print(f'{t} has {len(f)} games listed: '+', '.join(f"{g['away']} at {g['home']}, {tip(g)}" for g in f) if f else f'No {t} game found today.');continue
        g=f[0];name=f"{g['away']} at {g['home']}"
        if g['id'] in seen: continue
        seen.add(g['id'])
        if g['state']=='post': print(f'{name} is already over.');continue
        rings.append(Ring(g,a.watch,a.at));kept.append(g);print(f"{name}: "+('on now' if g['state']=='in' else f'starts {tip(g)}'),flush=True)
    if not rings: sys.exit(1)
    if a.watch: print("I'll say when it's safe to turn off, and only then start watching for you. Leaving sooner? Start me again without --watch.")
    say('This is what a ring looks like. No pop-up? Check notifications, or add --cmd say on a Mac.' if not a.cmd else 'This is what a ring sounds like.')
    print('Stop with Ctrl+C.',flush=True)
    book=Notebook(a.save,rings,kept,at=a.at,watch=a.watch,every=a.every) if a.save else None
    def get(d):
        try: board=fetch(date=d)
        except FeedError:
            if book: book.page(d,None)
            raise
        if book: book.page(d,board)
        return parse(board)
    def rest(s):                                                             # saved only after anything worth saying has been said
        if book: book.close_look()
        time.sleep(s)
    try: follow(rings,get,rest,say,a.every)
    except KeyboardInterrupt: print('\nStopped. Nothing will ring now.')
    finally:
        if book: book.close_look()
if __name__=='__main__': main()

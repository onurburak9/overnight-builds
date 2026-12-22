"""One whole real night through the finished program: a local web server plays every game of the busiest regular-season night of 2025-26 in real clock order,
ring.py follows all of them from before the first tip, over HTTP, sped up. Writes one_night.json: when each game rang and how it ended.
The night is picked by number of games kept (first such date), not by result."""
import http.server,json,os,pathlib,re,subprocess,sys,threading;sys.path.insert(0,'/tmp/night')
import numpy as np,pandas as pd
from scripts.ring_replay import shown
d=pd.read_parquet('/tmp/data/states.parquet');d=d[(d.season==2026)&(d.season_type==2)];n=d.groupby('game_date').game_id.nunique();day=n[n==n.max()].index[0];d=d[d.game_date==day]
G=[]
for gid,x in d.groupby('game_id',sort=False):
    w=x.wall.dropna();t0=w.iloc[0];G.append(dict(id=str(gid),h=x.home_team_abbrev.iloc[0],a=x.away_team_abbrev.iloc[0],t=(t0-pd.Timestamp('2000',tz='UTC')).total_seconds()/60+x['min'].to_numpy(),p=x.period_number.to_numpy(int),c=x.clock_s.to_numpy(float),hs=x.home_score.to_numpy(int),as_=x.away_score.to_numpy(int),e=x.elapsed.to_numpy(float)))
T0=min(g['t'][0] for g in G)-5;tick=[-1];END=max(g['t'][-1] for g in G)
def page(m):
    out=[]
    for g in G:
        i=int(np.searchsorted(g['t'],m-1,side='right'))-1;over=m-1>g['t'][-1]+1;st='pre' if i<0 else 'post' if over else 'in';i=max(i,0);z=st=='pre'
        T=lambda k,ab,s:dict(homeAway=k,score=str(0 if z else int(s)),team=dict(abbreviation=ab,displayName=ab,location=ab,name=ab))
        out.append(dict(id=g['id'],date=None,competitions=[dict(competitors=[T('home',g['h'],g['hs'][i]),T('away',g['a'],g['as_'][i])],status=dict(clock=g['c'][i],displayClock='0.0' if z else shown(g['c'][i]),period=0 if z else int(g['p'][i]),type=dict(name='STATUS_X',state=st)))]))
    return dict(events=out)
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(s): tick[0]+='dates' not in s.path;b=json.dumps(page(T0+max(0,tick[0]))).encode();s.send_response(200);s.end_headers();s.wfile.write(b)
    def log_message(s,*a): pass
v=http.server.ThreadingHTTPServer(('127.0.0.1',0),H);threading.Thread(target=v.serve_forever,daemon=True).start()
said='/tmp/data/said.txt';open(said,'w').close();hook='/tmp/data/hook.sh';open(hook,'w').write(f'#!/bin/sh\necho "$1" >> {said}\n');os.chmod(hook,0o755)
log=[]
p=subprocess.Popen([sys.executable,'/tmp/night/ring.py',*[g['h'] for g in G],'--every','0.01','--cmd',hook],env={**os.environ,'RING_URL':f'http://127.0.0.1:{v.server_port}/','no_proxy':'*'},stdout=subprocess.PIPE,text=True)
for l in p.stdout: log.append((tick[0],l.strip()))
print(p.wait(),'exit; minutes played',tick[0])
R=[]
for g in G:
    r=[(k,re.search(r'worth turning on: (.*)\.',l)[1]) for k,l in log if f"{g['a']} at {g['h']} is worth" in l];q=np.nonzero((g['e']>=2700)&(abs(g['hs']-g['as_'])<=3))[0];at=lambda m:(pd.Timestamp('2000',tz='UTC')+pd.Timedelta(minutes=float(m))).tz_convert('America/Los_Angeles').strftime('%-I:%M %p')
    R.append(dict(game=f"{g['a']} at {g['h']}",rings=[dict(time=at(T0+k),when=w) for k,w in r],close=bool(len(q)),margin=int(abs(g['hs'][-1]-g['as_'][-1])),ot=bool(g['p'][-1]>4),start=at(g['t'][0]),lead_time=round(float(g['t'][q[0]]-(T0+r[0][0])),1) if len(q) and r else None))
R.sort(key=lambda x:x['start']);json.dump(dict(date=str(day),games=R),open('/tmp/night/one_night.json','w'),indent=1)
print(day);[print(x) for x in R]

"""ring.py against a fake scoreboard in ESPN's shape (field names and values as in public captures of the real feed)."""
import json,os,subprocess,sys,threading,http.server,pathlib,pytest
R=pathlib.Path(__file__).parents[1];sys.path.insert(0,str(R))
import ring
from ring import Ring,FeedError,parse,find,follow,teams
def ev(state='in',period=4,clock='6:00',home=90,away=98,id='7',h='LAL',a='GS',name=None,date='2026-12-22T03:00Z'):
    T=lambda k,ab,s,full:dict(homeAway=k,score=str(s),team=dict(abbreviation=ab,displayName=full,location=full.rsplit(' ',1)[0],name=full.rsplit(' ',1)[1]))
    return dict(id=id,date=date,competitions=[dict(competitors=[T('home',h,home,'Los Angeles Lakers'),T('away',a,away,'Golden State Warriors')],status=dict(clock=1,displayClock=clock,period=period,type=dict(name=name or dict(pre='STATUS_SCHEDULED',post='STATUS_FINAL').get(state,'STATUS_IN_PROGRESS'),state=state)))])
B=lambda *e:dict(events=list(e));G=lambda **k:parse(B(ev(**k)))
def drive(boards,off=True,n=None,**k):
    """boards: a list of raw boards, 'x' for a failed request. Returns what was said."""
    said=[];it=iter(boards+[boards[-1]]);first=parse(boards[0]);r=Ring(first['7'],watching=not off,**k)
    def get(d):
        if d: raise FeedError('no such day')
        b=next(it)
        if b=='x': raise FeedError('down')
        return parse(b)
    follow([r],get,lambda s:None,said.append);return said
END=B(ev('post',home=100,away=99))
@pytest.mark.parametrize('p,c,left',[(1,'12:00',48),(2,'1:38',25+38/60),(2,'0.0',24),(4,'48.3',48.3/60),(4,'0.0',0),(3,'5:00',17)])
def test_clock(p,c,left): assert abs(48-G(period=p,clock=c)['7']['played']-left)<1e-9
def test_overtime_clock_is_not_regulation(): g=G(period=5,clock='4:10')['7'];assert abs(g['played']-48-50/60)<1e-9 and G(period=6,clock='5:00')['7']['played']==53
def test_lead_is_home_minus_away(): assert G(home=90,away=98)['7']['lead']==-8
@pytest.mark.parametrize('c',['','abc','13:00','-3','nan','1:2:3'])
def test_bad_clock_is_unreadable(c):
    b=B(ev(clock=c));b['events'][0]['competitions'][0]['status']['clock']=None if c=='' else 60;assert parse(b)['7']['played'] is None
def test_bad_score(): assert G(home='')['7']['played'] is None
@pytest.mark.parametrize('b',[[],{},dict(events=None),dict(events=[{}]),dict(events=[1,2])])
def test_new_shape_is_an_error(b):
    with pytest.raises(FeedError): parse(b)
def test_no_games_is_fine(): assert parse(B())=={}
@pytest.mark.parametrize('typed,want',[('new york','NY'),('new orleans','NO'),('la clippers','LAC'),('Los Angeles Lakers','LAL'),('gsw','GS'),('golden  state warriors','GS'),('nets','BKN'),('sixers','PHI'),('trail blazers','POR'),('utah','UTAH'),('den','DEN'),('oklahoma city thunder','OKC'),('new york lakers','NY LAL'),('lakers, warriors','LAL GS'),('lal lakers','LAL')])
def test_teams(typed,want): assert teams(typed.split(' '))==(want.split(),[]) and teams([typed])==(want.split(),[])
@pytest.mark.parametrize('typed',['la','los angeles','new','york','hello'])
def test_teams_unknown(typed): assert teams([typed])[1]
def test_every_team_in_the_data_is_known():
    L=json.load(open(R/'list.json'));assert {t for g in L['games'] for t in g[2:4]}==set(ring.TEAMS)
def test_find(): g=parse(B(ev(),ev(id='8',h='SA',a='NY')));assert [x['id'] for x in find(g,'SA')]==['8'] and not find(g,'BOS')
def test_day(): assert ring.eastern_date('2026-12-22T03:00Z')=='20261221' and ring.eastern_date('2026-12-21T17:00Z')=='20261221' and ring.eastern_date(None) is None
def test_story():
    s=drive([B(ev(clock='8:00',home=80,away=100)),B(ev(clock='5:00',home=88,away=100)),B(ev(clock='3:00',home=94,away=100)),B(ev(clock='1:00',home=98,away=100)),END]);assert len(s)==1 and s[0]=='GS at LAL is worth turning on: 3:00 left in the 4th quarter.'
def test_watch_mode_says_off_then_on_then_off_again():
    s=drive([B(ev(clock='11:00',home=90,away=98)),B(ev(clock='8:00',home=80,away=100)),B(ev(clock='5:00',home=94,away=100)),B(ev(clock='4:00',home=94,away=108)),END],off=False);assert ['turn GS at LAL off' in x for x in s]==[True,False] and 'worth' in s[1]
def test_never_names_a_leader_or_score():
    for h,a in((94,100),(100,94)):
        for x in drive([B(ev(clock='8:00',home=80 if h<a else 120,away=100)),B(ev(clock='3:00',home=h,away=a)),END]): assert not any(w in x for w in('94','100','lead','ahead','behind','down','up '))
def test_ring_in_overtime(): assert drive([B(ev(clock='1:00',home=80,away=95)),B(ev(period=5,clock='4:00',home=97,away=97)),END])==['GS at LAL is worth turning on: overtime.']
PRE=B(ev('pre',period=0,clock='0.0',home=0,away=0))
def at(p,c,lead): return B(ev(period=p,clock=c,home=100+lead,away=100))
def test_left_before_tip_rings_once_for_a_close_finish(): s=drive([PRE,at(1,'12:00',0),at(1,'8:00',4),at(3,'9:00',6),at(4,'8:00',5),at(4,'5:30',6),at(4,'4:00',3),at(4,'1:00',1),END]);assert len(s)==1 and '5:30 left in the 4th' in s[0]
def test_left_before_tip_blowout_is_silent(): assert drive([PRE,at(1,'12:00',0),at(2,'8:00',9),at(3,'9:00',14),at(4,'8:00',20),at(4,'5:30',22),END])==[]
def test_left_in_first_half_still_gets_the_finish(): assert len(drive([at(1,'4:00',15),at(2,'8:00',8),at(3,'6:00',20),at(4,'10:00',16),at(4,'7:00',12),at(4,'3:00',4),at(4,'0:40',1),END]))==1
def test_already_close_when_started_says_so_once(): assert len(drive([at(4,'5:50',2),at(4,'4:00',9),at(4,'3:00',13),at(4,'1:30',5),END]))==1 and len(drive([at(5,'4:00',10),at(5,'2:00',6),END]))==1
def test_slept_from_before_tip_to_a_close_finish(): assert len(drive([PRE,at(4,'4:00',3),at(4,'3:00',2),END]))==1
def test_overtime_call_comes_at_the_start_or_not_at_all():
    s=drive([at(4,'9:00',20),at(4,'5:00',8),at(4,'0:30',2),at(5,'5:00',0),at(5,'0:40',11),END]);assert len(s)==2 and 'overtime' in s[1]
    assert len(drive([at(4,'9:00',20),at(4,'2:30',8),at(4,'0:30',2),at(5,'5:00',0),at(5,'0:40',11),END]))==1
def test_early_calls_keep_their_distance(): assert len(drive([at(3,'10:00',15),at(3,'8:00',8),at(3,'7:00',13),at(3,'6:00',8),at(3,'5:00',13),at(3,'4:00',8),END]))==1
def test_early_call_does_not_block_the_finish(): assert len(drive([at(4,'9:00',20),at(4,'6:30',8),at(4,'4:00',12),at(4,'2:00',3),at(4,'0:40',1),END]))==2
def test_one_false_final_is_ignored(): assert len(drive([at(4,'9:00',12),END,at(5,'5:00',0),END]))==1
def test_null_team_is_skipped(): b=B(ev(),ev(id='8'));b['events'][1]['competitions'][0]['competitors']=[None];assert set(parse(b))=={'7'};b=B(ev(),ev(id='8',h='SA'));b['events'][1]['competitions'][0]['competitors'][0]['team']['abbreviation']=None;assert set(parse(b))=={'7'}
def test_sleep_then_failed_look_then_final():
    t=iter([0,0,5000,5060,5120]);L=iter([at(4,'9:00',20),'x',END,END]);said=[]
    def get(d):
        b=None if d else next(L)
        if b in(None,'x'): raise FeedError('down')
        return parse(b)
    follow([Ring(parse(at(4,'9:00',20))['7'])],get,lambda s:None,said.append,clock=lambda:next(t));assert len(said)==1 and 'slept' in said[0]
def run_main(monkeypatch,capsys,pages,*args):
    """main() with pages by date; None is the first page. Following is cut short."""
    got=[]
    def f(url=None,date=None):
        p=pages.get(date) if date in pages or date is None else B()
        if p=='x': raise FeedError('down')
        return p
    monkeypatch.setattr(ring,'fetch',f);monkeypatch.setattr(ring,'follow',lambda rs,*a:got.extend(rs));monkeypatch.setattr(ring,'alert',lambda *a:None)
    try: ring.main(list(args))
    except SystemExit: pass
    return [r.id for r in got],capsys.readouterr().out
def ago(d): return (ring.datetime.now(ring.timezone.utc)-ring.timedelta(hours=5+24*d)).strftime('%Y%m%d')
def test_start_prefers_a_live_game_on_yesterdays_page(monkeypatch,capsys): assert run_main(monkeypatch,capsys,{None:B(ev('pre',id='2')),ago(1):B(ev(id='1'))},'lal')[0]==['1']
def test_start_looks_past_last_nights_final(monkeypatch,capsys): assert run_main(monkeypatch,capsys,{None:B(ev('post',id='1')),ago(0):B(ev('pre',id='2'))},'lal')[0]==['2']
def test_start_says_when_it_could_not_check(monkeypatch,capsys): i,o=run_main(monkeypatch,capsys,{None:B(ev('pre',id='2')),ago(1):'x'},'lal');assert i==['2'] and "Couldn't check yesterday" in o
def test_start_two_words_and_a_missing_team(monkeypatch,capsys): assert run_main(monkeypatch,capsys,{None:B(ev())},'golden','state')[0]==['7'];i,o=run_main(monkeypatch,capsys,{None:B(ev())},'lakers','heat');assert i==['7'] and 'No MIA game' in o
def test_start_never_follows_a_similar_name(monkeypatch,capsys): assert run_main(monkeypatch,capsys,{None:B(ev(h='OKC',a='NO'))},'new','york')[0]==[]
def test_start_prefers_a_live_game_on_todays_page(monkeypatch,capsys): assert run_main(monkeypatch,capsys,{None:B(ev('pre',id='2')),ago(0):B(ev(id='1'))},'lal')[0]==['1']
def test_recovery_before_tip_is_said(): s=drive([PRE]+['x']*6+[PRE,at(1,'5:00',3),END]);assert len(s)==2 and 'again' in s[1]
def test_no_flicker_when_the_lead_sits_at_eight(): assert len(drive([at(4,'8:00',20),at(4,'3:00',8),at(4,'2:00',8),at(4,'1:00',8),at(4,'0:40',8),END],off=False))==2
def test_overtime_after_an_early_call(): assert len(drive([at(3,'10:00',20),at(3,'5:00',8),at(3,'1:00',16),at(4,'5:00',12),at(4,'0:50',11),at(5,'5:00',0),at(5,'5:00',0),END]))==2
def test_typo_does_not_ring(): assert drive([at(4,'9:00',20),at(4,'8:30',2),at(4,'8:00',20),END])==[]
@pytest.mark.parametrize('p,c,w',[(4,'12:00','start of the 4th quarter'),(3,'0.3','end of the 3rd quarter'),(4,'1:05','1:05 left in the 4th quarter'),(5,'3:00','overtime')])
def test_when(p,c,w): assert ring.when(G(period=p,clock=c)['7'])==w
def test_sleep_through_the_finish():
    t=iter([0,0,4000,4060]);L=iter([at(4,'9:00',20),END,END]);said=[];follow([Ring(parse(at(4,'9:00',20))['7'])],lambda d:parse(next(L)),lambda s:None,said.append,clock=lambda:next(t));assert len(said)==1 and 'slept for 67 minutes' in said[0]
def test_frozen_feed_is_said(): s=drive([at(4,'9:00',20)]*40+[END]);assert len(s)==2 and "can't see" in s[0]
def test_halftime_is_not_frozen(): assert drive([at(2,'0.0',20)]*20+[at(4,'5:00',20),END])==[]
def test_outage_is_said_once_and_recovery_too():
    s=drive([B(ev(clock='8:00',home=80,away=100))]+['x']*9+[B(ev(clock='4:00',home=82,away=100)),END]);assert len(s)==2 and "can't see" in s[0] and 'again' in s[1]
def test_short_outage_is_silent(): assert drive([B(ev(clock='8:00',home=80,away=100))]+['x']*4+[END])==[]
def test_ring_right_after_outage(): s=drive([B(ev(clock='8:00',home=80,away=100))]+['x']*6+[B(ev(clock='2:00',home=96,away=100)),END]);assert len(s)==2 and 'worth' in s[1]
def test_finished_during_outage(): s=drive([B(ev(clock='8:00',home=80,away=100))]+['x']*6+[END]);assert len(s)==2 and 'finished' in s[1]
def test_unreadable_score_counts_as_outage(): assert len(drive([B(ev(clock='8:00',home=80,away=100))]+[B(ev(home='?'))]*6+[END]))==2
def test_page_moves_to_next_day():
    asked=[];r=Ring(G()['7']);n=[0]
    def get(d):
        asked.append(d)
        if d is None: return parse(B(ev(id='99')))
        n[0]+=1;return parse(END if n[0]>2 else B(ev(clock='5:00',home=80,away=100)))
    follow([r],get,lambda s:None,lambda m:None);assert r.done and set(asked)=={None,'20261221'}
def test_postponed(capsys): drive([B(ev()),B(ev('post',name='STATUS_POSTPONED'))]);assert 'postponed' in capsys.readouterr().out
def test_two_games_end_apart():
    a,b=Ring(G()['7']),Ring(parse(B(ev(id='8')))['8']);L=iter([B(ev('post'),ev(id='8')),B(ev('post'),ev('post',id='8')),B(ev('post'),ev('post',id='8'))]);follow([a,b],lambda d:parse(next(L)),lambda s:None,lambda m:None);assert a.done and b.done
def test_popup_failure_is_said(capsys): ring.alert('hello','false');assert 'pop-up failed' in capsys.readouterr().out
def test_demo(): o=subprocess.run([sys.executable,'ring.py','--demo'],cwd=R,env={**os.environ,'RING_DEMO_PAUSE':'0'},capture_output=True,text=True,timeout=60).stdout;assert o.count('worth turning on')==1 and o.count('You can turn')==1 and 'Over.' in o
def test_whole_program_over_http(tmp_path):
    seq=[B(ev(clock='8:00',home=80,away=100)),None,'<html>','cut',B(ev(clock='3:00',home=94,away=100)),END];i=[-1]
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(s):
            i[0]=min(i[0]+1,len(seq)) ;b=seq[max(0,i[0]-1)]
            s.send_response(500 if b is None else 200);b=='cut' and s.send_header('Content-Length','500');s.end_headers();s.wfile.write(b'' if b is None else b.encode() if isinstance(b,str) else json.dumps(b).encode())
        def log_message(s,*a): pass
    v=http.server.HTTPServer(('127.0.0.1',0),H);threading.Thread(target=v.serve_forever,daemon=True).start()
    env={**os.environ,'RING_URL':f'http://127.0.0.1:{v.server_port}/x','no_proxy':'*'};hook=tmp_path/'hook';hook.write_text(f'#!/bin/sh\necho "$1" >> {tmp_path}/said\n');hook.chmod(0o755)
    p=subprocess.run([sys.executable,str(R/'ring.py'),'lakers','--every','0.02','--cmd',str(hook)],env=env,capture_output=True,text=True,timeout=30);v.shutdown()
    assert p.returncode==0,p.stderr;assert (tmp_path/'said').read_text().split('\n',1)[1]=='GS at LAL is worth turning on: 3:00 left in the 4th quarter.\n' and 'is over' in p.stdout
    l=subprocess.run([sys.executable,str(R/'ring.py')],env={**env,'RING_URL':'http://127.0.0.1:1/'},capture_output=True,text=True,timeout=30);assert l.returncode and "Couldn't read" in l.stderr and 'Traceback' not in l.stderr

# ---------- --save and scripts/replay_saved.py ----------
from scripts.replay_saved import load,replay
def live(monkeypatch,path,looks,*args,date='2026-12-22T03:00Z'):
    """main() itself on a pretend clock. looks: (minutes later, first page, {day: page}); 'x' for a failed request. Returns what was said."""
    said=[];T=[1e9];now=[None]
    def fetch(url=None,date=None):
        b=now[0][1] if date is None else now[0][2].get(date,'x')
        if b=='x': raise FeedError('down')
        return b
    it=iter(looks);now[0]=(0,B(ev(clock='11:00',home=90,away=110,date=date)),{})
    def step(s=0):
        try: now[0]=next(it)
        except StopIteration: raise KeyboardInterrupt
        T[0]+=60*now[0][0]
    real=ring.follow
    def follow(rings,get,sleep,say,every,clock=None): step();return real(rings,get,sleep,say,every,lambda:T[0])
    monkeypatch.setattr(ring,'fetch',fetch);monkeypatch.setattr(ring,'follow',follow);monkeypatch.setattr(ring.time,'time',lambda:T[0]);monkeypatch.setattr(ring.time,'sleep',step);monkeypatch.setattr(ring,'alert',lambda m,c=None:said.append(m))
    ring.main(['LAL','--save',str(path),*args]);monkeypatch.undo();return said[1:]
L=lambda c,l,m=1,**k:(m,B(ev(clock=c,home=90,away=90+l),ev(id='8',h='BOS',a='NY')),{})
X=(1,'x',{});OVER=(1,END,{});D='20261221'
NEXT=lambda c,l,pg=None:(1,B(ev(id='9',h='BOS',a='NY')),{D:pg or B(ev(clock=c,home=90,away=90+l))})
CASES=dict(plain=([L('9:00',18),L('6:30',11),X,L('5:30',7),L('4:00',6),OVER,OVER],[]),
 at12=([L('8:00',20),L('5:00',11),L('4:00',10),OVER,OVER],['--at','12']),at5=([L('8:00',20),L('5:00',8),L('4:00',7),L('3:00',9),OVER,OVER],['--at','5']),
 watching=([L('10:00',19),L('8:00',18),L('5:00',8),OVER,OVER],['--watch']),slept=([L('9:00',18),L('8:30',18),(120,END,{}),OVER],[]),
 no_start=([X]*6+[L('8:00',20),L('5:00',7),OVER,OVER],[]),midnight=([L('9:00',18),NEXT('8:00',15),NEXT('7:00',12),NEXT('5:00',7),NEXT('','',END),NEXT('','',END)],[]),
 midnight_lost=([L('9:00',18)]+[NEXT('','','x')]*6+[NEXT('','',END)]*2,[]),midnight_still=([L('9:00',18)]+[NEXT('8:00',15)]*9+[NEXT('','',END)]*2,[]),stopped=([L('9:00',18),L('5:00',7)],[]))
@pytest.mark.parametrize('k',CASES)
def test_a_saved_night_replays_exactly(tmp_path,monkeypatch,k):
    f=tmp_path/'n.jsonl';looks,args=CASES[k];said=live(monkeypatch,f,looks,*args);runs,bad=load(open(f));assert len(runs)==1 and not bad and len(runs[0][1])==len(looks)
    assert [m for _,m in replay(*runs[0])[0]]==said
    assert (len(said)==0)==(k in('at5','midnight_still')),said
def test_two_nights_in_one_file_stay_apart_and_a_cut_line_is_skipped(tmp_path,monkeypatch):
    f=tmp_path/'n.jsonl';looks,_=CASES['plain'];a=live(monkeypatch,f,looks);open(f,'a').write('{"t": 5, "pa\n');b=live(monkeypatch,f,looks);runs,bad=load(open(f));assert bad==1 and [[m for _,m in replay(*r)[0]] for r in runs]==[a,b]
@pytest.mark.parametrize('b',[dict(games=[]),[1],dict(events=5),dict(events=[dict(id='7')]),dict(events=[dict(id='7',competitions=[dict(competitors=[dict(team='LAL')])])]),dict(events=[ev(id='9'),dict(id='7',competitions=[{}])])])
def test_an_unknown_shape_is_kept_as_it_came(tmp_path,monkeypatch,b):
    f=tmp_path/'n.jsonl';live(monkeypatch,f,[(1,b,{})]);(h,looks),=load(open(f))[0];assert json.loads(looks[0]['pages']['']['raw'])==b and replay(h,looks)[2]==1
def test_endless_period_is_unreadable():
    b=B(ev());b['events'][0]['competitions'][0]['status']['period']=float('inf');assert parse(b)['7']['played'] is None
def test_a_bad_save_file_never_stops_the_ring(tmp_path,monkeypatch,capsys):
    assert any('worth turning on' in m for m in live(monkeypatch,tmp_path/'no'/'n.jsonl',CASES['plain'][0])) and capsys.readouterr().out.count("Can't save")==1
    for a in(['--save','x'],['LAL','--save',str(tmp_path)]):
        with pytest.raises(SystemExit): ring.main(a)

import json,re,sys,pathlib
R=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
import numpy as np,pytest
from dropin import clean,windows as W,menu
from dropin.load import elapsed
def test_elapsed_periods(): assert elapsed([1,4,5,6],[720,0,300,0]).tolist()==[0,2880,2880,3480]
def test_repair_outlier():
    m,s=clean.repair([0,60,99999,180,240]);assert np.allclose(m,[0,1,2,3,4]);assert s==.2
def test_repair_keeps_good(): assert clean.repair([0,10,10,30])[1]==0
def test_longest_brute():
    from itertools import combinations
    r=np.random.default_rng(1)
    for _ in range(40):
        x=r.integers(0,8,9);k=clean.longest_nondecreasing(x);assert (np.diff(x[k])>=0).all()
        b=max(n for n in range(1,10) for c in combinations(x,n) if all(a<=b for a,b in zip(c,c[1:])));assert k.sum()==b
def test_no_breaks(): assert np.allclose(clean.no_breaks(np.array([0,.5,15,15.2])),[0,.5,.5+2/3,.5+2/3+.2])
def test_surprise_ends_known():
    v=W.surprise(np.array([.5,1.]));assert v[0]==0 and abs(v[1]-1)<.01
def test_surprise_late_beats_midgame(): assert W.surprise(np.array([.01,.10]))[1]>W.surprise(np.array([.41,.50]))[1]
def test_best_brute():
    r=np.random.default_rng(2)
    for _ in range(50):
        t=np.sort(r.random(30)*60);v=r.random(30);s,b=W.best(t,v,10);assert abs(b-max(v[(t>=a)&(t<=a+10)].sum() for a in t))<1e-9;assert abs(v[(t>=s)&(t<=s+10)].sum()-b)<1e-9
def test_catch_start():
    t=np.arange(5.);v=np.array([0,1,1,1,1.]);assert W.catch_start(t,v,.5)==3 and W.catch_start(t,v,1)==1
def test_menu_pick():
    o=[(140,1.),(105,.95),(65,.9),(32,.3)];assert menu.pick(o,.005)==3;assert menu.pick(o,1)==0;assert menu.pick(o,0)==1
def test_menu_cap():
    o=[(140,1.),(105,.95),(65,.9),(32,.3)];assert menu.pick(o,.005,4)==4 and menu.pick(o,.02,4)==0
def test_menu_options():
    e=np.array([0,700,720,730,1440,1500,2160,2200,2880]);t=np.arange(9.);v=np.ones(9);assert [x[1] for x in menu.options(t,v,e)]==[9,6,4,2]
def test_price_monotone():
    o=[[(140,1.),(105,.9),(65,.8),(32,.5)]]*3+[[(140,.2),(105,.1),(65,.05),(32,.01)]]*3
    assert menu.price_for(o,20)>=menu.price_for(o,60)
@pytest.fixture(scope='module')
def L(): return json.load(open(R/'list.json'))
def test_list_has_no_scores(L):
    assert all(len(g)==7 and all(p in range(5) for p in g[4:7]) and g[4] in (0,4) and g[5] in (0,3,4) for g in L['games'])
    assert not re.search(r'score|winner|margin|overtime|"ot"|drama|wp',json.dumps([L['games'],L['one']]),re.I) # season-wide totals in levels/facts say nothing about one game
def test_games_match(L):
    G=json.load(open(R/'games.json'));assert set(G)=={str(g[0]) for g in L['games']}
    for g in G.values():
        assert g['s'][0]!=g['s'][1];assert (g['w'][-1]==100)==(g['s'][1]>g['s'][0]);assert np.sign(g['m'][-1])==np.sign(g['s'][1]-g['s'][0]) and abs(g['m'][-1]-(g['s'][1]-g['s'][0]))<=2;assert len(g['t'])==len(g['w'])==len(g['m'])
def test_verdict():
    p=np.repeat([1,2,3,4],36);e=np.arange(1,145)*20.;m=np.concatenate([np.linspace(0,30,36),np.linspace(32,62,36),np.linspace(77,105,36),np.linspace(108,140,36)])
    assert clean.verdict(m,0,p,e)=='';assert clean.verdict(m[:100],0,p[:100],e[:100])=='plays missing'
    assert clean.verdict(m,.2,p,e).startswith('over 5%');assert clean.verdict(m-np.where(p>2,13,0),0,p,e)=='halftime length'

@pytest.fixture(scope='module')
def S(): return json.load(open(R/'still.json'))
@pytest.mark.parametrize('k',[a+b for a in('live','back','flip') for b in('','_u','_f')])
def test_still_shape(S,k):
    g=np.array(S[k]);assert g.shape==(36,47) and g.min()>=0 and g.max()<=100
    assert (np.diff(g[1:],axis=0)<=0).all() # a bigger lead never helps
def test_still_underdog_order(S):
    for k in('live','back','flip'): assert (np.array(S[k+'_u'])[1:]>=np.array(S[k+'_f'])[1:]).all()
def test_still_flip_within_back(S): assert (np.array(S['flip'])[1:]<=np.array(S['back'])[1:]+2).all()

from dropin.still import label
def L_(pts,k): e,m=zip(*pts);return label(np.array(e,float),np.array(m),k)
END=(2880,12)
def test_label_never_close(): assert L_([(0,0),(2000,12),(2700,4),(2800,8),END],14)==dict(lead=12,side=1,back=0,live=0,flip=0)
def test_label_three_is_close(): assert L_([(0,0),(2000,12),(2701,3),(2800,8),END],14)['live']==1
def test_label_two_is_not_erased(): assert L_([(0,0),(2000,12),(2701,1),(2800,8),END],14)['back']==0
def test_label_tie_erases(): r=L_([(0,0),(2000,12),(2500,0),(2600,9),END],14);assert r['back']==1 and r['live']==0 and r['flip']==0
def test_label_close_but_early(): assert L_([(0,0),(2000,12),(2400,2),(2650,9),(2750,10),END],14)['live']==0
def test_label_standing_at_three_minutes(): assert L_([(0,0),(2000,12),(2690,2),(2760,8),END],14)['live']==1
def test_label_exactly_three_minutes(): assert L_([(0,0),(2000,12),(2650,8),(2700,3),(2760,8),END],14)['live']==1
def test_label_away_leads_and_loses(): r=L_([(0,0),(2000,-9),(2850,1),(2880,2)],14);assert (r['side'],r['flip'],r['back'])==(-1,1,1)
def test_label_overtime(): r=L_([(0,0),(2000,9),(2880,0),(3180,-5)],14);assert r['live'] and r['flip'] and r['back']
def test_label_uses_state_before_time(): assert L_([(0,0),(2040,5),(2041,8),(2700,8),END],14)['lead']==5
def test_no_ranks_and_one_pick(L):
    ok={g[0]:g for g in L['games']}
    for j,m in enumerate(L['one']):
        assert all(ok[i][4+j]>0 and (not t or t in ok[i][2:4]) for t,i in m.items())
def test_static_page_has_no_scores():
    h=(R/'index.html').read_text().split('<script>{')[0];assert not re.search(r'\b\d{2,3}[–-]\d{2,3}\b(?!-)',re.sub(r'<style.*?</style>','',h.split('<body>')[1],flags=re.S))
from dropin.moments import lead_line,choose
def test_lead_line(): assert lead_line([0,30,45,2880],[0,2,-1,5])[:4]==[0,2,-1,-1] and lead_line([0,30,45,2880],[0,2,-1,5])[-1]==5 and len(lead_line([0,2880],[0,5]))==97
def test_choose_one_per_game_and_blind():
    r=np.random.default_rng(0);p=np.linspace(0,1,200);g=np.repeat(np.arange(50),4);c=choose(p,g,[0,.5,1.01],10,r);assert len(c)==20 and len(set(g[c]))==20 and sum(p[i]<.5 for i in c)==10
from scripts.robust import leak
def test_leak(): assert leak([1,1,0,0],[1,0,0,0])==dict(ot_if_watch=.5,ot_if_skip=0.,auc=round(5/6,3))
from scripts.rule import safe
def test_james_duke_1974(): assert safe(8,1,17) and safe(8,-1,17) # the one famous failure was a 'safe' lead
def test_james_edges(): assert not safe(10,-1,43) and safe(10,1,56) and not safe(10,1,57) and not safe(2,1,0)
def test_rule_numbers():
    r=json.load(open(R/'rule.json'));u,a,b=(r['plus|'+k] for k in('unseen','2025-26','this season'));assert u['n']==a['n']+b['n'] and u['lost']==a['lost']+b['lost'];assert u['got_close']<.1
from dropin.teams import true_spread,shrink,team_table,shuffle_p
def test_team_spread_finds_planted_and_ignores_luck():
    r=np.random.default_rng(0);t=np.repeat(np.arange(180),40);x=r.normal(0,.44,len(t));e=r.normal(0,.06,180)[t]
    assert abs(true_spread(x,t)[0])<.03**2 and abs(true_spread(x+e,t)[0]**.5-.06)<.015
    y=np.repeat(np.arange(6),1200);assert shuffle_p(x+e,t,y,r,100)<.03
    p=[shuffle_p(np.random.default_rng(i).normal(0,.44,7200),t,y,r,50) for i in range(20)];assert .3<np.mean(p)<.7   # pure luck: no lean either way
def test_team_shrink(): assert shrink(.2,10,0,.2)==0 and shrink(.2,10,.02,.2)==.1 and shrink(.2,10,-1,.2)==0
def test_team_table_min(): assert team_table(np.ones(9),np.array(['a']*8+['b']))[0].tolist()==['a']
def test_one_moment_per_game_is_fair():
    import json;t=json.load(open(R/'teams.json'))['by_season'].values()   # the dropped version sat about 6 points above the odds
    g=sum(q[1] for s in t for q in s['teams']);assert abs(sum(q[2]-q[3] for s in t for q in s['teams'])/g)<.025
from dropin.watcher import Watcher
def feed(w,*a): return [w.update(*x) for x in a]
def test_watcher_story(): assert feed(Watcher(),(30,20),(24,25),(18,27),(12,20),(8,12),(4,6),(3,2))==[None,None,'off',None,None,'ring',None]
def test_watcher_edges(): assert Watcher().update(10,17) is None and Watcher().update(10,-18)=='off' and Watcher().update(30,40) is None
def test_watcher_ignores_one_typo(): assert feed(Watcher(),(20,30),(19,3),(18.9,30),(6,12),(3,6))==['off',None,None,None,'ring'] and feed(Watcher(),(20,5),(19.8,45),(19.5,5))==[None]*3
def test_watcher_accepts_repeated_correction(): assert feed(Watcher(),(20,30),(19,3),(18.8,3))==['off',None,'ring']
def test_watcher_rearms(): assert feed(Watcher(),(12,20),(9,8),(5,15),(2,6))==['off','ring','off','ring']
def test_watcher_feed_gap_into_overtime():
    w=Watcher();w.update(10,18);assert w.update(5,2,overtime=True)=='ring' # the overtime clock is not mistaken for regulation
def test_watcher_last_seconds_quiet(): assert feed(Watcher(),(10,18),(.2,5))==['off',None]
def test_watcher_restart():
    import json;w=Watcher();w.update(12,20);v=Watcher.load(json.loads(json.dumps(w.dump())));assert v.update(6,5)=='ring'
def test_watcher_ignores_scores_from_before_turning_off(): w=Watcher();w.turn_off(5);assert feed(w,(5.5,8),(5,8),(4,8))==[None,None,'ring']

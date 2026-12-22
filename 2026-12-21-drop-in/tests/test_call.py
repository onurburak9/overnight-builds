"""call.py without a phone or a network: what it says, what it understands, and what it does when things go wrong."""
import asyncio,json,pathlib,sys,time,types,pytest
R=pathlib.Path(__file__).parents[1];sys.path.insert(0,str(R));sys.path.insert(0,str(R/'scripts'))
import call,call_phrases
from call import Talk,intent,minutes,spoken
RING="LAL at GS is worth turning on: 5:20 left in the 4th quarter."
def said(*lines,**k):
    t=Talk(RING,**k);return [t.quiet() if x is None else t.hear(x) for x in lines]
@pytest.mark.parametrize('when,want',[('5:20 left in the 4th quarter','About five minutes left in the fourth quarter.'),('1:10 left in the 4th quarter','About one minute left in the fourth quarter.'),('0:16 left in the 4th quarter','Less than a minute left in the fourth quarter.'),('12:00 left in the 3rd quarter','About twelve minutes left in the third quarter.'),('overtime',"It's in overtime."),('start of the 4th quarter','Start of the fourth quarter.'),('end of the 3rd quarter','End of the third quarter.')])
def test_spoken(when,want): assert spoken(f'UTAH at PHI is worth turning on: {when}.')=='Jazz at Sixers is worth turning on. '+want
def test_every_line_ring_can_say_has_a_plan():
    import ring
    src=(R/'ring.py').read_text()
    for x in("is worth turning on","I can't see the score of","This is what a ring sounds like."): assert x in src       # if ring.py's words change, this fails before a call goes missing
    r=ring.Ring(dict(id='1',home='GS',away='LAL',start=None,state='in'));g=lambda p,l:{'1':dict(state='in',status='',played=p,lead=l,period=4,clock=2880-p*60)}
    m=r.step(g(43,3)) or r.step(g(43.5,3));assert call.kind(m)=='call' and 'Lakers at Warriors' in spoken(m)
    assert call.kind("You can turn LAL at GS off. I'll tell you if it gets closer.")=='quiet'
def test_no_score_is_ever_said(): assert not any(c.isdigit() for l in ['Hello?',"what's the score",'say that again','huh','blah blah'] for t in [Talk(RING)] for s in [t.hear('hi')[0],t.hear(l)[0]] if s for c in s)
def test_plain_call(): r=said('Hello?','Got it, thanks.');assert r[0][0].startswith("Hi, it's Drop In. Lakers at Warriors") and r[1]==('Enjoy the game.','end')
def test_silence(): r=said(None,None,None);assert [x[1] for x in r]==[None,None,'end'] and 'worth turning on' in r[1][0]
def test_slow_hello_over_the_opening_gets_the_alert_again(): assert 'worth turning on' in said(None,'Yeah, hello?')[1][0]
def test_old_clock_is_not_said(): t=Talk(RING,age=lambda:200);assert 'minutes left' not in t.hear('hello')[0]
def test_voicemail_first_and_second():
    v="You've reached Sam. Leave a message after the tone.";assert said(v)==[(None,'redial')];r=said(v,attempt=2)[0];assert 'worth turning on' in r[0] and r[1]=='end'
def test_a_person_who_says_not_available_is_not_voicemail(): assert said('Hello?',"I can't take this call right now")[1][1]=='end'
def test_screening_then_person(): r=said("Hi, if you record your name and reason for calling, I'll see if this person is available.",'Hello?');assert 'asked for' in r[0][0] and 'worth turning on' in r[1][0]
def test_a_third_call_back_is_not_promised(): r=said('Hello?','call me in five',can_later=False)[1];assert "can't call again" in r[0] and r[1]=='end'
def test_long_wait_says_its_limit(): t=Talk(RING);t.hear('hi');r=t.hear('call me back in an hour');assert 'Thirty' in r[0] and t.wait==30
@pytest.mark.parametrize('t,n',[('five minutes',5),('in ten',10),('in twenty five minutes',25),('in 15 minutes',15),('a couple of minutes',2),('in forty five minutes',45),('half an hour',30),('two hours',120),('later',None)])
def test_minutes(t,n): assert minutes(t)==n
@pytest.mark.parametrize('t',["Hold on, let me mute the TV.","Sorry, I had you on mute.","Don't stop calling me","The bus stop is over there","I'll never miss a game","Stop hitting your brother"])
def test_never_a_false_stop(t): assert intent(t)!='stop'
@pytest.mark.parametrize('t',["stop calling","No calls tonight","stop the calls","Don't call me later","don't call me back in five minutes","never call me again","No more calls, please"])
def test_stop(t): assert intent(t)=='stop' or t=="don't call me back in five minutes" and intent(t)!='later'
@pytest.mark.parametrize('t',["I'll turn it on in a minute","Thanks, I'll put it on in five minutes","Thanks, I'll check it later","talk to you later"])
def test_no_call_is_booked_unasked(t): assert intent(t)!='later'
def test_someone_who_talks_over_the_opening_still_gets_it(): assert all('worth turning on' in said('Hey there, sorry, I was in the kitchen.',x)[1][0] for x in('Who is it?','Blue bicycle'))
def test_busy_before_the_alert_does_not_count_as_told(): t=Talk(RING);assert t.hear("can't talk right now, I'm driving")[1]=='end' and not t.replied
def test_keys(): t=Talk(RING);t.hear('hi');assert t.key('9')[1]=='mute' and t.key('5')[1]=='later' and t.wait==5 and 'worth' in t.key('0')[0] and t.key('7')==(None,None)
def test_mute_lasts_until_six(tmp_path,monkeypatch):
    from datetime import datetime as D
    monkeypatch.setattr(call,'STATE',tmp_path);n=D(2026,12,22,21).timestamp();assert not call.muted(n);call.mute(n);assert call.muted(n+8*3600) and not call.muted(n+9.1*3600);call.mute(D(2026,12,23,1).timestamp());assert not call.muted(D(2026,12,23,6,1).timestamp())
def drive(monkeypatch,tmp_path,outcomes,**env):
    """ring_phone with one_call replaced by a list of outcomes. Returns (end, calls made, pop-ups)."""
    monkeypatch.setattr(call,'STATE',tmp_path);monkeypatch.setenv('DROPIN_MINUTE','0');pops=[];made=[];monkeypatch.setattr(call,'popup',pops.append);it=iter(outcomes)
    async def one(ctx,who,talk,log):
        made.append(who);x=next(it)
        if isinstance(x,Exception): raise x
        if x[0]=='later': talk.wait=1
        return x
    monkeypatch.setattr(call,'one_call',one);return asyncio.run(call.ring_phone(None,RING,time.time(),lambda *a:None)),len(made),len(pops)
@pytest.mark.parametrize('outs,want',[([('end',True)],('end',1,0)),([('end',False)],('end',1,1)),([('redial',False),('end',True)],('end',2,0)),([('redial',False),('redial',False)],('end',2,1)),([('later',True),('end',True)],('end',2,0)),([('later',True),('redial',False),('end',False)],('end',3,1)),([RuntimeError('x')],('failed',1,1)),([('mute',True)],('mute',1,0)),([('redial',False),('later',True),('redial',False)],('end',3,1))])
def test_every_ending_is_heard_or_shown(monkeypatch,tmp_path,outs,want): assert drive(monkeypatch,tmp_path,outs)==want
def test_stop_on_one_call_holds_the_next(monkeypatch,tmp_path):
    monkeypatch.setattr(call,'STATE',tmp_path);pops=[];made=[];monkeypatch.setattr(call,'popup',pops.append)
    async def one(ctx,who,talk,log): made.append(1);await asyncio.sleep(.4);return 'mute',True
    monkeypatch.setattr(call,'one_call',one)
    async def two(): return await asyncio.gather(*[call.ring_phone(None,RING,time.time(),lambda *a:None) for _ in range(2)])
    assert sorted(asyncio.run(two()))==['mute','muted'] and len(made)==1 and len(pops)==1      # the second game still shows on the computer
@pytest.mark.parametrize('code,want',[(486,'declined'),(603,'declined'),(480,'no answer'),(408,'no answer'),(403,'failed'),(404,'failed'),(None,'failed'),('dropped','failed'),('ok','answered')])
def test_dial(monkeypatch,code,want):
    from livekit import api
    monkeypatch.setenv('DROPIN_TRUNK','ST_x');monkeypatch.setenv('DROPIN_PHONE','+15555550100');got=[]
    class E(api.SipCallError):
        def __init__(s,c): s.c=c
        sip_status_code=property(lambda s:s.c);sip_status='x'
        def __repr__(s): return 'E'
    async def create(q,timeout=None):
        got.append(q)
        if code is None: raise asyncio.TimeoutError
        if code=='dropped': import aiohttp;raise aiohttp.ServerDisconnectedError
        if code!='ok': raise E(code)
    class Lk:
        sip=types.SimpleNamespace(create_sip_participant=create)
        async def __aenter__(s): return s
        async def __aexit__(s,*a): pass
    monkeypatch.setattr(api,'LiveKitAPI',lambda **k:Lk() if k=={'failover':False} else 1/0)      # with failover on, Cloud could ring the phone three times
    ctx=types.SimpleNamespace(room=types.SimpleNamespace(name='r'))
    assert asyncio.run(call.dial(ctx,'phone-1'))==want and got[0].max_call_duration.seconds==90 and got[0].wait_until_answered
def test_command_line_falls_back(monkeypatch):
    pops=[];monkeypatch.setattr(call,'popup',lambda t:pops.append(t) or True);monkeypatch.setattr(call,'muted',lambda:False);monkeypatch.setattr(sys,'argv',['call.py',RING])
    async def no(t): return False
    monkeypatch.setattr(call,'send',no);assert call.main()==0 and 'failed' in pops[0]
    async def yes(t): return True
    monkeypatch.setattr(call,'send',yes);assert call.main()==0 and len(pops)==1
@pytest.mark.parametrize('f',['call_phrases.json','call_phrases2.json','call_phrases3.json'])
def test_phrase_sets(f):
    """Written by someone who hadn't seen the rules. A miss is allowed; silencing the night or booking a call by mistake isn't."""
    p=R/'tests'/f
    if not p.exists(): pytest.skip()
    r=call_phrases.score(json.loads(p.read_text()));assert not [x for v in r.values() for x in v if x[1] in('stop','later')] and sum(map(len,r.values()))<=20
@pytest.mark.parametrize('case,want,deleted',[('running',True,0),('finished',True,0),('nobody',False,1),('hiccup',False,1)])
def test_send(monkeypatch,case,want,deleted):
    from livekit import api
    log=[];N=types.SimpleNamespace;job=N(state=N(status=1 if case=='running' else 0))
    class Lk:
        async def __aenter__(s): return s
        async def __aexit__(s,*a): pass
        class room:
            async def create_room(q): log.append(q)
            async def delete_room(q): log.append('deleted')
            async def list_rooms(q): return N(rooms=[] if case=='finished' else [1])
        class agent_dispatch:
            async def create_dispatch(q): return N(id='d')
            async def list_dispatch(r):
                if case in('finished','hiccup'): raise api.ServerError('unavailable','no response from servers',status=503)
                return [N(id='d',state=N(jobs=[job]))]
    monkeypatch.setattr(api,'LiveKitAPI',lambda **k:Lk() if k=={'failover':False} else 1/0);assert asyncio.run(call.send(RING,within=.5)) is want and log.count('deleted')==deleted
    assert log[0].departure_timeout>30*60 and len(log[0].name)>10          # the room outlives the longest call-back
def test_agent_never_reports_a_full_load():
    """A LiveKit server skips an agent that says its load is 1.0, and asks only once, so the ring would be lost."""
    s=call.server();assert s._load_fnc()==0 if not __import__('inspect').signature(s._load_fnc).parameters else s._load_fnc(s)==0

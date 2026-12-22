#!/usr/bin/env python3
"""ring.py, but your phone rings. A LiveKit voice agent calls you when a game is worth turning on. No language model.

Setup, once:   pip install "livekit-agents~=1.9"
               export LIVEKIT_URL=... LIVEKIT_API_KEY=... LIVEKIT_API_SECRET=...     your LiveKit project
               export DROPIN_TRUNK=ST_...  DROPIN_PHONE=+1...                         your outbound SIP trunk, your own number
Window 1:      python3 call.py start                       the agent; leave it running on the same computer
Window 2:      python3 ring.py LAL --cmd ./call.py         rings your phone in place of a pop-up (chmod +x call.py first)

Each ring is one short call. It never knows the score, so it can't spoil it. Say: got it / say that again / call me in five /
stop calling. Or press 5 (call me in five), 0 (say it again), 9 (stop). Stop lasts until 6 AM; python3 call.py unmute undoes it.
Voicemail or no answer: it hangs up and tries once more. If you never heard it, a pop-up on this computer says it instead.
Many phones send a declined call to voicemail, so declining can bring one more call. Calls cost what your SIP provider and
LiveKit charge: the agent hangs up after 60 seconds, and the phone network is told to cut every call at 90.
Ctrl+C on the agent can take two minutes while a call-back is waiting; press it once, and the pop-up still comes.
Tested against a real LiveKit server with a pretend phone. It has never placed a real call. Mac or Linux.
"""
import asyncio,json,os,pathlib,re,sys,time,uuid
from datetime import datetime,timedelta
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))
import ring
AGENT='dropin-call';STATE=pathlib.Path(os.environ.get('DROPIN_STATE',pathlib.Path.home()/'.dropin'))
MAX_CALL,RINGING,HELLO,QUIET,FRESH=60,25,2.0,5.0,60      # seconds: longest call; how long it rings; wait for a hello; silence before repeating; after this the game clock is too old to say

# ---------- what is said: plain functions, no LiveKit ----------
ONES='zero one two three four five six seven eight nine ten eleven twelve'.split()
def nickname(k): return {'UTAH':'Jazz','PHI':'Sixers'}.get(k) or (ring.TEAMS[k][1].title() if k in ring.TEAMS else k)
def kind(text):
    """call: phone them. quiet: a pop-up will do."""
    return 'call' if re.search(r"worth turning on|can't see the score|This is what a ring",text) else 'quiet'
def spoken(text,fresh=True):
    """ring.py's line as it should sound: nicknames for abbreviations, a rounded clock for 5:20."""
    if 'This is what a ring' in text: return "This is a test call. When a game is worth turning on, I'll call like this."
    m=re.match(r'([A-Z]{2,4}) at ([A-Z]{2,4}) is worth turning on: (.*)\.$',text)
    if m:
        a,h,w=m.groups();s=f'{nickname(a)} at {nickname(h)} is worth turning on.'
        if not fresh: return s
        c=re.match(r'(\d+):(\d\d) left in the (\w+) quarter',w)
        if c:
            q={'1st':'first','2nd':'second','3rd':'third','4th':'fourth'}[c[3]];sec=int(c[1])*60+int(c[2]);n=round(sec/60)
            w='less than a minute left' if sec<50 else f"about {ONES[n]} minute{'s'*(n!=1)} left";w+=f' in the {q} quarter'
        elif w=='overtime': w="it's in overtime"
        else: w=re.sub(r'\d\w\w',lambda x:{'1st':'first','2nd':'second','3rd':'third','4th':'fourth'}[x[0]],w)
        return s+' '+w[0].upper()+w[1:]+'.'
    m=re.search(r'score of ([A-Z]{2,4}) at ([A-Z]{2,4})',text)
    if m: return f"I've lost the scores for {nickname(m[1])} at {nickname(m[2])}, so check on it yourself."
    return text
MACHINE=re.compile(r"voice ?mail|leave (me |us |your |a )*(\w+ )?(name|message|number)|(after|at|wait for) the (tone|beep)|record (your|a) (message|name and (number|message))|mailbox|(you'?ve|you have) reached|get back to you|has been forwarded|no longer in service|press (one|two|1|2|pound)|you know what to do|do your thing|(called|calling|customer|party|person|subscriber)( \w+)* (is|are|was) (not|un) ?(available|answer)|please try (again|your call)|office hours|cannot be completed|as dialed")
WEAK=re.compile(r"(not|un) ?available|can'?t (take|come to|answer|get to)|(away|step) from (my|the) phone")      # also said by people, so only believed before anyone has said hello
SCREEN=re.compile(r"(state|record|say) your name|name and reason|reason (for|you)|screening|see if (this|the) person|before (i|we) (try|connect)|stay on the line|having trouble understanding|is (it|this) urgent|(person|party) you('re| are) (calling|trying)|using a (call )?screen|let (them|the person) know|virtual assistant|what is this regarding|what'?s this about")
TELL=re.compile(r"\b(i'?ll|i will|i'?m (going to|gonna|turning|putting|about to)|gonna|let me|we'?ll|lemme)\b")
CALL=r"(call|ring|try|phone|buzz|remind|ping|check back( with)?|check in( with)?|get back to|hit)"
GREET=re.compile(r"^(yeah|yes|yep|yo|oh|um|uh|hi|hey|hello|good|evening|afternoon|morning|there|who'?s this|who is this|speaking|this is \w+)( (yeah|yes|hi|hey|hello|good|evening|afternoon|morning|there|who'?s this|who is this|speaking|this is \w+))*$")
def norm(t): return re.sub(r'\s+',' ',re.sub(r"[^a-z0-9' ]",' ',t.lower().replace('’',"'"))).strip()
def is_machine(t,first): t=norm(t);return bool(MACHINE.search(t)) or(first and(bool(WEAK.search(t)) or len(t.split())>=16))      # hardly anyone answers a phone with a 16-word sentence
NUM={**{o:i for i,o in enumerate(ONES)},**{w:13+i for i,w in enumerate('thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split())},**{w:20+10*i for i,w in enumerate('twenty thirty forty fifty'.split())},'couple':2,'few':3,'a':1,'an':1}
def minutes(t):
    """Minutes asked for, or None. Can be more than we allow: the caller says so."""
    t=norm(t)
    if re.search(r'half (an )?hour',t): return 30
    n=r'(\d+|(?:twenty|thirty|forty|fifty) (?:one|two|three|four|five|six|seven|eight|nine)|'+'|'.join(sorted(NUM,key=len,reverse=True))+')'
    val=lambda w:int(w) if w.isdigit() else sum(NUM[x] for x in w.split())
    m=re.search(r'\b'+n+r'(?: of)?(?: more)? hours?\b',t)
    if m: return 60*val(m[1])
    m=re.search(r'\b'+n+r'(?: of)?(?: more)? min',t) or re.search(r'\bin (?:about |like |another )?'+n+r'$',t)
    return max(1,val(m[1])) if m else None
def intent(t):
    """stop, later, score, again, busy, ok, or None. 'stop' silences the night and 'later' books a call, so both need a clear ask."""
    t=norm(t);has=lambda p:re.search(p,t)
    if not t: return None
    no=r"\b(don'?t|do not|never|no need to|you don'?t (need|have) to|not|stop)\b";tell=TELL.search(t)
    keep=has(r"\b(don'?t|do not|never) (ever )?(stop|quit|mute)\b")
    if not keep and has(r"\b(stop|quit|no more|enough|cancel|end|turn off|kill)( with)?( (all|the|these|those|any|of|your))* (calling|calls?|phoning|ringing|alerts?|notifications?)\b|\b(don'?t|do not|never) (ever )?(call|ring|phone|bother)( (me|this|here|us|number|again|back|any ?more|tonight|later|either|ever|please|at|all|today|evening))*$|\b(don'?t|do not) want (any|these|your|this|to get|to be|more|anymore)( \w+)* ?(calls?|called|calling|alerts?|anymore)\b|\blose (my|this) number|\bjust never$|\bnot later\b.*\bnever\b|\bno (more )?calls\b|^(please )?mute( (me|it|calls|yourself))?( tonight| please)?$|\bleave me alone|^(okay |ok |please |just )*(stop|quit it)( it| please| now)*$|\bunsubscribe|\b(take|get) me off\b|\bremove (me|my number)|\bmake (it|this|them) stop|\bopt (me )?out|\blast (one|call)( for| i want| you make)* (tonight|today)|\bthat'?s enough (for|calls)|\bdone (with|for) (the |these |your )?(calls|night|tonight)"): return 'stop'
    if not keep and has(r"\b(don'?t|do not|no need to|don'?t (need|have) to) (call|ring|phone)( me)? back\b"): return 'ok' if tell or has(r'no need|need to|have to') else 'stop'
    if (not tell or has(r'\b(call|ring|phone|try|remind) me\b')) and not has(r"\btalk to you\b") and has(r"\b"+CALL+r"( me| us| again| back| a (ring|call))+( \w+){0,2} ?(in|later|after|around|at|when|if|before|once|back|again|with)\b|\b(call|ring|phone) me( back| again)?$|\bcall back\b|\bgive me (a |another )?((\w+ ){0,3}(min|minutes?|mins?|call|ring)|(call|ring) back)\b|\bsnooze\b|\b(can|could) (we|you|i) (\w+ ){1,3}(later|after|in)\b|^(in )?(about |like |maybe )?(a |an )?\w+( more)? (minutes?|mins)( please)?$|\bremind me\b|^(maybe |okay |ok )?later( please)?$"): return 'later'
    if has(r"\bno need to (repeat|say)\b|\bdon'?t worry about\b"): return 'ok'
    time=has(r"\b(how (much|long)|time)( \w+){0,2} (is )?left\b") and not has(r"\b(oven|dryer|laundry|timer|homework|meeting|movie)\b")
    if time and(has(r"\b(not|don'?t)( \w+){0,2} (the )?score\b") or not has(r'\bscore\b')): return 'again'
    if has(r"\b(oven|dryer|laundry|spelling|homework|dishes|teacher|your sister|your brother|dinner)\b"): return None
    if has(r"\b(margin|how many are|how tight|actually close|(what'?s|what is|what are) (it|they)( sitting)? at|give me the numbers)\b"): return 'score'
    if has(r"\b(don'?t|do not|please don'?t|no) (want to know |need |spoil |ruin |tell me |say |give me )*(it|the score|who|anything|spoilers)\b"): return 'ok'
    if has(r"\b(score|winning|won|ahead|leading|losing|up by|down by|who'?s up|the lead|by how many|by how much|is it (close|tied|a tie)|how close|tied|tie game|possession game|what'?s the (margin|difference)|points?|beating|trailing|blowout)\b"): return 'score'
    if has(r"\b(repeat|(say|tell me|go over) (that|it|this)( all)?( one)?( more)?( time| again)?|one more time|come again|what (game|teams?)|which (game|teams?|one)|who'?s playing|who is playing|what was that|say what|pardon|sorry what|didn'?t (catch|hear|get)|couldn'?t (hear|catch)|missed (that|it)|cut out|breaking up|how (much|long|many)|what (quarter|period|time)|or a different (one|game)|did you say|who'?s (calling|this|it)|who is (calling|this|it)|who are you|and who|versus who|against who|time (is )?left)\b|\bagain$|^(huh|what|sorry|excuse me|who|which|what now|wait what)$"): return 'again'
    if has(r'\b(busy|bad time|in a meeting|not now|not right now|not yet)\b') and (minutes(t) or has(r'\b(later|in a (little )?(while|bit)|maybe (in|at|after))\b')) and not tell: return 'later'
    if has(r"\b(busy|bad time|in a meeting|not now|not right now|driving|can'?t (talk|take|do this)|not available|on another call)\b") and len(t.split())<=12: return 'busy'
    if has(r"\b(what|which|who|where|how|are you|is that|do you|don'?t we|did you|you okay)\b"): return None
    if has(r"^((oh|well|all|yeah|yes|ah|and|so|um|hey|wow) )*(ok|okay|got it|gotcha|thanks|thank you|thx|cool|great|perfect|sure|yes|yeah|yep|yup|alright|right|nice|bye|goodbye|awesome|good|sweet|excellent|will do|copy|nope?|fine|understood|love it|appreciate|sounds|on it|roger|noted|wonderful|beautiful|amazing|lovely|word|fantastic)\b") and(len(t.split())<=5 or has(r"\b(thanks|thank|got it|watch\w*|turn\w*|tun\w*|put\w*|tv|game|appreciate|heads up|skip\w*|pass|miss\w*|talk to you|bed|good night|work|switch\w*|on it|love|call\w*|fourth|quarter|finish|catch)\b")): return 'ok'
    if has(r"\b(thanks|thank you|appreciate (it|you|that|the)|got it|turning it on|(i'?ll|i'?m|let me|gonna|going to) (\w+ )?(watch|turn|tune|put|skip|pass|switch|check|catch|flip)\w*|good to know|good call|good looking out|love these|heads up|skip(ping)? (this|it|that)|no worries|on it|thanks anyway)\b"): return 'ok'
    return None
KEYS={'9':'stop calling','5':'call me in five minutes','0':'say that again'}
class Talk:
    """The whole conversation. hear() and quiet() return (what to say or None, what to do or None). do: end, redial, later, mute."""
    HELP="Say got it, or call me in five. Press nine to stop calls tonight."
    def __init__(self,text,attempt=1,age=lambda:0.,callback=False,can_later=True):
        self.text,self.attempt,self.age,self.callback,self.can_later=text,attempt,age,callback,can_later
        self.opened=self.person=self.replied=False;self.odd=self.quiets=self.screens=self.heard=0;self.wait=None      # person: someone, not a machine, has spoken. replied: and it was an answer to the alert
    def line(self): return spoken(self.text,self.age()<FRESH and not self.callback)
    def open(self): self.opened=True;return ("Drop In again. " if self.callback else "Hi, it's Drop In. ")+self.line(),None
    def hear(self,t):
        n=norm(t)
        if not n: return None,None
        self.heard+=1;i=intent(n);clear=i in('stop','later')
        if SCREEN.search(n) and len(n.split())>=5 and self.screens<3 and not(MACHINE.search(n) and not re.search(r'your name|screen',n)) and i!='stop': self.screens+=1;return "It's Drop In, with the basketball alert you asked for.",None
        if not clear and not GREET.match(n) and is_machine(n,not self.person) or MACHINE.search(n) and len(n.split())>=8:
            if self.attempt==1: return None,'redial'
            if self.opened: return None,'end'
            self.opened=True;return self.line(),'end'                      # second try: say it anyway, so a person taken for a machine still hears it
        new=not self.person;self.person=True;self.quiets=0
        if not clear and i!='busy' and not self.opened: return self.open()
        if new and self.opened and GREET.match(n): return self.line(),None      # a slow hello landed on top of our first sentence
        self.opened=True;self.replied=self.replied or i not in(None,'again','busy')
        if i=='stop': return "Okay. No more calls tonight.",'mute'
        if i=='later':
            if not self.can_later: return "I can't call again for this one. It's worth a look soon. Bye.",'end'
            m=minutes(n) or 3;self.wait=min(30,m);said=f"{ONES[self.wait] if self.wait<=12 else self.wait} minute{'s'*(self.wait!=1)}"
            return ("Thirty minutes is the longest I can do. I'll call back then." if m>30 else f"Okay, I'll call back in {said}."),'later'
        if i=='score': return "I don't know the score, so I can't spoil it.",None
        if i=='again': return self.line(),None
        if i=='busy': return "Okay. Bye.",'end'
        if i=='ok': return 'Enjoy the game.' if 'worth turning on' in self.text else 'Okay. Bye.','end'
        self.odd+=1
        return (self.line()+' '+self.HELP,None) if self.odd==1 else (None,None) if self.odd==2 else ("I'll leave you to it. Bye.",'end')
    def key(self,k): return self.hear(KEYS[k]) if k in KEYS else (None,None)
    def quiet(self):
        """Nobody has said anything for a while."""
        if not self.opened: return self.open()
        self.quiets+=1
        return (self.line(),None) if self.quiets==1 and not self.replied and not self.odd else ("Bye.",'end')

# ---------- small shared files: muted until, one call at a time ----------
def muted(now=None):
    try: return float((STATE/'muted').read_text())>(now or time.time())
    except (OSError,ValueError): return False
def mute(now=None):
    d=datetime.fromtimestamp(now or time.time());e=d.replace(hour=6,minute=0,second=0,microsecond=0);e+=timedelta(days=e<=d)
    STATE.mkdir(parents=True,exist_ok=True);(STATE/'muted').write_text(str(e.timestamp()))
class Line:
    """One call at a time, across the agent's processes. The system frees the lock if a process dies."""
    def __init__(self,wait=200): self.wait=wait
    async def __aenter__(self):
        import fcntl
        STATE.mkdir(parents=True,exist_ok=True);end=time.time()+self.wait;self.f=open(STATE/'line','w')
        while True:
            try: fcntl.flock(self.f,fcntl.LOCK_EX|fcntl.LOCK_NB);return self
            except OSError:
                if time.time()>end: self.f.close();raise Busy('another call never ended') from None
                await asyncio.sleep(.3)
    async def __aexit__(self,*a): self.f.close()
class Busy(Exception): pass
def popup(text):
    """The computer's own alert. True if one was shown."""
    return bool(ring.alert(text))

# ---------- the agent ----------
def models():
    """Speech in and out, through LiveKit Inference. Swap for any plugin."""
    return dict(stt=os.environ.get('DROPIN_STT','deepgram/nova-3'),tts=os.environ.get('DROPIN_TTS','cartesia/sonic-3'))
async def dial(ctx,who):
    """Rings the phone and returns 'answered', 'no answer', 'declined' or 'failed'."""
    import aiohttp
    from google.protobuf.duration_pb2 import Duration
    from livekit import api
    q=api.CreateSIPParticipantRequest(room_name=ctx.room.name,sip_trunk_id=os.environ['DROPIN_TRUNK'],sip_call_to=os.environ['DROPIN_PHONE'],participant_identity=who,participant_name='You',wait_until_answered=True,
        ringing_timeout=Duration(seconds=RINGING),max_call_duration=Duration(seconds=MAX_CALL+30))
    try:
        async with api.LiveKitAPI(failover=False) as lk: await lk.sip.create_sip_participant(q,timeout=RINGING+20)      # failover off: on LiveKit Cloud a request that times out is sent again, which would ring the phone again
    except api.SipCallError as e:
        print(f'  the carrier said {e.sip_status_code} {e.sip_status}',file=sys.stderr);return {408:'no answer',480:'no answer',487:'no answer',486:'declined',600:'declined',603:'declined'}.get(e.sip_status_code,'failed')
    except (api.TwirpError,aiohttp.ClientError,asyncio.TimeoutError,OSError) as e: print(f'  the call could not be placed: {e!r}',file=sys.stderr);return 'failed'
    return 'answered'
async def hang_up(ctx,who):
    import aiohttp
    from livekit import api
    try: await ctx.api.room.remove_participant(api.RoomParticipantIdentity(room=ctx.room.name,identity=who))
    except (api.TwirpError,aiohttp.ClientError,asyncio.TimeoutError,OSError): pass      # already gone, or the 90-second limit ends it
async def one_call(ctx,who,talk,log):
    """Dial, talk, hang up. Returns (what to do next, whether a person heard the alert). Next: end, redial, later or mute."""
    from livekit.agents import Agent,AgentSession,CloseReason,StopResponse
    from livekit.agents.voice.room_io import RoomOptions
    q=asyncio.Queue()
    class Ears(Agent):
        async def on_user_turn_completed(self,turn_ctx,new_message): q.put_nowait(('heard',new_message.text_content or ''));raise StopResponse()
    session=AgentSession(**models(),turn_handling=dict(turn_detection='vad',endpointing=dict(min_delay=.3,max_delay=1.5)),user_away_timeout=None,aec_warmup_duration=None)      # by default nobody can interrupt the first 3 seconds: that's for speakerphones, and here it lost "okay, got it"
    said=[];last=[]                                                        # last words before hanging up skip the turn hook and only show up here
    session.on('conversation_item_added',lambda e:last.append(e.item.text_content or '') if getattr(e.item,'role','')=='user' else None)
    session.on('agent_state_changed',lambda e:said.append(time.monotonic()) if e.new_state=='speaking' else None)
    session.on('user_state_changed',lambda e:q.put_nowait(('state',e.new_state)))
    session.on('close',lambda e:q.put_nowait(('closed','the speech service failed' if e.reason==CloseReason.ERROR else 'they hung up')))
    keys=lambda e:q.put_nowait(('key',e.digit)) if e.participant and e.participant.identity==who else None;ctx.room.on('sip_dtmf_received',keys)
    await session.start(Ears(instructions=''),room=ctx.room,room_options=RoomOptions(participant_identity=who))      # ready before the phone rings, so the first word isn't lost
    alert=None                                                             # the last time the alert itself was spoken
    heard=lambda:talk.person and bool(said) and(talk.replied or(alert is not None and alert.done() and not alert.interrupted))      # said: sound really came out
    try:
        got=await dial(ctx,who);log(got,'')
        if got!='answered': return ('redial' if got=='no answer' else 'end'),False
        t0=time.monotonic();await asyncio.wait_for(ctx.wait_for_participant(identity=who),15);speaking=False;due=time.monotonic()+HELLO;handle=None
        async def act(say,do):
            nonlocal handle,alert
            if say:
                log('agent',say)
                try: handle=session.say(say,allow_interruptions=do is None)
                except RuntimeError: return do or 'end'                    # they've just hung up
                if talk.line() in say: alert=handle
            if do and say: await handle.wait_for_playout()
            return do
        while True:
            now=time.monotonic()
            if now-t0>MAX_CALL: log('hung up','60 seconds');return 'end',heard()
            if handle and not handle.done(): due=now+QUIET
            try: what,val=await asyncio.wait_for(q.get(),min(.25,max(.01,due-now)))
            except asyncio.TimeoutError:
                if not speaking and time.monotonic()>=due and(handle is None or handle.done()):
                    r=await act(*talk.quiet());due=time.monotonic()+QUIET
                    if r: return r,heard()
                continue
            if what=='closed':
                log(val,'');do=None
                for t in last:
                    if intent(t) in('stop','later'): log('you, hanging up',t);do=talk.hear(t)[1]
                    elif intent(t)=='ok' and alert: talk.person=talk.replied=True
                return do if do in('mute','later') else 'end',val=='they hung up' and heard()
            if what=='state': speaking=val=='speaking';due=time.monotonic()+(QUIET if talk.opened else HELLO+1.5);continue
            if what=='key' and handle and not handle.done(): handle.interrupt()
            log('you' if what=='heard' else 'key',val);r=await act(*(talk.hear(val) if what=='heard' else talk.key(val)));due=time.monotonic()+QUIET
            if r: return r,heard()
    finally:
        ctx.room.off('sip_dtmf_received',keys)
        try: await hang_up(ctx,who)
        finally: await session.aclose()
async def ring_phone(ctx,text,sent,log=None):
    """Everything one ring leads to: at most one redial and two call-backs, and a pop-up if nobody heard it."""
    log=log or(lambda who,what:print(f'  {who}: {what}' if what else f'  {who}',flush=True));redialled=False;backs=n=0;told=False
    try:
        while True:
            n+=1;talk=Talk(text,1+redialled,lambda:time.time()-sent,backs>0,backs<2)
            async with Line():
                if muted(): log('muted','no call');return 'muted'          # checked with the line in hand: the call before this one may have muted the night
                r,ok=await one_call(ctx,f'phone-{n}',talk,log);told=told or ok
                if r=='mute': mute()
            if r=='redial':
                if redialled: return 'end'
                redialled=True;log('trying once more','');continue
            if r!='later': return r
            backs+=1;told=False
            await asyncio.sleep(talk.wait*60*float(os.environ.get('DROPIN_MINUTE','1')))
    except Exception as e: log('failed',repr(e));told=False;return 'failed'
    finally:
        if not told: log('pop-up','');await asyncio.to_thread(popup,text)
async def entrypoint(ctx):
    d=json.loads(ctx.job.metadata);await ctx.connect()
    t=time.monotonic()
    try: await ring_phone(ctx,d['text'],d['sent'])
    finally:
        await asyncio.sleep(max(0,2-(time.monotonic()-t)))                 # send() is still looking for this room when a call ends at once
        await ctx.delete_room();ctx.shutdown()
async def send(text,within=10):
    """Hands one ring to the agent. True once an agent has taken it."""
    from livekit import api
    async with api.LiveKitAPI(failover=False) as lk:
        room=f'dropin-{uuid.uuid4().hex[:8]}';taken=False;end=time.monotonic()+within
        await lk.room.create_room(api.CreateRoomRequest(name=room,empty_timeout=600,departure_timeout=2400))      # by default a room closes 20 seconds after the phone leaves, which would kill every "call me in five"
        try:
            d=await lk.agent_dispatch.create_dispatch(api.CreateAgentDispatchRequest(agent_name=AGENT,room=room,metadata=json.dumps(dict(text=text,sent=time.time()))))
            while not taken and time.monotonic()<end:
                try: got=await lk.agent_dispatch.list_dispatch(room)
                except api.TwirpError:
                    rooms=(await lk.room.list_rooms(api.ListRoomsRequest(names=[room]))).rooms
                    if rooms: await asyncio.sleep(.25);continue
                    taken=True;break                                       # only the agent closes this room, so it took the ring and has already finished
                taken=any(x.id==d.id and any(j.state.status in(1,2) for j in x.state.jobs) for x in got)
                if not taken: await asyncio.sleep(.25)
        finally:
            if not taken:                                                  # nobody took it: don't let it ring much later
                try: await asyncio.wait_for(lk.room.delete_room(api.DeleteRoomRequest(room=room)),4)
                except Exception: pass
        return taken
def server():
    from livekit.agents import AgentServer
    s=AgentServer(load_threshold=float('inf'),load_fnc=lambda *_:0.,num_idle_processes=1,host='127.0.0.1',port=0,drain_timeout=90);s.rtc_session(entrypoint,agent_name=AGENT);return s      # the defaults suit a fleet: on a busy laptop the server would skip this agent, and it asks only once
def main():
    a=sys.argv[1:]
    if not a or a[0] in('-h','--help'): print(__doc__);return 0
    if a[0]=='unmute': (STATE/'muted').unlink(missing_ok=True);print('Calls are on again.');return 0
    if a[0] in('start','dev'):
        miss=[k for k in('LIVEKIT_URL','LIVEKIT_API_KEY','LIVEKIT_API_SECRET','DROPIN_TRUNK','DROPIN_PHONE') if not os.environ.get(k)]
        if miss: sys.exit('Set these first: '+', '.join(miss))
        from livekit.agents import cli
        cli.run_app(server());return 0
    text=' '.join(a)
    if kind(text)=='quiet' or muted(): return 0 if popup(text) else 1
    try: ok=asyncio.run(asyncio.wait_for(send(text),18))
    except Exception as e: print(f'The call was not placed: {e!r}',file=sys.stderr);ok=False
    return 0 if ok or popup(text+' (The phone call failed: is call.py start running?)') else 1
if __name__=='__main__': sys.exit(main())

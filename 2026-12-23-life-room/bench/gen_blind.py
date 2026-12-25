import json, math, os
import numpy as np
D=os.path.dirname(os.path.abspath(__file__))
rng=np.random.default_rng(20261224)
V=json.load(open(D+'/views.json')); VI={v['id']:v for v in V}
U=lambda a,b:float(rng.uniform(a,b))
def ch(a,p=None): return a[int(rng.choice(len(a),p=p))]
SD='LR'
BONES=['pelvis','torso','girdle','head']+[b+s for s in SD for b in('upperarm','forearm','thigh','shin')]
OWN=dict(hipL='pelvis',hipR='pelvis',pit='torso',shL='girdle',shR='girdle',top='head',chin='head')
KID={'torso':['torso','girdle','head'],'pelvis':['pelvis'],'girdle':['girdle'],'head':['head']}
for s in SD:
    OWN.update({'elbow'+s:'upperarm'+s,'hand'+s:'forearm'+s,'knee'+s:'thigh'+s,'foot'+s:'shin'+s})
    KID['torso']+=['upperarm'+s,'forearm'+s]
    KID['upperarm'+s]=['upperarm'+s,'forearm'+s]; KID['forearm'+s]=['forearm'+s]
    KID['thigh'+s]=['thigh'+s,'shin'+s]; KID['shin'+s]=['shin'+s]
RAD=dict(pelvis=.13,torso=.16,girdle=.08,head=.1,upperarm=.055,forearm=.045,thigh=.085,shin=.055)
rad=lambda b:RAD[b.rstrip('LR')]
def segd(p,a,b):
    d=b-a; L=d@d
    t=np.clip(((p-a)@d)/(L+1e-9),0,1); return np.linalg.norm(p-(a+t[:,None]*d),axis=1)
def wrap(a): return (a+180)%360-180
def vang(a,b):  # angle of a->b from vertical-up, + = to the right
    d=b-a; return math.degrees(math.atan2(d[0],-d[1]))
def tilt(a,b):
    d=b-a
    if d[0]<0:d=-d
    return math.degrees(math.atan2(d[1],d[0]))
def ends(P,b):
    s=b[-1]
    if b=='pelvis':return P['hipL'],P['hipR']
    if b=='torso':return (P['hipL']+P['hipR'])/2,P['pit']
    if b=='girdle':return P['shL'],P['shR']
    if b=='head':return P['chin'],P['top']
    a,c={'upperarm':('sh','elbow'),'forearm':('elbow','hand'),'thigh':('hip','knee'),'shin':('knee','foot')}[b[:-1]]
    return P[a+s],P[c+s]
class Fig:
    def __init__(f,v):
        f.v=v; f.sup=v['support']; f.P0={k:np.array(p,float) for k,p in v['points'].items()}
        f.M={b:np.eye(3) for b in BONES}
        f.O=[np.array(o,float) for o in v['outline'] if len(o)>5]
        f.W=[]; tips={}
        for o in f.O:
            w=np.stack([segd(o,*ends(f.P0,b))/rad(b) for b in BONES],1); near=w.argmin(1)
            for i,b in enumerate(BONES):
                if b[:-1] in('shin','forearm'):
                    a,c=ends(f.P0,b); d=np.linalg.norm(o-c,axis=1)
                    m=(near==i)&(d>.03)&(d<.24)&(((o-c)@(c-a)>0)|((b[:-1]=='shin')&(segd(o,a,c)>.075)))
                    if m.any():
                        j=np.where(m)[0][d[m].argmax()]
                        if d[j]>tips.get(b,(0,))[0]: tips[b]=(d[j],o[j])
            w=1/(w+.12)**5; w/=w.sum(1,keepdims=True)
            k=min(4,len(o)//4)
            w=sum(np.roll(w,j,0) for j in range(-k,k+1)); f.W.append(w/w.sum(1,keepdims=True))
        f.tips={b:t[1] for b,t in tips.items()}
    def ap(f,b,p): return (f.M[b]@np.array([p[0],p[1],1.]))[:2]
    def P(f): return {k:f.ap(OWN[k],p) for k,p in f.P0.items()}
    def lin(f,A,c,bones):
        T=np.eye(3);T[:2,:2]=A;T[:2,2]=c-A@c
        for b in bones:f.M[b]=T@f.M[b]
    def rot(f,a,c,bones):   # + = clockwise on the page, i.e. top goes to the right
        a=math.radians(a);f.lin(np.array([[math.cos(a),-math.sin(a)],[math.sin(a),math.cos(a)]]),c,bones)
    def shift(f,d,bones):
        T=np.eye(3);T[:2,2]=d
        for b in bones:f.M[b]=T@f.M[b]
    def stretch(f,b,k):
        P=f.P();a,c=ends(P,b);u=(c-a)/(np.linalg.norm(c-a)+1e-9)
        f.lin(np.eye(2)+(k-1)*np.outer(u,u),a,[b])
        f.shift(ends(f.P(),b)[1]-c,[x for x in KID[b] if x!=b])
    def turnline(f,which,a):  # shoulder/hip line; limbs keep direction, move with the joint
        j,l=('sh',('upperarm','forearm')) if which=='girdle' else ('hip',('thigh','shin'))
        P=f.P(); f.rot(a,(P[j+'L']+P[j+'R'])/2,[which]); Q=f.P()
        for s in SD:f.shift(Q[j+s]-P[j+s],[x+s for x in l])
    def base(f,P=None):
        P=P or f.P()
        return P['foot'+f.sup] if f.sup in('L','R') else (P['footL']+P['footR'])/2
    def feat(f):
        P=f.P();b=f.base(P);h=(P['hipL']+P['hipR'])/2
        return dict(lean=vang(b,P['pit']),leanh=vang(b,P['top']),bend=wrap(vang(h,P['top'])-vang(b,h)),
          torso=vang(h,P['pit']),shoulders=tilt(P['shL'],P['shR']),hips=tilt(P['hipL'],P['hipR']))
    def leanby(f,a):
        b=f.base()
        if f.sup=='both':
            l=f.feat()['lean']; k=math.tan(math.radians(l+a))-math.tan(math.radians(l))
            f.lin(np.array([[1,-k],[0,1.]]),b,BONES)
        else: f.rot(a,b,BONES)
    def bendby(f,a):
        P=f.P();b=f.base(P);h=(P['hipL']+P['hipR'])/2;l=vang(b,P['top'])
        f.rot(a,h,KID['torso']); f.rot(l-vang(b,f.P()['top']),b,BONES)
    def wobble(f):
        w={b:U(-2.5,2.5) for b in BONES}; r=U(-1.3,1.3)
        P=f.P();c=f.base(P) if f.sup in('L','R','both') else (P['hipL']+P['hipR'])/2
        f.rot(r,c,BONES)
        w['torso']*=.7
        f.rot(w['torso'],ends(f.P(),'torso')[0],KID['torso']); f.stretch('torso',U(.965,1.035))
        f.turnline('pelvis',w['pelvis']); f.turnline('girdle',w['girdle']-w['torso'])
        P=f.P();f.rot(w['head']-w['torso'],P['pit'],['head']); s=U(.95,1.05);f.lin(np.eye(2)*s,f.P()['chin'],['head'])
        for s in SD:
            for u,l,p in(('upperarm','forearm',w['torso']),('thigh','shin',0)):
                f.rot(w[u+s]-p,ends(f.P(),u+s)[0],KID[u+s]);f.stretch(u+s,U(.96,1.04))
                f.rot(w[l+s]-w[u+s],ends(f.P(),l+s)[0],KID[l+s]);f.stretch(l+s,U(.96,1.04))
    def outline(f):
        out=[]
        for o,w in zip(f.O,f.W):
            h=np.c_[o,np.ones(len(o))]; out.append(sum(w[:,i:i+1]*(h@f.M[b].T)[:,:2] for i,b in enumerate(BONES)))
        return out
sgn=lambda x:1 if x>=0 else -1
def seglen(v,b):
    P={k:np.array(p) for k,p in v['points'].items()};a,c=ends(P,b);return float(np.linalg.norm(c-a))
FE={v['id']:Fig(v).feat() for v in V}
FEET=('L','R','both')
def limbs(v):
    r=[b+s for b in('upperarm','forearm','thigh','shin') for s in SD if seglen(v,b+s)>(.24 if b in('thigh','shin') else .2)]
    if v['support'] in SD:r=[b for b in r if b not in('thigh'+v['support'],'shin'+v['support'])]
    if v['support']=='both':r=[b for b in r if b[:-1] in('upperarm','forearm')]
    if v['support']=='hands':r=[b for b in r if b[:-1] in('thigh','shin')]
    P={k:np.array(p) for k,p in v['points'].items()};h,t=ends(P,'torso')
    def clear(b):
        a,c=ends(P,b)
        return segd(np.array([c]),h,t)[0]>.24 and segd(np.array([(a+c)/2]),h,t)[0]>.1
    return [b for b in r if clear(b)]
def ok(v,k):
    e=FE[v['id']];s=v['support'];ft=s in FEET
    if k in('upright','lean_wrong','lean'):
        return ft and abs(e['torso'])<80 and (12 if k!='lean' else 9)<=abs(e['lean'])<=40 and e['lean']*e['leanh']>0 and abs(e['leanh'])>8
    if k in('stiff','bend'):
        spread=abs(v['points']['footL'][0]-v['points']['footR'][0])
        return (s in SD or (s=='both' and spread<.45)) and abs(e['torso'])<65 and (24 if k=='stiff' else 18)<=abs(e['bend'])<=75
    if k=='torso': return s in FEET+('seat',) and 20<=abs(e['torso'])<=95
    if k in('shoulders','hips'):
        return 14<=abs(e[k])<=50 and seglen(v,'girdle' if k=='shoulders' else 'pelvis')>(.22 if k=='shoulders' else .17)
    if k.startswith('legs'): return all(seglen(v,'thigh'+x)+seglen(v,'shin'+x)>.55 for x in SD)
    if k.startswith('head'): return seglen(v,'head')>.17
    if k=='limb': return bool(limbs(v))
    return True
def plant(f,k):
    e=f.feat();v=f.v
    if k in('upright','lean_wrong'):
        l=e['lean']
        if k=='upright':
            r=U(0,.35); r=min(r,max(0,1-10/abs(l))); t=l*r; note='gone' if r<.12 else 'part left'
        else: t=-sgn(l)*max(U(6,9),abs(l)*U(.4,.8)); note=''
        f.leanby(t-l); return t-l,note
    if k=='stiff':
        r=U(0,.35);a=-e['bend']*(1-r);a=sgn(a)*min(max(abs(a),18),42);f.bendby(a);return a,''
    if k=='torso':
        a=-e['torso']*U(.5,.85);a=sgn(a)*max(abs(a),13);f.rot(a,ends(f.P(),'torso')[0],KID['torso']);return a,''
    if k in('shoulders','hips'):
        rev=rng.random()<.5;t=e[k]*(-U(.4,1) if rev else U(-.1,.08))
        f.turnline('girdle' if k=='shoulders' else 'pelvis',t-e[k]);return t-e[k],'reversed' if rev else 'flat'
    if k.startswith('head'):
        s=U(1.32,1.65) if k=='head_big' else U(.52,.73);P=f.P()
        f.lin(np.eye(2)*s,P['chin']*.7+P['pit']*.3,['head']);return s,''
    if k.startswith('legs'):
        s=U(.66,.8) if k=='legs_short' else U(1.22,1.38)
        for x in SD:
            f.stretch('thigh'+x,s);f.stretch('shin'+x,s)
        return s,''
    if k=='limb':
        b=ch(limbs(v));a=U(20,45)*ch([-1,1]);f.rot(a,ends(f.P(),b)[0],KID[b]);return a,b
def push(f,k):
    e=f.feat()
    if k=='lean':
        a=sgn(e['lean'])*min(max(abs(e['lean'])*U(.25,.5),4.5),11);f.leanby(a)
    elif k=='bend':
        a=sgn(e['bend'])*min(max(abs(e['bend'])*U(.2,.4),6),16);f.bendby(a)
    elif k=='torso':
        a=sgn(e['torso'])*min(max(abs(e['torso'])*U(.2,.35),6),14);f.rot(a,ends(f.P(),'torso')[0],KID['torso'])
    else:
        a=sgn(e[k])*min(max(abs(e[k])*U(.3,.6),6),14);f.turnline('girdle' if k=='shoulders' else 'pelvis',a)
    return a

# ---------------- pencil ----------------
def resample(p,step):
    p=np.asarray(p,float);d=np.r_[0,np.cumsum(np.linalg.norm(np.diff(p,axis=0),axis=1))]
    if d[-1]<1e-6:return p[:1]
    n=max(3,int(d[-1]/step)+1);t=np.linspace(0,d[-1],n)
    return np.c_[np.interp(t,d,p[:,0]),np.interp(t,d,p[:,1])]
def spline(pts,n=14):
    p=np.array(pts,float);p=np.vstack([2*p[0]-p[1],p,2*p[-1]-p[-2]]);o=[]
    for i in range(1,len(p)-2):
        t=np.linspace(0,1,n,endpoint=False)[:,None];a,b,c,d=p[i-1:i+3]
        o.append(.5*(2*b+(c-a)*t+(2*a-5*b+4*c-d)*t**2+(3*b-a-3*c+d)*t**3))
    return np.vstack(o+[p[-2:-1]])
def smooth(p,k):
    if len(p)<2*k+3 or k<1:return p
    q=np.vstack([np.repeat(p[:1],k,0),p,np.repeat(p[-1:],k,0)]);c=np.ones(2*k+1)/(2*k+1)
    r=np.c_[np.convolve(q[:,0],c,'valid'),np.convolve(q[:,1],c,'valid')];r[0]=p[0];r[-1]=p[-1];return r
class Pen:
    def __init__(s,secs):
        s.S=[];s.hand=U(.6,1.35)*{30:1.3,60:1.15,120:1,300:.85}[secs];s.secs=secs
        s.flat=rng.random()<.12;s.base=U(.35,.65)
    def drift(s,p,amp):
        L=np.r_[0,np.cumsum(np.linalg.norm(np.diff(p,axis=0),axis=1))];o=np.zeros_like(p)
        for a,l in((1,.7),(.55,.28),(.22,.1)):
            for i in(0,1):o[:,i]+=amp*a*np.sin(2*math.pi*L/(l*U(.75,1.3))+U(0,6.28))*U(.4,1)
        return p+o
    def draw(s,p,w=1.,over=0.,amp=.0075,sm=0,off=.006):
        p=resample(p,U(.018,.03))
        if len(p)<3:return
        p=smooth(p,sm)
        def ext(q,e):
            k=min(3,len(q)-1);d=q[0]-q[k];n=np.linalg.norm(d);return q if n<1e-6 else np.vstack([q[0]+d/n*e,q])
        if over>0:
            if rng.random()<.7:p=ext(p,U(.2,1)*over)
            if rng.random()<.7:p=ext(p[::-1],U(.2,1)*over)[::-1]
        p=s.drift(p,amp*s.hand)+rng.normal(0,off*s.hand,2)+rng.normal(0,.0012,p.shape)
        n=len(p);t=np.linspace(0,1,n)
        pr=s.base*w*(1+.25*np.sin(t*U(2,7)+U(0,6)))*np.clip(np.minimum((t+.05)/U(.06,.18),(1.05-t)/U(.1,.35)),.25,1)+rng.normal(0,.02,n)
        s.S.append(np.c_[p,np.full(n,.5) if s.flat else np.clip(pr,.05,1)])
def oval(c,ax,ra,rb,turns=1.15,start=None):
    n=int(26*turns);t=np.linspace(0,2*math.pi*turns,n)*ch([-1,1])+(U(0,6.28) if start is None else start)
    px=np.array([-ax[1],ax[0]]);g=np.linspace(U(.93,1.0),U(1,1.07),n)
    return c+np.outer(np.cos(t)*ra*g,ax)+np.outer(np.sin(t)*rb*g,px)
def unit(d):return d/(np.linalg.norm(d)+1e-9)
def bow(a,b,k=None):
    d=b-a;k=U(-.05,.05) if k is None else k
    t=np.linspace(0,1,10)[:,None];return a+d*t+4*t*(1-t)*k*np.array([-d[1],d[0]])
def headgeom(f,P):
    # head oval from the outline points that belong to the head
    q=[o[w[:,3]>.75] for o,w in zip(f.outline(),f.W)];q=np.vstack(q) if q else np.zeros((0,2))
    ax=unit(P['top']-P['chin']);L=np.linalg.norm(P['top']-P['chin'])
    c=(P['top']+P['chin'])/2;k=np.linalg.norm(f.M['head'][:2,0])
    if len(q)>12:
        c2=(q.max(0)+q.min(0))/2
        px=np.array([-ax[1],ax[0]]);c=c+px*np.clip((c2-c)@px*.7,-.06*k,.06*k)
    return c,ax,max(L*.52,.1*k),max(L*.38,.083*k)
def inside(p,polys):
    r=np.zeros(len(p),bool)
    for o in polys:
        a=o;b=np.roll(o,-1,0)
        for i,(x,y) in enumerate(p):
            m=(a[:,1]>y)!=(b[:,1]>y);xx=a[m,0]+(y-a[m,1])*(b[m,0]-a[m,0])/(b[m,1]-a[m,1]);r[i]^=bool((xx>x).sum()%2)
    return r
def runs(m,mn=3):
    o=[];i=0
    while i<len(m):
        if m[i]:
            j=i
            while j<len(m) and m[j]:j+=1
            if j-i>=mn:o.append((i,j))
            i=j
        else:i+=1
    return o
def render(f,style,secs,cut):
    """cut: None, 'feet' (lower shins+feet missing) or 'legs'."""
    s=Pen(secs);P=f.P();H=(P['hipL']+P['hipR'])/2;Ssh=(P['shL']+P['shR'])/2
    sup=f.sup if f.sup in SD else ch(SD);oth='R' if sup=='L' else 'L'
    fast=secs<=60;R=lambda a,b:int(rng.integers(a,b+1));got={'top','chin'}
    kshin=U(.25,.6) if cut=='feet' else 1.
    if cut=='legs' and rng.random()<.4: kth=U(.3,.6)
    else: kth=0. if cut=='legs' else 1.
    tip={b:f.ap(b,t) for b,t in f.tips.items()}
    def tube(b):
        a,c=ends(P,b);return a,c,rad(b)
    def legpath(x):
        h,k,t=P['hip'+x],P['knee'+x],P['foot'+x]
        if cut=='legs':return [h,h+(k-h)*kth] if kth else None
        if cut=='feet':got.update(['hip'+x,'knee'+x])
        if cut=='feet':return [h,k,k+(t-k)*kshin]
        got.update(['hip'+x,'knee'+x,'foot'+x]);r=[h,k,t]
        if 'shin'+x in tip and rng.random()<.75:r.append(tip['shin'+x])
        return r
    def head(n=1,w=1.):
        c,ax,ra,rb=headgeom(f,P)
        for _ in range(n):s.draw(oval(c+rng.normal(0,.006,2),ax,ra*U(.95,1.04),rb*U(.93,1.06),U(1.02,1.35) if n==1 else U(.6,1.5)),w,0,.005,1)
    def lines(w=.8):
        for a in('sh','hip'):
            if a=='hip' and cut=='legs' and rng.random()<.3:continue
            for _ in range(1 if fast else R(1,2)):s.draw(bow(P[a+'L'],P[a+'R'],U(-.04,.04)),w,.03,.005)
            got.update([a+'L',a+'R'])
    def arm(x,w=.9,n=1):
        r=[P['sh'+x],P['elbow'+x],P['hand'+x]]
        got.update(['sh'+x,'elbow'+x,'hand'+x])
        if 'forearm'+x in tip and rng.random()<.6:r.append(tip['forearm'+x])
        for _ in range(n):
            if rng.random()<.5:s.draw(np.vstack([bow(a,b)[:-1] for a,b in zip(r,r[1:])]+[r[-1:]]),w,.03,.007,1)
            else:
                for a,b in zip(r,r[1:]):s.draw(bow(a,b),w*U(.8,1.1),.03,.006)
    def leg(x,w=1.,n=1):
        r=legpath(x)
        if r is None:return
        for _ in range(n):
            if rng.random()<.5:s.draw(np.vstack([bow(a,b)[:-1] for a,b in zip(r,r[1:])]+[r[-1:]]),w,.03,.007,1)
            else:
                for a,b in zip(r,r[1:]):s.draw(bow(a,b),w*U(.8,1.1),.03,.006)
    def action(n=1,w=1.):
        r=legpath(sup);got.update(['pit'])
        q=[P['chin'] if rng.random()<.6 else P['top'],P['pit'],(P['pit']+H)/2,H]
        if r:q+= [r[1]*.93+H*.07]+[z for z in r[2:3]]
        for _ in range(n):s.draw(spline(q),w,.05,.009,2,.009)
    if style=='line':
        head(R(1,2));action(R(1,2) if fast else R(2,3),1.25)
        if not fast or rng.random()<.85:lines()
        leg(sup,.8) if not fast or rng.random()<.6 else None
        leg(oth,1,1 if fast else R(1,2))
        for x in SD:
            if secs>30 or rng.random()<.75:arm(x,.8,1 if fast else R(1,2))
        if not fast:
            for a,b in(('shL','hipL'),('shR','hipR')):s.draw(bow(P[a],P[b],U(-.08,.08)),.5,.02)
    elif style=='stick':
        if rng.random()<.6:action(1,.6)
        s.draw(spline([P['chin'],P['pit'],(P['pit']+H)/2+rng.normal(0,.008,2),H]),1,.02);got.add('pit')
        head(R(1,2) if fast else R(2,3));lines(.9)
        ax=unit(H-P['pit']);T=np.linalg.norm(H-P['pit']);wsh=np.linalg.norm(P['shL']-P['shR'])
        for _ in range(R(1,2)):
            s.draw(oval(P['pit']*.25+Ssh*.25+H*.5-ax*T*.16+rng.normal(0,.006,2),ax,max(T*.3,.09),max(wsh*.4,.1),U(1.02,1.4)),.8,0,.006,1)
            hx=unit(P['hipR']-P['hipL']);hw=np.linalg.norm(P['hipL']-P['hipR'])
            s.draw(oval(H-ax*.02,hx,max(hw*.75,.12),.085,U(1.02,1.4)),.8,0,.006,1)
        for x in SD:
            arm(x,.95,1 if fast else R(1,2));leg(x,1,1 if fast else R(1,2))
            if not fast:
                for j in('elbow','knee'):
                    if j=='knee' and cut=='legs':continue
                    if rng.random()<.6:s.draw(oval(P[j+x],np.array([1.,0]),.025,.022,1.2),.7,0,.002)
            if secs==300:
                for b in('upperarm','forearm','thigh','shin'):
                    a,c,r=tube(b+x);n=unit(np.array([-(c-a)[1],(c-a)[0]]))
                    if rng.random()<.7:s.draw(oval((a+c)/2,unit(c-a),np.linalg.norm(c-a)*.5,r*.85,1.1),.6,0,.005,1)
    elif style=='scribble':
        if rng.random()<.5:action(1,.7)
        c,ax,ra,rb=headgeom(f,P);n=R(2,3) if fast else R(3,5)
        s.draw(np.vstack([oval(c,ax,ra*k,rb*k,1.,0)[:-1] if 0 else c+(oval(c*0,ax,ra,rb,n,0))*np.interp(np.arange(26*n),[0,26,26*n],[1.02,1,.35])[:,None]]),.9,0,.005,0)
        def zig(a1,b1,a2,b2,w,gap):
            L=np.linalg.norm((a1+b1)/2-(a2+b2)/2);n=max(4,int(L/gap));q=[]
            for i in range(n+1):
                t=i/n;l=a1+(a2-a1)*t;r=b1+(b2-b1)*t;l,r=l+(l-r)*U(-.08,.08),r+(r-l)*U(-.08,.08)
                q+= [l,r] if i%2==0 else [r,l]
                q=q[:-1] if i%2 else q
            s.draw(spline(q,8),w,0,.004,1)
        gap=.05 if fast else .036
        def capsule(b,k0=0,k1=1.,ext=None):
            a,c,r=tube(b);c2=a+(c-a)*k1;n=unit(np.array([-(c-a)[1],(c-a)[0]]))*r*.85
            zig(a+n,a-n,c2+n*.8,c2-n*.8,U(.7,1.05),gap)
            if ext is not None:s.draw(oval((c2+ext)/2,unit(ext-c2),np.linalg.norm(ext-c2)*.55,r*.6,1.7),.8,0,.003)
        hx=unit(P['hipR']-P['hipL']);sx=unit(P['shR']-P['shL'])
        if (hx@sx)<0:hx=-hx
        sw=max(np.linalg.norm(P['shR']-P['shL'])/2,.1);hw=max(np.linalg.norm(P['hipR']-P['hipL'])*.8,.11)
        for _ in range(1 if fast else 2):zig(Ssh-sx*sw,Ssh+sx*sw,H-hx*hw,H+hx*hw,U(.75,1),gap*1.3)
        s.draw(bow(P['chin'],P['pit']),.8,.03);got.update(['pit','shL','shR','hipL','hipR'])
        for x in SD:
            capsule('upperarm'+x);capsule('forearm'+x,ext=tip.get('forearm'+x));got.update(['elbow'+x,'hand'+x])
            if cut=='legs':
                if kth:capsule('thigh'+x,k1=kth)
                continue
            capsule('thigh'+x);capsule('shin'+x,k1=kshin,ext=None if cut else tip.get('shin'+x))
            got.add('knee'+x)
            if not cut:got.add('foot'+x)
        if rng.random()<.6:lines(.8)
        if secs==300:
            for o in f.outline()[:1]:
                for _ in range(8):
                    i=R(0,len(o)-1);s.draw(np.roll(o,-i,0)[:R(30,90)],.9,.02,.006,1)
    else:
        O=f.outline();got.update(['pit','shL','shR','elbowL','elbowR','handL','handR','hipL','hipR'])
        if cut!='legs':got.update(['kneeL','kneeR'])
        if not cut:got.update(['footL','footR'])
        if style=='outline' and rng.random()<.6:action(1,.45)
        if rng.random()<(.55 if style=='outline' else .3):lines(.5)
        iS={x:BONES.index('shin'+x) for x in SD};iT={x:BONES.index('thigh'+x) for x in SD}
        for k,(o,w) in enumerate(zip(O,f.W)):
            keep=np.ones(len(o),bool)
            if cut:
                near=w.argmax(1)
                for x in SD:
                    a,c=ends(P,'shin'+x);t=((o-a)@(c-a))/((c-a)@(c-a))
                    m=near==iS[x]
                    if cut=='feet':keep&=~(m&(t>kshin))
                    else:
                        a2,c2=ends(P,'thigh'+x);t2=((o-a2)@(c2-a2))/((c2-a2)@(c2-a2));keep&=~(m|((near==iT[x])&(t2>max(kth,.12))))
            n=len(o);st=int(rng.integers(n)) if keep.all() else int(np.where(~keep)[0][0])
            o=np.roll(o,-st,0);keep=np.roll(keep,-st);o=np.vstack([o,o[:4]]) if keep.all() else o;keep=np.r_[keep,np.ones(len(o)-len(keep),bool)]
            for i,j in runs(keep,6):
                q=o[i:j]
                if cut and np.linalg.norm(np.diff(q,axis=0),axis=1).sum()<.4:continue
                if style=='contour':
                    pos=0
                    while pos<len(q)-5:
                        L=R(120,420) if n>150 else n+4;e=min(len(q),pos+L);s.draw(q[pos:e],1.05,.015,.011,2 if fast else 1,.007);pos=e-R(0,4)
                        if rng.random()<.1:pos+=R(4,12)
                else:
                    pos=0;lo,hi=(35,95) if fast else(22,75)
                    while pos<len(q)-5:
                        e=min(len(q),pos+R(lo,hi))
                        for r in range(1+(rng.random()<(.25 if fast else .5))+(secs==300 and rng.random()<.3)):
                            a=max(0,pos+R(-6,6)*(r>0));s.draw(q[a:e+(R(-4,8) if r else 0)],U(.55,1.15),.035,.008,2,.009)
                        pos=e-R(-4,14) if e<len(q) else e
        # limbs that cross in front of the body, invisible in the silhouette
        for x in SD:
            for b in('upperarm','forearm','thigh','shin'):
                if (fast and rng.random()<.5) or (cut and b in('thigh','shin')):continue
                a,c,r=tube(b+x)
                if np.linalg.norm(c-a)<.08:continue
                nn=unit(np.array([-(c-a)[1],(c-a)[0]]))*r*.8
                for g in(1,-1):
                    q=resample(bow(a+nn*g,c+nn*g*.75,.03*g),.02);allo=np.vstack(O)
                    d=np.sqrt(((q[:,None]-allo[None])**2).sum(2)).min(1)
                    for i,j in runs(inside(q,O)&(d>.035),5):s.draw(q[i:j],U(.5,.9),.02,.005)
        if secs==300 and rng.random()<.7:head(1,.35)
    pts=np.vstack([z[:,:2] for z in s.S])
    marks={}
    for k in P:
        if k in got:
            lim=.2 if k in('pit','hipL','hipR','shL','shR') else .13
            if np.linalg.norm(pts-P[k],axis=1).min()<lim*(1.4 if k in('top','chin') else 1):marks[k]=P[k]
    return s.S,marks
def styles(secs):
    return {30:(['line','stick','outline','scribble','contour'],[.4,.25,.12,.18,.05]),60:(['line','stick','outline','scribble','contour'],[.25,.25,.2,.2,.1]),
     120:(['line','stick','outline','scribble','contour'],[.12,.24,.27,.17,.2]),300:(['line','stick','outline','scribble','contour'],[.05,.23,.33,.16,.23])}[secs]
Q=dict(hips=26,shoulders=26,stiff=28,lean_wrong=26,upright=30,torso=28,legs_short=14,legs_long=14,head_big=16,head_small=16,limb=28,unfinished=26,push=50,none=92)
SECS=dict(shoulders=[120,300],hips=[120,300],legs_short=[300],legs_long=[300],limb=[300],unfinished=[30,60],head_big=[60,120,300],head_small=[60,120,300])
use={v['id']:0 for v in V};jobs=[]
for k,n in Q.items():
    pk=['lean','bend','torso','shoulders','hips'];mine={v['id']:0 for v in V}
    for i in range(n):
        kk=pk[i%5] if k=='push' else k;el=[v for v in V if ok(v,kk)]
        v=min(el,key=lambda v:(mine[v['id']]*(3 if k!='none' else 1)+use[v['id']],rng.random()));use[v['id']]+=1;mine[v['id']]+=1
        secs=SECS.get(k,[30,60,120,300])
        if k=='push' and kk in('shoulders','hips'):secs=[120,300]
        assert el;jobs.append((v['id'],k,kk,secs[i%len(secs)] if len(secs)>1 else secs[0]))
if __name__=='__main__':
    for k in Q:print(k,sum(ok(v,k) for v in V),end='; ')
    print()
    rng.shuffle(jobs);out=[]
    for n,(vid,k,kk,secs) in enumerate(jobs):
        secs=int(secs);v=VI[vid];ss,pp=styles(secs);style=ch(ss,pp);ref=FE[vid];cut=None
        for _ in range(60):
            f=Fig(v);amt,note,fault=0,'',k
            if k=='push':amt,note,fault=push(f,kk),'push','none'
            elif k=='unfinished':
                cut=ch(['feet','legs']);note=cut;amt=1
            elif k!='none':amt,note=plant(f,k)
            pre=f.feat();f.wobble();e=f.feat()
            # total wobble on every measured feature has to stay ordinary
            lim=dict(lean=2.8,leanh=2.8,bend=5,torso=3,shoulders=3,hips=3)
            if all(abs(wrap(e[q]-pre[q]))<=l for q,l in lim.items() if not(q in('lean','leanh','bend') and v['support'] not in FEET)):break
        else:print('wobble not settled',n,vid,k)
        S,marks=render(f,style,secs,cut)
        o=np.vstack(f.O);h=float((o.max(0)-o.min(0)).max())
        a=np.vstack([z[:,:2] for z in S]);lo,hi=a.min(0),a.max(0)
        sc=min(U(.55,1.15),1.9/(hi-lo)[1],2.3/(hi-lo)[0]);d=[]
        for i,m in((0,1.2),(1,.97)):
            x0,x1=-m-lo[i]*sc,m-hi[i]*sc;d.append(float(np.clip(rng.normal(0,.16),min(x0,x1),max(x0,x1))))
        d=np.array([round(x,4) for x in d]);sc=round(float(sc),4);mk={}
        for q,p in marks.items():
            t=U(0,6.283);r=U(.01,.02)*h*sc;p=p*sc+d+r*np.array([math.cos(t),math.sin(t)]);mk[q]=[round(float(z),4) for z in p]
        st=[]
        for z in S:
            z=z.copy();z[:,:2]=z[:,:2]*sc+d;st.append([round(float(q),3) for q in z.ravel()])
        r=dict(id=f'g{n:03d}',view=vid,secs=secs,style=style,fault=fault,amount=round(float(amt),3),note=note,strokes=st,marks=mk,moved=dict(scale=sc,dx=float(d[0]),dy=float(d[1])))
        if k=='push':r['pushed']=kk
        out.append(r)
    json.dump(out,open(D+'/drawings.json','w'),separators=(',',':'))

"""A rule short enough to remember, against Bill James's. C = 7 is the smallest whole number whose first firing was followed by a
close finish less than 1 time in 10 on 2021-22 to 2024-25 (C=5 15.1%, 6 11.4%, 7 8.2%, 8 5.5%). 2025-26 and this season were only scored.
Bill James's 'safe lead' (Slate, 2008, written for college): (lead - 3, +/- half a point for the ball) squared > seconds left.
How often does it fail in the NBA, and how much later does it switch off than 'minutes left plus C'? First time each fires, from halftime on."""
import json,sys,os;sys.path.insert(0,'/tmp/night')
import numpy as np,pandas as pd
C=int(os.environ.get('C',7))
def safe(lead,ball,seconds): return np.maximum(0,np.asarray(lead)-3+.5*np.asarray(ball))**2>np.asarray(seconds)
if __name__=='__main__':
    d=pd.read_parquet('/tmp/data/wp.parquet',columns=['game_id','season','period_number','elapsed','margin','poss','min','home_team_spread']);R={};O=[]
    for (y,g),x in d.groupby(['season','game_id'],sort=False):
        e=x.elapsed.to_numpy();m=x.margin.to_numpy();sec=2880-e;t=x['min'].to_numpy();half=(e>=1440)&(e<2880);J=int(np.searchsorted(e,2700,side='right'))-1
        o=[y,int((abs(m[J:])<=3).any())]
        sp=x.home_team_spread.iloc[0];z9=np.nonzero(half&(abs(m)>sec/60+9))[0];z7=np.nonzero(half&(abs(m)>sec/60+C))[0]
        # a team that came in 5 or more points worse and leads: close share after the plus-C and the plus-9 firing
        fire=lambda z:(np.sign(m[z[0]])*sp<=-5,int((abs(m[max(z[0],J):])<=3).any())) if len(z) else (False,0)
        (b7,c7),(b9,c9)=fire(z7),fire(z9);o+=[(int(b7),c7*b7),(int(b9),c9*b9)]
        for on in (half&safe(abs(m),np.sign(m)*x.poss.to_numpy(),sec),half&(abs(m)>sec/60+C)):
            i=np.nonzero(on)[0]
            if len(i)==0: o+=[0,0,0,0,0];continue
            i=i[0];s=np.sign(m[i]);r=m[i+1:];late=abs(m[max(i,J):]);o+=[1,int((np.sign(r)!=s).any()),int(np.sign(m[-1])==-s),t[-1]-t[i],int((late<=3).any())]
        O.append(o)
    a=pd.DataFrame(O,columns=['y','close','bigdog','nine',*[f'{r}_{k}' for r in('james','plus') for k in('on','lost','flip','saved','close')]])
    for r in('james','plus'):
        for nm,b in(('fit 2021-25',a[a.y<=2025]),('2021-26',a[a.y<=2026]),('2025-26',a[a.y==2026]),('this season',a[a.y==2027]),('unseen',a[a.y>=2026])):
            z=b[b[r+'_on']==1];R[f'{r}|{nm}']=dict(games=len(b),fires=round(len(z)/len(b),3),tied_or_passed=int(z[r+'_lost'].sum()),lost=int(z[r+'_flip'].sum()),close=int(z[r+'_close'].sum()),all_close=int(b.close.sum()),got_close=round(float(z[r+'_close'].mean()),3),ci=np.percentile(np.random.default_rng(0).binomial(len(z),z[r+'_close'].mean(),4000)/len(z),[2.5,97.5]).round(3).tolist(),n=len(z),minutes_saved=round(float(z[r+'_saved'].mean()),1));print(r,nm,R[f'{r}|{nm}'])
    b=a[a.y>=2026];R['big underdog leads|unseen']={'7':[int(b.bigdog.str[1].sum()),int(b.bigdog.str[0].sum())],'9':[int(b.nine.str[1].sum()),int(b.nine.str[0].sum())]};print(R['big underdog leads|unseen'])
    if 'C' not in os.environ: json.dump(R,open('/tmp/night/rule.json','w'),indent=1)

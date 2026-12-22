"""Our repaired game length against published regular-season, no-overtime averages (thef5.substack.com/p/games-are-too-long)."""
import pandas as pd,json
PUB={2022:133.35,2023:134.32,2024:133.6,2025:135.12}
w=pd.read_parquet('/tmp/data/wp.parquet',columns=['season','game_id','season_type','period_number','min','elapsed'])
g=w[w.season_type==2].groupby(['season','game_id']).agg(p=('period_number','max'),m=('min','last'));g=g[g.p==4]
o=g.m.groupby('season').mean();R={int(y):dict(ours=round(float(o[y]),1),published=v,gap=round(float(o[y])-v,2)) for y,v in PUB.items()}
R['last_minute_median']=round(float(w[(w.period_number==4)&(w.elapsed>=2820)].groupby('game_id')['min'].agg(lambda x:x.max()-x.min()).median()),1)
print(R);json.dump(R,open('/tmp/night/length_check.json','w'),indent=1)

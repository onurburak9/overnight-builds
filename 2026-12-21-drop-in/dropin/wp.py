"""Home win probability after each play. Two models that share no fitting method:
`fit_tree` (gradient boosted, monotone in margin and spread) and `fit_simple` (logistic on two scaled terms)."""
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
FEATURES=['margin','left','spread_left','poss','margin_scaled']
def states(d):
    """Add model inputs. A tie at the end of a period is the start of an overtime."""
    d=d.copy();p=d.period_number.to_numpy();m=(d.home_score-d.away_score).to_numpy(float)
    left=np.where(p<=4,(4-p)*720+d.clock_s,d.clock_s).astype(float)
    left=np.where((left==0)&(m==0),300.,left)
    nxt=d.groupby('game_id').offense_team_id.shift(-1)
    d['poss']=np.where(nxt.isna(),0,np.where(nxt==d.home_team_id,1,-1))
    d['margin']=m;d['left']=left;d['spread_left']=d.home_team_spread*left/2880
    d['margin_scaled']=(m+d.spread_left+.5*d.poss)/np.sqrt(left+4)
    d['home_win']=(d.groupby('game_id').margin.transform('last')>0).astype(int)
    return d
def fit_tree(d,**kw):
    k=dict(max_iter=250,learning_rate=.05,max_leaf_nodes=24,min_samples_leaf=600,l2_regularization=5.);k.update(kw)
    return HistGradientBoostingClassifier(monotonic_cst=[1,0,1,1,1],random_state=0,early_stopping=False,**k).fit(d[FEATURES].to_numpy(),d.home_win)
def simple_x(d): return np.c_[(d.margin+.5*d.poss)/np.sqrt(d.left+15),d.home_team_spread*np.sqrt(d.left/2880)]
def fit_simple(d): return make_pipeline(StandardScaler(),LogisticRegression()).fit(simple_x(d),d.home_win)
def predict(model,d,simple=False):
    q=model.predict_proba(simple_x(d) if simple else d[FEATURES].to_numpy())[:,1]
    last=~d.game_id.duplicated(keep='last').to_numpy()
    return np.where(last,d.home_win,q)

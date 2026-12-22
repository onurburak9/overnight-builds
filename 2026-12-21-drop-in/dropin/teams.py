"""Is "team X always comes back" a trait or luck? Every game counts once per team."""
import numpy as np
def team_table(resid,team,min_n=8):
    """Per team: games, mean leftover (what happened minus the odds), for teams with at least min_n games."""
    ids,c=np.unique(team,return_inverse=True);n=np.bincount(c);m=np.bincount(c,resid)/n;k=n>=min_n
    return ids[k],n[k],m[k]
def true_spread(resid,team,min_n=8):
    """Method-of-moments spread of real team differences, as a variance (can be negative: less spread than luck alone)."""
    ids,n,m=team_table(resid,team,min_n);keep=np.isin(team,ids);r=resid[keep];c=np.unique(team[keep],return_inverse=True)[1]
    within=((r-m[c])**2).sum()/(len(r)-len(ids));w=n/n.sum();mu=(w*m).sum()
    return float(((n*(m-mu)**2).sum()-(len(ids)-1)*within)/(n.sum()-(n**2).sum()/n.sum())),float(within)
def shuffle_p(resid,team,season,rng,times=2000,min_n=8):
    """Share of random re-deals of games to teams, within a season, that look at least as spread out."""
    t,w=true_spread(resid,team,min_n);groups=[np.nonzero(season==s)[0] for s in np.unique(season)];hit=0
    for _ in range(times):
        r=resid.copy()
        for g in groups: r[g]=resid[rng.permutation(g)]
        hit+=true_spread(r,team,min_n)[0]>=t
    return (hit+1)/(times+1)
def shrink(m,n,tau2,within):
    """Pull a team's average toward zero by how much of it is likely luck."""
    tau2=max(0.,tau2);return m*tau2/(tau2+within/n) if tau2 else m*0.

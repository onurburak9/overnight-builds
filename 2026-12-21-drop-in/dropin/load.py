"""Load play-by-play and keep only what the model and the page need."""
import numpy as np, pandas as pd
COLS=['game_id','season','season_type','game_date','period_number','start_game_seconds_remaining','clock_minutes','clock_seconds','home_score','away_score','wallclock','home_team_spread','game_spread_available','home_team_abbrev','away_team_abbrev','home_team_id','offense_team_id','order_index','type_text','is_garbage_time']
def elapsed(period, clock_s):
    """Game seconds played. Periods 1-4 are 720 s, overtimes 300 s."""
    p=np.asarray(period); c=np.asarray(clock_s,float)
    return np.where(p<=4,p*720-c,2880+(p-4)*300-c)
def load(path):
    d=pd.read_parquet(path,columns=COLS).sort_values(['game_id','order_index'],kind='stable')
    d['clock_s']=d.clock_minutes*60+d.clock_seconds
    d['elapsed']=elapsed(d.period_number,d.clock_s)
    d['wall']=pd.to_datetime(d.wallclock,utc=True,errors='coerce',format='ISO8601')
    return d

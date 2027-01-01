"""The skyline worked out a second way: plain numpy on the same elevation, 4 m steps, no shared code with land.js."""
import json,os,subprocess,numpy as np,pytest
from scipy.ndimage import map_coordinates
from PIL import Image
R=os.path.join(os.path.dirname(__file__),'..')
def g(id,k):
    a=np.array(Image.open(f'{R}/data/{id}-{k}.png')).astype(float); return (a[...,0]*256+a[...,1])*(.25 if k=='near' else 1)-100
def h(N,F,x,y):
    near=map_coordinates(N,[(5120-y)/10-.5,(x+5120)/10-.5],order=1,mode='nearest'); far=map_coordinates(F,[(30720-y)/60-.5,(x+30720)/60-.5],order=1,mode='nearest')
    return np.where(np.maximum(abs(x),abs(y))<5000,near,far)
@pytest.fixture(scope='module')
def places(): return json.loads(subprocess.run(['node',f'{R}/tests/parity.js'],capture_output=True,check=True).stdout)
def test_skyline(places):
    diff=[]; C={}
    d=np.concatenate([np.arange(2,6000,4.),np.arange(6000,29000,20.)])
    for p in places:
        if p['id'] not in C: C[p['id']]=(g(p['id'],'near'),g(p['id'],'far'))
        N,F=C[p['id']]; h0=h(N,F,np.array([p['x']]),np.array([p['y']]))[0]; assert abs(h0-p['h'])<.3
        for k,u in enumerate(p['up']):
            b=np.radians(k*5); z=h(N,F,p['x']+np.sin(b)*d,p['y']+np.cos(b)*d)
            drop=d*d*(1-.13)/(2*6371000)
            diff.append(np.degrees(np.arctan2(z-drop-h0-1.7,d)).max()-u)
    a=np.abs(diff); print(len(places),'places',len(a),'bearings: median %.3f  95%% %.3f  worst %.2f degrees'%(np.median(a),np.percentile(a,95),a.max()))
    assert len(places)>=60 and np.median(a)<.3 and np.percentile(a,95)<.5

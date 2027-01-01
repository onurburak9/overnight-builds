"""After build_marks: list each lake once (a lake on two map sheets came twice, and drawing it twice left it blank),
and drop ponds whose old outline lies on sloping ground, since they would hang on the hillside in the view. Other lakes are made level at their middle height (a change of 1.5 m at most).
Usage: tidy_water.py [id ...]"""
import json,glob,os,math,sys,numpy as np
from PIL import Image
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from areas import SEA
from scipy import ndimage as nd
from shapely.geometry import Polygon,Point
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','data'))
for f in sorted(glob.glob('*.json')):
    id=f[:-5]
    if sys.argv[1:] and id not in sys.argv[1:]: continue
    J=json.load(open(f)); im=np.array(Image.open(id+'-near.png')); a=im.astype(int); h=(a[...,0]*256+a[...,1])*.25-100
    seen=set(); L=[]
    for l in J['lakes']:
        k=json.dumps(l)
        if k not in seen: seen.add(k); L.append(l)
    lab,n=nd.label((a[...,2]&2)>0,np.ones((3,3))); gone=0
    for i,s in enumerate(nd.find_objects(lab)):
        m=lab[s]==i+1; v=h[s][m]; tilt=float(np.percentile(v,90)-np.percentile(v,10))
        if tilt<=3 or tilt/(10*math.sqrt(m.sum()))<=.045:
            if tilt<=3 and id not in SEA:
                y=int(round((float(np.median(v))+100)/.25)); ok=(lab==i+1)&(np.abs(h-np.median(v))<=3); im[...,0][ok]=y>>8; im[...,1][ok]=y&255
            continue
        gone+=1; im[...,2][lab==i+1]&=253
        r,c=np.argwhere(lab==i+1).T; P=[Point(x,y) for x,y in zip((c+.5)*10-5120,5120-(r+.5)*10)]
        L=[l for l in L if not any(Polygon(l[0]).buffer(0).contains(p) for p in P)]
    print(id,'lakes',len(J['lakes']),'->',len(L),'tilted ponds dropped',gone)
    J['lakes']=L; Image.fromarray(im).save(id+'-near.png',optimize=True)
    open(f,'w').write('{'+',\n'.join(json.dumps(k)+':'+json.dumps(v,separators=(',',':')) for k,v in J.items())+'}')

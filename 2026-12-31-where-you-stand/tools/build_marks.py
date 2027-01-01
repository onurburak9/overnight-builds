"""Water, woodland, trails and names from the USGS topo map vectors and the GNIS names file.
Woodland goes in bit 1 and open water in bit 2 of the near grid's blue byte; lines and names go to <id>.json in whole metres.
Usage: build_marks.py <work folder with gnis/> [id ...]"""
import sys,os,csv,json,math,subprocess,collections,glob
import numpy as np, shapefile
from PIL import Image
from pyproj import Transformer
from shapely.geometry import shape, box, LineString
from shapely.ops import transform as tf, linemerge
from rasterio.features import rasterize
from rasterio.transform import from_origin
sys.path.insert(0,os.path.dirname(__file__))
from areas import AREAS, SEA
W=sys.argv[1]; want=sys.argv[2:]
OUT=os.path.join(os.path.dirname(__file__),'..','data')
GN=list(csv.DictReader(open(f'{W}/gnis/Text/DomesticNames_CA.txt',encoding='utf-8-sig'),delimiter='|'))
KEEP={'Summit','Lake','Gap','Flat','Ridge','Valley','Stream','Reservoir','Basin','Cliff','Pillar','Bay','Beach','Spring','Cape','Bench','Range','Crater','Glacier'}
H=5120
def read(z,layer):
    try: r=shapefile.Reader(f'/vsizip/{z}') if 0 else shapefile.Reader(shp=open(f'{z}/Shape/{layer}.shp','rb'),dbf=open(f'{z}/Shape/{layer}.dbf','rb'),shx=open(f'{z}/Shape/{layer}.shx','rb'))
    except FileNotFoundError: return
    for s in r.iterShapeRecords():
        if s.shape.shapeType and s.shape.points: yield shape(s.shape.__geo_interface__),{k.lower():v for k,v in s.record.as_dict().items()}
def rnd(g): return [[round(x),round(y)] for x,y,*_ in g.coords]
for id,name,lat,lon in AREAS:
    if want and id not in want: continue
    T=Transformer.from_crs('EPSG:4269',f'+proj=tmerc +lat_0={lat} +lon_0={lon} +k=1 +datum=NAD83 +units=m',always_xy=True)
    quads=set(); names=[]
    for r in GN:
        try: la,lo=float(r['prim_lat_dec']),float(r['prim_long_dec'])
        except ValueError: continue
        if abs(la-lat)>.45 or abs(lo-lon)>.55: continue
        x,y=T.transform(lo,la)
        if abs(x)<6500 and abs(y)<6500: quads.add(r['map_name'])
        c=r['feature_class']
        if c in KEEP and abs(x)<H and abs(y)<H: names.append([r['feature_name'],c,round(x),round(y)])
        elif c=='Summit' and abs(x)<30000 and abs(y)<30000: names.append([r['feature_name'],c,round(x),round(y)])
    # the names file places summits to the nearest second or so; move each to the top it stands beside
    im=np.array(Image.open(f'{OUT}/{id}-near.png')).astype(int); nr=(im[...,0]*256+im[...,1])*.25-100
    im=np.array(Image.open(f'{OUT}/{id}-far.png')).astype(int); fr=im[...,0]*256+im[...,1]-100.
    for n in names:
        if n[1]!='Summit': continue
        g,res,h=(nr,10,5120) if max(abs(n[2]),abs(n[3]))<4900 else (fr,60,30720)
        c,r=int((n[2]+h)//res),int((h-n[3])//res); k=round(150/res) if res==10 else 3
        r0,c0=max(0,r-k),max(0,c-k); w=g[r0:r+k+1,c0:c+k+1]
        if w.size: i,j=np.unravel_index(w.argmax(),w.shape); n[2]=round((c0+j+.5)*res-h); n[3]=round(h-(r0+i+.5)*res)
    wood=[];water=[];streams=[];trails=[];B=box(-H,-H,H,H); got=[]
    for q in sorted(quads):
        k='VECTOR_'+q.replace(' ','_').replace("'",'')+'_CA_7_5_Min_Shape'; d=f'{W}/quads/{k}'
        if not os.path.isdir(d+'/Shape'):
            os.makedirs(d,exist_ok=True)
            if subprocess.run(['curl','-sf','-o',d+'.zip',f'https://prd-tnm.s3.amazonaws.com/StagedProducts/TopoMapVector/CA/Shape/{k}.zip']).returncode: print('  no quad',q); continue
            subprocess.run(['unzip','-qo',d+'.zip','-d',d]+[f'Shape/{l}.*' for l in('LANDCOVER_WOODLAND','NHDFlowline','NHDWaterbody','Trans_TrailSegment')])
        got.append(q)
        for L,o in (('LANDCOVER_WOODLAND',wood),('NHDWaterbody',water),('NHDFlowline',streams),('Trans_TrailSegment',trails)):
            for g,rec in read(d,L):
                mnx,mny,mxx,mxy=g.bounds
                if mxx<lon-.07 or mnx>lon+.07 or mxy<lat-.055 or mny>lat+.055: continue
                g=tf(T.transform,g)
                if not g.is_valid: g=g.buffer(0)
                g=g.intersection(B)
                if not g.is_empty: o.append((g,rec))
    tr=from_origin(-H,H,10,10)
    ras=lambda o:rasterize([(g,1) for g,_ in o if g.geom_type in('Polygon','MultiPolygon')],out_shape=(1024,1024),transform=tr,dtype='u1') if o else np.zeros((1024,1024),'u1')
    wd=ras(wood)
    water=[(g,r) for g,r in water if r.get('ftype') in (390,436,'390','436','LakePond','Reservoir')or 'ake' in str(r.get('ftype'))]
    wt=ras(water)
    def lines(o,tol,minlen):
        ls=[]
        for g,_ in o:
            ls+= [g] if g.geom_type=='LineString' else [p for p in getattr(g,'geoms',[]) if p.geom_type=='LineString']
        if not ls: return []
        m=linemerge(ls); m=[m] if m.geom_type=='LineString' else list(m.geoms)
        return [rnd(l.simplify(tol)) for l in m if l.length>minlen]
    # a flowline that is a made-up path through a lake or the sea, or a canal, is left out
    peren=[(g,r) for g,r in streams if str(r.get('fcode')) in('46006','46000')]; inter=[(g,r) for g,r in streams if str(r.get('fcode')) in('46003','46007')]
    im=np.array(Image.open(f'{OUT}/{id}-near.png')); 
    near=im[...,0].astype(int)*256+im[...,1]
    if id in SEA: wt|=(near*.25-100<.6).astype('u1')
    im[...,2]=wd+2*wt; Image.fromarray(im).save(f'{OUT}/{id}-near.png',optimize=True)
    polys=[]
    for g,r in water:
        for p in ([g] if g.geom_type=='Polygon' else getattr(g,'geoms',[])):
            if p.geom_type=='Polygon' and p.area>900: polys.append([rnd(q) for q in [p.simplify(4).exterior]+[h for h in p.simplify(4).interiors]])
    js={'id':id,'name':name,'lat':lat,'lon':lon,'streams':lines(peren,4,60),'dry':lines(inter,5,120),'lakes':polys,'trails':lines(trails,4,80),'names':names}
    open(f'{OUT}/{id}.json','w').write('{'+',\n'.join(json.dumps(k)+':'+json.dumps(v,separators=(',',':')) for k,v in js.items())+'}')
    c=slice(256,768)
    print(id,'quads',len(got),'wood in square %.0f%%'%(100*wd[c,c].mean()),'water %.1f%%'%(100*wt[c,c].mean()),'streams',len(js['streams']),'dry',len(js['dry']),'lakes',len(polys),'trails',len(js['trails']),'names',len(names),os.path.getsize(f'{OUT}/{id}.json')//1024,'KB',collections.Counter(str(r.get('fcode')) for _,r in streams).most_common(4),flush=True)

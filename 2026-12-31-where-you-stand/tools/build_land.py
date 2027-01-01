"""Cut USGS 3DEP elevation into one near grid and one far grid per area, in metres east/north of the area's centre.
near: 10 m cells, 10.24 km across, 0.25 m steps.  far: 60 m cells, 61.44 km across, 1 m steps.
Each is a PNG whose red and green bytes hold (height + 100 m) / step. Usage: build_land.py [id ...]"""
import sys, math, json, os
import numpy as np, rasterio
from rasterio.warp import reproject, Resampling
from rasterio.transform import from_origin
from PIL import Image
sys.path.insert(0, os.path.dirname(__file__))
from areas import AREAS
B='/vsicurl/https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/'
OUT=os.path.join(os.path.dirname(__file__),'..','data')
def tiles(lat,lon,half_m):
    dla=half_m/111000*1.05; dlo=half_m/(111320*math.cos(math.radians(lat)))*1.05
    for n in range(math.floor(lat-dla)+1, math.floor(lat+dla)+2):
        for w in range(math.floor(-(lon+dlo))+1, math.floor(-(lon-dlo))+2):
            yield f'n{n:02d}w{w:03d}'
def cut(lat,lon,res,n,src):
    crs=f'+proj=tmerc +lat_0={lat} +lon_0={lon} +k=1 +x_0=0 +y_0=0 +datum=NAD83 +units=m'
    h=res*n/2; T=from_origin(-h,h,res,res)
    out=np.full((n,n),np.nan,'f4')
    for t in tiles(lat,lon,h):
        try: d=rasterio.open(f'{B}{src}/TIFF/current/{t}/USGS_{src}_{t}.tif')
        except rasterio.errors.RasterioIOError: print('  no tile',t); continue
        part=np.full((n,n),np.nan,'f4')
        reproject(rasterio.band(d,1),part,dst_transform=T,dst_crs=crs,dst_nodata=np.nan,resampling=Resampling.average if src=='1' else Resampling.bilinear)
        out=np.where(np.isnan(out),part,out)
    print('  missing cells',int(np.isnan(out).sum()))
    return np.nan_to_num(out,nan=0.0)
def save(a,step,path):
    v=np.clip(np.round((a+100)/step),0,65535).astype('u4')
    rgb=np.zeros(a.shape+(3,),'u1'); rgb[...,0]=v>>8; rgb[...,1]=v&255
    Image.fromarray(rgb).save(path,optimize=True)
if __name__=='__main__':
    want=sys.argv[1:]
    for id,name,lat,lon in AREAS:
        if want and id not in want: continue
        near=cut(lat,lon,10,1024,'13'); far=cut(lat,lon,60,1024,'1')
        os.makedirs(OUT,exist_ok=True)
        save(near,.25,f'{OUT}/{id}-near.png'); save(far,1,f'{OUT}/{id}-far.png')
        c=near[256:768,256:768]
        print(id,name,'play square %.0f-%.0f m'%(c.min(),c.max()), [os.path.getsize(f'{OUT}/{id}-{k}.png')//1024 for k in('near','far')],'KB',flush=True)

# usage: holdsweep.py COND STREAMS...  (expects /tmp/b8_<COND>/<ID>/ from tools/noisebench8.sh; writes /tmp/e8/)  -> resegment noise-aware with hold 1,2,3,4 and evaluate v6 weights
import json,sys,subprocess,shutil,os
sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from clipfactory.resegment import resegment
from clipfactory.ingest import load_audio
cond=sys.argv[1]; ids=sys.argv[2:]
for sid in ids:
    d=f'/tmp/e8/{cond}/{sid}'; os.makedirs(d,exist_ok=True)
    for f in ('truth.json','transcript.json','transcript_rs.json','transcript_na.json','stream.wav'):
        shutil.copy(f'/tmp/b8_{cond}/{sid}/{f}', d)
    x=load_audio(f'{d}/stream.wav'); tr=json.load(open(f'{d}/transcript.json'))
    for h in (2,3,4):
        json.dump(resegment(tr,x,noise_aware=True,hold=h),open(f'{d}/transcript_na_h{h}.json','w'))

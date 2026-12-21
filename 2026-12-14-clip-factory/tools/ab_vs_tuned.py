"""Dec 15 4:30 AM: which clips change between --weights tuned and ab (the housekeeping penalty), on v5 and v10 renders.
usage (from the repo root): python tools/ab_vs_tuned.py"""
from pathlib import Path
import json,sys; sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from clipfactory import score as S, evaluate as E

for bench in ["results/v5","results/v10"]:
  for sid in "ABCD":
    d=Path(__file__).resolve().parents[1] / bench/sid
    segs=json.loads((d/"transcript_rs.json").read_text())["segments"]; tr=json.loads((d/"truth.json").read_text())
    L=tr["highlights"]; dec=tr["decoys"]
    out={}
    for n in ("tuned","ab"):
        _,ch=S.rank(segs,k=len(L),weights=None if n=="tuned" else n); out[n]=ch
    a={(round(c["start"],1),round(c["end"],1)) for c in out["tuned"]}; b={(round(c["start"],1),round(c["end"],1)) for c in out["ab"]}
    if a!=b:
      for c in out["ab"]:
        if (round(c["start"],1),round(c["end"],1)) not in a:
          txt=" ".join(s["text"] for s in segs[c["i"]:c["j"]+1])[:110]
          isdec=any(E.iou(c,x)>=0.3 for x in dec); hl=any(E.iou(c,x)>=0.3 for x in L)
          print(bench,sid,"ab-only clip",round(c["start"]),round(c["end"]),"decoy" if isdec else "","hit" if hl else "", "hk=%.2f"%c["f"]["housekeeping"], txt)
      print(bench,sid,"hits tuned",sum(E.hits(out["tuned"],L)),"ab",sum(E.hits(out["ab"],L)))

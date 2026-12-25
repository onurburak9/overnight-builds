import random,sys
import os;sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))));import hashline as hl
R=random.Random(7);bad=0
for n in range(20000):
    k=R.randint(1,8);lines=[R.choice("abcx")+str(i) for i in range(k)]
    eols=[R.choice(["\n","\r\n"]) for _ in lines]
    if R.random()<0.3: eols[-1]=""
    t="".join(l+e for l,e in zip(lines,eols))
    s=R.randint(1,k);e=R.randint(s,k);kind=R.choice(["replace","before","after","cut","append"])
    body=[f"N{j}" for j in range(R.randint(0 if kind=="replace" else 1,3))]
    op=hl.Op(kind,s,e if kind in("replace","cut") else s,[] if kind=="cut" else body)
    a=hl._apply_keep_eol(t,[op]).replace("\r\n","\n")
    b=hl._join(hl._apply_on(hl._lines(t),[op]),t.replace("\r\n","\n"))
    if a!=b: bad+=1; 
    if a!=b and bad<3: print(repr(t),kind,s,e,body,repr(a),repr(b))
print("mismatch",bad)

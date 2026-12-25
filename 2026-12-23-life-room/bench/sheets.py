"""python bench/sheets.py IMGDIR OUT DRAWING_JSON... : pose + drawing side by side, with the numbered dots (OUT/dots) and without (OUT/plain); needs scripts/export.js pictures and /tmp/vn.json (views_now)"""
import json, os, sys
from PIL import Image, ImageDraw, ImageFont
img, out, *files = sys.argv[1:]; V = {v['id']: v for v in json.load(open('/tmp/vn.json'))}; F = ImageFont.load_default(size=17); o = []; os.makedirs(out + '/dots', exist_ok=True); os.makedirs(out + '/plain', exist_ok=True)
N = ["top","chin","pit","shL","shR","elbowL","elbowR","handL","handR","hipL","hipR","kneeL","kneeR","footL","footR"]; ims = []
for k, p in enumerate(files):
    for d in json.load(open(p)):
        v = d['view'].replace('.jpg', ''); ss = [[tuple(q) for q in s] if isinstance(s[0], list) else [tuple(s[i:i+3]) for i in range(0, len(s) - 2, 3)] for s in d['strokes']]
        o.append(dict(id=f'memory{k}-{v}', view=v, strokes=[[round(c, 4) for q in s for c in ((q[0]-320)/400, (q[1]-400)/400, q[2])] for s in ss]))
        for dots in (1, 0):
            S = Image.new('RGB', (1300, 800), '#f4f0e8'); a = Image.open(f'{img}/{v}.jpg'); g = ImageDraw.Draw(a)
            for i, m in enumerate(N if dots else [], 1):
                x, y = [c*400+q for c, q in zip(V[v]['points'][m], (320, 400))]; g.ellipse([x-5, y-5, x+5, y+5], fill='#1040ff', outline='white'); g.text((x+7, y-9), str(i), fill='#d00000', font=F, stroke_width=2, stroke_fill='white')
            S.paste(a, (0, 0)); g = ImageDraw.Draw(S)
            for s in ss: g.line([(q[0]+660, q[1]) for q in s], fill='#222', width=3)
            g.rectangle([640, 0, 659, 800], fill='#888'); S.save(f"{out}/{'dots' if dots else 'plain'}/memory{k}-{v}.png")
        ims.append(S.resize((325, 200)))
T = Image.new('RGB', (8*325, 200*((len(ims)+7)//8)), 'white')
for n, S in enumerate(ims): T.paste(S, ((n % 8)*325, (n//8)*200))
T.save(out + '/all.png'); json.dump(o, open('bench/by_memory.json', 'w')); print(len(o))

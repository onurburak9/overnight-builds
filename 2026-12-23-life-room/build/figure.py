"""Build the mannequin: MakeHuman CC0 base mesh + shape targets + default rig -> compact mesh, bones, weights."""
import json, glob, os, numpy as np
D = os.environ.get("DL", "/home/user/dl") + "/"

def load_obj():
    v, faces, g = [], {}, None
    for l in open(D + "base.obj"):
        if l.startswith("v "): v.append([float(x) for x in l.split()[1:4]])
        elif l.startswith("g "): g = l.split()[1]
        elif l.startswith("f "): faces.setdefault(g, []).append([int(x.split("/")[0]) - 1 for x in l.split()[1:]])
    return np.array(v), faces

def target(name):
    out = {}
    for l in open(D + "targets/" + name + ".target"):
        if l.startswith("#") or not l.strip(): continue
        i, x, y, z = l.split(); out[int(i)] = (float(x), float(y), float(z))
    return out

def shaped(v, mix):
    v = v.copy()
    for name, w in mix.items():
        for i, d in target(name).items(): v[i] += w * np.array(d)
    return v

def build_mix(sex, muscle, weight="average", height=0.0, ideal=0.6):
    """muscle 0 (average) .. 1 (max)"""
    m = {f"{r}-{sex}-young.target"[:-7]: 0.5 for r in ("african", "caucasian")}
    for mu, w in (("averagemuscle", 1 - muscle), ("maxmuscle", muscle)):
        if not w: continue
        m[f"universal-{sex}-young-{mu}-{weight}weight"] = w
        m[f"proportions_{sex}-young-{mu}-{weight}weight-idealproportions"] = w * ideal
        if height: m[f"height_{sex}-young-{mu}-{weight}weight-{'max' if height > 0 else 'min'}height"] = w * abs(height)
    return m

BONES = ["root", "spine05", "spine04", "spine03", "spine02", "spine01", "neck01", "neck02", "neck03", "head"]
for s in "LR":
    BONES += [b + "." + s for b in ["pelvis", "clavicle", "shoulder01", "upperarm01", "upperarm02", "lowerarm01", "lowerarm02", "wrist",
              "upperleg01", "upperleg02", "lowerleg01", "lowerleg02", "foot"]]
    BONES += [f"finger{f}-{k}.{s}" for f in range(1, 6) for k in (1, 2, 3)]
    BONES += ["toes." + s]

def skeleton():
    sk = json.load(open(D + "default.mhskel")); w = json.load(open(D + "default_weights.mhw"))["weights"]
    b = sk["bones"]
    def owner(n):           # nearest ancestor we keep (toes of a foot become one bone)
        side = n[-2:]
        while n not in BONES:
            if n.startswith("toe"): return "toes" + side
            n = b[n]["parent"]
        return n
    par = {}
    for n in BONES:
        if n.startswith("toes"): par[n] = "foot" + n[-2:]; continue
        p = b[n]["parent"]; par[n] = owner(p) if p else None
    return sk, w, owner, par

def make(mix, verts, faces):
    v = shaped(verts, mix); sk, w, owner, par = skeleton()
    J = {k: v[idx].mean(0) for k, idx in sk["joints"].items()}
    head = np.array([J[sk["bones"][n if not n.startswith("toes") else "toe2-1" + n[-2:]]["head"]] for n in BONES])
    tail = np.array([J[sk["bones"][n if not n.startswith("toes") else "toe2-3" + n[-2:]]["tail"]] for n in BONES])
    body = np.unique(np.concatenate([np.array(f) for f in faces["body"]]))
    remap = -np.ones(len(v), int); remap[body] = np.arange(len(body))
    W = np.zeros((len(v), len(BONES)))
    for n, lst in w.items():
        k = BONES.index(owner(n))
        for i, x in lst: W[int(i), k] += x
    W = W[body]; top = np.argsort(-W, 1)[:, :4]; tw = np.take_along_axis(W, top, 1); tw /= tw.sum(1, keepdims=True)
    quads = remap[np.array(faces["body"])]
    par_i = [BONES.index(par[n]) if par[n] else -1 for n in BONES]
    return dict(v=v[body], quads=quads, head=head, tail=tail, bi=top, bw=tw, parent=par_i, body=body)

"""Read a CMU BVH clip (cgspeed 2010 conversion) and turn it into world rotations and joint positions."""
import numpy as np

def parse(path, step=1):
    names, parent, offset, chan = [], [], [], []
    stack, cur, frames = [], -1, None
    with open(path) as f:
        it = iter(f)
        for line in it:
            t = line.split()
            if not t: continue
            if t[0] in ("ROOT", "JOINT", "End"):
                names.append(t[1] if t[0] != "End" else names[cur] + "_end"); parent.append(cur)
                offset.append([0, 0, 0]); chan.append(0)
            elif t[0] == "{": stack.append(cur); cur = len(names) - 1
            elif t[0] == "}": cur = stack.pop()
            elif t[0] == "OFFSET": offset[cur] = [float(x) for x in t[1:4]]
            elif t[0] == "CHANNELS": chan[cur] = int(t[1])
            elif t[0] == "Frames:": n = int(t[1])
            elif t[0] == "Frame": break
        keep = [l for i, l in enumerate(it) if (i == 0 or (i - 1) % step == 0) and l.strip()]
    data = np.array([np.fromstring(l, sep=" ") for l in keep])
    return names, np.array(parent), np.array(offset, float), chan, data

def euler_zyx(d):
    """degrees (Z, Y, X) in BVH order -> rotation matrices Rz Ry Rx"""
    z, y, x = np.radians(d).T
    cz, sz, cy, sy, cx, sx = np.cos(z), np.sin(z), np.cos(y), np.sin(y), np.cos(x), np.sin(x)
    m = np.empty((len(d), 3, 3))
    m[:, 0] = np.stack([cz*cy, cz*sy*sx - sz*cx, cz*sy*cx + sz*sx], 1)
    m[:, 1] = np.stack([sz*cy, sz*sy*sx + cz*cx, sz*sy*cx - cz*sx], 1)
    m[:, 2] = np.stack([-sy, cy*sx, cy*cx], 1)
    return m

def world(clip):
    """-> rotations (frames, joints, 3, 3), positions (frames, joints, 3); frame 0 is the T-pose"""
    names, parent, off, chan, data = clip
    F, J = len(data), len(names)
    R, P, c = np.empty((F, J, 3, 3)), np.empty((F, J, 3)), 0
    for j in range(J):
        if parent[j] < 0:
            P[:, j] = data[:, 0:3]; R[:, j] = euler_zyx(data[:, 3:6]); c = 6; continue
        p = parent[j]
        P[:, j] = P[:, p] + np.einsum("fij,j->fi", R[:, p], off[j])
        if chan[j]: R[:, j] = R[:, p] @ euler_zyx(data[:, c:c+3]); c += 3
        else: R[:, j] = R[:, p]
    return R, P

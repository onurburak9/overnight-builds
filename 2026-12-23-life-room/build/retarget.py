"""CMU T-pose clip -> rotations (from rest) for every kept mannequin bone."""
import numpy as np
from figure import BONES
I = {n: i for i, n in enumerate(BONES)}
FINGER = [n for n in BONES if n.startswith("finger")]

def unit(a): return a / np.linalg.norm(a, axis=-1, keepdims=True)
def minrot(a, b):
    a, b = unit(a), unit(b); v = np.cross(a, b); c = a @ b
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + K + K @ K / (1 + c)
def axisrot(ax, ang):
    ax = unit(np.asarray(ax, float)); K = np.array([[0, -ax[2], ax[1]], [ax[2], 0, -ax[0]], [-ax[1], ax[0], 0]])
    ang = np.asarray(ang)[..., None, None]; return np.eye(3) + np.sin(ang) * K + (1 - np.cos(ang)) * (K @ K)
def twist_angle(R, ax):
    """signed angle of the part of R (n,3,3) that turns about ax"""
    ax = unit(ax); w = 1 + np.trace(R, axis1=1, axis2=2)
    v = np.stack([R[:, 2, 1] - R[:, 1, 2], R[:, 0, 2] - R[:, 2, 0], R[:, 1, 0] - R[:, 0, 1]], 1)
    return 2 * np.arctan2(v @ ax, np.maximum(w, 1e-9))
def mix(A, B, t):
    """rotation part-way from A to B (n,3,3)"""
    from scipy.spatial.transform import Rotation as Ro
    d = Ro.from_matrix(np.swapaxes(A, 1, 2) @ B).as_rotvec(); return A @ Ro.from_rotvec(d * t).as_matrix()

def tpose(fig, names, P0, palm=0.0):
    """rest A-pose -> CMU T-pose, one matrix per bone (arms and legs follow the clip's own first frame)"""
    ix = {n: i for i, n in enumerate(names)}; h = fig["head"]; A = {n: np.eye(3) for n in BONES}
    for s, S in (("L", "Left"), ("R", "Right")):
        d = lambda a, b: P0[ix[b]] - P0[ix[a]]
        b = lambda a, c: h[I[f"{c}.{s}"]] - h[I[f"{a}.{s}"]]
        up = minrot(b("upperarm01", "lowerarm01"), d(S + "Arm", S + "ForeArm"))
        fo = minrot(up @ b("lowerarm01", "wrist"), d(S + "ForeArm", S + "Hand")) @ up
        ha = minrot(fo @ b("wrist", "finger3-1"), d(S + "ForeArm", S + "Hand")) @ fo
        if palm: r = axisrot(d(S + "ForeArm", S + "Hand"), palm if s == "L" else -palm); ha = r @ ha
        for n in ("upperarm01", "upperarm02"): A[f"{n}.{s}"] = up
        for n in ("lowerarm01", "lowerarm02"): A[f"{n}.{s}"] = fo
        for n in ["wrist"] + [f[:-2] for f in FINGER if f.endswith(s)]: A[f"{n}.{s}"] = ha
        th = minrot(b("upperleg01", "lowerleg01"), d(S + "UpLeg", S + "Leg"))
        sh = minrot(th @ b("lowerleg01", "foot"), d(S + "Leg", S + "Foot")) @ th
        A[f"upperleg01.{s}"] = A[f"upperleg02.{s}"] = th; A[f"lowerleg01.{s}"] = A[f"lowerleg02.{s}"] = sh
    return A

def retarget(fig, clip, R, P, palm=0.0):
    names = clip[0]; ix = {n: i for i, n in enumerate(names)}; T = tpose(fig, names, P[0], palm)
    D = np.einsum("fjab,jcb->fjac", R, R[0]); d = lambda n: D[:, ix[n]]      # change since the T-pose, world axes
    out = np.empty((len(R), len(BONES), 3, 3))
    def put(b, M): out[:, I[b]] = M @ T[b]
    hip = d("Hips"); put("root", hip); put("spine05", mix(hip, d("LowerBack"), .5)); put("spine04", d("LowerBack"))
    put("spine03", mix(d("LowerBack"), d("Spine"), .6)); put("spine02", d("Spine")); put("spine01", d("Spine1"))
    put("neck01", mix(d("Spine1"), d("Neck"), .5)); put("neck02", d("Neck")); put("neck03", d("Neck1")); put("head", d("Head"))
    for s, S in (("L", "Left"), ("R", "Right")):
        ch, sho, arm, fore, hand = d("Spine1"), d(S + "Shoulder"), d(S + "Arm"), d(S + "ForeArm"), d(S + "Hand")
        put("pelvis." + s, hip); put("clavicle." + s, mix(ch, sho, .7)); put("shoulder01." + s, sho)
        ax = unit(P[0, ix[S + "ForeArm"]] - P[0, ix[S + "Arm"]])
        tw = twist_angle(np.swapaxes(sho, 1, 2) @ arm, ax); put("upperarm01." + s, arm @ axisrot(ax, -tw * .55)); put("upperarm02." + s, arm)
        ax = unit(P[0, ix[S + "Hand"]] - P[0, ix[S + "ForeArm"]])
        tw = twist_angle(np.swapaxes(fore, 1, 2) @ hand, ax); put("lowerarm01." + s, fore @ axisrot(ax, tw * .15)); put("lowerarm02." + s, fore @ axisrot(ax, tw * .6))
        put("wrist." + s, hand)
        for f in FINGER:
            if f.endswith(s): put(f, hand)
        th = d(S + "UpLeg"); ax = unit(P[0, ix[S + "Leg"]] - P[0, ix[S + "UpLeg"]])
        tw = twist_angle(np.swapaxes(hip, 1, 2) @ th, ax); put("upperleg01." + s, th @ axisrot(ax, -tw * .5)); put("upperleg02." + s, th)
        put("lowerleg01." + s, d(S + "Leg")); put("lowerleg02." + s, d(S + "Leg")); put("foot." + s, d(S + "Foot")); put("toes." + s, d(S + "ToeBase"))
    return out

def fk(fig, Q):
    """Q (n,B,3,3) -> joint positions (n,B,3), root at origin height"""
    h, par = fig["head"], fig["parent"]; X = np.empty((len(Q), len(BONES), 3))
    for b, p in enumerate(par):
        X[:, b] = h[b] if p < 0 else X[:, p] + np.einsum("nab,b->na", Q[:, p], h[b] - h[p])
    return X

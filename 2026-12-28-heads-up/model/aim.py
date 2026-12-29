"""Who was a failed pass meant for? The data records where it was cut out, not where it was aimed."""
import numpy as np
from sklearn.linear_model import LogisticRegression

BINS = np.array([0, 0.05, 0.12, 0.25, 0.5, 1.0])


def aim_features(ball, end, mates):
    ball, end, mates = map(lambda a: np.asarray(a, float), (ball, end, mates))
    a = end - ball
    L = max(np.hypot(*a), 0.5)
    v = mates - ball
    d = np.maximum(np.hypot(v[:, 0], v[:, 1]), 0.5)
    c = np.clip((v @ a) / (d * L), -1, 1)
    ang = np.arccos(c)
    off = d * np.sqrt(1 - c * c)
    short = np.maximum(d * c - L, 0) / 10     # teammate beyond where it stopped
    past = np.maximum(L - d * c, 0) / 10      # ball went past the teammate
    gap = np.hypot(mates[:, 0] - end[0], mates[:, 1] - end[1])
    return np.c_[np.minimum(ang, 1.0), np.minimum(ang, .3), np.minimum(off, 20) / 10, short, np.minimum(short, .8), past, np.minimum(gap, 15) / 10]


def cut_point(ball, mate, opps_late_frac):
    return np.asarray(ball) + (np.asarray(mate) - np.asarray(ball)) * opps_late_frac


def fit(P, rng, n=40000):
    """Fit on completed passes that we cut short ourselves. P: list of (ball, end, mates, true index)."""
    X, y = [], []
    for k in rng.permutation(len(P))[:n]:
        b, e, m, j = P[k]
        f = 1.0 if rng.random() < .3 else rng.uniform(.15, .95)
        X.append(aim_features(b, b + (e - b) * f, m)); t = np.zeros(len(m)); t[j] = 1; y.append(t)
    return LogisticRegression(max_iter=300, alpha=0.1).fit(np.vstack(X), np.concatenate(y))


def guess(lr, ball, end, mates):
    z = aim_features(ball, end, mates) @ lr.coef_[0]
    q = np.exp(z - z.max()); q /= q.sum()
    return int(q.argmax()), float(q.max())

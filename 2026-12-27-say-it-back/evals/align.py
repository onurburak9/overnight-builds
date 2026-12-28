"""Character alignment between what was said and what was written: swaps, drops, extras."""
def align(ref, hyp):
    n, m = len(ref), len(hyp)
    D = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1): D[i][0] = i
    for j in range(m + 1): D[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            D[i][j] = min(D[i-1][j-1] + (ref[i-1] != hyp[j-1]), D[i-1][j] + 1, D[i][j-1] + 1)
    i, j, ops = n, m, []
    while i or j:
        if i and j and D[i][j] == D[i-1][j-1] + (ref[i-1] != hyp[j-1]):
            ops.append(("ok" if ref[i-1] == hyp[j-1] else "swap", i-1, j-1)); i -= 1; j -= 1
        elif i and D[i][j] == D[i-1][j] + 1: ops.append(("drop", i-1, None)); i -= 1
        else: ops.append(("extra", None, j-1)); j -= 1
    return ops[::-1]

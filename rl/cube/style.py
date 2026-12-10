"""Style-adjusted co-occurrence: does A appear with B more than cube style
alone predicts?

  python -I rl/cube/style.py   -> style.npz, style.json, graph_style.npz, graph_style.json

1. Cube embedding: truncated SVD (k=DIM) of the dedup cube x card matrix,
   columns scaled by 1/sqrt(count) so staples do not dominate.
2. Spherical k-means (S clusters, numpy, fixed seed) on L2-normalised
   cube embeddings -> style label per cube.
3. Expected co-count under "style only": E_ab = sum_s n_as * n_bs / N_s.
   Score = log(C_ab / E_ab) for pairs with C_ab >= MINCO; top K per card.

Also saves per-style card counts (n_as, N_s): the builder uses
p(a | style) as a style-conditional power measure.
"""
import gzip
import json
import sys
import time

import numpy as np
import scipy.sparse as sp
from scipy.sparse.linalg import svds

D = "rl/artifacts/cube_v1"
DIM, ITERS = 24, 30
S = int(sys.argv[1]) if len(sys.argv) > 1 else 24
# optional: h0 / h1 = only that half of the dedup cubes; noset = drop set cubes (split.py)
OPTS = set(sys.argv[2:])
HALF = 0 if "h0" in OPTS else 1 if "h1" in OPTS else None
NOSET = "noset" in OPTS
TAG = f"s{S}" + (f"_h{HALF}" if HALF is not None else "") + ("_noset" if NOSET else "")
K, BLOCK = 50, 512
MINCO = 10 if HALF is not None else 20  # half the data -> half the support threshold
NCARD = 39290


def main():
    t0 = time.time()
    keep = np.load(f"{D}/keep_dedup.npy")
    keepset = set(keep.tolist())
    sp_ = np.load(f"{D}/split.npz")
    use = np.ones(len(keep), bool)
    if HALF is not None:
        use &= sp_["half"] == HALF
    if NOSET:
        use &= ~sp_["setcube"]
    rows, cols = [], []
    j = 0
    k = -1
    with gzip.open(f"{D}/cubes.jsonl.gz", "rt", encoding="utf-8") as f:
        for i, line in enumerate(f):
            if i not in keepset:
                continue
            k += 1
            if not use[k]:
                continue
            c = json.loads(line)["c"]
            rows.extend([j] * len(c))
            cols.extend(c)
            j += 1
    N = j
    X = sp.csr_matrix((np.ones(len(rows), np.float32), (np.asarray(rows, np.int32), np.asarray(cols, np.int32))),
                      shape=(N, NCARD))
    del rows, cols
    cnt = np.asarray(X.sum(axis=0)).ravel()
    print(f"N={N} nnz={X.nnz} {time.time()-t0:.0f}s", flush=True)

    scale = sp.diags(1.0 / np.sqrt(np.maximum(cnt, 1)).astype(np.float32))
    U, sv, _ = svds(X @ scale, k=DIM, random_state=0)
    Z = U * sv
    Z /= np.linalg.norm(Z, axis=1, keepdims=True) + 1e-9
    print(f"svd done {time.time()-t0:.0f}s", flush=True)

    rng = np.random.default_rng(0)
    cent = Z[rng.choice(N, S, replace=False)]
    for it in range(ITERS):
        lab = np.argmax(Z @ cent.T, axis=1)
        for s in range(S):
            m = Z[lab == s]
            if len(m):
                v = m.sum(0)
                cent[s] = v / (np.linalg.norm(v) + 1e-9)
            else:
                cent[s] = Z[rng.integers(N)]
    lab = np.argmax(Z @ cent.T, axis=1)
    Ns = np.bincount(lab, minlength=S).astype(np.float64)
    onehot = sp.csr_matrix((np.ones(N, np.float32), (np.arange(N), lab)), shape=(N, S))
    Cs = np.asarray((X.T @ onehot).todense(), dtype=np.float64)  # NCARD x S
    print(f"kmeans done {time.time()-t0:.0f}s", flush=True)

    # name styles by their most distinctive common cards
    names = {}
    oname = {}
    with gzip.open(f"{D}/oracle_min.jsonl.gz", "rt", encoding="utf-8") as f:
        for line in f:
            c = json.loads(line)
            oname[c["oracle_id"]] = c["name"]
    imap = json.load(open(f"{D}/indexToOracleMap.json", encoding="utf-8"))
    names = {int(k): oname.get(v, v) for k, v in imap.items()}
    pa = cnt / N
    styles = []
    for s in range(S):
        ps = Cs[:, s] / max(Ns[s], 1)
        lift = np.where(ps >= 0.3, ps / np.maximum(pa, 1e-9), 0)
        top = np.argsort(-lift)[:6]
        styles.append({"style": s, "cubes": int(Ns[s]),
                       "median_size": int(np.median(np.asarray(X[lab == s].sum(1)).ravel())) if Ns[s] else 0,
                       "distinctive": [names[int(i)] for i in top if lift[i] > 0]})
    np.savez_compressed(f"{D}/style_{TAG}.npz", label=lab.astype(np.int16), Cs=Cs.astype(np.int32), Ns=Ns, cnt=cnt, N=N)

    XT = X.T.tocsr()
    W = (Cs / np.maximum(Ns, 1)).T  # S x NCARD
    SC = ("lift", "nlift", "z")
    part = {k: np.full((NCARD, K), -1, np.int32) for k in SC}
    score = {k: np.zeros((NCARD, K), np.float16) for k in SC}
    coc = {k: np.zeros((NCARD, K), np.int32) for k in SC}
    for s0 in range(0, NCARD, BLOCK):
        e0 = min(s0 + BLOCK, NCARD)
        C = (XT[s0:e0] @ X).toarray()
        E = Cs[s0:e0] @ W
        for r in range(e0 - s0):
            a = s0 + r
            if cnt[a] < MINCO:
                continue
            c = C[r]
            c[a] = 0
            idx = np.nonzero(c >= MINCO)[0]
            if not len(idx):
                continue
            ci, ei = c[idx], np.maximum(E[r, idx], 1e-9)
            lift = np.log(ci / ei)
            vals = {"lift": lift,
                    "nlift": lift / -np.log(ci / N),  # NPMI-style normalisation
                    "z": (ci - ei) / np.sqrt(ei)}     # favours well-supported pairs
            for k, v in vals.items():
                top = np.argsort(-v)[:K]
                part[k][a, :len(top)] = idx[top]
                score[k][a, :len(top)] = v[top]
                coc[k][a, :len(top)] = ci[top]
    for k in SC:
        np.savez_compressed(f"{D}/graph_style_{TAG}_{k}.npz", partners=part[k], npmi=score[k],
                            cocount=coc[k], count=cnt.astype(np.int32), N=N)
    out = {"N": N, "dim": DIM, "styles": S, "K": K, "minco": MINCO,
           "cards_with_partners": int((part["z"][:, 0] >= 0).sum()),
           "seconds": round(time.time() - t0), "style_table": styles}
    json.dump(out, open(f"{D}/style_{TAG}.json", "w"), indent=1)
    for s in sorted(styles, key=lambda x: -x["cubes"]):
        print(s["style"], s["cubes"], s["median_size"], "; ".join(s["distinctive"][:5]))
    print(json.dumps({k: v for k, v in out.items() if k != "style_table"}))


if __name__ == "__main__":
    main()

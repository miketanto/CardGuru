"""Deduplicate CubeCobra cubes, then build a top-K NPMI co-occurrence graph.

  python -I rl/cube/pmi.py dedupe        -> keep_dedup.npy, dedupe.json
  python -I rl/cube/pmi.py graph ARM     -> graph_<ARM>.npz, graph_<ARM>.json
      ARM = dedup    : deduplicated cubes
            followed : deduplicated cubes with >= 1 follower (control arm)

Dedupe: MinHash (128 hashes, 16 bands x 8 rows) LSH; a cube joins a bucket
head when exact Jaccard >= JTHR. One representative per cluster is kept
(most followers, then most recently updated).

Graph: binary cube x card matrix X; co-counts C = X^T X computed in column
blocks so the dense 39k x 39k never exists. NPMI(a,b) =
log(p_ab / p_a p_b) / -log p_ab over N kept cubes. Per card keep the top K
partners by NPMI among pairs with co-count >= MINCO.
"""
import gzip
import json
import sys
import time

import numpy as np
import scipy.sparse as sp

D = "rl/artifacts/cube_v1"
JTHR = 0.8
NH, BANDS = 128, 16
K, MINCO, BLOCK = 50, 20, 512
NCARD = 39290  # len(indexToOracleMap.json)


def load():
    cubes, foll, upd = [], [], []
    with gzip.open(f"{D}/cubes.jsonl.gz", "rt", encoding="utf-8") as f:
        for line in f:
            c = json.loads(line)
            cubes.append(np.asarray(c["c"], dtype=np.int64))
            foll.append(c["f"])
            upd.append(c["u"] or 0)
    return cubes, np.asarray(foll), np.asarray(upd, dtype=np.float64)


def dedupe():
    t0 = time.time()
    cubes, foll, upd = load()
    n = len(cubes)
    print(f"loaded {n} cubes in {time.time()-t0:.0f}s", flush=True)
    rng = np.random.default_rng(0)
    P = (1 << 31) - 1
    a = rng.integers(1, P, NH, dtype=np.int64)[:, None]
    b = rng.integers(0, P, NH, dtype=np.int64)[:, None]
    sig = np.empty((n, NH), dtype=np.int64)
    for i, c in enumerate(cubes):
        sig[i] = ((a * c[None, :] + b) % P).min(axis=1)
    print(f"minhash done {time.time()-t0:.0f}s", flush=True)

    parent = np.arange(n)

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    r = NH // BANDS
    verified = joined = 0
    for band in range(BANDS):
        heads = {}
        keys = sig[:, band * r:(band + 1) * r]
        for i in range(n):
            k = keys[i].tobytes()
            h = heads.get(k)
            if h is None:
                heads[k] = i
                continue
            ri, rh = find(i), find(h)
            if ri == rh:
                continue
            ch, ci = cubes[h], cubes[i]  # both sorted, unique
            inter = len(np.intersect1d(ch, ci, assume_unique=True))
            jac = inter / (len(ch) + len(ci) - inter)
            verified += 1
            if jac >= JTHR:
                parent[ri] = rh
                joined += 1
        print(f"band {band} verified={verified} joined={joined} {time.time()-t0:.0f}s", flush=True)

    roots = np.array([find(i) for i in range(n)])
    # representative: most followers, then most recent
    order = np.lexsort((-upd, -foll, roots))
    first = np.ones(n, dtype=bool)
    first[1:] = roots[order][1:] != roots[order][:-1]
    keep = np.sort(order[first])
    sizes = np.bincount(roots)
    sizes = sizes[sizes > 0]
    np.save(f"{D}/keep_dedup.npy", keep)
    out = {
        "cubes_in": n, "jaccard_thr": JTHR, "kept": int(len(keep)),
        "clusters_size_gt1": int((sizes > 1).sum()),
        "largest_clusters": sorted(sizes.tolist(), reverse=True)[:10],
        "kept_with_ge1_follower": int((foll[keep] >= 1).sum()),
        "lsh_verified_pairs": verified, "seconds": round(time.time() - t0),
    }
    json.dump(out, open(f"{D}/dedupe.json", "w"), indent=1)
    print(json.dumps(out))


def graph(arm):
    t0 = time.time()
    cubes, foll, _ = load()
    keep = np.load(f"{D}/keep_dedup.npy")
    if arm == "followed":
        keep = keep[foll[keep] >= 1]
    elif arm != "dedup":
        raise SystemExit(f"unknown arm {arm}")
    rows = np.concatenate([np.full(len(cubes[i]), j, dtype=np.int32) for j, i in enumerate(keep)])
    cols = np.concatenate([cubes[i] for i in keep]).astype(np.int32)
    del cubes
    N = len(keep)
    X = sp.csr_matrix((np.ones(len(rows), dtype=np.float32), (rows, cols)), shape=(N, NCARD))
    XT = X.T.tocsr()
    cnt = np.asarray(X.sum(axis=0)).ravel()
    print(f"{arm}: N={N} nnz={X.nnz} {time.time()-t0:.0f}s", flush=True)

    p = cnt / N
    logp = np.log(np.maximum(p, 1e-12))
    part = np.full((NCARD, K), -1, dtype=np.int32)
    npmi = np.zeros((NCARD, K), dtype=np.float16)
    coc = np.zeros((NCARD, K), dtype=np.int32)
    for s in range(0, NCARD, BLOCK):
        e = min(s + BLOCK, NCARD)
        C = (XT[s:e] @ X).toarray()  # (e-s) x NCARD co-counts
        for r_ in range(e - s):
            a_ = s + r_
            if cnt[a_] < MINCO:
                continue
            c = C[r_]
            c[a_] = 0
            ok = c >= MINCO
            if not ok.any():
                continue
            idx = np.nonzero(ok)[0]
            pab = c[idx] / N
            v = (np.log(pab) - logp[a_] - logp[idx]) / -np.log(pab)
            top = np.argsort(-v)[:K]
            m = len(top)
            part[a_, :m] = idx[top]
            npmi[a_, :m] = v[top]
            coc[a_, :m] = c[idx[top]]
        if (s // BLOCK) % 8 == 0:
            print(f"  block {s}/{NCARD} {time.time()-t0:.0f}s", flush=True)
    np.savez_compressed(f"{D}/graph_{arm}.npz", partners=part, npmi=npmi, cocount=coc, count=cnt.astype(np.int32), N=N)
    out = {"arm": arm, "N": int(N), "cards_with_partners": int((part[:, 0] >= 0).sum()),
           "K": K, "minco": MINCO, "seconds": round(time.time() - t0)}
    json.dump(out, open(f"{D}/graph_{arm}.json", "w"), indent=1)
    print(json.dumps(out))


if __name__ == "__main__":
    if sys.argv[1] == "dedupe":
        dedupe()
    else:
        graph(sys.argv[2])

"""Per kept (dedup) cube: half label and set-cube flag -> split.npz, split.json.

half   : 0/1 from a seed-0 permutation (graph built on one half, scored on the other)
setfrac: max over sets of (cube cards printed in that set) / cube size,
         sets of type expansion/core/draft_innovation/funny/masters
setcube: setfrac >= SETTHR  (a cube drawn mostly from one set)
"""
import gzip
import json
import collections

import numpy as np
import scipy.sparse as sp

D = "rl/artifacts/cube_v1"
NCARD = 39290
SETTHR = 0.6
TYPES = {"expansion", "core", "draft_innovation", "funny", "masters"}

imap = json.load(open(f"{D}/indexToOracleMap.json", encoding="utf-8"))
o2idx = collections.defaultdict(list)
for k, v in imap.items():
    o2idx[v].append(int(k))
setid, rows, cols = {}, [], []
with gzip.open(f"{D}/printings.jsonl.gz", "rt", encoding="utf-8") as f:
    for line in f:
        p = json.loads(line)
        for s, (r, t) in p["sets"].items():
            if t in TYPES:
                j = setid.setdefault(s, len(setid))
                for i in o2idx.get(p["oracle_id"], []):
                    rows.append(i)
                    cols.append(j)
M = sp.csr_matrix((np.ones(len(rows), np.float32), (rows, cols)), shape=(NCARD, len(setid)))
M.data[:] = 1
# drop catch-all reprint sets (The List, Mystery Booster): > 1000 cards
big = np.asarray(M.sum(0)).ravel() > 1000
M = M[:, np.nonzero(~big)[0]]
setid = {s: k for s, k in ((s, i) for s, i in setid.items())}
kept_cols = np.nonzero(~big)[0]
setid = {s: int(np.searchsorted(kept_cols, i)) for s, i in setid.items() if not big[i]}

keep = set(np.load(f"{D}/keep_dedup.npy").tolist())
r, c, j = [], [], 0
with gzip.open(f"{D}/cubes.jsonl.gz", "rt", encoding="utf-8") as f:
    for i, line in enumerate(f):
        if i in keep:
            cc = json.loads(line)["c"]
            r.extend([j] * len(cc))
            c.extend(cc)
            j += 1
X = sp.csr_matrix((np.ones(len(r), np.float32), (r, c)), shape=(j, NCARD))
size = np.asarray(X.sum(1)).ravel()
per_set = (X @ M).toarray() if j * len(setid) < 4e8 else None
if per_set is None:
    raise SystemExit("too large for dense cube x set")
best = per_set.argmax(1)
setfrac = per_set.max(1) / size
setcube = setfrac >= SETTHR
half = np.zeros(j, np.int8)
half[np.random.default_rng(0).permutation(j)[: j // 2]] = 1
np.savez(f"{D}/split.npz", half=half, setcube=setcube, setfrac=setfrac.astype(np.float32))
inv = {v: k for k, v in setid.items()}
top = collections.Counter(inv[b] for b, s in zip(best, setcube) if s).most_common(12)
out = {"cubes": int(j), "sets": len(setid), "dropped_catchall_sets": int(big.sum()), "setthr": SETTHR, "setcubes": int(setcube.sum()),
       "setfrac_p10_p50_p90": [round(float(np.quantile(setfrac, q)), 3) for q in (.1, .5, .9)],
       "half1": int(half.sum()), "top_setcube_sets": top}
json.dump(out, open(f"{D}/split.json", "w"), indent=1)
print(json.dumps(out))

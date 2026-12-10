"""Explain a built cube: archetype clusters from its synergy links, and
known combos from Commander Spellbook.

  python -I rl/cube/explain.py BUILD_BASENAME   (e.g. build_s96__s96_s7)
  -> <BUILD_BASENAME>_explain.json

Archetypes: label propagation (seeded, 30 rounds) on the cube's in-cube
partner graph (graph_style_s96_z top-50, symmetric). Clusters >= 8 cards
are reported with colour mix, hubs (most in-cluster partners) and the
strongest in-cluster pairs (highest z).
Combos: POST the 360 names to Commander Spellbook find-my-combos; keep
combos fully included in the cube.
"""
import collections
import gzip
import json
import sys
import urllib.request

import numpy as np

D = "rl/artifacts/cube_v1"
base = sys.argv[1]
names = [l.strip() for l in open(f"{D}/{base}.txt", encoding="utf-8") if l.strip() and not l.startswith("#")]
meta = {}
for l in gzip.open(f"{D}/oracle_min.jsonl.gz", "rt", encoding="utf-8"):
    c = json.loads(l)
    meta.setdefault(c["name"], c)
imap = json.load(open(f"{D}/indexToOracleMap.json", encoding="utf-8"))
o2i = {}
for k, v in imap.items():
    o2i.setdefault(v, int(k))
idx = [o2i.get(meta[n]["oracle_id"], -1) for n in names]
pos = {i: k for k, i in enumerate(idx) if i >= 0}
g = dict(np.load(f"{D}/graph_style_s96_z.npz"))
n = len(names)
A = np.zeros((n, n), np.float32)
for k, i in enumerate(idx):
    if i < 0:
        continue
    for j, v in zip(g["partners"][i], g["npmi"][i]):
        j = int(j)
        if j in pos and v > 0:
            A[k, pos[j]] = A[pos[j], k] = max(A[k, pos[j]], float(v))

rng = np.random.default_rng(0)
lab = np.arange(n)
for _ in range(30):
    for k in rng.permutation(n):
        nb = np.nonzero(A[k])[0]
        if len(nb):
            w = collections.Counter()
            for j in nb:
                w[lab[j]] += A[k, j]
            lab[k] = max(w.items(), key=lambda x: (x[1], -x[0]))[0]

clusters = []
for L, members in sorted(collections.Counter(lab).items(), key=lambda x: -x[1]):
    if members < 8:
        continue
    m = np.nonzero(lab == L)[0]
    sub = A[np.ix_(m, m)]
    deg = (sub > 0).sum(1)
    cols = collections.Counter(c for k in m for c in meta[names[k]]["color_identity"])
    pairs = sorted(((sub[a, b], a, b) for a in range(len(m)) for b in range(a + 1, len(m)) if sub[a, b] > 0), reverse=True)[:4]
    clusters.append({"size": int(len(m)), "colours": dict(cols.most_common()),
                     "hubs": [names[m[h]] for h in np.argsort(-deg)[:6]],
                     "top_pairs": [[names[m[a]], names[m[b]]] for _, a, b in pairs]})

combos, err = [], None
try:
    body = json.dumps({"main": [{"card": x} for x in names], "commanders": []}).encode()
    req = urllib.request.Request("https://backend.commanderspellbook.com/find-my-combos",
                                 data=body, headers={"Content-Type": "application/json",
                                                     "User-Agent": "cube-research-client/0.1"})
    with urllib.request.urlopen(req, timeout=90) as r:
        res = json.load(r)
    res = res.get("results", res)
    for c in res.get("included", []):
        combos.append({"cards": [u["card"]["name"] for u in c.get("uses", [])],
                       "produces": [p["feature"]["name"] for p in c.get("produces", [])][:4]})
except Exception as e:  # recorded, not hidden
    err = repr(e)[:200]

out = {"build": base, "edges": int((A > 0).sum() // 2), "clusters": clusters,
       "combos_included": combos, "combo_error": err}
json.dump(out, open(f"{D}/{base}_explain.json", "w", encoding="utf-8"), indent=1)
print(json.dumps({"edges": out["edges"], "clusters": [(c["size"], list(c["colours"])[:3], c["hubs"][:3]) for c in clusters],
                  "combos": len(combos), "err": err}, ensure_ascii=False))
for c in combos[:12]:
    print("COMBO", " + ".join(c["cards"]), "->", "; ".join(c["produces"][:2]))

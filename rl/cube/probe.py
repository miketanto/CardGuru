"""Sanity probes over graph_dedup / graph_followed -> probe.json.

Pre-registered expectations (written before the graph existed):
  Reanimate          -> Entomb / Exhume / Animate Dead / big reanimation targets
  Goblin Bombardment -> token makers / sacrifice payoffs
  Arcbound Ravager   -> artifact synergies (artifact lands, Atog-likes, modular)
  Abrade, Lightning Bolt -> generic staples: low top NPMI, colour-mates only
Arm agreement: top-20 overlap between dedup and followed for cards in
>= 100 cubes of both arms.
"""
import gzip
import json
import sys

import numpy as np

D = "rl/artifacts/cube_v1"
ARMS = (sys.argv[1] if len(sys.argv) > 1 else "dedup,followed").split(",")
PROBES = sys.argv[2:] or ["Reanimate", "Goblin Bombardment", "Arcbound Ravager",
                          "Abrade", "Lightning Bolt"]

oname = {}
with gzip.open(f"{D}/oracle_min.jsonl.gz", "rt", encoding="utf-8") as f:
    for line in f:
        c = json.loads(line)
        oname[c["oracle_id"]] = c["name"]
imap = json.load(open(f"{D}/indexToOracleMap.json", encoding="utf-8"))
name = {int(k): oname.get(v, v) for k, v in imap.items()}
byname = {}
for i, nm in name.items():
    byname.setdefault(nm, i)

# materialise: NpzFile re-decompresses on every key access
G = {a: dict(np.load(f"{D}/graph_{a}.npz")) for a in ARMS}
out = {"probes": {}}
for p in PROBES:
    i = byname.get(p)
    if i is None:
        out["probes"][p] = "not found"
        continue
    row = {}
    for a, g in G.items():
        part, v = g["partners"][i], g["npmi"][i]
        row[a] = {"count": int(g["count"][i]),
                  "top8": [(name[int(j)], round(float(x), 3)) for j, x in zip(part[:8], v[:8]) if j >= 0]}
    out["probes"][p] = row

d, f_ = G[ARMS[0]], G[ARMS[1]]
mask = (d["count"] >= 100) & (f_["count"] >= 100) & (d["partners"][:, 19] >= 0) & (f_["partners"][:, 19] >= 0)
ov = [len(set(d["partners"][i, :20]) & set(f_["partners"][i, :20])) / 20 for i in np.nonzero(mask)[0]]
out["arm_agreement_top20"] = {"cards": len(ov), "mean": round(float(np.mean(ov)), 3) if ov else None,
                              "p10_p50_p90": [round(float(np.quantile(ov, q)), 3) for q in (.1, .5, .9)] if ov else None}
out["N"] = {a: int(g["N"]) for a, g in G.items()}
json.dump(out, open(f"{D}/probe_{'_'.join(ARMS)}.json", "w"), indent=1)
print(json.dumps(out, indent=1))

"""Share of in-cube synergy edges whose two cards share an expansion/core/draft_innovation set (build_s0)."""
import gzip, json, numpy as np
D = "rl/artifacts/cube_v1"
meta = {}; sets = {}
for l in gzip.open(f"{D}/oracle_min.jsonl.gz", "rt", encoding="utf-8"):
    c = json.loads(l); meta.setdefault(c["name"], c["oracle_id"])
for l in gzip.open(f"{D}/printings.jsonl.gz", "rt", encoding="utf-8"):
    p = json.loads(l); sets[p["oracle_id"]] = {s for s, (r, t) in p["sets"].items() if t in ("expansion", "core", "draft_innovation")}
imap = json.load(open(f"{D}/indexToOracleMap.json", encoding="utf-8"))
o2i = {}
[o2i.setdefault(v, int(k)) for k, v in imap.items()]
g = dict(np.load(f"{D}/graph_style_s96_z.npz"))
names = [l.strip() for l in open(f"{D}/build_s0.txt", encoding="utf-8") if l.strip() and not l.startswith("#")]
ids = [o2i[meta[n]] for n in names]; pos = set(ids); oid = {o2i[meta[n]]: meta[n] for n in names}
same = tot = 0
for i in ids:
    for j in g["partners"][i]:
        j = int(j)
        if j in pos and j != i:
            tot += 1; same += bool(sets[oid[i]] & sets[oid[j]])
# graph-wide baseline: random collection pairs sharing a set
rng = np.random.default_rng(0); L = list(oid)
rb = np.mean([bool(sets[oid[a]] & sets[oid[b]]) for a, b in rng.choice(L, (5000, 2))])
print(json.dumps({"cube_cards": len(ids), "in_cube_edges": tot, "same_set_share": round(same / tot, 3), "random_pair_same_set": round(float(rb), 3)}))

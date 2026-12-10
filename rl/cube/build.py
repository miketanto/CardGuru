"""Build a cube from a card collection using the style-adjusted graph.

  python -I rl/cube/build.py SEED [LAMBDA]
    -> build_s<SEED>.json (numbers) and build_s<SEED>.txt (the cube list)

Collection: SEED-sampled 1000 cards with a paper printing in an
expansion / core / draft_innovation set released in the 3 years before
2026-12-10. Basic lands excluded.

Power (style-conditional): p(card | style) maximised over styles with
>= 2000 cubes, i.e. "how often a cube of the style that best suits this
card includes it". Cards with no cube data get power 0.

Selection: greedy, 360 cards, quotas W/U/B/R/G 50 each, multicolour 50,
colourless non-land 30, non-basic land 30 (unfilled quota spills to the
best remaining cards). Objective per pick:
    z(power) + LAMBDA * number of picked cards among its top-50 partners
(graph_style_s96_z: 96 style clusters, z-score vs style-expected co-count).

Arms reported: random (same quotas, 20 draws), power-only (LAMBDA=0),
power+synergy (LAMBDA). Counter: in-cube partner edges per card.
"""
import gzip
import json
import sys

import numpy as np

D = "rl/artifacts/cube_v1"
CUTOFF = "2023-12-10"
SET_TYPES = {"expansion", "core", "draft_innovation"}
QUOTA = {"W": 50, "U": 50, "B": 50, "R": 50, "G": 50, "M": 50, "C": 30, "L": 30}
SIZE = sum(QUOTA.values())


def load_cards():
    meta = {}
    with gzip.open(f"{D}/oracle_min.jsonl.gz", "rt", encoding="utf-8") as f:
        for line in f:
            c = json.loads(line)
            meta[c["oracle_id"]] = c
    imap = json.load(open(f"{D}/indexToOracleMap.json", encoding="utf-8"))
    o2i = {}
    for k, v in imap.items():
        o2i.setdefault(v, int(k))
    return meta, o2i


def bucket(m):
    t = m["type_line"]
    if "Land" in t and "//" not in t:
        return "L"
    ci = m["color_identity"]
    if len(ci) == 0:
        return "C"
    if len(ci) > 1:
        return "M"
    return ci[0]


def main():
    seed = int(sys.argv[1])
    lam = float(sys.argv[2]) if len(sys.argv) > 2 else 0.3
    btag = sys.argv[3] if len(sys.argv) > 3 else "s96"   # graph the builder uses
    etag = sys.argv[4] if len(sys.argv) > 4 else btag    # graph the cube is scored on
    xset = len(sys.argv) > 5 and sys.argv[5] == "xset"   # objective counts cross-set edges only
    meta, o2i = load_cards()

    pool, csets = [], {}
    with gzip.open(f"{D}/printings.jsonl.gz", "rt", encoding="utf-8") as f:
        for line in f:
            p = json.loads(line)
            if any(r >= CUTOFF and st in SET_TYPES for r, st in p["sets"].values()):
                m = meta.get(p["oracle_id"])
                if m and "Basic Land" not in m["type_line"] and "Token" not in m["type_line"]:
                    pool.append(p["oracle_id"])
                    csets[p["oracle_id"]] = {k for k, (r, t) in p["sets"].items() if t in SET_TYPES}
    pool.sort()
    rng = np.random.default_rng(seed)
    coll = list(rng.choice(pool, 1000, replace=False))

    st = dict(np.load(f"{D}/style_{btag}.npz"))
    g = dict(np.load(f"{D}/graph_style_{btag}_z.npz"))
    ge = dict(np.load(f"{D}/graph_style_{etag}_z.npz"))
    big = st["Ns"] >= 0.01 * st["Ns"].sum()  # styles with >= 1 % of cubes
    pstyle = st["Cs"][:, big] / st["Ns"][big]
    powr_all = pstyle.max(axis=1)

    idx = [o2i.get(o, -1) for o in coll]
    powr = np.array([powr_all[i] if i >= 0 else 0.0 for i in idx])
    z = (powr - powr.mean()) / (powr.std() + 1e-9)
    buck = [bucket(meta[o]) for o in coll]
    pos = {i: k for k, i in enumerate(idx) if i >= 0}

    # symmetric in-collection synergy weights from top-50 partners
    def adj(gr):
        A = np.zeros((1000, 1000), np.float32)
        for k, i in enumerate(idx):
            if i < 0:
                continue
            for j, v in zip(gr["partners"][i], gr["npmi"][i]):
                if j >= 0 and v > 0 and int(j) in pos:
                    kk = pos[int(j)]
                    A[k, kk] = A[kk, k] = 1.0  # edge = in top-50 z partners
        return A
    W, We = adj(g), adj(ge)
    same = np.array([[bool(csets[a] & csets[b]) for b in coll] for a in coll])
    if xset:
        W = W * ~same

    TRACE = {}

    def greedy(lmb):
        left = dict(QUOTA)
        chosen, gain = [], np.zeros(1000)
        avail = np.ones(1000, bool)
        while len(chosen) < SIZE and avail.any():
            obj = z + lmb * gain
            ok = avail & np.array([left[b] > 0 for b in buck])
            if not ok.any():
                ok = avail  # spill
            k = int(np.argmax(np.where(ok, obj, -np.inf)))
            chosen.append(k)
            TRACE.setdefault(lmb, []).append((k, float(z[k]), int(gain[k])))
            avail[k] = False
            left[buck[k]] -= 1
            gain += W[k]
        return chosen

    def rand_quota(r):
        left = dict(QUOTA)
        chosen = []
        for k in r.permutation(1000):
            if left[buck[k]] > 0:
                chosen.append(k)
                left[buck[k]] -= 1
        rest = [k for k in r.permutation(1000) if k not in set(chosen)]
        return chosen + rest[:SIZE - len(chosen)]

    def stats(ch):
        ch = list(ch)
        sub = We[np.ix_(ch, ch)] > 0  # scored on the eval graph
        deg = sub.sum(1)
        ss = same[np.ix_(ch, ch)][sub]
        cm = [meta[coll[k]]["cmc"] or 0 for k in ch if buck[k] != "L"]
        return {"edges_per_card": round(float(deg.mean()), 3),
                "same_set_share": round(float(ss.mean()), 3) if ss.size else None,
                "xset_edges_per_card": round(float((sub & ~same[np.ix_(ch, ch)]).sum(1).mean()), 3),
                "cards_with_ge3_partners": int((deg >= 3).sum()),
                "mean_power": round(float(powr[ch].mean()), 4),
                "no_cube_data": int(sum(1 for k in ch if idx[k] < 0)),
                "buckets": {b: sum(1 for k in ch if buck[k] == b) for b in QUOTA},
                "mean_cmc_nonland": round(float(np.mean(cm)), 2),
                "cmc_hist": np.bincount(np.minimum(np.asarray(cm, int), 7), minlength=8).tolist()}

    rr = np.random.default_rng(1000 + seed)
    rnd = [stats(rand_quota(rr)) for _ in range(20)]
    p0, ps = greedy(0.0), greedy(lam)
    out = {
        "seed": seed, "lambda": lam, "build_graph": btag + ("+xset" if xset else ""), "eval_graph": etag, "pool_recent_cards": len(pool),
        "collection_with_cube_data": int(sum(1 for i in idx if i >= 0)),
        "collection_buckets": {b: buck.count(b) for b in QUOTA},
        "random_edges_per_card_mean_sd": [round(float(np.mean([r["edges_per_card"] for r in rnd])), 3),
                                          round(float(np.std([r["edges_per_card"] for r in rnd])), 3)],
        "random_same_set_share": round(float(np.mean([r["same_set_share"] for r in rnd])), 3),
        "random_mean_power": round(float(np.mean([r["mean_power"] for r in rnd])), 4),
        "power_only": stats(p0), "power_synergy": stats(ps),
        "overlap_power_only_vs_synergy": len(set(p0) & set(ps)),
    }

    out["trace"] = [[meta[coll[k]]["name"], buck[k], round(zz, 2), gg] for k, zz, gg in TRACE[lam]]

    # packages: hubs with most in-cube partners
    sub = W[np.ix_(ps, ps)]
    deg = (sub > 0).sum(1)
    hubs = []
    for h in np.argsort(-deg)[:10]:
        nb = np.argsort(-sub[h])[:6]
        hubs.append([meta[coll[ps[h]]]["name"], [meta[coll[ps[n]]]["name"] for n in nb if sub[h, n] > 0]])
    out["hubs"] = hubs

    # buy list: cards outside the collection, gain = sum of lift to cube cards
    inv = {v: k for k, v in o2i.items()}
    gainb = {}
    for k in ps:
        i = idx[k]
        if i < 0:
            continue
        for j, v in zip(g["partners"][i], g["npmi"][i]):
            j = int(j)
            if j >= 0 and v > 0 and j not in pos:
                gainb[j] = gainb.get(j, 0.0) + float(v)
    buys = []
    for j, gv in sorted(gainb.items(), key=lambda x: -x[1])[:400]:
        m = meta.get(inv.get(j))
        if not m or not m.get("usd"):
            continue
        usd = float(m["usd"])
        buys.append((gv / max(usd, 0.25), m["name"], usd, round(gv, 2)))
    buys.sort(reverse=True)
    out["buy_top15"] = [{"name": n, "usd": u, "gain": gv} for _, n, u, gv in buys[:15]]

    json.dump(out, open(f"{D}/build_{btag}{'_xset' if xset else ''}__{etag}_s{seed}.json", "w"), indent=1)
    with open(f"{D}/build_{btag}{'_xset' if xset else ''}__{etag}_s{seed}.txt", "w", encoding="utf-8") as f:
        for b in QUOTA:
            f.write(f"# {b}\n")
            for k in ps:
                if buck[k] == b:
                    f.write(meta[coll[k]]["name"] + "\n")
    print(json.dumps({k: v for k, v in out.items() if k not in ("hubs", "buy_top15")}, indent=1))
    for h in hubs:
        print("HUB", h[0], "->", "; ".join(h[1]))
    for b in out["buy_top15"]:
        print("BUY", b)


if __name__ == "__main__":
    main()

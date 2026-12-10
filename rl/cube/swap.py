"""Swap test (CUBE-BUILDER-PLAN §4b): does an embedding-similar stand-in
keep the replaced card's partners?

  python -I rl/cube/swap.py [NSWAP]   -> swap.json

Truth graph: graph_style_s96_h1_z (half 1). Real cubes: half 1, not set
cubes, 300..600 cards. Slot x: a card with >= 3 truth partners inside the
cube; its top (<= 5) in-cube partners P_x. Stand-in y must match colour
identity, main type, |cmc diff| <= 1, not be in the cube, be in the v8
embedder and have truth partners.

Arms
  emb     : max cosine to x in card_emb_v8
  random  : uniform among eligible
  ceiling : most h0-graph (other half) partners inside the cube
  hybrid  : top-20 by cosine, then most h0-graph partners inside the cube
Metric: retention = |P_x ∩ top-50 truth partners of y| / |P_x|;
success = retention >= 0.4. Wilson 95 % intervals.
"""
import gzip
import json
import math
import sys

import numpy as np
import torch

D = "rl/artifacts/cube_v1"
NSWAP = int(sys.argv[1]) if len(sys.argv) > 1 else 600
TYPES = ["Land", "Creature", "Planeswalker", "Instant", "Sorcery", "Artifact", "Enchantment", "Battle"]


def wilson(k, n, z=1.96):
    if n == 0:
        return [None, None]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(c - h, 3), round(c + h, 3)]


def main():
    rng = np.random.default_rng(0)
    meta = {}
    for l in gzip.open(f"{D}/oracle_min.jsonl.gz", "rt", encoding="utf-8"):
        c = json.loads(l)
        meta[c["oracle_id"]] = c
    imap = json.load(open(f"{D}/indexToOracleMap.json", encoding="utf-8"))
    truth = dict(np.load(f"{D}/graph_style_s96_h1_z.npz"))
    other = dict(np.load(f"{D}/graph_style_s96_h0_z.npz"))
    # torch here is built against numpy 1.x: .numpy() fails, go through a list
    emb = np.array(torch.load("rl/artifacts/card_emb_v8/emb.pt", map_location="cpu").tolist(), dtype=np.float32)
    emb = emb / (np.linalg.norm(emb, axis=1, keepdims=True) + 1e-9)
    names = json.load(open("rl/artifacts/cards_v1/index.json", encoding="utf-8"))["names"]

    # eligible card table (CubeCobra index space)
    info = {}
    for k, o in imap.items():
        i, m = int(k), meta.get(o)
        if not m or truth["partners"][i, 0] < 0:
            continue
        n = m["name"].lower()
        e = names.get(n, names.get(n.split(" // ")[0]))
        if e is None:
            continue
        t = next((T for T in TYPES if T in m["type_line"]), None)
        if t is None:
            continue
        info[i] = ("".join(sorted(m["color_identity"])), t, m["cmc"] or 0, e)
    ids = np.array(sorted(info))
    key = {i: (info[i][0], info[i][1]) for i in ids}
    groups = {}
    for i in ids:
        groups.setdefault(key[i], []).append(i)
    tset = {i: set(truth["partners"][i].tolist()) for i in ids}

    keep = np.load(f"{D}/keep_dedup.npy")
    keepset = set(keep.tolist())
    spl = np.load(f"{D}/split.npz")
    cubes, k = [], -1
    with gzip.open(f"{D}/cubes.jsonl.gz", "rt", encoding="utf-8") as f:
        for i, line in enumerate(f):
            if i not in keepset:
                continue
            k += 1
            if spl["half"][k] == 1 and not spl["setcube"][k]:
                c = json.loads(line)["c"]
                if 300 <= len(c) <= 600:
                    cubes.append(c)
    order = rng.permutation(len(cubes))

    res = {a: [] for a in ("emb", "random", "ceiling", "hybrid")}
    used_cubes = 0
    for ci in order:
        if len(res["emb"]) >= NSWAP:
            break
        C = set(cubes[ci])
        slots = [x for x in cubes[ci] if x in info]
        rng.shuffle(slots)
        took = 0
        for x in slots:
            if took >= 3:
                break
            px = [p for p in truth["partners"][x].tolist() if p in C][:5]
            if len(px) < 3:
                continue
            cmc = info[x][2]
            cand = [y for y in groups[key[x]] if y not in C and abs(info[y][2] - cmc) <= 1]
            if len(cand) < 5:
                continue
            cand = np.array(cand)
            ex = emb[info[x][3]]
            sims = emb[[info[y][3] for y in cand]] @ ex
            ys = {
                "emb": int(cand[np.argmax(sims)]),
                "random": int(rng.choice(cand)),
                "ceiling": int(cand[np.argmax([sum(1 for p in other["partners"][y].tolist() if p in C) for y in cand])]),
            }
            short = cand[np.argsort(-sims)[:20]]  # hybrid: embedding top-20, re-ranked by half-0 partners in cube
            ys["hybrid"] = int(short[np.argmax([sum(1 for p in other["partners"][y].tolist() if p in C) for y in short])])
            for a, y in ys.items():
                res[a].append(len(set(px) & tset[y]) / len(px))
            took += 1
        used_cubes += took > 0

    out = {"swaps": len(res["emb"]), "cubes_used": used_cubes, "success_threshold": 0.4}
    for a, r in res.items():
        r = np.array(r)
        s = int((r >= 0.4).sum())
        out[a] = {"mean_retention": round(float(r.mean()), 3), "success": s,
                  "success_rate": round(s / len(r), 3), "wilson95": wilson(s, len(r))}
    json.dump(out, open(f"{D}/swap.json", "w"), indent=1)
    print(json.dumps(out))


if __name__ == "__main__":
    main()

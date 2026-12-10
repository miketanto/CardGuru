"""Table over build_<btag>__<etag>_s<seed>.json: mean ± sd across seeds."""
import glob, json, re
import numpy as np
D = "rl/artifacts/cube_v1"
rows = {}
for f in glob.glob(f"{D}/build_*__*_s[0-9].json"):
    d = json.load(open(f))
    rows.setdefault((d["build_graph"], d["eval_graph"]), []).append(d)
out = []
for (b, e), ds in sorted(rows.items()):
    def ms(xs): return [round(float(np.mean(xs)), 3), round(float(np.std(xs)), 3)]
    r = {"build": b, "eval": e, "seeds": len(ds),
         "random_edges": ms([d["random_edges_per_card_mean_sd"][0] for d in ds]),
         "random_same_set": ms([d["random_same_set_share"] for d in ds])}
    for a in ("power_only", "power_synergy"):
        r[a + "_edges"] = ms([d[a]["edges_per_card"] for d in ds])
        r[a + "_same_set"] = ms([d[a]["same_set_share"] for d in ds])
        r[a + "_xset"] = ms([d[a].get("xset_edges_per_card", float("nan")) for d in ds])
        r[a + "_power"] = ms([d[a]["mean_power"] for d in ds])
    out.append(r)
json.dump(out, open(f"{D}/heldout_summary.json", "w"), indent=1)
for r in out:
    print(f'{r["build"]:>14} -> {r["eval"]:<14} n={r["seeds"]} edges rnd {r["random_edges"]} pow {r["power_only_edges"]} syn {r["power_synergy_edges"]} | same-set syn {r["power_synergy_same_set"]} | xset pow {r["power_only_xset"]} syn {r["power_synergy_xset"]}')

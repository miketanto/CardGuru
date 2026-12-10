"""Sanity stats over rl/artifacts/cube_v1/cubes.jsonl.gz -> stats.json.

A "real" cube here: 180..1000 decoded cards (drops stubs, test lists and
card-pool dumps). Thresholds are a first cut, recorded in the output.
"""
import collections
import gzip
import json
import statistics
import sys

D = "rl/artifacts/cube_v1"
LO, HI = 180, 1000

oname = {}
with gzip.open(f"{D}/oracle_min.jsonl.gz", "rt", encoding="utf-8") as f:
    for line in f:
        c = json.loads(line)
        oname[c["oracle_id"]] = c["name"]
imap = json.load(open(f"{D}/indexToOracleMap.json", encoding="utf-8"))
names = {int(k): oname.get(v) for k, v in imap.items()}

# fetch.py already keeps only LO..HI cubes; total count lives in its log.
sizes, real_sizes, follows = [], [], []
appear = collections.Counter()
n = real = 0
with gzip.open(f"{D}/cubes.jsonl.gz", "rt", encoding="utf-8") as f:
    for line in f:
        c = json.loads(line)
        n += 1
        k = len(c["c"])
        sizes.append(k)
        real += 1
        real_sizes.append(k)
        follows.append(c["f"])
        appear.update(c["c"])

def q(xs, p):
    xs = sorted(xs)
    return xs[int(p * (len(xs) - 1))] if xs else None

out = {
    "cubes_total": n,
    "real_filter": [LO, HI],
    "cubes_real": real,
    "size_real_median": statistics.median(real_sizes) if real_sizes else None,
    "size_all_p10_p50_p90": [q(sizes, .1), q(sizes, .5), q(sizes, .9)],
    "followers_real_p50_p90_p99": [q(follows, .5), q(follows, .9), q(follows, .99)],
    "real_with_ge1_follower": sum(1 for x in follows if x >= 1),
    "distinct_cards_in_real": len(appear),
    "cards_ge20_cubes": sum(1 for v in appear.values() if v >= 20),
    "cards_ge100_cubes": sum(1 for v in appear.values() if v >= 100),
    "unnamed_indices": sum(1 for o in appear if not names.get(o)),
    "top15": [(names.get(o, o), v) for o, v in appear.most_common(15)],
}
json.dump(out, open(f"{D}/stats.json", "w"), indent=1)
json.dump(out, sys.stdout, indent=1)

"""Stream CubeCobra / Scryfall bulk data from stdin into compact gz JSONL.

Never stores the raw download (C: is nearly full). Usage:

  curl -s <scryfall jsonl.gz> | gunzip | python -I rl/cube/fetch.py scryfall OUT
  curl -s <cubecobra cubes.json> | python -I rl/cube/fetch.py cubes OUT MAP.json

`cubes` decodes card indices with CubeCobra's indexToOracleMap.json
(index -> Scryfall oracle_id; non-UUID values like 'custom-card' dropped).
"""
import collections
import gzip
import json
import shutil
import sys


def scryfall(out):
    n = 0
    with gzip.open(out, "wt", encoding="utf-8") as w:
        for line in sys.stdin.buffer:
            line = line.strip().rstrip(b",")
            if not line or line in (b"[", b"]"):
                continue
            c = json.loads(line)
            if "oracle_id" not in c:
                continue
            w.write(json.dumps({
                "oracle_id": c["oracle_id"],
                "name": c["name"],
                "cmc": c.get("cmc"),
                "type_line": c.get("type_line", ""),
                "color_identity": c.get("color_identity", []),
                "rarity": c.get("rarity"),
                "usd": (c.get("prices") or {}).get("usd"),
                "legal_vintage": (c.get("legalities") or {}).get("vintage"),
            }) + "\n")
            n += 1
    print(f"scryfall cards={n}")


def iter_array(stream, chunk=1 << 20):
    """Yield top-level objects of a JSON array without loading it whole."""
    dec = json.JSONDecoder()
    buf = ""
    started = False
    while True:
        data = stream.read(chunk)
        buf += data
        pos = 0
        while True:
            while pos < len(buf) and buf[pos] in " \t\r\n,":
                pos += 1
            if not started and pos < len(buf) and buf[pos] == "[":
                started = True
                pos += 1
                continue
            if pos < len(buf) and buf[pos] == "]":
                return
            try:
                obj, end = dec.raw_decode(buf, pos)
            except json.JSONDecodeError:
                break
            yield obj
            pos = end
        buf = buf[pos:]
        if not data:
            if buf.strip(" \t\r\n]"):
                raise ValueError(f"trailing data: {buf[:80]!r}")
            return


def printings(out):
    """Per oracle_id: earliest release date, and the paper sets it was
    printed in (set code, released_at, set_type). Reads default-cards JSONL."""
    agg = {}
    for line in sys.stdin.buffer:
        line = line.strip().rstrip(b",")
        if not line or line in (b"[", b"]"):
            continue
        c = json.loads(line)
        o = c.get("oracle_id") or ((c.get("card_faces") or [{}])[0].get("oracle_id"))
        if not o or "paper" not in (c.get("games") or []):
            continue
        a = agg.setdefault(o, {"first": "9999", "sets": {}})
        r = c.get("released_at", "9999")
        a["first"] = min(a["first"], r)
        a["sets"][c["set"]] = [r, c.get("set_type")]
    with gzip.open(out, "wt", encoding="utf-8") as w:
        for o, a in agg.items():
            w.write(json.dumps({"oracle_id": o, **a}, separators=(",", ":")) + "\n")
    print(f"printings oracle_ids={len(agg)}")


LO, HI = 180, 1000  # "real" cube size window, on distinct decoded cards


def cubes(out, map_path):
    # Cards stay as CubeCobra integer indices (decode later with MAP):
    # expanding to 36-char oracle_ids made the output 1.3 GB and filled C:.
    with open(map_path, encoding="utf-8") as f:
        valid = {int(k) for k, v in json.load(f).items() if len(v) == 36}
    n = kept = cards = unknown = 0
    hist = collections.Counter()
    stream = open(sys.stdin.fileno(), "r", encoding="utf-8", closefd=False)
    with gzip.open(out, "wt", encoding="utf-8", compresslevel=9) as w:
        for c in iter_array(stream):
            n += 1
            raw = c.get("cards") or []
            ids = sorted({i for i in raw if i in valid})
            unknown += len(raw) - sum(1 for i in raw if i in valid)
            hist[min(len(ids) // 90, 20) * 90] += 1
            if n % 5000 == 0:
                free = shutil.disk_usage(".").free
                print(f"  cubes={n} kept={kept} free_mb={free >> 20}", flush=True)
                if free < 600 << 20:
                    raise SystemExit("ABORT: <600 MB free on disk")
            if not LO <= len(ids) <= HI:
                continue
            w.write(json.dumps({
                "id": c.get("id"),
                "name": c.get("name"),
                "f": len(c.get("following") or []),
                "u": c.get("date_last_updated"),
                "c": ids,
            }, separators=(",", ":")) + "\n")
            kept += 1
            cards += len(ids)
    print(f"cubes_total={n} kept={kept} cards_kept={cards} unknown_or_custom={unknown}")
    print("size_hist_by90=" + json.dumps(sorted(hist.items())))


if __name__ == "__main__":
    mode, out = sys.argv[1], sys.argv[2]
    if mode == "scryfall":
        scryfall(out)
    elif mode == "printings":
        printings(out)
    elif mode == "cubes":
        cubes(out, sys.argv[3])
    else:
        raise SystemExit(f"unknown mode {mode}")

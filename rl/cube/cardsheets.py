"""Card-image sheets for a built cube: 25 cards per JPEG (9 x 3 grid).

  python -I rl/cube/cardsheets.py BUILD_TXT IMG_CACHE_DIR OUT_DIR

Looks up each card's Scryfall image by oracle_id (/cards/collection, 75 per
request), downloads the 'normal' image once into IMG_CACHE_DIR, and writes
OUT_DIR/<slot>-<n>.jpg plus sheets.json (slot, file, card names in order).
"""
import gzip
import io
import json
import os
import sys
import time
import urllib.request

from PIL import Image

D = "rl/artifacts/cube_v1"
UA = {"User-Agent": "cube-research-client/0.1", "Accept": "application/json"}
CW, CH, GAP, COLS, PER = 366, 510, 24, 9, 25


def post(url, body):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={**UA, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def main():
    txt, cache, out = sys.argv[1:4]
    os.makedirs(cache, exist_ok=True)
    os.makedirs(out, exist_ok=True)
    byname = {}
    for l in gzip.open(f"{D}/oracle_min.jsonl.gz", "rt", encoding="utf-8"):
        c = json.loads(l)
        byname.setdefault(c["name"], c["oracle_id"])
    slots, cur = {}, None
    for l in open(txt, encoding="utf-8"):
        l = l.strip()
        if l.startswith("# "):
            cur = l[2:]
            slots[cur] = []
        elif l:
            slots[cur].append(l)
    oids = [byname[n] for names in slots.values() for n in names]
    img = {}
    for i in range(0, len(oids), 75):
        r = post("https://api.scryfall.com/cards/collection",
                 {"identifiers": [{"oracle_id": o} for o in oids[i:i + 75]]})
        for c in r["data"]:
            u = (c.get("image_uris") or (c.get("card_faces") or [{}])[0].get("image_uris") or {}).get("normal")
            if u:
                img[c["oracle_id"]] = u
        time.sleep(0.15)
    missing = []
    for o in oids:
        p = os.path.join(cache, o + ".jpg")
        if os.path.exists(p):
            continue
        if o not in img:
            missing.append(o)
            continue
        with urllib.request.urlopen(urllib.request.Request(img[o], headers=UA), timeout=60) as r:
            data = r.read()
        Image.open(io.BytesIO(data)).convert("RGB").save(p, quality=90)
        time.sleep(0.08)
    sheets = []
    for slot, names in slots.items():
        chunks = [names[i:i + PER] for i in range(0, len(names), PER)]
        if len(chunks) > 1 and len(chunks[-1]) < 10:  # e.g. 30 -> 15 + 15
            half = (len(names) + 1) // 2
            chunks = [names[:half], names[half:]]
        for k, chunk in enumerate(chunks, 1):
            rows = -(-len(chunk) // COLS)
            W = COLS * CW + (COLS - 1) * GAP
            H = rows * CH + (rows - 1) * GAP
            sheet = Image.new("RGB", (W, H), (246, 243, 236))
            for j, n in enumerate(chunk):
                p = os.path.join(cache, byname[n] + ".jpg")
                if not os.path.exists(p):
                    continue
                im = Image.open(p).resize((CW, CH), Image.LANCZOS)
                sheet.paste(im, ((j % COLS) * (CW + GAP), (j // COLS) * (CH + GAP)))
            f = f"{slot.lower()}-{k}.jpg"
            sheet.save(os.path.join(out, f), quality=82)
            sheets.append({"slot": slot, "part": k, "of": len(chunks), "file": f, "rows": rows, "names": chunk})
    json.dump(sheets, open(os.path.join(out, "sheets.json"), "w", encoding="utf-8"), indent=1)
    print(json.dumps({"cards": len(oids), "images": len(img), "missing": len(missing), "sheets": len(sheets)}))


if __name__ == "__main__":
    main()

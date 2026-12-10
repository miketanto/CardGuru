# Cube builder from a collection — feasibility and plan (2026-12-10)

Goal: given a collection of a few thousand cards, build a cube (~360–540),
using CubeCobra cubes as references and our card embeddings / ability graph
to find stand-ins for cards we lack.

## 1. What was checked (2026-12-10)

| check | result |
|---|---|
| CubeCobra plaintext list `GET /cube/api/cubelist/<id>` | works, no auth (thepaupercube, vintage, LSVCube: 200, 7–9 KB) |
| CubeCobra JSON `GET /cube/api/cubeJSON/<id>` | works; `cards.mainboard[]` with cmc, colors, type_line, rarity, tags |
| owner tags as archetype labels | **not usable as ground truth**: LSVCube 1/515 tagged, vintage 33/540 (mostly "test"/"cut"), pauper 177/450 (mixed: "removal", "ETB", update notes) |
| bulk discovery of thousands of cube ids | **not checked** — open item |
| our card embeddings (`rl/cardemb/`, `CARDEMB-RESEARCH.md`) | measure *mechanical similarity*, not synergy. Seed-to-seed top-10 overlap 0.369 (v6) — single-model nearest neighbours are unstable |
| our graph (`research/scripts/m2_graph_emit.py`) | oracle-derived *ability* graph built for rules retrieval; contains no card-to-card interaction edges |
| artifacts on disk | `rl/artifacts/card_emb_v1..v8` are **deleted in the working tree** (uncommitted). Recover with `git checkout -- rl/artifacts/card_emb_v*` before using them |

## 2. Answer to "will semantic search + graph find the interactions?"

Partly, and not the part that matters most.

- **Similarity ("do I have something like X?")** — yes, this is what the
  embeddings are for. Caveat: use a seed-averaged space and accept a
  constrained shortlist (same colour, ±1 cmc, same role), not the single
  nearest neighbour.
- **Interaction ("A makes B good")** — the embeddings do not encode it, and
  the graph has no interaction edges yet. Deriving them means a
  produces/consumes matcher over the ability graph (makes tokens ↔
  sacrifices creatures; self-mill ↔ reanimate). Doable, heuristic, the
  largest new piece of work.
- **Cheaper interaction signal:** co-occurrence across many cubes (PMI over
  a card × cube matrix). Cards that cube designers repeatedly put together
  form archetype packages. This needs many cubes (hundreds+), hence the
  discovery question in §1.
- **Combos:** an external combo database (e.g. Commander Spellbook) is
  likelier to be correct than anything derived. Not checked.

## 3. Pipeline

1. Ingest collection → join to Scryfall oracle (`research/scripts/join_scryfall.py`).
2. Scrape N reference cubes → card × cube matrix.
3. Profile each reference cube: colour balance, curve, type mix, removal
   density, archetype packages (communities in the PMI graph).
4. Map each reference slot to the collection: exact card → else
   constrained embedding neighbour → else graph role match.
5. Score coverage per archetype package (a package survives only if its
   key enablers/payoffs are covered).
6. Balance with a constraint fill (colours, curve, removal count, packages).

## 4. How we know it works (pre-registered)

- **Reconstruction test:** hold one real cube out of the scrape; give the
  tool collection = that cube ∪ 2,000 random cards. Metric: fraction of the
  held-out cube recovered. Random baseline ≈ cube_size / collection_size.
- **Substitution test:** delete 20 % of a held-out cube; metric: share of
  chosen substitutes that appear in *other* cubes alongside the remaining
  80 % (co-occurrence agreement), with Wilson intervals over ≥100 slots.
- Step 4's embedding substitution cannot change step 3's profiles; a
  profile shift from it is a bug.

## 5. Open, in order

1. Find how to list many cube ids (search endpoint / data export).
2. Recover the embedding artifacts.
3. Build steps 1–3 and the reconstruction test before any interaction work.

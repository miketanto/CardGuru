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

## 4b. Swap test — does a "similar" card keep the synergy? (designed 2026-12-10)

Question: after the pairwise (PMI) graph exists, if card x in a cube is
replaced by an embedding-similar card y, does y keep x's partnerships?

Setup: PMI graph from the scraped cubes **minus** held-out cube C. For each
x in C with ≥ 20 cube appearances, pick y = best embedding neighbour under
the step-4 constraints (same colour identity, |Δcmc| ≤ 1, same card type),
y ∉ C, y also with ≥ 20 appearances (so its PMI is measurable).

Per-swap behaviour counters:
- **partner retention** — of x's top-5 PMI partners inside C\{x}, how many
  are in y's top-20 partners overall.
- **synergy ratio** — mean PMI(y, C\{x}) / mean PMI(x, C\{x}).

Arms (same slots, same constraints):
1. embedding neighbour (the method)
2. random card meeting the constraints (floor)
3. best-PMI card meeting the constraints (ceiling: what co-occurrence alone picks)

Read-out: share of swaps with retention ≥ 2/5, Wilson 95 %, ≥ 100 swaps
per arm. The method is useful only if arm 1 beats arm 2 by more than the
interval width; if arm 3 ≈ arm 1, embeddings add nothing over PMI for
cards that have PMI.

Pre-registered: colour balance and curve of C cannot move beyond the
constraint tolerance under any arm; if they do, the swap code is wrong.

Cannot support: (a) anything about cards with < 20 cube appearances —
exactly the obscure collection cards where embeddings matter most;
(b) "fun". Co-occurrence measures what designers chose, not what plays
well. A play-quality check would need drafting/playtests (or the XMage
agents, which are not strong enough to judge yet).

## 4c. Objective for the real build

Collection-only first; buying is a ranked list, not part of the build.
Score a candidate cube by archetype packages covered (§3 step 5) subject
to colour/curve balance. Buy list = missing cards ranked by packages
completed per dollar (Scryfall `prices.usd`), so "buy 6 cards for ~$15,
unlocks reanimator and tokens" is a direct output.

## 4d. Cube discovery — resolved (2026-12-10)

- **Bulk export:** `https://cubecobra-public.s3.amazonaws.com/export/cubes.json`
  — HEAD 200, 489,624,838 B, Last-Modified 2026-11-10 (verified). Written by
  `packages/jobs/src/export_cubes.ts` in dekkerglen/CubeCobra (read by a
  subagent, not by me). Public cubes only. Each entry: `id`, `name`, `cards`
  (integer indices → `export/indexToOracleMap.json`, −1 = unknown),
  `following`, `date_last_updated`. Same job also writes decks/picks exports.
- **Paged search** (`POST /search/getmoresearchitems`) exists, but
  robots.txt disallows `/search` and `/api/` — do not scrape it.
- **Terms caveat:** robots.txt carries `Content-Signal: search=yes,
  ai-train=no, use=reference` (verified). Computing co-occurrence counts for
  a personal cube tool reads as "reference"; training embedding models on
  the export would be "ai-train" and is out. The export's licence is **not
  checked** — read the repo LICENSE/README before downloading.

## 4e. Export downloaded and decoded (2026-12-10)

User decision (2026-12-10): personal use; embedding training on this data
is acceptable to them. CubeCobra code licence is Apache-2.0; the data
export carries no separate licence that we found.

`rl/cube/fetch.py` streams the export (raw file never stored — C: has
~1.4 GB free). Output `rl/artifacts/cube_v1/cubes.jsonl.gz`, 127 MB,
gitignored; counts in `stats.json` and `fetch_cubes.log`.

| quantity | value |
|---|---|
| public cubes in export (2026-11-10) | 234,998 |
| kept, 180–1000 distinct cards | 140,373 (median size 360) |
| cubes < 90 cards (stubs) | 67,540 |
| distinct cards in kept cubes | 37,738 (all named via Scryfall oracle) |
| cards in ≥ 20 cubes / ≥ 100 cubes | 34,537 / 32,017 |
| kept cubes with ≥ 1 follower | 19,862 (14 %); follower p99 = 12 |

Consequences:
- §4b caveat (a) mostly dissolves: almost every card has co-occurrence
  data, so PMI covers obscure collection cards too.
- **Confound, not yet handled:** 86 % of kept cubes have zero followers,
  and many are likely forks/copies of popular lists. Duplicates inflate
  PMI for whatever those lists contain. Abrade at #4 (67k cubes, above
  Swords to Plowshares) looks like a template/clone effect. Dedupe
  (near-duplicate Jaccard) before building the graph, and compare against
  a followers ≥ 1 subset.

First-attempt failure, for the record: expanding card indices to 36-char
oracle ids made a 1.3 GB output that filled C: to zero; the truncated file
was deleted. fetch.py now keeps integer indices and aborts below 600 MB free.

## 4f. Dedupe + co-occurrence graph (2026-12-10)

`rl/cube/pmi.py` (MinHash LSH, Jaccard ≥ 0.8, star-verified against the
bucket head) then top-50 NPMI partners per card, co-count ≥ 20.
`rl/cube/probe.py` checks it. Total runtime ~2.5 min. Outputs
`graph_{dedup,followed}.npz` (gitignored, regenerable); counts in
`dedupe.json`, `graph_*.json`, `probe.json`, `pmi_run.log`.

| quantity | value |
|---|---|
| cubes after dedupe | 106,096 of 140,373 (7,275 clusters of size > 1) |
| largest clone clusters | 4,114; 1,094; 708; 640; 613 |
| control arm (dedup, ≥ 1 follower) | 17,842 cubes |
| cards with partners: dedup / followed | 33,711 / 25,172 |
| top-20 partner overlap between arms (12,961 cards, ≥ 100 cubes each) | mean 0.577; p10 0.20, p50 0.65, p90 0.85 |

Probes against the pre-registered expectations in `probe.py`:

| card | expectation | result |
|---|---|---|
| Arcbound Ravager | artifact package | **met** — Steel Overseer, Arcbound Worker, Cranial Plating, Scrap Trawler, KCI |
| Goblin Bombardment | sacrifice / tokens | **met in top 3** (Carrion Feeder, Blood Artist, Mayhem Devil, Zulaport), then Reanimate / Mother of Runes |
| Reanimate | reanimation package | **partial** — Animate Dead, Entomb top 2; then Force of Will, Demonic Tutor, Toxic Deluge |
| Lightning Bolt, Abrade | staples, colour-mates only | met — generic staples, low NPMI for Abrade (≤ 0.33) |

**Finding — the graph mixes two signals.** Raw NPMI captures archetype
packages *and* cube style / power level: Reanimate's partners after the
top 2 are vintage-cube staples (Force of Will, Mother of Runes), which sit
in the same cubes for power reasons, not synergy. Before the graph is used
for packages, that style component has to be factored out (options:
NPMI within cube-style clusters, or remove the top few SVD components of
the cube × card matrix and recompute co-occurrence on the residual).

**Correction to §4e:** I wrote that Abrade at #4 "looks like a
template/clone effect". Dedupe does not support that: Abrade is in 47.6 %
of cubes before dedupe (67,365 / 140,373) and 47.0 % after
(49,872 / 106,096). Its frequency is not explained by J ≥ 0.8 clones.
Cause unknown (looser forks below J 0.8 remain possible).

Cannot support: whether a graph edge means "plays well together". It
means "cube designers put these together", and that includes power-level
grouping.

## 4g. Style-adjusted graph (2026-12-10)

`rl/cube/style.py S`: truncated SVD (24 dims, columns / sqrt(count)) of
the dedup cube × card matrix → spherical k-means into S styles →
expected co-count under style alone E_ab = Σ_s n_as n_bs / N_s. Three
scores saved per run: lift log(C/E), nlift (lift / −log(C/N)), and
z = (C − E)/√E. Runtime ~100 s. Styles are interpretable (S=24 log:
vintage, commander, pauper, old-school, and single-set cubes: LotR,
Ravnica guilds, Lorwyn, Innistrad, Tarkir, Kamigawa, Unfinity, Avatar).

Probe results (top partners; expectation from `probe.py`):

| graph | Reanimate top 6 | Bombardment | Ravager | top-20 overlap with raw dedup |
|---|---|---|---|---|
| raw NPMI (§4f) | Animate Dead, Entomb, Sneak Attack, Mother of Runes, Force of Will, Demonic Tutor | 3/6 sac | artifacts | — |
| S=24 lift | obscure Final Fantasy / Doctor Who cards | obscure set cards | Mirrodin commons | 0.396 |
| S=96 lift | obscure set cards | obscure | off-theme | 0.316 |
| S=96 nlift | Animate Dead + obscure set cards | 3/6 sac | artifacts | 0.438 |
| **S=96 z** | **Animate Dead, Entomb, Exhume, Swords, Necromancy, Dark Ritual** | **6/6 sac** | **artifacts** | 0.493 |

**Regression, recorded:** plain log-lift (the first fix attempted)
made every probe *worse* than raw NPMI — it rewards rare pairs from
single-set cubes the style clusters do not resolve. z-score with 96
styles is the only variant that beats raw NPMI on the probes. That is
five probe cards, a sanity check, not a measured improvement.

Power measure (user asked for an alternative): **style-conditional
inclusion** = max over styles with ≥ 2000 cubes of p(card | style).
A pauper staple scores high in pauper-style cubes instead of being
ranked against vintage power.

## 4h. First build: random 1000-card collection from recent sets (2026-12-10)

`rl/cube/build.py 0 0.3`. Pool: 6,355 cards with a paper printing in an
expansion / core / draft_innovation set released 2023-12-10 … 2026-12-10
(basics excluded). Seed-0 sample of 1,000; **all 1,000 have cube data.**
Cube: 360 cards, quotas 50 per colour, 50 multicolour, 30 colourless,
30 non-basic lands. Output list `build_s0.txt`, numbers `build_s0.json`.

| arm | partner edges / card | cards with ≥ 3 partners | mean power | mean cmc (non-land) |
|---|---|---|---|---|
| random, same quotas (20 draws) | 3.00 ± 0.16 | — | 0.037 | — |
| power only | 4.46 | 258 | 0.094 | 2.89 |
| power + synergy (λ 0.3) | 8.48 | 314 | 0.088 | 3.05 |

216 of 360 cards are shared between the two non-random arms.

**What these numbers cannot support:**
- The edge counts are **in-sample**: the synergy arm optimises the same
  graph it is scored on, so beating random is by construction. A fair
  test builds the graph on half the cubes and scores on the other half.
- **Same-set confound (measured, `sameset.py`):** 92.9 % of the cube's
  2,166 synergy edges join two cards sharing a set, against 12.1 % for
  random collection pairs. For recent cards, "synergy" here is mostly
  "drafted together in that set's cube". The hubs confirm it (Aetherdrift
  vehicles, Duskmourn). Set archetypes are designed to be playable, so
  the cube may still draft well, but it assembles set packages; it does
  not find cross-set interactions.
- The buy list ranks by summed z-score per dollar, which favours $0.10–0.30
  commons from the same sets. Useful as "complete this set package", not
  as "best upgrades".
- Nothing here measures fun.

## 4i. Held-out test and set-cube removal (2026-12-10)

`rl/cube/split.py`: seed-0 halves of the 106,096 dedup cubes; a cube is a
*set cube* if ≥ 60 % of its cards share one expansion/core/draft_innovation/
funny/masters set. Catch-all sets > 1,000 cards are excluded (The List alone
flagged 2,335 ordinary cubes). Result: **3,678 set cubes (3.5 %)**, top
FDN 312, LTR 299, BLB 209, TLA 151, FIN 134.
Graphs: `style.py 96 h0|h1 [noset]` (co-count ≥ 10 on halves).
Builds: `run_heldout.sh` → `heldout_summary.json`; 5 collections (seeds
0–4), λ 0.3, power = max p(card|style) over styles with ≥ 1 % of cubes.

Partner edges per card, scored on the **other half** (mean ± sd over 5 seeds):

| build graph → scoring graph | random | power only | power + synergy |
|---|---|---|---|
| h0 → h1 | 2.81 ± 0.10 | 5.09 ± 0.58 | **6.99 ± 0.72** |
| h0 no-set → h1 | 2.81 ± 0.10 | 4.42 ± 0.43 | 6.76 ± 0.60 |
| h0 no-set → h1 no-set | 2.65 ± 0.09 | 4.41 ± 0.33 | 6.55 ± 0.46 |

Same-set share of those edges:

| config | random | power only | power + synergy |
|---|---|---|---|
| h0 → h1 | 0.899 | 0.874 | 0.900 |
| h0 no-set → h1 | 0.899 | 0.852 | 0.908 |
| h0 no-set → h1 no-set | 0.896 | 0.835 | 0.876 |

Findings:
- **The synergy gain holds out-of-sample.** Picks made with half 0's graph
  have 2.5× random's partner edges on half 1's graph, and +1.9 over
  power-only (≈ 3 sd of the seed spread). §4h's "in-sample" caveat is
  answered: it was not only circular.
- **Removing set cubes does not remove the same-set effect** (pre-
  registered expectation: share drops; it did not, 0.90 → 0.88–0.91).
  Single-set cubes are 3.5 % of cubes; the same-set pairing lives in mixed
  cubes too.
- **Correction to §4h.** I compared 92.9 % same-set edges against 12.1 %
  for *random pairs* and called the builder's cube a set-package assembly.
  The right baseline is edges in a *random cube*: **≈ 90 % same-set**. The
  graph's edges among recent cards are same-set almost regardless of
  selection; the builder does not raise it (0.900 vs 0.899). For recent
  cards, the graph mostly encodes set-mate relations, and that is a
  property of the data, not of the builder.
- Five collections, one λ, one quota scheme. Seed spread is the only
  interval here; no claim about other collections or λ.

Cannot support: whether more partner edges makes a more fun cube.

## 4j. Cross-set objective (2026-12-10)

`build.py SEED 0.3 s96_h0 s96_h1 xset`: the synergy term counts only
partner edges between cards that share no set. Scored on half 1, 5 seeds:

| arm | all edges / card | cross-set edges / card | same-set share |
|---|---|---|---|
| power only | 5.09 ± 0.58 | 0.62 ± 0.14 | 0.874 |
| power + synergy | 6.99 ± 0.72 | 0.69 ± 0.16 | 0.900 |
| power + cross-set synergy | 4.93 ± 0.45 | **0.96 ± 0.19** | 0.803 |

- Cross-set objective raises cross-set edges +0.34 over power-only
  (≈ 2 sd of seed spread) and +0.27 over plain synergy (≈ 1.5 sd). Small,
  and below one cross-set partner per card.
- It costs total edges (4.93, below power-only's 5.09).
- Reading: for recent cards, co-occurrence data supports **about one
  cross-set partner per card at most**. Cross-set interaction discovery
  will not come from cube co-occurrence; that is where the ability graph
  or embeddings would have to contribute (§2).

## 4k. Embeddings restored (2026-12-10)

`git checkout -- 'rl/artifacts/card_emb_v*'` (218 MB; v1–v8 had been
deleted in the working tree, uncommitted). Use **card_emb_v8** — the
accepted embedder (`card_emb_v8/README.md`): `emb.pt` [35478, 128], rows =
`cards_v1` face ids, names via `rl/artifacts/cards_v1/index.json`.
Block layout: text 0:48, ability tree 48:80, readout bag 80:96, printed
96:128; whole-vector cosine = width-weighted mean of slice cosines.

Coverage of the recent-set pool (printing in an expansion/core/
draft_innovation set since 2023-12-10): **5,879 of 6,361 cards (92.4 %)**.
The 7.6 % missing are cards newer than the `cards_v1` pool; stand-in
search cannot cover them.

## 4l. Swap test run (2026-12-10)

`rl/cube/swap.py 600` → `swap.json`. 600 swaps across 200 real cubes
(half 1, not set cubes, 300–600 cards; ≤ 3 slots per cube). Slot x needs
≥ 3 partners inside its cube on the half-1 graph; stand-in y matches
colour identity, main type, |Δcmc| ≤ 1, is outside the cube, and is in
card_emb_v8. Retention = share of x's top (≤ 5) in-cube partners that are
in y's top-50 half-1 partners. Success = retention ≥ 0.4.

| arm | picks y by | mean retention | success | Wilson 95 % |
|---|---|---|---|---|
| random | uniform among eligible | 0.009 | 3 / 600 (0.5 %) | 0.002–0.015 |
| **emb** | max cosine in card_emb_v8 | 0.077 | 57 / 600 (9.5 %) | **0.074–0.121** |
| ceiling | most half-0 partners inside the cube | 0.155 | 108 / 600 (18.0 %) | 0.151–0.213 |

Against the pre-registered read-out (§4b):
- emb beats random by far more than the interval width — **the embedding
  stand-in carries real partner information.**
- ceiling beats emb with disjoint intervals: **for cards that have cube
  data, co-occurrence picks better stand-ins than the embedding** —
  about twice as often.
- Absolute rates are low under this strict metric (top-50 lists, 5
  partners); compare arms, not levels.

Implication for the builder: use co-occurrence first; the embedding is the
fallback for cards with thin cube data. Untested next arm: embedding
shortlist (top-20 cosine) re-ranked by co-occurrence.

**Hybrid arm (run 2026-12-10, same 600 swaps):** top-20 by cosine, then
most half-0 partners in the cube → 108 / 600 = **18.0 % [0.151, 0.213]**,
mean retention 0.152 — the same as the ceiling (18.0 %, 0.155). The
embedding shortlist loses nothing and keeps stand-ins mechanically
similar. This is the stand-in rule the builder should use.

Cannot support: anything about cards absent from cube data or from the
embedder (7.6 % of the recent pool); whether a retained partner list means
the swap plays well.

## Context checkpoint (2026-12-10, end of first cube session)

STATE:   nothing running. Data in rl/artifacts/cube_v1/ (gitignored gz/npz,
         regenerable: fetch.py → pmi.py dedupe → split.py → style.py 96
         [h0|h1] [noset] → build.py SEED λ BUILDTAG EVALTAG). C: has ~2 GB free.
DONE:    §4d–4i above. Held-out synergy gain real (6.99 vs 5.09 vs 2.81);
         same-set share ≈ 0.90 is a property of the graph for recent cards.
OPEN:    1. DONE §4j (cross-set gain small: 0.96 vs 0.62 edges/card)

         2. buy list: rank by binary edges gained per $ on the held-out graph,
            not summed z (§4h caveat)
         3. playtest a built cube (only "fun" check available)
         4. swap test done (§4l): emb 9.5 % vs random 0.5 % vs ceiling 18.0 %;
            hybrid (emb top-20 → co-occurrence) = ceiling, 18.0 %
NEXT:    add a cross-set mask to build.py's W (pairs with csets[a] & csets[b]
         empty) behind an argv flag; run run_heldout.sh's h0→h1 config.
GOTCHAS: never expand card indices to oracle_ids on disk (1.3 GB, filled C:);
         NpzFile re-decompresses per key access — dict(np.load(...));
         sklearn is broken against numpy 2.0.2 here; The List (plst) poisons
         any per-set statistic; halves need co-count ≥ 10 and style cutoff
         ≥ 1 % of cubes.
COMMITS: all pushed through adf5d6b plus this checkpoint.

## 5. Open, in order

1. ~~Find how to list many cube ids~~ → §4d. Next: licence check, then download.
2. Recover the embedding artifacts.
3. Build steps 1–3 and the reconstruction test before any interaction work.

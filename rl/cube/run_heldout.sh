#!/bin/bash
# Held-out test: build on half 0, score on half 1; 5 collections per config.
cd /c/Users/sutanto4/Documents/CardGuru
for cfg in "s96_h0 s96_h1" "s96_h0_noset s96_h1" "s96_h0_noset s96_h1_noset"; do
  for seed in 0 1 2 3 4; do
    python -I rl/cube/build.py $seed 0.3 $cfg > /dev/null 2>&1 || echo "FAIL $cfg $seed"
  done
done
python -I rl/cube/heldout_summary.py

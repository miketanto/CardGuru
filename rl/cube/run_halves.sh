#!/bin/bash
# Graphs for the held-out test: each half, with and without set cubes.
cd /c/Users/sutanto4/Documents/CardGuru
for a in "h0" "h1" "h0 noset" "h1 noset"; do
  python -I rl/cube/style.py 96 $a 2>&1 | tail -1
done
echo done

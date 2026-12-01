#!/usr/bin/env bash
# Follow-up to load.sh: the same equal-delay cells at closely spaced absolute
# rates around the limits load.sh bracketed, to compare the limits of 3, 5
# and 7 signers. Rates are handshakes per second; --mu 100 makes a factor of
# 2.6 mean 260 per second.
#
# usage: load-fine.sh BIN_DIR RESULTS_ROOT KEYS_DIR COMMIT [RUN ...]
# Same host layout as load.sh. Cells that already have a meta.json are
# skipped.
set -u
BIN=${1:?binary directory}
ROOT=${2:?results root}
KEYS=${3:?keys directory}
COMMIT=${4:?commit}
shift 4
RUNS=${*:-run1 run2}

for run in $RUNS; do
  D="$ROOT/2026-11-29-signer-load/$run"
  fine() {
    python3 experiments/run_procs.py sweep "$@" --stage fine --mu 100 --delays 5 --bin "$BIN" --out "$D" --keys "$KEYS" \
      --commit "$COMMIT" --signer-cpus 0,1,2,3,4,5,6 --server-cpus 8-11,24-27 --client-cpus 12-15,28-31
  }
  echo "== $run fine $(date +%T)"
  fine --configs rsa:3:3 --policies fastest --factors 2.5,2.6,2.7,2.8
  fine --configs rsa:3:5 --policies load --factors 4.1,4.25,4.4,4.55
  fine --configs rsa:3:7 --policies load --factors 5.6,5.9,6.2,6.5,6.8
done
echo "== load-fine finished $(date +%T)"

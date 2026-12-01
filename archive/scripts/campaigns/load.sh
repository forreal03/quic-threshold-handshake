#!/usr/bin/env bash
# Signer-load measurements of 2026-11-29: how many handshakes per second the
# signers sustain under each selection policy as their number grows.
#
# Runs as plain processes (harness/run_procs.py), for a host without Docker.
# Offered rates are multiples of mu, the rate one signer set sustains, which
# every run calibrates first.
#
# usage: load.sh BIN_DIR RESULTS_ROOT KEYS_DIR COMMIT [RUN ...]
# Run from the directory that holds harness/. Cells that already have a
# meta.json are skipped, so the script can be restarted.
#
# CPUs are those of a 16-core host whose CPU k and k + 16 share a core: one
# core per signer with its second thread left idle, four cores for the
# server and four for the client.
set -u
BIN=${1:?binary directory}
ROOT=${2:?results root}
KEYS=${3:?keys directory}
COMMIT=${4:?commit}
shift 4
RUNS=${*:-run1 run2}
SIGNERS=0,1,2,3,4,5,6
SERVER=8-11,24-27
CLIENT=12-15,28-31
BASE=0.5,0.9,1.1,1.3,1.5

for run in $RUNS; do
  D="$ROOT/2026-11-29-signer-load/$run"
  procs() {
    python3 harness/run_procs.py "$@" --bin "$BIN" --out "$D" --keys "$KEYS" --commit "$COMMIT" \
      --signer-cpus $SIGNERS --server-cpus $SERVER --client-cpus $CLIENT
  }
  echo "== $run calibrate $(date +%T)"
  procs calibrate --config rsa:3:3 --delays 5

  echo "== $run equal $(date +%T)"
  # Every signer 5 ms away. With n = t the policies have no choice.
  procs sweep --stage equal --configs rsa:3:3 --policies fastest,first,load --delays 5 --factors 0.5,0.9,1.1,1.3
  procs sweep --stage equal --configs rsa:3:5,rsa:3:7 --policies fastest,first --delays 5 --factors $BASE
  procs sweep --stage equal --configs rsa:3:5 --policies load --delays 5 --factors $BASE,1.8,2.1
  procs sweep --stage equal --configs rsa:3:7 --policies load --delays 5 --factors $BASE,1.8,2.1,2.5

  echo "== $run regions $(date +%T)"
  # The region-safe placement of the earlier campaigns.
  procs sweep --stage regions --configs rsa:3:5 --policies fastest,first --delays 5/5/20/20/80 --factors $BASE
  procs sweep --stage regions --configs rsa:3:5 --policies load --delays 5/5/20/20/80 --factors $BASE,1.8
done
echo "== load finished $(date +%T)"

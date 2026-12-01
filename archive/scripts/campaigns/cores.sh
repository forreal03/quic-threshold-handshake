#!/usr/bin/env bash
# Measurements of 2026-11-29 on one signer's CPUs and on its precomputed
# commitments, without QUIC (archive/scripts/run_bench_procs.py).
#
# rsa      rate a threshold RSA signer sustains with 1, 2 and 4 CPUs.
# frost    the same for a FROST signer, whose process serializes every call
#          into the FROST library with one lock: one process on all CPUs,
#          and one process per CPU.
# pool     signing time of FROST under waves of simultaneous signatures, by
#          size of the precomputed commitment pool. A refill request asks
#          for a quarter of the pool.
# batch    the largest pool again with refill requests of 64 commitments.
#
# usage: cores.sh BIN_DIR RESULTS_ROOT KEYS_DIR COMMIT [RUN ...]
# Run from the repository root. Cells that already have a
# meta.json are skipped, so the script can be restarted.
#
# CPUs are those of a 16-core host whose CPU k and k + 16 share a core. The
# two signers of the rate stages use cores 0-3 and 4-7; eight coordinators
# use one core each, with both of its threads. The five signers of the pool
# stage use cores 0-4 and one coordinator uses cores 8-15.
set -u
BIN=${1:?binary directory}
ROOT=${2:?results root}
KEYS=${3:?keys directory}
COMMIT=${4:?commit}
shift 4
RUNS=${*:-run1 run2}
COORDS="8,24;9,25;10,26;11,27;12,28;13,29;14,30;15,31"

for run in $RUNS; do
  D="$ROOT/2026-11-29-signer-cores/$run"
  bench() { python3 archive/scripts/run_bench_procs.py "$@" --bin "$BIN" --out "$D" --keys "$KEYS" --commit "$COMMIT"; }
  rate() { bench limit "$@" --signer-groups "0,1,2,3;4,5,6,7" --coord-cpus "$COORDS"; }

  echo "== $run rsa $(date +%T)"
  rate --stage rsa --config rsa:2:2 --cores 1,2,4 --start-rate 200

  echo "== $run frost $(date +%T)"
  rate --stage frost --config frost:2:2:pre --commit-pool 1024 --cores 1,2,4 --start-rate 2000
  rate --stage frost --config frost:2:2:pre --commit-pool 1024 --cores 2,4 --start-rate 2000 --layout split

  echo "== $run pool $(date +%T)"
  bench burst --stage pool --config frost:3:5:pre --delays 5/5/20/20/80 --policies fastest,hedge \
    --pools 64,256,1024,4096 --bursts 10,100,300 --waves 30 --gap-ms 100 \
    --signer-groups "0;1;2;3;4" --coord-cpus "8-15,24-31"

  echo "== $run batch $(date +%T)"
  bench burst --stage batch --config frost:3:5:pre --delays 5/5/20/20/80 --policies fastest,hedge \
    --pools 4096 --commit-batch 64 --bursts 10,100,300 --waves 30 --gap-ms 100 \
    --signer-groups "0;1;2;3;4" --coord-cpus "8-15,24-31"
done
echo "== cores finished $(date +%T)"

#!/usr/bin/env bash
# Measurements of 2026-11-30 on what key splitting costs in signer CPU time
# and on how a signer scales (archive/scripts/run_bench_procs.py).
#
# base     signature rate one signer sustains: a signer that holds the whole
#          key, a threshold RSA signer with 1, 2 and 4 CPUs, and a FROST
#          signer as one process and as one process per CPU that every
#          coordinator uses.
# hedge    signature rate of FROST (3, 5) under the fastest and the hedge
#          policy, with one process per signer and with two.
# front    the same as handshake rates behind a quic-go front server, and
#          threshold RSA (2, 2) with 1, 2 and 4 CPUs per signer.
# burst    signing time under waves of 100 simultaneous signatures, with one
#          process per signer and with two.
# control  added after the first run: the hedge stages again with two CPUs
#          but one process per signer, to tell more CPUs from more
#          processes, and the fastest policy with two coordinator processes.
#
# usage: scaling.sh BIN_DIR RESULTS_ROOT KEYS_DIR COMMIT [RUN ...]
# Run from the repository root. A run is named runN; N seeds
# the first rate of every search, so that runs probe different rates. Cells
# that already have a meta.json are skipped, so the script can be restarted.
#
# CPUs are those of a 16-core host whose CPU k and k + 16 share a core.
# Signers get whole cores. In the base stage two signers use cores 0-3 and
# 4-7 and eight coordinators one core each. In the other FROST stages five
# signers use cores 0-9, two each; the coordinator or the front server and
# the client share cores 10-15. The threshold RSA front stage gives the
# front server cores 8-11 and the client cores 12-15.
set -u
BIN=${1:?binary directory}
ROOT=${2:?results root}
KEYS=${3:?keys directory}
COMMIT=${4:?commit}
shift 4
RUNS=${*:-run1 run2 run3 run4 run5}
COORDS="8,24;9,25;10,26;11,27;12,28;13,29;14,30;15,31"
PAIR="0,1,2,3;4,5,6,7"
FIVE="0,1;2,3;4,5;6,7;8,9"
REGIONS="--config frost:3:5:pre --delays 5/5/20/20/80 --commit-pool 4096 --commit-batch 512 --signer-groups $FIVE"

for run in $RUNS; do
  D="$ROOT/2026-11-30-signer-scaling/$run"
  bench() { python3 archive/scripts/run_bench_procs.py "$@" --bin "$BIN" --out "$D" --keys "$KEYS" --commit "$COMMIT"; }
  limit() { bench limit "$@" --seed "${run#run}" --tolerance 0.04; }

  echo "== $run base $(date +%T)"
  base() { limit --stage base "$@" --signer-groups "$PAIR" --coord-cpus "$COORDS"; }
  base --config plain-rsa:1:1 --start-rate 1500
  base --config plain-ed25519:1:1 --start-rate 8000
  base --config rsa:2:2 --cores 1,2,4 --start-rate 200
  base --config frost:2:2:pre --commit-pool 1024 --cores 1,2,4 --start-rate 6000 --absolute-start
  base --config frost:2:2:pre --commit-pool 1024 --cores 2,4 --start-rate 5000 --layout routed

  echo "== $run hedge $(date +%T)"
  for policy in fastest:3000 hedge:600; do
    hedge() { limit --stage hedge $REGIONS --coord-cpus "10-15,26-31" --policy "${policy%:*}" --start-rate "${policy#*:}" "$@"; }
    hedge --cores 1
    hedge --cores 2 --layout routed
  done

  echo "== $run front $(date +%T)"
  for policy in fastest:1500 hedge:600; do
    front() {
      limit --stage front $REGIONS --front --server-cpus "10-12,26-28" --client-cpus "13-15,29-31" \
        --policy "${policy%:*}" --start-rate "${policy#*:}" "$@"
    }
    front --cores 1
    front --cores 2 --layout routed
  done
  limit --stage front --config rsa:2:2 --cores 1,2,4 --start-rate 200 --signer-groups "$PAIR" \
    --front --server-cpus "8-11,24-27" --client-cpus "12-15,28-31"

  echo "== $run burst $(date +%T)"
  burst() {
    bench burst --stage burst --config frost:3:5:pre --delays 5/5/20/20/80 --policies fastest,hedge --pools 4096 \
      --commit-batch 512 --bursts 100 --waves 30 --gap-ms 100 --signer-groups "$FIVE" --coord-cpus "10-15,26-31" "$@"
  }
  burst --cores 1
  burst --cores 2 --layout routed

  echo "== $run control $(date +%T)"
  limit --stage control $REGIONS --coord-cpus "10-15,26-31" --policy hedge --start-rate 1000 --absolute-start --cores 2
  limit --stage control $REGIONS --front --server-cpus "10-12,26-28" --client-cpus "13-15,29-31" \
    --policy hedge --start-rate 1000 --absolute-start --cores 2
  bench burst --stage control --config frost:3:5:pre --delays 5/5/20/20/80 --policies fastest,hedge --pools 4096 \
    --commit-batch 512 --bursts 100 --waves 30 --gap-ms 100 --signer-groups "$FIVE" --coord-cpus "10-15,26-31" --cores 2
  two() { limit --stage control-coord $REGIONS --coord-cpus "10-12,26-28;13-15,29-31" --policy fastest --start-rate 3000 "$@"; }
  two --cores 1
  two --cores 2 --layout routed
done
echo "== scaling finished $(date +%T)"

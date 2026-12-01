#!/usr/bin/env bash
# Builds the programs of this branch into one directory, next to bin/ and
# without touching it. qth-signer is built with cgo and the tag opensslexp,
# which adds the OpenSSL power of threshold RSA shares. The other Go programs
# are built as build.sh builds them. Programs that are not Go are linked to
# the ones in bin/.
#
#   experiments/local/build_tuning.sh                 builds into $QTH_ROOT/bin-tuning
#   QTH_BUILD_P=1 experiments/local/build_tuning.sh   limits the build to one job
set -euo pipefail

LOCAL=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
# shellcheck source=env.sh
source "$LOCAL/env.sh"
SRC_BIN=${QTH_SRC_BIN:-$QTH_ROOT/bin}
BIN=${QTH_TUNING_BIN:-$QTH_ROOT/bin-tuning}
JOBS=${QTH_BUILD_P:-4}
mkdir -p "$BIN"

cd "$LOCAL/../../src"
for name in client server-quicgo dealer signbench coordd netproxy; do
	CGO_ENABLED=0 go build -p "$JOBS" -o "$BIN/qth-$name" "./cmd/$name"
done
CGO_ENABLED=1 go build -p "$JOBS" -tags opensslexp -o "$BIN/qth-signer" ./cmd/signer

for name in qth-server-quiche qth-server-s2n qth-client-s2n qth-server-aioquic qth-aioquic-server.py serve-with-coordd; do
	ln -sfn "$SRC_BIN/$name" "$BIN/$name"
done
echo "built $BIN"

#!/usr/bin/env bash
# Builds every program of the local measurement setup into one directory.
#
#   experiments/local/build.sh   builds what changed
#   QTH_ROOT=... QTH_BIN=...     moves the build tree and the result directory
#
# What it builds follows src/docker/*.Dockerfile:
#   Go (go.Dockerfile, CGO off)   qth-client qth-server-quicgo qth-dealer qth-signer
#                                 qth-signbench qth-coordd, and qth-netproxy
#   Rust (quiche.Dockerfile)      qth-server-quiche
#   Rust (s2n-quic.Dockerfile)    qth-server-s2n qth-client-s2n
#   Python (aioquic.Dockerfile)   qth-server-aioquic, a wrapper around a venv
# All build output, caches and the virtual environment live under QTH_ROOT.
set -euo pipefail

LOCAL=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
# The sources: the Go module, the servers and clients, and the Dockerfiles.
SRC=$(cd "$LOCAL/../../src" && pwd)
# shellcheck source=env.sh
source "$LOCAL/env.sh"
BIN=${QTH_BIN:-$QTH_ROOT/bin}
VENV=${QTH_AIOQUIC_VENV:-$QTH_TOOLS/venvs/qth-aioquic}
export PIP_CACHE_DIR=$QTH_ROOT/cache/pip
export UV_CACHE_DIR=$QTH_ROOT/cache/uv
export UV_PYTHON_INSTALL_DIR=$QTH_ROOT/cache/uv-python
mkdir -p "$BIN" "$QTH_ROOT/logs"

# Replaces dst with src only when the content differs, so that a rebuild
# that changed nothing leaves the file and its time alone.
install_if_changed() {
	if ! cmp -s "$1" "$2"; then
		install -m 755 "$1" "$2.new"
		mv -f "$2.new" "$2"
		echo "  updated $(basename "$2")"
	fi
}

echo "Go programs"
cd "$SRC"
for name in client server-quicgo dealer signer signbench coordd netproxy; do
	CGO_ENABLED=0 go build -o "$TMPDIR/qth-$name" "./cmd/$name"
	install_if_changed "$TMPDIR/qth-$name" "$BIN/qth-$name"
done

echo "libclang"
if [ ! -e "$LIBCLANG_PATH/libclang.so" ] && ! ls "$LIBCLANG_PATH"/libclang-*.so* >/dev/null 2>&1; then
	# No system libclang: take the one of the pip package, which needs no root.
	python3 -m venv "$QTH_TOOLS/venvs/qth-libclang"
	"$QTH_TOOLS/venvs/qth-libclang/bin/pip" install -q libclang
	LIBCLANG_PATH=$(echo "$QTH_TOOLS"/venvs/qth-libclang/lib/python*/site-packages/clang/native)
	export LIBCLANG_PATH
fi
echo "  LIBCLANG_PATH=$LIBCLANG_PATH"

echo "Rust programs"
# The Dockerfiles build quiche alone and the two s2n-quic crates in one target
# directory so that they share the AWS-LC build. One directory serves all three.
cargo build --release --locked --manifest-path servers/quiche/Cargo.toml
cargo build --release --locked --manifest-path servers/s2n-quic/Cargo.toml
cargo build --release --locked --manifest-path clients/s2n-quic/Cargo.toml
install_if_changed "$CARGO_TARGET_DIR/release/qth-server-quiche" "$BIN/qth-server-quiche"
install_if_changed "$CARGO_TARGET_DIR/release/qth-server-s2n" "$BIN/qth-server-s2n"
install_if_changed "$CARGO_TARGET_DIR/release/qth-client-s2n" "$BIN/qth-client-s2n"

echo "aioquic"
want=$(sed -n 's/.*aioquic==\([0-9.]*\).*/\1/p' "$SRC/docker/aioquic.Dockerfile")
have=$("$VENV/bin/python" -c 'import aioquic; print(aioquic.__version__)' 2>/dev/null || true)
if [ "$have" != "$want" ]; then
	rm -rf "$VENV"
	mkdir -p "$(dirname "$VENV")"
	# The Docker image uses Python 3.12. The system Python is tried first;
	# if aioquic does not install on it, uv fetches 3.12 into the user area.
	if python3 -m venv "$VENV" && "$VENV/bin/pip" install -q "aioquic==$want"; then
		:
	else
		echo "  aioquic $want does not install on the system Python; using uv with Python 3.12"
		rm -rf "$VENV"
		UV=${UV:-$(command -v uv || echo "$QTH_TOOLS/tools/uvenv/bin/uv")}
		"$UV" venv --python 3.12 "$VENV"
		"$UV" pip install --python "$VENV/bin/python" "aioquic==$want"
	fi
fi
echo "  aioquic $("$VENV/bin/python" -c 'import aioquic; print(aioquic.__version__)') on $("$VENV/bin/python" --version)"
install_if_changed "$SRC/servers/aioquic/server.py" "$BIN/qth-aioquic-server.py"
cat >"$TMPDIR/qth-server-aioquic" <<WRAP
#!/bin/sh
exec "$VENV/bin/python" "$BIN/qth-aioquic-server.py" "\$@"
WRAP
install_if_changed "$TMPDIR/qth-server-aioquic" "$BIN/qth-server-aioquic"
install_if_changed "$SRC/docker/serve-with-coordd" "$BIN/serve-with-coordd"

echo "done: $(ls "$BIN" | tr '\n' ' ')"

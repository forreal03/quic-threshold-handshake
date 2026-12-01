# Build and run environment of the local (Docker-free) measurement setup.
# Sourced by build.sh and run_local.py. Every large file lives under QTH_ROOT.
QTH_ROOT=${QTH_ROOT:-/mnt/data8tb/jypark/qth}
QTH_TOOLS=${QTH_TOOLS:-/mnt/data8tb/jypark}
export QTH_ROOT
export GOROOT=${GOROOT:-$QTH_TOOLS/tools/go1.26.11}
export GOTOOLCHAIN=local
export GOPATH=$QTH_ROOT/go
export GOCACHE=$QTH_ROOT/cache/go-build
export GOFLAGS=-mod=readonly
export RUSTUP_HOME=${RUSTUP_HOME:-$QTH_TOOLS/rust/rustup}
export CARGO_HOME=${CARGO_HOME:-$QTH_TOOLS/rust/cargo}
export CARGO_TARGET_DIR=$QTH_ROOT/cache/cargo-target
export TMPDIR=$QTH_ROOT/tmp
# Rust bindings generators (boring, aws-lc) need libclang, which the system ships without a clang binary.
export LIBCLANG_PATH=${LIBCLANG_PATH:-/usr/lib/llvm-21/lib}
# libclang finds no standard headers without a clang installation; point it at the ones of gcc.
export BINDGEN_EXTRA_CLANG_ARGS=${BINDGEN_EXTRA_CLANG_ARGS:--I$(gcc -print-file-name=include)}
export PATH=$GOROOT/bin:$CARGO_HOME/bin:$PATH
mkdir -p "$GOPATH" "$GOCACHE" "$CARGO_TARGET_DIR" "$TMPDIR"

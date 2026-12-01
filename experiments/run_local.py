#!/usr/bin/env python3
"""Runs the measurements of run.py and run_sign.py as plain processes.

For hosts without Docker, root rights or tc netem. Every program is a
prebuilt binary (experiments/local/build.sh) pinned to CPUs with taskset. They talk over
loopback. Delay and loss come from qth-netproxy, a relay that holds every
packet for its delay and drops some of them. The options and the result
directories are those of the two Docker runners, so a command changes only
in the name of the script.

inject            like run.py: a server with the certificate key, a client,
                  and a relay between them.
sign bench        like run_sign.py bench: signbench with one relay per signer.
sign handshake    like run_sign.py handshake: a server whose key is split over
                  the signers, a relay per signer, a relay to the client.

Every meta.json carries "link": "netproxy". The counts of delivered and
dropped packets of every relay are stored in meta.json and, as written by the
relay, in the directory netproxy/ of the cell.

The default CPU layout is made for 16 cores with two threads each (CPU c and
c+16 share a core). Only the first thread of a core is used by default, so no
two roles share a physical core:

  server (and coordd)  4,5        client  6,7
  signers              0,1,2,3,8,9,10,11,12 (one each)
  relays               13,14,15 (shared by all relays of a cell)

The run stops when two roles share a physical core, unless
--allow-shared-cores is given. A client with --conc of 50 or more gets every
core the other roles leave free, unless --client-cpus is given.

Environment: QTH_ROOT (default /mnt/data8tb/jypark/qth) holds bin/, the keys
and certificates, and the logs; QTH_BIN replaces bin/.
"""

import argparse
import hashlib
import itertools
import json
import os
import random
import re
import shlex
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

from run import CLIENTS
from run_procs import raise_open_files
from run_sign import (
    HEDGE, SERVERS as SIGN_SERVERS, base_meta, cell_name, coordinator_flags, finish, parse_config, parse_events,
    parse_rtts,
)

ROOT = Path(os.environ.get("QTH_ROOT", "/mnt/data8tb/jypark/qth"))
BIN = Path(os.environ.get("QTH_BIN", ROOT / "bin"))
HOST = "127.0.0.1"

SERVER_CPUS = "4,5"
CLIENT_CPUS = "6,7"
SIGNER_CPUS = "0,1,2,3,8,9,10,11,12"
PROXY_CPUS = "13,14,15"
CLIENT_WIDE_CONC = 50

CERT_KINDS = {
    "p256": ["-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256"],
    "ed25519": ["-newkey", "ed25519"],
    "rsa": ["-newkey", "rsa:2048"],
}
# name -> (server program, listen flag style, flag that sets the signing delay)
INJECT_SERVERS = {
    "quic-go": ("qth-server-quicgo", "-", "-sign-delay-ms"),
    "aioquic": ("qth-server-aioquic", "--", "--sign-delay-ms"),
    "quiche": ("qth-server-quiche", "--", "--sign-delay-ms"),
    "s2n-quic": ("qth-server-s2n", "--", "--sign-delay-ms"),
}
# Servers that cannot hold a certificate key of this kind in local key mode
# (checked on 2026-12-01 with the sources in src/servers).
UNSUPPORTED_CERTS = {
    ("aioquic", "ed25519"): "server.py accepts only EC private keys",
    ("aioquic", "rsa"): "server.py accepts only EC private keys",
    ("quiche", "ed25519"): "the key method signs only ECDSA_SECP256R1_SHA256; every handshake ends with INTERNAL_ERROR",
    ("quiche", "rsa"): "the key method signs only ECDSA_SECP256R1_SHA256; every handshake ends with INTERNAL_ERROR",
    ("s2n-quic", "ed25519"): "the server loads only P-256 and RSA keys",
}
CLIENT_PROGRAMS = {"quic-go": "qth-client", "s2n-quic": "qth-client-s2n"}


# ---------------------------------------------------------------- CPUs and ports

def parse_cpus(spec: str) -> list[int]:
    cpus = []
    for part in filter(None, spec.split(",")):
        low, _, high = part.partition("-")
        cpus += range(int(low), int(high or low) + 1)
    return cpus


def core_of(cpu: int) -> int:
    path = Path(f"/sys/devices/system/cpu/cpu{cpu}/topology/core_id")
    return int(path.read_text()) if path.exists() else cpu


def check_layout(roles: dict[str, str], allow_shared: bool) -> None:
    """Stops when a CPU does not exist or two roles share a physical core."""
    available = os.sched_getaffinity(0)
    owner: dict[int, str] = {}
    for role, spec in roles.items():
        for cpu in parse_cpus(spec):
            if cpu not in available:
                raise SystemExit(f"{role}: CPU {cpu} is not available to this process")
            core = core_of(cpu)
            if core in owner and owner[core] != role and not allow_shared:
                raise SystemExit(
                    f"{role} and {owner[core]} share physical core {core} (CPU {cpu}); "
                    "change the CPU options or give --allow-shared-cores"
                )
            owner.setdefault(core, role)


def spare_cpus(used: list[str]) -> list[int]:
    """First threads of the physical cores that no role in used touches."""
    taken = {core_of(c) for spec in used for c in parse_cpus(spec)}
    seen: set[int] = set()
    spare = []
    for cpu in sorted(os.sched_getaffinity(0)):
        core = core_of(cpu)
        if core not in taken and core not in seen:
            seen.add(core)
            spare.append(cpu)
    return spare


def resolve_client_cpus(args, others: list[str], conc: int) -> str:
    if args.client_cpus:
        return args.client_cpus
    if conc >= CLIENT_WIDE_CONC:
        extra = spare_cpus([CLIENT_CPUS, *others])
        return ",".join(str(c) for c in parse_cpus(CLIENT_CPUS) + extra)
    return CLIENT_CPUS


class Ports:
    """Hands out ports that are free for TCP and UDP, below the range of the
    ports the kernel gives to outgoing connections."""

    def __init__(self) -> None:
        self.used: set[int] = set()

    def take(self, count: int = 1) -> list[int]:
        ports = []
        while len(ports) < count:
            port = random.randint(20000, 30000)
            if port in self.used:
                continue
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as t, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as u:
                    t.bind((HOST, port))
                    u.bind((HOST, port))
            except OSError:
                continue
            self.used.add(port)
            ports.append(port)
        return ports


# ---------------------------------------------------------------- processes

class Proc:
    def __init__(self, name: str, popen: subprocess.Popen, log: Path) -> None:
        self.name, self.popen, self.log = name, popen, log

    def alive(self) -> bool:
        return self.popen.poll() is None

    def signal(self, sig: int) -> None:
        if self.alive():
            os.killpg(self.popen.pid, sig)

    def stop(self, timeout: float = 5) -> None:
        """Ends the process group: SIGTERM, then SIGKILL after timeout."""
        try:
            os.killpg(self.popen.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            self.popen.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            pass
        try:
            os.killpg(self.popen.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        self.popen.wait()


class Group:
    """The processes one cell starts. stop_all runs however the cell ends."""

    def __init__(self, env: dict[str, str]) -> None:
        self.procs: list[Proc] = []
        self.env = env

    def start(self, name: str, command: list[str], cpus: str, log: Path, stdin: bool = False, env: dict | None = None) -> Proc:
        log.parent.mkdir(parents=True, exist_ok=True)
        popen = subprocess.Popen(
            ["taskset", "-c", cpus, *map(str, command)], stdout=log.open("wb"), stderr=subprocess.STDOUT,
            stdin=subprocess.PIPE if stdin else subprocess.DEVNULL, env={**self.env, **(env or {})},
            preexec_fn=raise_open_files, start_new_session=True,
        )
        proc = Proc(name, popen, log)
        self.procs.append(proc)
        return proc

    def stop_all(self) -> None:
        for proc in reversed(self.procs):
            proc.stop()
        self.procs.clear()


def wait_ready(proc: Proc, timeout_s: float = 30) -> None:
    """Waits until the log of proc says "ready". A process that ends first is an error."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        text = proc.log.read_text(errors="replace")
        if not proc.alive():
            raise RuntimeError(f"{proc.name} exited with {proc.popen.returncode}: {text[-800:]}")
        if re.search(r"\bready\b", text):
            return
        time.sleep(0.05)
    raise RuntimeError(f"{proc.name} did not become ready: {proc.log.read_text(errors='replace')[-800:]}")


def child_env() -> dict[str, str]:
    tmp = ROOT / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    return {
        "PATH": f"{BIN}:{os.environ.get('PATH', '')}", "TMPDIR": str(tmp), "HOME": os.environ.get("HOME", str(tmp)),
        "LANG": "C.UTF-8",
    }


def start_proxy(group: Group, name: str, cell: Path, routes: list[tuple[str, int, int]], rtt: float, loss: float,
                cpus: str, seed: int, control: bool = False) -> Proc:
    """Starts qth-netproxy. routes are (udp or tcp, listen port, target port).
    rtt is split into two equal delays, as netem is used with half the RTT
    on each direction."""
    stats = cell / "netproxy" / f"{name}.json"
    command = [BIN / "qth-netproxy", "-rtt-ms", f"{rtt:g}", "-loss", f"{loss:g}", "-seed", seed, "-stats", stats]
    if control:
        command.append("-control")
    for proto, listen, target in routes:
        command += [f"-{proto}", f"{HOST}:{listen}={HOST}:{target}"]
    proc = group.start(f"netproxy-{name}", command, cpus, cell / "netproxy" / f"{name}.log", stdin=control)
    wait_ready(proc)
    proc.stats_path = stats  # type: ignore[attr-defined]
    return proc


def finish_proxy(proc: Proc) -> dict:
    """Stops the relay and returns the totals it wrote."""
    proc.stop()
    path: Path = proc.stats_path  # type: ignore[attr-defined]
    if not path.exists():
        return {}
    data = json.loads(path.read_text())
    return {"delivered": data["delivered"], "dropped": data["dropped"]}


def proxy_command(proc: Proc, line: str) -> None:
    proc.popen.stdin.write((line + "\n").encode())
    proc.popen.stdin.flush()


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require_binaries(names: list[str]) -> None:
    missing = [n for n in names if not (BIN / n).exists()]
    if missing:
        raise SystemExit(f"missing in {BIN}: {', '.join(missing)}; run experiments/local/build.sh")


def write_run_record(out: Path, programs: list[str]) -> None:
    record = {"argv": sys.argv[1:], "runner": "local", "binaries": {n: sha256(BIN / n) for n in programs}}
    (out / f"run-{int(time.time())}.json").write_text(json.dumps(record, indent=2) + "\n")


def raise_on_signal() -> None:
    """SIGTERM ends the run through the finally blocks, which stop every process."""
    def handler(signum, frame):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, handler)


# ---------------------------------------------------------------- inject

CERT_MARKERS = {"p256": "prime256v1", "ed25519": "ED25519", "rsa": "rsaEncryption"}


def certificate_kind(cert: Path) -> str:
    """Kind of the public key of a certificate file."""
    text = subprocess.run(
        ["openssl", "x509", "-in", str(cert), "-noout", "-text"], check=True, capture_output=True, text=True,
    ).stdout
    for kind, marker in CERT_MARKERS.items():
        if marker in text:
            return kind
    return "unknown"


def ensure_certs(cert_dir: Path, kind: str) -> Path:
    """Self-signed certificate and key of one kind in cert_dir. A directory
    that holds a certificate of another kind is an error: it is never reused."""
    if (cert_dir / "cert.pem").exists():
        found = certificate_kind(cert_dir / "cert.pem")
        if found != kind:
            raise SystemExit(f"{cert_dir} holds a {found} certificate, not {kind}; give another --certs")
        return cert_dir
    cert_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["openssl", "req", "-x509", *CERT_KINDS[kind], "-nodes", "-days", "30", "-subj", "/CN=server",
         "-addext", "subjectAltName=DNS:server", "-keyout", str(cert_dir / "key.pem"), "-out", str(cert_dir / "cert.pem")],
        check=True, capture_output=True,
    )
    os.chmod(cert_dir / "key.pem", 0o600)
    return cert_dir


def server_command(name: str, port: int, cert: str, key: str | None = None, delay: int = 0,
                   coordd: str | None = None, digest: str | None = None, extra: list[str] | None = None) -> list:
    """Command line of a front server. With key it signs locally; with coordd
    through the daemon; with neither it is quic-go with the coordinator in
    its own process, whose flags come in extra."""
    program, style, delay_flag = INJECT_SERVERS[name]
    command: list = [BIN / program]
    address = f"{HOST}:{port}"
    if name == "aioquic":
        command += ["--host", HOST, "--port", port]
    else:
        command += [f"{style}listen", address]
    command += [f"{style}cert", cert]
    if key:
        command += [f"{style}key", key, delay_flag, delay]
    if coordd:
        command += [f"{style}coordd", coordd]
        if digest and name == "s2n-quic":
            command += ["--coordd-digest", digest]
    return command + (extra or [])


def run_cell(args, out: Path, server: str, rtt: float, loss: float, delay: int, conc: int, rate: float) -> None:
    load = f"r{rate:g}" if rate > 0 else f"c{conc}"
    cell = out / f"{server}_rtt{rtt:g}_loss{loss:g}_d{delay}_{load}"
    if (cell / "meta.json").exists():
        previous = json.loads((cell / "meta.json").read_text())
        if previous.get("cert_kind", "p256") != args.cert_kind:
            raise SystemExit(f"{cell.name} exists with cert_kind {previous.get('cert_kind', 'p256')}; use another --out")
        print(f"skip {cell.name}", flush=True)
        return
    (cell / "qlog").mkdir(parents=True, exist_ok=True)
    if rate > 0:
        n, pacing = int(rate * args.rate_seconds), ["-rate", rate]
    else:
        n, pacing = (args.n if conc == 1 else max(args.n, conc * args.waves)), ["-c", conc]
    client_cpus = resolve_client_cpus(args, [args.server_cpus, args.proxy_cpus], conc)
    check_layout({"server": args.server_cpus, "client": client_cpus, "relay": args.proxy_cpus}, args.allow_shared_cores)
    cert_dir = args.certs
    server_port, proxy_port = args.ports.take(2)
    group = Group(child_env())
    load_before = os.getloadavg()
    started = time.time()
    client_code, proxy_stats = -1, {}
    try:
        srv = group.start(
            "server", server_command(server, server_port, str(cert_dir / "cert.pem"), str(cert_dir / "key.pem"), delay),
            args.server_cpus, cell / "server.log",
        )
        wait_ready(srv)
        relay = start_proxy(group, "client", cell, [("udp", proxy_port, server_port)], rtt, loss, args.proxy_cpus, args.seed)
        client = group.start(
            "client",
            [BIN / CLIENT_PROGRAMS[args.client], "-addr", f"{HOST}:{proxy_port}", "-ca", cert_dir / "cert.pem", "-n", n,
             *pacing, "-out", cell / "client.jsonl"],
            client_cpus, cell / "client.log",
            # qlog files of every connection would cost the client more than a fixed-rate load itself.
            env={} if rate > 0 else {"QLOGDIR": str(cell / "qlog")},
        )
        client_code = wait_exit(client, args.cell_timeout)
        proxy_stats = {"client": finish_proxy(relay)}
    finally:
        group.stop_all()

    meta = {
        "server": server, "client": args.client, "rtt_ms": rtt, "loss_pct": loss, "sign_delay_ms": delay,
        "concurrency": conc, "rate": rate, "n": n,
        "client_exit_code": client_code, "started_unix": started, "duration_s": time.time() - started,
        "loadavg_before": load_before, "loadavg_after": os.getloadavg(),
        "server_cpus": args.server_cpus, "client_cpus": client_cpus,
        "link": "netproxy", "cert_kind": args.cert_kind, "netproxy_cpus": args.proxy_cpus, "netproxy_seed": args.seed,
        "netproxy": proxy_stats,
    }
    (cell / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(f"done {cell.name} exit={client_code} {meta['duration_s']:.1f}s", flush=True)


def wait_exit(proc: Proc, timeout_s: float) -> int:
    try:
        return proc.popen.wait(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        print(f"{proc.name} ran longer than {timeout_s:g} s and was stopped", flush=True)
        proc.stop()
        return -1


def inject(args) -> None:
    # One directory per kind: the default is certs/<kind>, and a given --certs is used as it is.
    args.certs = (args.certs or ROOT / "certs" / args.cert_kind).resolve()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    servers = args.servers.split(",")
    for server in servers:
        if server not in INJECT_SERVERS:
            raise SystemExit(f"unknown server {server}")
    if not args.allow_unsupported_cert:
        for server in servers:
            if reason := UNSUPPORTED_CERTS.get((server, args.cert_kind)):
                raise SystemExit(
                    f"{server} cannot serve a {args.cert_kind} key: {reason}. "
                    "Remove it from --servers, or give --allow-unsupported-cert to record the failure."
                )
    ensure_certs(args.certs, args.cert_kind)
    programs = ["qth-netproxy", CLIENT_PROGRAMS[args.client], *(INJECT_SERVERS[s][0] for s in servers)]
    require_binaries(programs)
    write_run_record(out, programs)
    args.ports = Ports()

    loads = [(int(v), 0.0) for v in args.concs.split(",") if v] + [(1, float(v)) for v in args.rates.split(",") if v]
    matrix = itertools.product(
        servers,
        [float(v) for v in args.rtts.split(",")],
        [float(v) for v in args.losses.split(",")],
        [int(v) for v in args.delays.split(",")],
        loads,
    )
    for server, rtt, loss, delay, (conc, rate) in matrix:
        run_cell(args, out, server, rtt, loss, delay, conc, rate)


# ---------------------------------------------------------------- sign

def ensure_keys(keys_root: Path, config: dict) -> Path:
    keys = keys_root / f"{config['scheme']}_t{config['t']}n{config['n']}"
    if not (keys / "public.json").exists():
        keys.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [BIN / "qth-dealer", "-scheme", config["scheme"], "-t", str(config["t"]), "-n", str(config["n"]), "-out", keys],
            check=True,
        )
    return keys


class Signers:
    """The signers of a cell, each with the relay that gives its link."""

    def __init__(self, args, group: Group, cell: Path, keys: Path, rtts: list[float], loss: float, transport: str) -> None:
        self.args, self.group, self.cell = args, group, cell
        self.rtts, self.losses = list(rtts), [loss] * len(rtts)
        self.procs: list[Proc] = []
        self.relays: list[Proc] = []
        self.addresses: list[str] = []
        routes: list[tuple[int, tuple[str, int, int]]] = []
        quic = transport.startswith("quic")
        if not quic and loss > 0:
            raise SystemExit(f"transport {transport} runs over TCP, where the relay cannot drop packets; use --losses 0")
        self.quic = quic
        available = [str(c) for c in parse_cpus(args.signer_cpu_list)]
        if len(rtts) * args.signer_cpus > len(available):
            raise SystemExit(f"{len(rtts)} signers with {args.signer_cpus} CPUs each need more than {len(available)} CPUs")
        tls = transport.startswith("tls")
        for i in range(1, len(rtts) + 1):
            cpus = ",".join(available[(i - 1) * args.signer_cpus:i * args.signer_cpus])
            port, tls_port, relay_port, relay_tls_port = args.ports.take(4)
            proc = group.start(
                f"signer-{i}",
                [BIN / "qth-signer", "-share", keys / f"share-{i}.json", "-listen", f"{HOST}:{port}",
                 "-tls-listen", f"{HOST}:{tls_port}", "-quic-listen", f"{HOST}:{port}",
                 *shlex.split(args.signer_flags),
                 *(["-cpu-out", cell / "signers" / f"signer-{i}.cpu.json"] if args.signer_cpu_out else [])],
                cpus, cell / "signers" / f"signer-{i}.log",
            )
            self.procs.append(proc)
            if quic:
                route = ("udp", relay_port, port)
            elif tls:
                route = ("tcp", relay_tls_port, tls_port)
            else:
                route = ("tcp", relay_port, port)
            routes.append((i, route))
            self.addresses.append(f"{HOST}:{route[1]}")
        for proc in self.procs:
            wait_ready(proc, 300)
        for i, route in routes:
            # Control is on, so that --events can change the link while the client runs.
            self.relays.append(start_proxy(
                group, f"signer-{i}", cell, [route], self.rtts[i - 1], loss, args.proxy_cpus, args.seed + i, control=True,
            ))

    def apply_event(self, event: tuple[float, str, int, float]) -> None:
        _, action, signer, value = event
        proc, relay = self.procs[signer - 1], self.relays[signer - 1]
        if action == "stop":
            proc.signal(signal.SIGKILL)
        elif action == "pause":
            proc.signal(signal.SIGSTOP)
        elif action == "unpause":
            proc.signal(signal.SIGCONT)
        elif action == "rtt":
            proxy_command(relay, f"set fwd-delay-ms={value / 2:g} rev-delay-ms={value / 2:g}")
        else:
            if not self.quic and value > 0:
                raise SystemExit("a loss event needs a QUIC signer transport")
            proxy_command(relay, f"set fwd-loss={value:g} rev-loss={value:g}")

    def finish(self) -> dict:
        return {f"signer-{i}": finish_proxy(relay) for i, relay in enumerate(self.relays, start=1)}


def local_meta(args, config, policy, transport, rtts, loss) -> dict:
    meta = base_meta(args, config, policy, transport, rtts, loss)
    meta.update(link="netproxy", netproxy_cpus=args.proxy_cpus, netproxy_seed=args.seed)
    if args.signer_flags or args.coordinator_flags:
        meta.update(signer_flags=args.signer_flags, coordinator_flags=args.coordinator_flags)
    return meta


def collect_signer_cpu(cell: Path, meta: dict) -> None:
    """Puts the CPU time and request count each signer wrote when it was
    stopped into the meta of the cell (--signer-cpu-out)."""
    files = sorted((cell / "signers").glob("signer-*.cpu.json"))
    if files:
        meta["signer_cpu"] = {f.name.removesuffix(".cpu.json"): json.loads(f.read_text()) for f in files}


def server_roles(args, client_cpus: str) -> dict[str, str]:
    return {"server": args.server_cpus, "client": client_cpus, "signers": args.signer_cpu_list, "relay": args.proxy_cpus}


def run_bench(args, out: Path, config: dict, policy: str, transport: str, rtt_spec: str, loss: float) -> None:
    cell = out / cell_name(config, policy, transport, rtt_spec, loss)
    if (cell / "meta.json").exists():
        print(f"skip {cell.name}", flush=True)
        return
    cell.mkdir(parents=True, exist_ok=True)
    keys = ensure_keys(args.keys, config)
    rtts = parse_rtts(rtt_spec, config["n"])
    check_layout({"server": args.server_cpus, "signers": args.signer_cpu_list, "relay": args.proxy_cpus}, args.allow_shared_cores)
    meta = local_meta(args, config, policy, transport, rtts, loss)
    group = Group(child_env())
    try:
        signers = Signers(args, group, cell, keys, rtts, loss, transport)
        command = [
            BIN / "qth-signbench", "-public", keys / "public.json", "-signers", ",".join(signers.addresses), "-n", args.n,
            "-out", cell / "sign.jsonl", *coordinator_flags(config, policy, transport), *signer_qlog_flags(args, cell),
            *shlex.split(args.coordinator_flags),
        ]
        bench = group.start("signbench", command, args.server_cpus, cell / "bench.log")
        code = wait_exit(bench, args.cell_timeout)
        meta["netproxy"] = signers.finish()
    finally:
        group.stop_all()
    collect_signer_cpu(cell, meta)
    finish(cell, meta, code)


def signer_qlog_flags(args, cell: Path) -> list[str]:
    if not args.signer_qlog:
        return []
    (cell / "signer-qlog").mkdir(exist_ok=True)
    return ["-signer-qlog", str(cell / "signer-qlog")]


def run_handshake(args, out: Path, config: dict, policy: str, transport: str, rtt_spec: str, loss: float) -> None:
    cell = out / cell_name(config, policy, transport, rtt_spec, loss)
    if (cell / "meta.json").exists():
        print(f"skip {cell.name}", flush=True)
        return
    (cell / "qlog").mkdir(parents=True, exist_ok=True)
    keys = ensure_keys(args.keys, config)
    rtts = parse_rtts(rtt_spec, config["n"])
    client_cpus = resolve_client_cpus(args, [args.server_cpus, args.signer_cpu_list, args.proxy_cpus], args.conc)
    check_layout(server_roles(args, client_cpus), args.allow_shared_cores)
    meta = local_meta(args, config, policy, transport, rtts, loss)
    meta.update(
        client_rtt_ms=args.client_rtt, client_loss_pct=args.client_loss, concurrency=args.conc, rate=args.rate,
        server_cpus=args.server_cpus, client_cpus=client_cpus, events=args.events,
        server=args.server, client=args.client,
    )
    _, _, daemon_server = SIGN_SERVERS[args.server]
    server_port, client_relay_port, daemon_port, digest_port = args.ports.take(4)
    group = Group(child_env())
    code = -1
    try:
        signers = Signers(args, group, cell, keys, rtts, loss, transport)
        coordinator = [
            "-threshold-public", keys / "public.json", "-signers", ",".join(signers.addresses),
            "-trace-out", cell / "server-trace.jsonl", *coordinator_flags(config, policy, transport),
            *signer_qlog_flags(args, cell), *shlex.split(args.coordinator_flags),
        ]
        cert = str(keys / "cert.pem")
        if daemon_server is None:
            command = server_command("quic-go", server_port, cert, extra=coordinator)
            server = group.start("server", command, args.server_cpus, cell / "server.log")
        else:
            daemon, digest = f"{HOST}:{daemon_port}", f"{HOST}:{digest_port}"
            front = server_command(args.server.removesuffix("-coordd"), server_port, cert, coordd=daemon, digest=digest)
            command = [BIN / "serve-with-coordd", "-listen", daemon, "-digest-listen", digest, *coordinator, "--", *front]
            server = group.start(
                "server", command, args.server_cpus, cell / "server.log", env={"COORDD_LOG": str(cell / "coordd.log")},
            )
        wait_ready(server, 300)
        client_relay = start_proxy(
            group, "client", cell, [("udp", client_relay_port, server_port)], args.client_rtt, args.client_loss,
            args.proxy_cpus, args.seed,
        )
        # A fixed rate has no waves; qlog files of every connection would
        # cost the client more than the handshakes themselves.
        pacing = ["-rate", args.rate] if args.rate > 0 else ["-c", args.conc]
        events = parse_events(args.events)
        while events and events[0][0] <= 0:
            signers.apply_event(events.pop(0))
        client = group.start(
            "client",
            [BIN / CLIENT_PROGRAMS[args.client], "-addr", f"{HOST}:{client_relay_port}", "-ca", keys / "cert.pem",
             "-n", args.n, *pacing, "-out", cell / "client.jsonl"],
            client_cpus, cell / "client.log", env={} if args.rate > 0 else {"QLOGDIR": str(cell / "qlog")},
        )
        client_started = time.time()
        meta["client_started_unix"] = client_started
        deadline = client_started + args.cell_timeout
        for event in events:
            while time.time() < client_started + event[0] and client.alive():
                time.sleep(min(0.01, max(0.0, client_started + event[0] - time.time())))
            if client.alive():
                signers.apply_event(event)
        code = wait_exit(client, max(1.0, deadline - time.time()))
        meta["netproxy"] = {"client": finish_proxy(client_relay), **signers.finish()}
    finally:
        group.stop_all()
    collect_signer_cpu(cell, meta)
    finish(cell, meta, code)


def sign(args) -> None:
    args.keys = args.keys.resolve()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    if args.signer_jitter_pct:
        raise SystemExit("qth-netproxy has no jitter; --signer-jitter-pct must be 0")
    if not args.signer_cpu_list:
        args.signer_cpu_list = SIGNER_CPUS
    programs = ["qth-netproxy", "qth-signer", "qth-dealer", "qth-signbench"]
    if args.mode == "handshake":
        _, _, daemon_server = SIGN_SERVERS[args.server]
        programs += [CLIENT_PROGRAMS[args.client], "qth-server-quicgo"]
        if daemon_server is not None:
            programs += ["serve-with-coordd", "qth-coordd", INJECT_SERVERS[args.server.removesuffix("-coordd")][0]]
    require_binaries(sorted(set(programs)))
    write_run_record(out, sorted(set(programs)))
    args.ports = Ports()

    matrix = itertools.product(
        [parse_config(token) for token in args.configs.split(",")],
        args.policies.split(","),
        args.transports.split(","),
        args.rtts.split(","),
        [float(v) for v in args.losses.split(",")],
    )
    run = run_bench if args.mode == "bench" else run_handshake
    for config, policy, transport, rtt_spec, loss in matrix:
        if policy.startswith("first") and config["scheme"] != "rsa":
            continue
        if policy.startswith("hedge") and config["scheme"] != "frost":
            continue
        run(args, out, config, policy, transport, rtt_spec, loss)


# ---------------------------------------------------------------- options

def add_local_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--proxy-cpus", default=PROXY_CPUS, help="CPUs shared by the relays of a cell")
    parser.add_argument("--seed", type=int, default=1, help="seed of the loss decisions of the relays")
    parser.add_argument("--cell-timeout", type=float, default=7200, help="seconds after which a client or signbench run is stopped")
    parser.add_argument("--allow-shared-cores", action="store_true", help="do not stop when two roles share a physical core")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    modes = parser.add_subparsers(dest="command", required=True)

    p = modes.add_parser("inject", help="like run.py")
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--servers", default="quic-go,aioquic")
    p.add_argument("--delays", default="0", help="signing delays in ms, comma separated")
    p.add_argument("--rtts", default="20", help="client-server RTTs in ms, comma separated")
    p.add_argument("--losses", default="0", help="per-direction loss in percent, comma separated")
    p.add_argument("--concs", default="1", help="handshakes per wave, comma separated")
    p.add_argument("--rates", default="", help="handshakes started per second, comma separated; each adds a fixed-rate cell")
    p.add_argument("--rate-seconds", type=float, default=10, help="length of a fixed-rate cell")
    p.add_argument("--n", type=int, default=50, help="measured handshakes per cell")
    p.add_argument("--waves", type=int, default=5, help="minimum waves per cell when concurrency > 1")
    p.add_argument("--client", default="quic-go", choices=sorted(CLIENTS))
    p.add_argument("--server-cpus", default=SERVER_CPUS)
    p.add_argument("--client-cpus", default="", help=f"default {CLIENT_CPUS}; with --concs of {CLIENT_WIDE_CONC} or more every core the other roles leave free")
    p.add_argument("--certs", type=Path, default=None, help="directory of cert.pem and key.pem, made if missing; one directory per kind, default $QTH_ROOT/certs/<kind>")
    p.add_argument("--cert-kind", default="p256", choices=sorted(CERT_KINDS), help="certificate key: p256 (as run.py), ed25519 or rsa (2048 bits)")
    p.add_argument("--allow-unsupported-cert", action="store_true", help="run server and certificate kind combinations that are known not to work")
    add_local_options(p)
    p.set_defaults(func=inject)

    p = modes.add_parser("sign", help="like run_sign.py")
    p.add_argument("mode", choices=["bench", "handshake"])
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--configs", required=True, help="scheme:t:n[:pre], comma separated")
    p.add_argument("--policies", default="fixed")
    p.add_argument("--transports", default="persistent")
    p.add_argument("--rtts", default="0", help="signer RTTs in ms; a/b/c gives one value per signer")
    p.add_argument("--losses", default="0", help="per-direction loss on signer links in percent (QUIC transports only)")
    p.add_argument("--n", type=int, default=200, help="measured signatures or handshakes per cell")
    p.add_argument("--client-rtt", type=float, default=20, help="client-server RTT in ms (handshake mode)")
    p.add_argument("--client-loss", type=float, default=0, help="per-direction loss on the client link in percent (handshake mode)")
    p.add_argument("--conc", type=int, default=1, help="handshakes per wave (handshake mode)")
    p.add_argument("--rate", type=float, default=0, help="handshakes started per second regardless of completions; replaces waves (handshake mode)")
    p.add_argument("--events", default="", help="signer changes while the client runs: AT:ACTION:SIGNER[:VALUE] separated by semicolons; ACTION is stop, pause, unpause, rtt (ms) or loss (percent) (handshake mode)")
    p.add_argument("--signer-cpus", type=int, default=1, help="CPU cores per signer")
    p.add_argument("--signer-cpu-list", default="", help=f"CPUs handed to the signers in order, comma separated, ranges such as 0-3 allowed; default {SIGNER_CPUS}")
    p.add_argument("--signer-jitter-pct", type=float, default=0, help="not supported by the relay; must be 0")
    p.add_argument("--server-cpus", default=SERVER_CPUS)
    p.add_argument("--client-cpus", default="", help=f"default {CLIENT_CPUS}; with --conc of {CLIENT_WIDE_CONC} or more every core the other roles leave free")
    p.add_argument("--keys", type=Path, default=ROOT / "keys")
    p.add_argument("--signer-qlog", action="store_true", help="write qlog files of the QUIC signer connections")
    p.add_argument("--server", default="quic-go", choices=sorted(SIGN_SERVERS), help="front server (handshake mode)")
    p.add_argument("--client", default="quic-go", choices=sorted(CLIENTS), help="client (handshake mode)")
    p.add_argument("--signer-flags", default="", help='extra flags of every qth-signer, e.g. "-rsa-blinding=false -rsa-exp openssl"')
    p.add_argument("--coordinator-flags", default="", help='extra flags of the coordinator, e.g. "-avoid-misses 2"; one --out per flag set, since cell names do not carry them')
    p.add_argument("--signer-cpu-out", action="store_true", help="each signer writes its CPU time and request count when stopped, and the meta of the cell keeps them (needs a qth-signer that has -cpu-out)")
    add_local_options(p)
    p.set_defaults(func=sign)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    raise_on_signal()
    args.func(args)


if __name__ == "__main__":
    main()

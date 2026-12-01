#!/usr/bin/env python3
"""Runs signer-load measurements as plain processes on one host.

For hosts without Docker and netem. Signers, the quic-go front server and the
client are prebuilt binaries pinned to CPUs with taskset and talk over
loopback. The round trip to a signer is the signer's -reply-delay; there is no
client link delay and no loss.

calibrate  measures the handshake rate one signer set sustains: a (t, t)
           configuration under handshakes that restart as soon as they
           finish. The result, mu, is written to OUT/calibration.json.
sweep      offers handshakes at fixed rates given as multiples of mu,
           whether or not earlier ones finished, one cell per rate.
"""

import argparse
import itertools
import json
import os
import resource
import signal
import statistics
import subprocess
import sys
import time
from pathlib import Path

SIGNER_PORT = 7100
SERVER_ADDR = "127.0.0.1:4433"
READY_TIMEOUT_S = 30


def parse_config(token: str) -> dict:
    """scheme:t:n"""
    scheme, t, n = token.split(":")
    return {"scheme": scheme, "t": int(t), "n": int(n)}


def parse_delays(spec: str, n: int) -> list[float]:
    """A single value applies to every signer; a/b/c lists one value per signer."""
    values = [float(v) for v in spec.split("/")]
    if len(values) == 1:
        values *= n
    if len(values) != n:
        raise ValueError(f"delay spec {spec} does not match {n} signers")
    return values


def raise_open_files() -> None:
    _, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    resource.setrlimit(resource.RLIMIT_NOFILE, (hard, hard))


def spawn(cpus: str, command: list[str], log: Path) -> subprocess.Popen:
    return subprocess.Popen(
        ["taskset", "-c", cpus, *command], stdout=log.open("w"), stderr=subprocess.STDOUT,
        preexec_fn=raise_open_files, start_new_session=True,
    )


def wait_ready(process: subprocess.Popen, log: Path) -> None:
    deadline = time.monotonic() + READY_TIMEOUT_S
    while time.monotonic() < deadline:
        if "ready" in log.read_text():
            return
        if process.poll() is not None:
            break
        time.sleep(0.05)
    raise RuntimeError(f"{log} did not report ready: {log.read_text()[-500:]}")


def stop(processes: list[subprocess.Popen]) -> None:
    for process in processes:
        if process.poll() is None:
            process.send_signal(signal.SIGTERM)
    for process in processes:
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def ensure_keys(args, config: dict) -> Path:
    keys = args.keys / f"{config['scheme']}_t{config['t']}n{config['n']}"
    if not (keys / "public.json").exists():
        keys.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [args.bin / "dealer", "-scheme", config["scheme"], "-t", str(config["t"]), "-n", str(config["n"]), "-out", keys],
            check=True, capture_output=True,
        )
    return keys


def run_cell(args, cell: Path, config: dict, policy: str, delays: list[float], pacing: list[str], extra: dict) -> None:
    """Starts the signers and the server, runs the client to its end and
    writes meta.json. A cell that already has a meta.json is skipped."""
    if (cell / "meta.json").exists():
        print(f"skip {cell.name}", flush=True)
        return
    cell.mkdir(parents=True, exist_ok=True)
    keys = ensure_keys(args, config)
    signer_cpus = args.signer_cpus.split(",")
    if config["n"] > len(signer_cpus):
        raise ValueError(f"{config['n']} signers need more than {len(signer_cpus)} CPUs")
    meta = {
        **config, "policy": policy, "transport": args.transport, "signer_delays_ms": delays,
        "signer_cpu_list": ",".join(signer_cpus[:config["n"]]), "server_cpus": args.server_cpus,
        "client_cpus": args.client_cpus, "commit": args.commit,
        "started_unix": time.time(), "loadavg_before": os.getloadavg(), **extra,
    }
    processes = []
    try:
        addrs = []
        for i, delay in enumerate(delays, start=1):
            addr = f"127.0.0.1:{SIGNER_PORT + i}"
            log = cell / f"signer-{i}.log"
            process = spawn(signer_cpus[i - 1], [
                str(args.bin / "signer"), "-share", str(keys / f"share-{i}.json"), "-listen", addr,
                "-tls-listen", "", "-quic-listen", addr, "-reply-delay", f"{delay}ms",
            ], log)
            processes.append(process)
            wait_ready(process, log)
            addrs.append(addr)
        kind, _, conns = args.transport.partition(":")
        log = cell / "server.log"
        server = spawn(args.server_cpus, [
            str(args.bin / "server-quicgo"), "-listen", SERVER_ADDR, "-cert", str(keys / "cert.pem"),
            "-threshold-public", str(keys / "public.json"), "-signers", ",".join(addrs), "-policy", policy,
            "-transport", kind, "-signer-conns", conns or "1", "-trace-out", str(cell / "server-trace.jsonl"),
        ], log)
        processes.append(server)
        wait_ready(server, log)
        meta["client_started_unix"] = time.time()
        client = spawn(args.client_cpus, [
            str(args.bin / "client"), "-addr", SERVER_ADDR, "-ca", str(keys / "cert.pem"),
            "-out", str(cell / "client.jsonl"), *pacing,
        ], cell / "client.log")
        exit_code = client.wait()
    finally:
        stop(processes)
    meta.update(exit_code=exit_code, duration_s=time.time() - meta["started_unix"], loadavg_after=os.getloadavg())
    (cell / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(f"done {cell.name} exit={exit_code} {meta['duration_s']:.1f}s", flush=True)
    time.sleep(1)


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def calibrate(args) -> None:
    config = parse_config(args.config)
    if config["t"] != config["n"]:
        raise ValueError("calibration needs a (t, t) configuration, where every signer computes every share")
    cell = args.out / "calibration"
    pacing = ["-n", str(args.n), "-c", str(args.conc), "-gap", "0s"]
    run_cell(args, cell, config, "fixed", parse_delays(args.delays, config["n"]), pacing, {"concurrency": args.conc})
    measured = [r for r in read_jsonl(cell / "client.jsonl") if not r.get("warmup")]
    failed = sum(not r["ok"] for r in measured)
    begin = min(r["start_unix_ns"] for r in measured)
    end = max(r["start_unix_ns"] + r["t_hs_ms"] * 1e6 for r in measured)
    wall_s = (end - begin) / 1e9
    # Compute time the signers reported per second of wall time. Requests
    # that overlap on a signer each count the time they share its CPU, so a
    # saturated signer shows more than 1; one that waits for the server or
    # the client shows well below 1.
    busy: dict[int, float] = {}
    computes = []
    for trace in read_jsonl(cell / "server-trace.jsonl"):
        for call in trace["rounds"][-1]["calls"]:
            busy[call["signer"]] = busy.get(call["signer"], 0) + call["compute_ns"] / 1e9
            computes.append(call["compute_ns"] / 1e6)
    result = {
        "mu_per_s": len(measured) / wall_s, "handshakes": len(measured), "failed": failed, "wall_s": wall_s,
        "concurrency": args.conc, "share_compute_ms_median": statistics.median(computes),
        "signer_busy_share": {signer: seconds / wall_s for signer, seconds in sorted(busy.items())},
    }
    (args.out / "calibration.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result), flush=True)


def sweep(args) -> None:
    mu = args.mu or json.loads((args.out / "calibration.json").read_text())["mu_per_s"]
    matrix = itertools.product(
        [parse_config(token) for token in args.configs.split(",")],
        args.policies.split(","),
        args.delays.split(","),
        [float(v) for v in args.factors.split(",")],
    )
    for config, policy, delay_spec, factor in matrix:
        rate = round(factor * mu)
        name = f"{config['scheme']}_t{config['t']}n{config['n']}_{policy}_delay{delay_spec.replace('/', '-')}_x{factor:g}"
        pacing = ["-n", str(rate * args.seconds), "-rate", str(rate)]
        extra = {"rate": rate, "factor": factor, "mu_per_s": mu, "seconds": args.seconds}
        run_cell(args, args.out / args.stage / name, config, policy, parse_delays(delay_spec, config["n"]), pacing, extra)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mode", choices=["calibrate", "sweep"])
    parser.add_argument("--bin", required=True, type=Path, help="directory with the dealer, signer, server-quicgo and client binaries")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--keys", required=True, type=Path, help="directory for dealt keys; kept apart from the results")
    parser.add_argument("--commit", default="", help="commit the binaries were built from, recorded in meta.json")
    parser.add_argument("--transport", default="quic:4", help="signer transport and connections per signer, as kind:count")
    parser.add_argument("--signer-cpus", required=True, help="one CPU per signer in ID order, comma separated")
    parser.add_argument("--server-cpus", required=True, help="taskset CPU list of the front server")
    parser.add_argument("--client-cpus", required=True, help="taskset CPU list of the client")
    parser.add_argument("--delays", default="5", help="signer reply delays in ms; a/b/c gives one value per signer, commas separate cells (sweep)")
    parser.add_argument("--config", default="rsa:3:3", help="scheme:t:t (calibrate)")
    parser.add_argument("--conc", type=int, default=8, help="handshakes in flight (calibrate)")
    parser.add_argument("--n", type=int, default=4000, help="handshakes (calibrate)")
    parser.add_argument("--stage", default="sweep", help="subdirectory of OUT for the cells (sweep)")
    parser.add_argument("--configs", default="rsa:3:5", help="scheme:t:n, comma separated (sweep)")
    parser.add_argument("--policies", default="fastest,first,load", help="comma separated (sweep)")
    parser.add_argument("--factors", default="0.5,0.9,1.1", help="offered rates as multiples of mu, comma separated (sweep)")
    parser.add_argument("--seconds", type=int, default=10, help="length of the offered load (sweep)")
    parser.add_argument("--mu", type=float, default=0, help="handshakes per second; default reads OUT/calibration.json (sweep)")
    args = parser.parse_args()
    args.bin, args.out, args.keys = args.bin.resolve(), args.out.resolve(), args.keys.resolve()
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / f"run-{int(time.time())}.json").write_text(json.dumps({"argv": sys.argv[1:]}, indent=2) + "\n")
    calibrate(args) if args.mode == "calibrate" else sweep(args)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Runs rate and burst measurements as plain processes on one host.

For hosts without Docker and netem. Every program is a prebuilt binary pinned
to CPUs with taskset and talks over loopback. The round trip to a signer is
the signer's -reply-delay. Every cell records the CPU time each process used
and, for FROST signers, the time requests waited for and held the lock around
the FROST library.

limit  finds the rate a configuration sustains. Requests start at a fixed
       rate for a fixed time whether or not earlier ones finished. The rate
       grows by half until a cell is not sustained and is then bisected until
       the sustained and the unsustained rate differ by at most --tolerance.
       Without --front the requests are signatures made by coordinators
       (qth-signbench), one process per entry of --coord-cpus. With --front
       they are handshakes a client opens to a quic-go front server whose
       coordinator signs them.
burst  signs in waves of --bursts signatures started at the same instant, for
       every pool size in --pools.

A signer gets --cores CPUs, arranged by --layout:
one     one process on all of them.
split   one process per CPU; a coordinator uses one process of each signer,
        the same for all its signatures.
routed  one process per CPU; a coordinator uses every process and keeps the
        commitments and the sign request of a signature on one of them.

A cell is sustained when every request succeeded, the generator kept its
schedule, and the median time of the requests started in the last two seconds
exceeds that of the first two seconds by at most SUSTAIN_GROWTH_MS.
"""

import argparse
import itertools
import json
import math
import os
import random
import signal
import statistics
import sys
import time
from pathlib import Path

# run_procs.py는 저장소의 experiments/에 있다.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "experiments"))
from run_procs import SIGNER_PORT, ensure_keys, parse_delays, spawn, wait_ready  # noqa: E402

SUSTAIN_GROWTH_MS = 50.0
EDGE_SECONDS = 2
# Seconds the last request may start behind schedule.
GENERATOR_LAG_S = 0.3
# Traces kept per coordinator and second of a fixed-rate signbench cell.
TRACES_PER_SECOND = 200
PORTS_PER_SIGNER = 20
SERVER_ADDR = "127.0.0.1:4433"
LAYOUTS = ("one", "split", "routed")


def parse_config(token: str) -> dict:
    """scheme:t:n or scheme:t:n:pre"""
    parts = token.split(":")
    return {"scheme": parts[0], "t": int(parts[1]), "n": int(parts[2]), "precompute": parts[3:] == ["pre"]}


def config_name(config: dict) -> str:
    return f"{config['scheme']}{'-pre' if config['precompute'] else ''}_t{config['t']}n{config['n']}"


def reap(process) -> tuple[int, float]:
    """Waits for process; returns its exit code and CPU seconds (user + system)."""
    _, status, usage = os.wait4(process.pid, 0)
    process.returncode = os.waitstatus_to_exitcode(status)
    return process.returncode, usage.ru_utime + usage.ru_stime


def terminate(processes: list) -> list[float]:
    """Stops processes that still run; returns the CPU seconds of each."""
    for process in processes:
        if process.returncode is None:
            process.send_signal(signal.SIGTERM)
    return [reap(process)[1] if process.returncode is None else float("nan") for process in processes]


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def coordinator_flags(args, config: dict, policy: str, pool: int) -> list[str]:
    kind, _, conns = args.transport.partition(":")
    return [
        "-policy", policy, "-transport", kind, "-signer-conns", conns or "1",
        *(["-precompute"] if config["precompute"] else []), *(["-commit-pool", str(pool)] if pool else []),
        *(["-commit-batch", str(args.commit_batch)] if args.commit_batch else []),
    ]


def run_cell(args, cell: Path, config: dict, policy: str, delays: list[float], cores: int, pool: int,
             generator: list[str], requests: int, extra: dict) -> dict:
    """Starts the signers, runs the load to its end and writes meta.json,
    which is returned. A cell that already has one is not rerun."""
    meta_path = cell / "meta.json"
    if meta_path.exists():
        print(f"skip {cell.name}", flush=True)
        return json.loads(meta_path.read_text())
    cell.mkdir(parents=True, exist_ok=True)
    keys = ensure_keys(args, config)
    groups = [group.split(",") for group in args.signer_groups.split(";")]
    if config["n"] > len(groups) or any(cores > len(group) for group in groups[:config["n"]]):
        raise ValueError(f"{config['n']} signers with {cores} CPUs each do not fit --signer-groups")
    coordinator_cpus = [] if args.front else args.coord_cpus.split(";")
    if args.layout == "split" and (args.front or len(coordinator_cpus) % cores):
        raise ValueError("the split layout needs coordinators, in a number divisible by the CPUs per signer")
    backends = 1 if args.layout == "one" else cores
    meta = {
        **config, "policy": policy, "transport": args.transport, "signer_delays_ms": delays,
        "cores_per_signer": cores, "layout": args.layout, "processes_per_signer": backends,
        "signer_groups": [group[:cores] for group in groups[:config["n"]]], "front": args.front,
        "coord_cpus": coordinator_cpus, "server_cpus": args.server_cpus if args.front else "",
        "client_cpus": args.client_cpus if args.front else "", "commit_pool": pool,
        "commit_batch": args.commit_batch, "requests": requests, "commit": args.commit,
        "started_unix": time.time(), "loadavg_before": os.getloadavg(), **extra,
    }
    signers, generators, server = [], [], []
    try:
        for i, delay in enumerate(delays):
            for b in range(backends):
                cpus = ",".join(groups[i][:cores]) if args.layout == "one" else groups[i][b]
                addr = f"127.0.0.1:{SIGNER_PORT + PORTS_PER_SIGNER * i + b}"
                log = cell / f"signer-{i + 1}-{b}.log"
                process = spawn(cpus, [
                    str(args.bin / "signer"), "-share", str(keys / f"share-{i + 1}.json"), "-listen", addr,
                    "-tls-listen", "", "-quic-listen", addr, "-reply-delay", f"{delay}ms",
                    "-stats", str(cell / f"signer-{i + 1}-{b}.stats.json"),
                ], log)
                signers.append(process)
                wait_ready(process, log)

        def signer_addrs(coordinator: int) -> str:
            """The -signers value: every process of each signer, or the one
            process a coordinator of the split layout is bound to."""
            chosen = [coordinator % backends] if args.layout == "split" else range(backends)
            return ",".join(
                "|".join(f"127.0.0.1:{SIGNER_PORT + PORTS_PER_SIGNER * i + b}" for b in chosen)
                for i in range(config["n"]))

        flags = coordinator_flags(args, config, policy, pool)
        loads = time.time()
        if args.front:
            log = cell / "server.log"
            server.append(spawn(args.server_cpus, [
                str(args.bin / "server-quicgo"), "-listen", SERVER_ADDR, "-cert", str(keys / "cert.pem"),
                "-threshold-public", str(keys / "public.json"), "-signers", signer_addrs(0), *flags,
                "-trace-out", str(cell / "server-trace.jsonl"),
            ], log))
            wait_ready(server[0], log)
            loads = time.time()
            generators.append(spawn(args.client_cpus, [
                str(args.bin / "client"), "-addr", SERVER_ADDR, "-ca", str(keys / "cert.pem"),
                "-out", str(cell / "client.jsonl"), *generator,
            ], cell / "client.log"))
        else:
            share = [requests // len(coordinator_cpus)] * len(coordinator_cpus)
            share[0] += requests - sum(share)
            for j, cpus in enumerate(coordinator_cpus):
                generators.append(spawn(cpus, [
                    str(args.bin / "signbench"), "-public", str(keys / "public.json"), "-signers", signer_addrs(j),
                    *flags, "-n", str(share[j]), "-out", str(cell / f"sign-{j}.jsonl"),
                    "-summary", str(cell / f"sign-{j}.summary.json"), *generator,
                ], cell / f"coord-{j}.log"))
        results = [reap(process) for process in generators]
        meta["load_wall_s"] = time.time() - loads
        meta["generator_exit"] = [code for code, _ in results]
        meta["generator_cpu_s"] = [cpu for _, cpu in results]
    finally:
        terminate(generators)
        server_cpu = terminate(server)
        cpu = terminate(signers)
    meta["server_cpu_s"] = server_cpu[0] if server_cpu else None
    meta["signer_cpu_s"] = [sum(cpu[i * backends:(i + 1) * backends]) for i in range(config["n"])]
    # Lock accounting summed over the processes of each signer.
    meta["signer_lock"] = []
    for i in range(config["n"]):
        total: dict[str, dict[str, int]] = {}
        for path in cell.glob(f"signer-{i + 1}-*.stats.json"):
            for kind, stats in json.loads(path.read_text()).items():
                for key, value in stats.items():
                    total.setdefault(kind, {}).setdefault(key, 0)
                    total[kind][key] += value
        meta["signer_lock"].append(total)
    if args.front:
        records = [r for r in read_jsonl(cell / "client.jsonl") if not r.get("warmup")]
        meta["failed"] = requests - sum(1 for r in records if r["ok"])
    else:
        summaries = [json.loads(path.read_text()) for path in sorted(cell.glob("sign-*.summary.json"))]
        meta["failed"] = sum(s["failed"] for s in summaries) if len(summaries) == len(coordinator_cpus) else requests
    meta.update(duration_s=time.time() - meta["started_unix"], loadavg_after=os.getloadavg())
    meta_path.write_text(json.dumps(meta, indent=2) + "\n")
    print(f"done {cell.name} failed={meta['failed']} {meta['duration_s']:.1f}s", flush=True)
    time.sleep(1)
    return meta


def timed_requests(cell: Path, meta: dict) -> tuple[list[tuple[float, float]], float]:
    """(seconds after the generator's first request, time in ms) of every
    successful request with a record, and the seconds the last request
    started behind schedule."""
    points, lag = [], 0.0
    if meta["front"]:
        records = [r for r in read_jsonl(cell / "client.jsonl") if not r.get("warmup")]
        begin = min(r["start_unix_ns"] for r in records)
        planned = (len(records) - 1) / meta["rate"]
        lag = (max(r["start_unix_ns"] for r in records) - begin) / 1e9 - planned
        points = [((r["start_unix_ns"] - begin) / 1e9, r["t_hs_ms"]) for r in records if r["ok"]]
    else:
        for path in sorted(cell.glob("sign-*.summary.json")):
            summary = json.loads(path.read_text())
            planned = (summary["signatures"] - 1) / meta["rate_per_generator"]
            lag = max(lag, summary["last_start_ns"] / 1e9 - planned)
            for record in read_jsonl(path.with_name(path.name.replace(".summary.json", ".jsonl"))):
                if "error" not in record:
                    at = (record["start_unix_ns"] - summary["begin_unix_ns"]) / 1e9
                    points.append((at, record["total_ns"] / 1e6))
    return points, lag


def judge(cell: Path, meta: dict) -> dict:
    """Applies the sustained criterion to a fixed-rate cell."""
    points, lag = timed_requests(cell, meta)
    first = [ms for at, ms in points if at < EDGE_SECONDS]
    last = [ms for at, ms in points if at >= meta["seconds"] - EDGE_SECONDS]
    growth = statistics.median(last) - statistics.median(first) if first and last else float("inf")
    return {
        "sustained": meta["failed"] == 0 and lag <= GENERATOR_LAG_S and growth <= SUSTAIN_GROWTH_MS,
        "first_2s_ms": statistics.median(first) if first else None,
        "last_2s_ms": statistics.median(last) if last else None, "generator_lag_s": lag,
    }


def find_limit(args) -> None:
    config = parse_config(args.config)
    delays = parse_delays(args.delays, config["n"])
    generators = 1 if args.front else len(args.coord_cpus.split(";"))
    for cores in [int(v) for v in args.cores.split(",")]:
        name = f"{config_name(config)}_{args.policy}_c{cores}_{args.layout}{'_front' if args.front else ''}"

        def probe(rate: int) -> bool:
            per = rate / generators
            if args.front:
                generator = ["-n", str(rate * args.seconds), "-rate", str(rate)]
            else:
                generator = ["-rate", f"{per:g}", "-trace-every", str(max(1, round(per / TRACES_PER_SECOND)))]
            cell = args.out / args.stage / f"{name}_r{rate}"
            meta = run_cell(args, cell, config, args.policy, delays, cores, args.commit_pool, generator,
                            rate * args.seconds, {"rate": rate, "rate_per_generator": per, "seconds": args.seconds})
            verdict = judge(cell, meta)
            (cell / "verdict.json").write_text(json.dumps(verdict, indent=2) + "\n")
            return verdict["sustained"]

        def snap(rate: float) -> int:
            return max(generators, round(rate / generators) * generators)

        # The seed moves the first rate, and with it every later one, so
        # that repeated runs do not probe the same rates.
        jitter = random.Random(args.seed).uniform(0.88, 1.12) if args.seed else 1.0
        low, high, rate = 0, 0, snap(args.start_rate * (1 if args.absolute_start else cores) * jitter)
        for _ in range(12):  # grow or shrink by half until the limit is bracketed
            if probe(rate):
                low = rate
                if high:
                    break
                rate = snap(rate * 1.5)
            else:
                high = rate
                if low:
                    break
                rate = snap(rate / 1.5)
        while low and high and high / low > 1 + args.tolerance:
            rate = snap(math.sqrt(low * high))
            if rate in (low, high):
                break
            if probe(rate):
                low = rate
            else:
                high = rate
        result = {**config, "policy": args.policy, "cores_per_signer": cores, "layout": args.layout,
                  "front": args.front, "sustained_rate": low, "unsustained_rate": high}
        (args.out / args.stage / f"{name}.limit.json").write_text(json.dumps(result, indent=2) + "\n")
        print(json.dumps(result), flush=True)


def run_bursts(args) -> None:
    config = parse_config(args.config)
    delays = parse_delays(args.delays, config["n"])
    matrix = itertools.product(
        [int(v) for v in args.cores.split(",")], args.policies.split(","),
        [int(v) for v in args.pools.split(",")], [int(v) for v in args.bursts.split(",")])
    for cores, policy, pool, burst in matrix:
        batch = f"_batch{args.commit_batch}" if args.commit_batch else ""
        name = f"{config_name(config)}_{policy}_c{cores}_{args.layout}_pool{pool}{batch}_burst{burst}"
        generator = ["-burst", str(burst), "-gap", f"{args.gap_ms}ms"]
        run_cell(args, args.out / args.stage / name, config, policy, delays, cores, pool, generator,
                 burst * args.waves, {"burst": burst, "waves": args.waves, "gap_ms": args.gap_ms})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mode", choices=["limit", "burst"])
    parser.add_argument("--bin", required=True, type=Path, help="directory with the binaries")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--keys", required=True, type=Path, help="directory for dealt keys; kept apart from the results")
    parser.add_argument("--stage", required=True, help="subdirectory of OUT for the cells")
    parser.add_argument("--commit", default="", help="commit the binaries were built from, recorded in meta.json")
    parser.add_argument("--config", required=True, help="scheme:t:n[:pre]")
    parser.add_argument("--transport", default="quic:4", help="signer transport and connections per signer process, as kind:count")
    parser.add_argument("--delays", default="0", help="signer reply delays in ms; a/b/c gives one value per signer")
    parser.add_argument("--signer-groups", required=True, help="CPUs of each signer in ID order: groups separated by semicolons, CPUs by commas")
    parser.add_argument("--cores", default="1", help="CPUs per signer, comma separated")
    parser.add_argument("--layout", choices=LAYOUTS, default="one", help="processes of a signer and how coordinators use them")
    parser.add_argument("--coord-cpus", default="", help="taskset CPU list of each coordinator process, separated by semicolons")
    parser.add_argument("--front", action="store_true", help="offer handshakes to a quic-go front server instead of signatures (limit)")
    parser.add_argument("--server-cpus", default="", help="taskset CPU list of the front server (--front)")
    parser.add_argument("--client-cpus", default="", help="taskset CPU list of the client (--front)")
    parser.add_argument("--commit-pool", type=int, default=0, help="precomputed FROST commitments per signer process; 0 means the default (limit)")
    parser.add_argument("--commit-batch", type=int, default=0, help="FROST commitments per refill request; 0 means a quarter of the pool")
    parser.add_argument("--policy", default="fixed", help="selection policy (limit)")
    parser.add_argument("--start-rate", type=float, default=200, help="first offered rate per CPU of a signer, requests per second (limit)")
    parser.add_argument("--absolute-start", action="store_true", help="--start-rate is the whole first rate, whatever the CPUs per signer (limit)")
    parser.add_argument("--seed", type=int, default=0, help="moves the first rate by up to 12 percent; 0 leaves it (limit)")
    parser.add_argument("--seconds", type=int, default=10, help="length of the offered load (limit)")
    parser.add_argument("--tolerance", type=float, default=0.06, help="relative distance between the sustained and the unsustained rate at which the search stops (limit)")
    parser.add_argument("--policies", default="fastest,hedge", help="comma separated (burst)")
    parser.add_argument("--pools", default="256", help="precomputed FROST commitments per signer process, comma separated (burst)")
    parser.add_argument("--bursts", default="100", help="signatures per wave, comma separated (burst)")
    parser.add_argument("--waves", type=int, default=30, help="waves per cell (burst)")
    parser.add_argument("--gap-ms", type=float, default=100, help="pause between waves (burst)")
    args = parser.parse_args()
    if args.mode == "limit" and args.seconds <= 2 * EDGE_SECONDS:
        parser.error(f"--seconds must exceed {2 * EDGE_SECONDS}: the criterion compares the first and the last {EDGE_SECONDS} seconds")
    if args.front and not (args.mode == "limit" and args.server_cpus and args.client_cpus):
        parser.error("--front belongs to the limit mode and needs --server-cpus and --client-cpus")
    if not args.front and not args.coord_cpus:
        parser.error("--coord-cpus is needed without --front")
    args.bin, args.out, args.keys = args.bin.resolve(), args.out.resolve(), args.keys.resolve()
    (args.out / args.stage).mkdir(parents=True, exist_ok=True)
    (args.out / f"run-{int(time.time())}.json").write_text(json.dumps({"argv": sys.argv[1:]}, indent=2) + "\n")
    find_limit(args) if args.mode == "limit" else run_bursts(args)


if __name__ == "__main__":
    main()

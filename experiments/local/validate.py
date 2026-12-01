#!/usr/bin/env python3
"""Runs conditions that were measured with Docker and compares the result.

Every condition runs through run_local.py, the same way a campaign would run
it. The value that is compared is the median of the connection time T_hs
(handshake conditions) or of the signing delay D_sign (the loss condition),
computed with the nearest-rank rule of analyze.py. A condition passes when
the median differs from the Docker value by at most --tolerance ms. The loss
condition passes when the 99th percentile (p99) is inside a given range.

Conditions without a Docker value (the two certificate kinds) are only
reported.

  experiments/local/validate.py --out DIR            runs everything and prints a table
  experiments/local/validate.py --out DIR --only 3   runs the conditions whose id is listed
  experiments/local/validate.py --out DIR --n 20     fewer runs, for a quick check

Results stay in DIR and cells that are complete are not run again.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

EXPERIMENTS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(EXPERIMENTS))
sys.path.insert(0, str(EXPERIMENTS.parent / "analysis"))

from analyze import percentile, read_lines  # noqa: E402
from run_sign import cell_name, parse_config  # noqa: E402

TRANSPORT = "quic4"
SIGNER_RTT = "5"


def handshake_condition(cid: str, label: str, server: str, config: str, docker: float | None) -> dict:
    return {"id": cid, "label": label, "kind": "handshake", "server": server, "config": config, "docker": docker}


CONDITIONS = [
    {"id": "1", "label": "quic-go, key on the server, client RTT 20 ms", "kind": "inject", "server": "quic-go", "docker": 21.0},
    handshake_condition("2", "quic-go, remote Ed25519 (1,1), signer RTT 5 ms", "quic-go", "plain-ed25519:1:1", 26.2),
    handshake_condition("3", "quic-go, FROST (3,5) with nonces, signer RTT 5 ms", "quic-go", "frost:3:5:pre", 26.6),
    handshake_condition("4", "quic-go, threshold RSA (3,5), signer RTT 5 ms", "quic-go", "rsa:3:5", 31.4),
    handshake_condition("5", "aioquic, FROST (3,5) with nonces, signer RTT 5 ms", "aioquic", "frost:3:5:pre", 27.3),
    handshake_condition("6", "quiche, FROST (3,5) with nonces, signer RTT 5 ms", "quiche", "frost:3:5:pre", 26.4),
    handshake_condition("7", "s2n-quic, FROST (3,5) with nonces, signer RTT 5 ms", "s2n-quic", "frost:3:5:pre", 26.6),
    {
        "id": "8", "label": "FROST (3,5), signer RTT 5/5/20/20/80 ms, signer loss 2%, fastest, 1,000 runs (D_sign)", "kind": "loss",
        "docker_p50": 20.6, "docker_p99": 70.7, "p99_range": (60.0, 85.0),
    },
    {"id": "9", "label": "quic-go, Ed25519 certificate on the server, client RTT 20 ms", "kind": "inject", "server": "quic-go",
     "cert_kind": "ed25519", "docker": None},
    {"id": "10", "label": "quic-go, RSA-2048 certificate on the server, client RTT 20 ms", "kind": "inject", "server": "quic-go",
     "cert_kind": "rsa", "docker": None},
]


def run(command: list[str]) -> None:
    print("+", " ".join(command), flush=True)
    subprocess.run(command, check=True)


def median_t_hs(cell: Path) -> tuple[float, int, int]:
    records = [json.loads(line) for line in read_lines(cell / "client.jsonl")]
    measured = [r for r in records if not r["warmup"]]
    ok = [r["t_hs_ms"] for r in measured if r["ok"]]
    return (percentile(ok, 50) if ok else float("nan")), len(ok), len(measured)


def sign_percentiles(cell: Path, file: str) -> tuple[float, float, int]:
    traces = [json.loads(line) for line in read_lines(cell / file)]
    values = [t["total_ns"] / 1e6 for t in traces if "error" not in t]
    return percentile(values, 50), percentile(values, 99), len(values)


def run_condition(c: dict, args) -> dict:
    out = args.out / f"c{c['id']}"
    runner = [sys.executable, str(EXPERIMENTS / "run_local.py")]
    n = args.n or (1000 if c["kind"] == "loss" else 200)
    row = {"id": c["id"], "label": c["label"], "n": n}
    if c["kind"] == "inject":
        run([*runner, "inject", "--out", str(out), "--servers", c["server"], "--rtts", "20", "--n", str(n),
             "--cert-kind", c.get("cert_kind", "p256")])
        p50, ok, total = median_t_hs(next(out.glob(f"{c['server']}_*")))
        row.update(local=p50, ok=f"{ok}/{total}")
    elif c["kind"] == "handshake":
        run([*runner, "sign", "handshake", "--out", str(out), "--server", c["server"], "--configs", c["config"],
             "--policies", "fastest", "--transports", TRANSPORT, "--rtts", SIGNER_RTT, "--client-rtt", "20", "--n", str(n)])
        p50, ok, total = median_t_hs(out / cell_name(parse_config(c["config"]), "fastest", TRANSPORT, SIGNER_RTT, 0))
        row.update(local=p50, ok=f"{ok}/{total}")
    else:
        rtts = "5/5/20/20/80"
        for mode in ("bench", "handshake"):
            run([*runner, "sign", mode, "--out", str(out / mode), "--configs", "frost:3:5:pre", "--policies", "fastest",
                 "--transports", TRANSPORT, "--rtts", rtts, "--losses", "2", "--client-rtt", "20", "--n", str(n)])
        cell = out / "bench" / cell_name(parse_config("frost:3:5:pre"), "fastest", TRANSPORT, rtts, 2.0)
        p50, p99, ok = sign_percentiles(cell, "sign.jsonl")
        # The same condition behind a QUIC front server; D_sign is the server's own trace.
        hs_cell = out / "handshake" / cell_name(parse_config("frost:3:5:pre"), "fastest", TRANSPORT, rtts, 2.0)
        hp50, hp99, hok = sign_percentiles(hs_cell, "server-trace.jsonl")
        row.update(local=p50, local_p99=p99, ok=f"{ok}/{n}", handshake_p50=hp50, handshake_p99=hp99, handshake_ok=f"{hok}")
    return row


def judge(c: dict, row: dict, tolerance: float) -> None:
    if c["kind"] == "loss":
        low, high = c["p99_range"]
        row["docker"] = f"{c['docker_p50']} / {c['docker_p99']}"
        row["diff"] = round(row["local"] - c["docker_p50"], 2)
        row["verdict"] = "pass" if low <= row["local_p99"] <= high else "FAIL"
        return
    row["docker"] = c["docker"]
    if c["docker"] is None:
        row["diff"], row["verdict"] = "", "no Docker value"
        return
    row["diff"] = round(row["local"] - c["docker"], 2)
    row["verdict"] = "pass" if abs(row["diff"]) <= tolerance else "FAIL"


def table(rows: list[dict]) -> str:
    lines = ["| # | condition | Docker (ms) | local (ms) | difference (ms) | runs ok | verdict |", "| --- | --- | --- | --- | --- | --- | --- |"]
    for r in rows:
        if "local_p99" in r:
            local = f"{r['local']:.1f} / {r['local_p99']:.1f}"
        else:
            local = f"{r['local']:.1f}"
        lines.append(f"| {r['id']} | {r['label']} | {r['docker'] if r['docker'] is not None else '-'} | {local} | {r['diff']} | {r['ok']} | {r['verdict']} |")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--only", default="", help="condition ids, comma separated")
    parser.add_argument("--n", type=int, default=0, help="runs per condition; default 200, and 1000 for the loss condition")
    parser.add_argument("--tolerance", type=float, default=1.5, help="largest difference of the medians in ms")
    args = parser.parse_args()
    args.out = args.out.resolve()
    args.out.mkdir(parents=True, exist_ok=True)
    wanted = set(filter(None, args.only.split(",")))
    rows = []
    for c in CONDITIONS:
        if wanted and c["id"] not in wanted:
            continue
        row = run_condition(c, args)
        judge(c, row, args.tolerance)
        rows.append(row)
        print(f"condition {c['id']}: local {row['local']:.2f} ms, {row['verdict']}", flush=True)
    text = table(rows)
    (args.out / "validation.md").write_text(text + "\n")
    (args.out / "validation.json").write_text(json.dumps(rows, indent=2) + "\n")
    print(text)


if __name__ == "__main__":
    main()

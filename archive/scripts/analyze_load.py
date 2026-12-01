#!/usr/bin/env python3
"""Summarizes the signer-load measurements written by campaigns/load.sh.

usage: analyze_load.py RUN_DIR [RUN_DIR ...]

Each RUN_DIR holds calibration.json and the stage directories equal, regions
and, from campaigns/load-fine.sh, fine, whose factors are handshakes per
second divided by 100. The script writes cells.csv and limits.csv next to
the first RUN_DIR and prints both as Markdown tables.

A cell is sustained when every handshake succeeded and the median handshake
time of the handshakes started in the last two seconds exceeds that of the
first two seconds by at most SUSTAIN_GROWTH_MS. The limit of a configuration
and policy is the largest offered factor that every run sustained with all
smaller factors sustained too.
"""

import argparse
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

# analyze.py는 저장소의 analysis/에 있다.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "analysis"))
from analyze import percentile, read_lines  # noqa: E402
from analyze_repeat import table, write_csv  # noqa: E402

SUSTAIN_GROWTH_MS = 50.0
EDGE_SECONDS = 2


def records(path: Path) -> list[dict]:
    return [json.loads(line) for line in read_lines(path)]


def cell_row(run: str, stage: str, cell: Path) -> dict:
    meta = json.loads((cell / "meta.json").read_text())
    measured = [r for r in records(cell / "client.jsonl") if not r.get("warmup")]
    ok = [r for r in measured if r["ok"]]
    times = sorted(r["t_hs_ms"] for r in ok)
    first = [r["t_hs_ms"] for r in ok if r["wave"] < EDGE_SECONDS]
    last = [r["t_hs_ms"] for r in ok if r["wave"] >= meta["seconds"] - EDGE_SECONDS]
    growth = statistics.median(last) - statistics.median(first) if first and last else float("inf")

    delays = meta["signer_delays_ms"]
    traces = records(cell / "server-trace.jsonl")
    shares: dict[int, int] = defaultdict(int)
    waits = []
    for trace in traces:
        for call in trace["rounds"][-1]["calls"]:
            shares[call["signer"]] += 1
            waits.append((call["rtt_ns"] - call["compute_ns"]) / 1e6 - delays[call["signer"] - 1])
    sign_ms = sorted(trace["total_ns"] / 1e6 for trace in traces)
    total_shares = sum(shares.values()) or 1
    farthest = max(range(len(delays)), key=lambda i: delays[i]) + 1
    return {
        "run": run, "stage": stage, "t": meta["t"], "n": meta["n"], "policy": meta["policy"],
        "delays": "/".join(f"{d:g}" for d in delays), "factor": meta["factor"], "rate": meta["rate"],
        "handshakes": len(measured), "failed": len(measured) - len(ok),
        "t_hs_p50": percentile(times, 50) if times else float("nan"),
        "t_hs_p99": percentile(times, 99) if times else float("nan"),
        "first_2s_p50": statistics.median(first) if first else float("nan"),
        "last_2s_p50": statistics.median(last) if last else float("nan"),
        "sustained": len(ok) == len(measured) and growth <= SUSTAIN_GROWTH_MS,
        "d_sign_p50": percentile(sign_ms, 50) if sign_ms else float("nan"),
        "wait_p50": percentile(sorted(waits), 50) if waits else float("nan"),
        # Shares in the answers the coordinator used. Under the first policy
        # every signer computes a share for every signature, and only the t
        # that arrived first are counted here.
        "share_min_pct": 100 * min(shares.get(i, 0) for i in range(1, meta["n"] + 1)) / total_shares,
        "share_max_pct": 100 * max(shares.values(), default=0) / total_shares,
        "farthest_share_pct": 100 * shares.get(farthest, 0) / total_shares,
        "load_before": meta["loadavg_before"][0],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("runs", nargs="+", type=Path)
    args = parser.parse_args()

    rows = []
    for run in args.runs:
        calibration = json.loads((run / "calibration.json").read_text())
        print(f"{run.name}: mu = {calibration['mu_per_s']:.1f} handshakes per second, "
              f"share compute {calibration['share_compute_ms_median']:.2f} ms, reported compute time per second "
              + ", ".join(f"{v:.2f}" for v in calibration["signer_busy_share"].values()))
        for stage in ("equal", "regions", "fine"):
            for cell in sorted((run / stage).glob("*/meta.json")):
                rows.append(cell_row(run.name, stage, cell.parent))
    print()
    rows.sort(key=lambda r: (r["stage"], r["n"], r["policy"], r["factor"], r["run"]))

    header = list(rows[0])
    body = [[f"{row[k]:.1f}" if isinstance(row[k], float) and k != "factor" else row[k] for k in header] for row in rows]
    table(header, body)
    write_csv(args.runs[0].parent / "cells.csv", header, body)

    groups: dict[tuple, dict[float, list[bool]]] = defaultdict(lambda: defaultdict(list))
    for row in rows:
        groups[(row["stage"], row["t"], row["n"], row["policy"])][row["factor"]].append(row["sustained"])
    limits = []
    for (stage, t, n, policy), by_factor in sorted(groups.items()):
        limit = 0.0
        for factor in sorted(by_factor):
            if not all(by_factor[factor]):
                break
            limit = factor
        failing = sorted(f for f, flags in by_factor.items() if not all(flags))
        limits.append([stage, t, n, policy, f"{n / t:.2f}", limit, failing[0] if failing else "", max(by_factor)])
    header = ["stage", "t", "n", "policy", "n_over_t", "largest_sustained_factor", "first_failed_factor", "largest_offered_factor"]
    table(header, limits)
    write_csv(args.runs[0].parent / "limits.csv", header, limits)


if __name__ == "__main__":
    main()

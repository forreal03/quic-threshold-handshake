#!/usr/bin/env python3
"""Summarizes the measurements run_bench_procs.py wrote (campaigns/cores.sh
and campaigns/scaling.sh).

usage: analyze_scaling.py RUN_DIR [RUN_DIR ...]

Each RUN_DIR holds stage directories of cells. The script writes
rate-cells.csv, limits.csv, limits-summary.csv and pool-cells.csv next to the
first RUN_DIR and prints them as Markdown tables.

The limit of a configuration in a run is the bracket its rate search ended
with: the largest sustained and the smallest unsustained rate. Speedup is the
sustained rate over that of the same stage, scheme, policy and kind of request
with one CPU per signer in the same run, and efficiency is speedup over the
number of CPUs. limits-summary.csv gives the mean over the runs with the half
width of its 95% confidence interval (Student-t).

CPU use is the CPU time of a process group divided by the time from the first
request's start to the last one's end, in CPUs. The busiest signer is the one
that used the most CPU time. Lock columns describe the busiest signer of a
FROST configuration: the time it held the lock around the FROST library per
request, the share of the time its processes held the lock, and the mean time
a sign request waited for the lock.

pool-cells.csv describes the last call the winning signer set of a signature
waited for: the median of the time the signer reported for it, which covers
waiting for the lock and computing, and the median of the rest of its round
trip beyond the signer's reply delay.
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
from analyze_repeat import T95, table, write_csv  # noqa: E402

NAN = float("nan")
LIMIT_KEY = ("stage", "scheme", "t", "n", "policy", "front", "cpus", "layout")
AT_LIMIT = ("signer_cpus_used", "busiest_signer_cpus", "generator_cpus_used", "server_cpus_used",
            "signer_cpu_ms_per_sig", "signers_cpu_ms_per_sig", "lock_hold_ms_per_sig", "lock_busy", "lock_wait_ms",
            "request_p50")


def records(path: Path) -> list[dict]:
    return [json.loads(line) for line in read_lines(path)]


def normalize(meta: dict) -> dict:
    """Gives the meta.json of the first campaign the keys of the later ones."""
    if "layout" not in meta:
        meta["layout"] = "split" if meta.pop("split") else "one"
        meta["front"] = False
        meta["requests"] = meta.pop("signatures")
        meta["generator_cpu_s"] = meta.pop("coord_cpu_s")
        meta["server_cpu_s"] = None
        meta["signer_lock"] = []
        meta["commit_batch"] = meta.get("commit_batch", 0)
    return meta


def load_cell(cell: Path) -> dict:
    """meta.json with the signature traces, the request times in ms and the
    seconds from the first request's start to the last one's end."""
    meta = normalize(json.loads((cell / "meta.json").read_text()))
    if meta["front"]:
        client = [r for r in records(cell / "client.jsonl") if not r.get("warmup")]
        meta["traces"] = records(cell / "server-trace.jsonl")
        meta["times"] = [r["t_hs_ms"] for r in client if r["ok"]]
        begin = min(r["start_unix_ns"] for r in client)
        meta["span"] = (max(r["start_unix_ns"] + r["t_hs_ms"] * 1e6 for r in client) - begin) / 1e9
    else:
        summaries = [json.loads(path.read_text()) for path in sorted(cell.glob("sign-*.summary.json"))]
        meta["traces"] = []
        for j in range(len(summaries)):
            meta["traces"] += [r for r in records(cell / f"sign-{j}.jsonl") if "error" not in r]
        meta["times"] = [t["total_ns"] / 1e6 for t in meta["traces"]]
        meta["span"] = (max(s["end_unix_ns"] for s in summaries) - min(s["begin_unix_ns"] for s in summaries)) / 1e9
    return meta


def lock_of(meta: dict, signer: int) -> dict:
    """Lock accounting of one signer (0-based); empty without it."""
    stats = meta["signer_lock"][signer] if meta["signer_lock"] else {}
    return stats if stats.get("sign", {}).get("requests") else {}


def common_columns(meta: dict) -> dict:
    span, requests = meta["span"], meta["requests"]
    busiest = max(range(meta["n"]), key=lambda i: meta["signer_cpu_s"][i])
    lock = lock_of(meta, busiest)
    hold = sum(kind["hold_ns"] for kind in lock.values()) / 1e9 if lock else NAN
    return {
        "signer_cpus_used": statistics.mean(meta["signer_cpu_s"]) / span,
        "busiest_signer_cpus": meta["signer_cpu_s"][busiest] / span,
        "generator_cpus_used": sum(meta["generator_cpu_s"]) / span,
        "server_cpus_used": meta["server_cpu_s"] / span if meta["server_cpu_s"] else NAN,
        "signer_cpu_ms_per_sig": 1e3 * meta["signer_cpu_s"][busiest] / requests,
        "signers_cpu_ms_per_sig": 1e3 * sum(meta["signer_cpu_s"]) / requests,
        "lock_hold_ms_per_sig": 1e3 * hold / requests,
        "lock_busy": hold / (span * meta["processes_per_signer"]),
        "lock_wait_ms": lock["sign"]["wait_ns"] / lock["sign"]["requests"] / 1e6 if lock else NAN,
        "load_before": meta["loadavg_before"][0],
    }


def identity(run: str, stage: str, meta: dict) -> dict:
    return {
        "run": run, "stage": stage, "scheme": meta["scheme"], "t": meta["t"], "n": meta["n"],
        "policy": meta["policy"], "front": meta["front"], "cpus": meta["cores_per_signer"],
        "layout": meta["layout"], "processes": meta["processes_per_signer"],
    }


def rate_row(run: str, stage: str, cell: Path) -> dict:
    meta = load_cell(cell)
    verdict = json.loads((cell / "verdict.json").read_text())
    sign_ms = [t["total_ns"] / 1e6 for t in meta["traces"]]
    compute_ms = [call["compute_ns"] / 1e6 for t in meta["traces"] for call in t["rounds"][-1]["calls"]]
    return {
        **identity(run, stage, meta), "rate": meta["rate"], "sustained": verdict["sustained"],
        "failed": meta["failed"], "first_2s_p50": verdict["first_2s_ms"] or NAN,
        "last_2s_p50": verdict["last_2s_ms"] or NAN, "lag_s": verdict["generator_lag_s"],
        "request_p50": percentile(meta["times"], 50) if meta["times"] else NAN,
        "request_p99": percentile(meta["times"], 99) if meta["times"] else NAN,
        "d_sign_p50": percentile(sign_ms, 50) if sign_ms else NAN,
        "compute_p50": percentile(compute_ms, 50) if compute_ms else NAN,
        **common_columns(meta),
    }


def pool_row(run: str, stage: str, cell: Path) -> dict:
    meta = load_cell(cell)
    delays = meta["signer_delays_ms"]
    near = sorted(range(1, meta["n"] + 1), key=lambda i: delays[i - 1])[:meta["t"]]
    missed = [set(t.get("pool_missed", [])) for t in meta["traces"]]
    count = len(meta["traces"]) or 1
    locks = [lock_of(meta, i - 1) for i in near]
    waits = [lock["sign"]["wait_ns"] / lock["sign"]["requests"] / 1e6 for lock in locks if lock]
    holds = [lock["sign"]["hold_ns"] / lock["sign"]["requests"] / 1e6 for lock in locks if lock]
    slowest = [max(t["rounds"][-1]["calls"], key=lambda call: call["rtt_ns"]) for t in meta["traces"]]
    inside = [call["compute_ns"] / 1e6 for call in slowest]
    outside = [(call["rtt_ns"] - call["compute_ns"]) / 1e6 - delays[call["signer"] - 1] for call in slowest]
    return {
        **identity(run, stage, meta), "pool": meta["commit_pool"],
        "batch": meta["commit_batch"] or meta["commit_pool"] // 4, "burst": meta["burst"],
        "signatures": meta["requests"], "failed": meta["failed"],
        "d_sign_p50": percentile(meta["times"], 50), "d_sign_p90": percentile(meta["times"], 90),
        "d_sign_p99": percentile(meta["times"], 99),
        "miss_any_pct": 100 * sum(1 for m in missed if m) / count,
        "miss_near_pct": 100 * sum(1 for m in missed if m & set(near)) / count,
        "shares_per_sig": statistics.mean(t.get("hedge_shares", meta["t"]) for t in meta["traces"]),
        "wave_s": (meta["span"] - meta["gap_ms"] / 1e3 * meta["waves"]) / meta["waves"],
        "near_lock_wait_ms": statistics.mean(waits) if waits else NAN,
        "near_lock_hold_ms": statistics.mean(holds) if holds else NAN,
        "last_call_signer_p50": percentile(inside, 50), "last_call_rest_p50": percentile(outside, 50),
        **common_columns(meta),
    }


def mean_ci(values: list[float]) -> tuple[float, float]:
    """Mean and the half width of its 95% confidence interval; NaN when a
    value is missing."""
    if not values or any(v != v for v in values):
        return NAN, NAN
    if len(values) < 2:
        return values[0], NAN
    return statistics.mean(values), T95[len(values) - 1] * statistics.stdev(values) / len(values) ** 0.5


def show(path: Path, rows: list[dict], digits: dict[str, int]) -> None:
    header = list(rows[0])
    body = [[f"{row[k]:.{digits.get(k, 1)}f}" if isinstance(row[k], float) else row[k] for k in header] for row in rows]
    table(header, body)
    write_csv(path, header, body)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("runs", nargs="+", type=Path)
    args = parser.parse_args()
    out = args.runs[0].parent

    rates, limits, pools = [], [], []
    for run in args.runs:
        mine = []
        for stage in sorted(p for p in run.iterdir() if p.is_dir()):
            for path in sorted(stage.glob("*/meta.json")):
                if "rate" in json.loads(path.read_text()):
                    mine.append(rate_row(run.name, stage.name, path.parent))
                else:
                    pools.append(pool_row(run.name, stage.name, path.parent))
            for path in sorted(stage.glob("*.limit.json")):
                limit = json.loads(path.read_text())
                layout = limit.get("layout") or ("split" if limit["split"] else "one")
                limits.append({
                    "run": run.name, "stage": stage.name, "scheme": limit["scheme"], "t": limit["t"], "n": limit["n"],
                    "policy": limit["policy"], "front": limit.get("front", False), "cpus": limit["cores_per_signer"],
                    "layout": layout, "processes": 1 if layout == "one" else limit["cores_per_signer"],
                    "sustained": limit["sustained_rate"], "unsustained": limit["unsustained_rate"],
                })
        rates += mine
        by_cell = {tuple(row[k] for k in LIMIT_KEY) + (row["rate"],): row for row in mine}
        for limit in limits:
            if limit["run"] != run.name:
                continue
            key = tuple(limit[k] for k in LIMIT_KEY)
            base = next((b for b in limits if b["run"] == run.name and b["cpus"] == 1 and b["layout"] == "one"
                         and all(b[k] == limit[k] for k in LIMIT_KEY[:6])), None)
            at = by_cell.get(key + (limit["sustained"],), {})
            speedup = limit["sustained"] / base["sustained"] if base and base["sustained"] else NAN
            limit.update(
                speedup=speedup, efficiency=speedup / limit["cpus"],
                speedup_low=limit["sustained"] / base["unsustained"] if base and base["unsustained"] else NAN,
                speedup_high=limit["unsustained"] / base["sustained"] if base and base["sustained"] else NAN,
                **{column: at.get(column, NAN) for column in AT_LIMIT},
            )

    digits = {
        "signer_cpu_ms_per_sig": 4, "signers_cpu_ms_per_sig": 4, "lock_hold_ms_per_sig": 4, "compute_p50": 4,
        "d_sign_p50": 3, "request_p50": 3, "first_2s_p50": 3, "last_2s_p50": 3, "lag_s": 3, "speedup": 2,
        "efficiency": 2, "speedup_low": 2, "speedup_high": 2, "signer_cpus_used": 2, "busiest_signer_cpus": 2,
        "generator_cpus_used": 2, "server_cpus_used": 2, "lock_busy": 2, "lock_wait_ms": 3, "load_before": 2,
        "wave_s": 3, "near_lock_wait_ms": 3, "near_lock_hold_ms": 3, "speedup_mean": 2, "speedup_ci95": 2,
        "efficiency_mean": 2,
    }
    order = lambda r: (r["stage"], r["scheme"], r["n"], r["front"], r["policy"], r["processes"], r["cpus"])  # noqa: E731
    if rates:
        rates.sort(key=lambda r: order(r) + (r["rate"], r["run"]))
        show(out / "rate-cells.csv", rates, digits)
    if limits:
        limits.sort(key=lambda r: order(r) + (r["run"],))
        show(out / "limits.csv", limits, digits)
        groups: dict[tuple, list[dict]] = defaultdict(list)
        for limit in limits:
            groups[tuple(limit[k] for k in LIMIT_KEY)].append(limit)
        summary = []
        for key, runs in groups.items():
            sustained, sustained_ci = mean_ci([float(r["sustained"]) for r in runs])
            speedup, speedup_ci = mean_ci([r["speedup"] for r in runs])
            summary.append({
                **dict(zip(LIMIT_KEY, key)), "processes": runs[0]["processes"], "runs": len(runs),
                "sustained_mean": sustained, "sustained_ci95": sustained_ci,
                "sustained_min": min(r["sustained"] for r in runs), "sustained_max": max(r["sustained"] for r in runs),
                "unsustained_min": min(r["unsustained"] for r in runs),
                "speedup_mean": speedup, "speedup_ci95": speedup_ci, "efficiency_mean": speedup / key[6],
                **{column: statistics.mean(r[column] for r in runs) for column in AT_LIMIT},
            })
        summary.sort(key=order)
        show(out / "limits-summary.csv", summary, digits)
    if pools:
        pools.sort(key=lambda r: (r["stage"], r["burst"], r["pool"], -r["batch"], r["policy"], r["cpus"], r["run"]))
        show(out / "pool-cells.csv", pools, digits)


if __name__ == "__main__":
    main()

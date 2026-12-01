#!/usr/bin/env python3
"""기존 측정 기록에서 세 가지를 다시 센다. 새로 측정하지 않는다.

  e3-runs   E3의 회(run1~5)별 연결 시간 p99와 99.9번째 백분위수. 조건마다 한 줄.
  e5-grace  E5에서 멈추기 GRACE_S초 전부터 멈출 때까지 시작해 두 구간에서 뺀 연결의 성공률.
  pool-miss 쪼갬 조건의 서명 기록에서 사전 계산 풀이 모자랐던(pool_miss) 서명 수.

usage: analyze_geo_records.py {e3-runs,e5-grace,pool-miss} RESULTS_ROOT [--out FILE.md]

RESULTS_ROOT는 E1, E3, E5 폴더가 있는 곳(측정 서버의 결과 폴더나 저장소의 results/geo)이다.
연결 기록은 analyze_geo와 같은 읽기 함수를 쓴다. 방해받아 옮긴 폴더(disturbed*)는 읽지 않는다.
"""

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from analyze import percentile, read_lines  # noqa: E402
from analyze_geo import GRACE_S, stop_time_ns  # noqa: E402


def cells(root: Path):
    """meta.json이 있는 조건 폴더. disturbed*와 stopped* 아래는 뺀다."""
    for meta in sorted(root.rglob("meta.json")):
        if any(p.startswith(("disturbed", "stopped")) for p in meta.relative_to(root).parts):
            continue
        yield meta.parent


def records(cell: Path) -> list[dict]:
    return [json.loads(line) for line in read_lines(cell / "client.jsonl")]


def parts(cell: Path, root: Path) -> dict:
    """<구성>/<구현체>/<위치>/(run<r>/)<조건> 경로에서 이름을 뽑는다."""
    rel = cell.relative_to(root).parts
    run = next((p for p in rel if p.startswith("run") and p[3:].isdigit()), "")
    return {"config": rel[0], "impl": rel[1], "location": rel[2], "run": run, "cell": rel[-1]}


def policy_loss(cell: str) -> tuple[str, str]:
    """조건 폴더 이름 frost-pre_t3n9_hedge4_quic4_rtt..._loss1에서 정책과 손실."""
    fields = cell.split("_")
    return fields[2], fields[-1].removeprefix("loss")


def e3_runs(root: Path) -> list[str]:
    rows = defaultdict(list)
    for cell in cells(root / "E3"):
        p = parts(cell, root / "E3")
        ok = sorted(r["t_hs_ms"] for r in records(cell) if not r["warmup"] and r["ok"])
        policy, loss = policy_loss(p["cell"])
        rows[(p["location"], loss, policy)].append((p["run"], len(ok), percentile(ok, 50), percentile(ok, 99), percentile(ok, 99.9)))
    out = ["| 사용자 위치 | 손실(%) | 여유 | 회 | 연결 수 | 중앙값(ms) | p99(ms) | 99.9번째(ms) |", "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for (loc, loss, policy), runs in sorted(rows.items()):
        for run, n, p50, p99, p999 in sorted(runs):
            out.append(f"| {loc} | {loss} | {'1대 (' + policy + ')' if policy != 'fastest' else '0대 (fastest)'} | {run} | {n} | "
                       f"{p50:.1f} | {p99:.1f} | {p999:.1f} |")
    out += ["", "회마다 p99를 따로 구한 값이다. 표의 요약 p99는 회 5개를 합친 5,000회에서 구했다."]
    return out


def e5_grace(root: Path) -> list[str]:
    out = ["| 구성 | 사용자 위치 | 서명 방식 | 정책 | 뺀 구간의 연결 | 성공 | 성공률 | 멈추기 전 | 멈춘 뒤 |",
           "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for cell in cells(root / "E5"):
        p = parts(cell, root / "E5")
        meta = json.loads((cell / "meta.json").read_text())
        stop = stop_time_ns(meta)
        if stop is None:
            continue
        recs = [r for r in records(cell) if not r["warmup"]]
        grace = [r for r in recs if stop - GRACE_S * 1e9 <= r["start_unix_ns"] < stop]
        before = [r for r in recs if r["start_unix_ns"] < stop - GRACE_S * 1e9]
        after = [r for r in recs if r["start_unix_ns"] >= stop]
        ok = sum(1 for r in grace if r["ok"])
        name = {"near": "근처 서버 + 키 서버", "split_t3": "쪼갬"}.get(p["config"], p["config"])
        fields = p["cell"].split("_")
        scheme = fields[0]
        policy = fields[2]
        out.append(f"| {name} | {p['location']} | {scheme} | {policy} | {len(grace)} | {ok} | "
                   f"{100 * ok / len(grace):.0f}% | {sum(r['ok'] for r in before)}/{len(before)} | {sum(r['ok'] for r in after)}/{len(after)} |"
                   if grace else f"| {name} | {p['location']} | {scheme} | {policy} | 0 | | | | |")
    out += ["", f"멈추기 {GRACE_S:g}초 전부터 멈출 때까지 시작한 연결이다. 서명 도중에 signer가 죽을 수 있어 두 구간에서 뺐다."]
    return out


def pool_miss(root: Path) -> list[str]:
    rows = defaultdict(lambda: [0, 0, 0])
    for exp in sorted(p for p in root.iterdir() if p.is_dir() and p.name.startswith("E")):
        for cell in cells(exp):
            if not (cell / "server-trace.jsonl.gz").exists() and not (cell / "server-trace.jsonl").exists():
                continue
            p = parts(cell, exp)
            if not p["cell"].startswith("frost-pre"):
                continue
            policy, loss = policy_loss(p["cell"])
            stop = stop_time_ns(json.loads((cell / "meta.json").read_text()))
            for line in read_lines(cell / "server-trace.jsonl"):
                t = json.loads(line)
                # E5는 signer를 멈춘 시각 앞뒤로 나눈다.
                label = policy if stop is None else policy + (" (멈추기 전)" if t.get("start_unix_ns", 0) < stop else " (멈춘 뒤)")
                row = rows[(exp.name, p["impl"], label)]
                row[0] += 1
                row[1] += bool(t.get("pool_miss"))
                row[2] += "error" in t
    out = ["| 실험 | 구현체 | 정책 | 서명 수 | pool_miss | 오류 |", "| --- | --- | --- | --- | --- | --- |"]
    for (exp, impl, policy), (n, miss, errors) in sorted(rows.items()):
        out.append(f"| {exp} | {impl} | {policy} | {n:,} | {miss:,} | {errors:,} |")
    out += ["", "FROST 사전 계산(`frost-pre`) 조건의 서명 기록(예열 연결의 서명 포함)을 센 값이다. pool_miss는 사전 계산한 값이 모자라 그 자리에서 만든 서명이다."]
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=["e3-runs", "e5-grace", "pool-miss"])
    parser.add_argument("root", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    lines = {"e3-runs": e3_runs, "e5-grace": e5_grace, "pool-miss": pool_miss}[args.what](args.root)
    text = "\n".join(lines) + "\n"
    if args.out:
        args.out.write_text(text)
    sys.stdout.write(text)


if __name__ == "__main__":
    main()

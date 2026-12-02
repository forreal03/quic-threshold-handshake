#!/usr/bin/env python3
"""tuning_campaign.py의 결과 폴더를 읽어 표로 모은다.

폴더 구성은 OUT/{rsa,frost,avoid,decomp}/... 이고, 조건 폴더마다 meta.json이 있다.
방해받아 옮긴 폴더(disturbed*)는 읽지 않는다.

- 연결 시간은 client.jsonl(또는 .gz)의 t_hs_ms다. 예열 연결은 뺀다.
- 서명 지연은 server-trace.jsonl의 total_ns다. 예열 연결의 서명(첫 측정 연결보다 먼저 시작한 것)은 뺀다.
- c는 서명 지연의 중앙값에서 t번째로 가까운 signer까지의 왕복 시간을 뺀 값이다.
  왕복 시간은 meta.json의 signer_rtts_ms다. 계산한 왕복 시간과 측정한 서명 지연을 뺀 값이다.
- signer CPU 시간은 meta.json의 signer_cpu(signer가 서비스를 시작한 뒤 쓴 user + sys)를 모든 signer에서 더한 값이다.
  서명당 값은 서명 기록의 수로 나눈다. 예열 서명도 CPU에 들어 있으므로 예열 서명까지 센다.
- 평균은 사용자 위치별 중앙값의 평균이다.

출력: OUT_TABLES/{rsa,frost,avoid,decomp}.csv 와 report.md
"""

import argparse
import csv
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

from analyze import percentile, read_lines
from analyze_geo import GRACE_S, stop_time_ns

RSA_ORDER = ["old-bin", "base", "noblind", "openssl", "openssl-noblind", "vartime", "vartime-noblind"]


def fmt(value, digits=2) -> str:
    return "" if value is None else f"{value:.{digits}f}"


def cells(root: Path) -> list[Path]:
    # disturbed<N>/은 다시 측정하려고 따로 둔 방해받은 시도이고, stopped<N>/은 중간에 멈춘 시도다. 둘 다 뺀다.
    return sorted(m.parent for m in root.rglob("meta.json")
                  if not any(p.startswith(("disturbed", "stopped")) for p in m.parts) and m.parent != root)


def disturbance(cell: Path) -> dict | None:
    """재측정 상한에 닿아 방해받음으로 남은 작업이면 그 기록을, 아니면 None을 돌려준다."""
    mark = cell.parent / "DISTURBED.json"
    return json.loads(mark.read_text()) if mark.exists() else None


def load(cell: Path) -> dict | None:
    meta = json.loads((cell / "meta.json").read_text())
    out = {"cell": cell, "meta": meta, "records": [], "traces": []}
    try:
        records = [json.loads(line) for line in read_lines(cell / "client.jsonl")]
        out["records"] = [r for r in records if not r["warmup"]]
    except FileNotFoundError:
        pass
    for name in ("server-trace.jsonl", "sign.jsonl"):
        try:
            out["traces"] = [t for t in map(json.loads, read_lines(cell / name)) if "error" not in t]
            break
        except FileNotFoundError:
            continue
    out["all_traces"] = len(out["traces"])
    if out["records"] and out["traces"]:
        first = min(r["start_unix_ns"] for r in out["records"])
        out["traces"] = [t for t in out["traces"] if t["start_unix_ns"] >= first]
    return out


def d_t(meta: dict) -> float:
    """t번째로 가까운 signer까지의 왕복 시간(ms). 계산한 값이다."""
    return sorted(meta["signer_rtts_ms"])[meta["t"] - 1]


def med(values):
    return statistics.median(values) if values else None


def cpu_of(c: dict) -> dict:
    """signer CPU 시간(ms)의 합과 요청 수. 기록이 없으면 빈 값."""
    per = c["meta"].get("signer_cpu")
    if not per:
        return {"cpu_ms": None, "requests": None}
    return {"cpu_ms": sum(v["user_ns"] + v["sys_ns"] for v in per.values()) / 1e6,
            "requests": sum(v["requests"] for v in per.values())}


def round_stats(traces: list[dict]) -> dict:
    """서명 기록에서 서명 한 번의 시간을 나눈다. 단위는 ms, 값은 중앙값이다.

    합치기+검증 = total - 요청 라운드의 길이(coordinator가 라운드 밖에서 쓴 시간: 채우기, 합치기, 검증).
    전송 = 가장 늦게 온 응답의 왕복 - signer가 보고한 계산 시간 - 설정한 왕복 시간은 따로 구하지 않는다."""
    outside, calls_compute, last_rtt, last_compute = [], [], [], []
    for t in traces:
        wall = sum(r["wall_ns"] for r in t["rounds"])
        outside.append((t["total_ns"] - wall) / 1e6)
        for r in t["rounds"]:
            calls_compute += [c["compute_ns"] / 1e6 for c in r["calls"]]
        final = t["rounds"][-1]["calls"]
        if final:
            slowest = max(final, key=lambda c: c["rtt_ns"])
            last_rtt.append(slowest["rtt_ns"] / 1e6)
            last_compute.append(slowest["compute_ns"] / 1e6)
    return {"outside": med(outside), "share_compute": med(calls_compute), "last_rtt": med(last_rtt),
            "last_compute": med(last_compute)}


# ---------------------------------------------------------------- rsa

def rsa_rows(root: Path) -> list[dict]:
    rows = []
    for c in map(load, cells(root / "rsa")):
        meta = c["meta"]
        combo, location = c["cell"].parts[-3], c["cell"].parts[-2]
        times = [r["t_hs_ms"] for r in c["records"] if r["ok"]]
        d_sign = [t["total_ns"] / 1e6 for t in c["traces"]]
        stats = round_stats(c["traces"])
        cpu = cpu_of(c)
        rows.append({
            "combo": combo, "location": location, "n": len(c["records"]), "ok": sum(r["ok"] for r in c["records"]),
            "conn_p50": med(times), "conn_p99": percentile(times, 99) if times else None, "sign_p50": med(d_sign),
            "d_t": d_t(meta), "c": med(d_sign) - d_t(meta) if d_sign else None, "share_compute": stats["share_compute"],
            "outside": stats["outside"], "cpu_per_sig": cpu["cpu_ms"] / c["all_traces"] if cpu["cpu_ms"] and c["all_traces"] else None,
            "cpu_per_share": cpu["cpu_ms"] / cpu["requests"] if cpu["cpu_ms"] and cpu["requests"] else None,
        })
    return rows


def rsa_summary(rows: list[dict]) -> list[dict]:
    out = []
    for combo in RSA_ORDER:
        part = [r for r in rows if r["combo"] == combo]
        if not part:
            continue
        mean = lambda key: statistics.fmean([r[key] for r in part if r[key] is not None]) if any(  # noqa: E731
            r[key] is not None for r in part) else None
        out.append({"combo": combo, "locations": len(part), "n": sum(r["n"] for r in part), "ok": sum(r["ok"] for r in part),
                    **{k: mean(k) for k in ("conn_p50", "sign_p50", "c", "share_compute", "outside", "cpu_per_sig", "cpu_per_share")}})
    return out


# ---------------------------------------------------------------- frost

def frost_rows(root: Path, disturbed: bool = False) -> list[dict]:
    """깨끗한 FROST 결과의 표. disturbed가 참이면 방해받음으로 남은 작업만 따로 센다. 둘은 섞지 않는다."""
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for cell in cells(root / "frost"):
        mark = disturbance(cell)
        if (mark is not None) != disturbed:
            continue
        c = load(cell)
        c["mark"] = mark
        meta = c["meta"]
        groups[(c["cell"].parts[-2], meta["policy"], meta["signer_loss_pct"])].append(c)
    rows = []
    for (location, policy, loss), runs in sorted(groups.items()):
        times = [r["t_hs_ms"] for c in runs for r in c["records"] if r["ok"]]
        per_run_p99 = [percentile([r["t_hs_ms"] for r in c["records"] if r["ok"]], 99) for c in runs if c["records"]]
        traces = [t for c in runs for t in c["traces"]]
        shares = [t.get("hedge_shares") or t["threshold"] for t in traces]
        cpus = [cpu_of(c) for c in runs]
        total_cpu = sum(x["cpu_ms"] for x in cpus if x["cpu_ms"])
        total_sigs = sum(c["all_traces"] for c, x in zip(runs, cpus) if x["cpu_ms"])
        total = sum(len(c["records"]) for c in runs)
        rows.append({
            "location": location, "policy": policy, "loss": loss, "runs": len(runs), "n": total,
            "ok": sum(r["ok"] for c in runs for r in c["records"]), "conn_p50": med(times),
            "conn_p99": percentile(times, 99) if times else None,
            "p99_min": min(per_run_p99) if per_run_p99 else None, "p99_max": max(per_run_p99) if per_run_p99 else None,
            "shares_per_sig": statistics.fmean(shares) if shares else None,
            "hedge_fired": statistics.fmean([bool(t.get("hedge_fired")) for t in traces]) if traces else None,
            "cpu_per_sig": total_cpu / total_sigs if total_sigs else None,
            "others_worst_window_cores": max((c["mark"]["others_worst_window_cores"] for c in runs if c["mark"]), default=None),
        })
    return rows


def frost_summary(rows: list[dict]) -> list[dict]:
    out = []
    keys = sorted({(r["policy"], r["loss"]) for r in rows}, key=lambda k: (k[1], ["fastest", "hedge4", "hedge4d1.5"].index(k[0])))
    for policy, loss in keys:
        part = [r for r in rows if r["policy"] == policy and r["loss"] == loss]
        mean = lambda key: statistics.fmean([r[key] for r in part if r[key] is not None]) if any(  # noqa: E731
            r[key] is not None for r in part) else None
        out.append({"policy": policy, "loss": loss, "locations": len(part), "n": sum(r["n"] for r in part),
                    "ok": sum(r["ok"] for r in part),
                    **{k: mean(k) for k in ("conn_p50", "conn_p99", "p99_min", "p99_max", "shares_per_sig", "hedge_fired", "cpu_per_sig")}})
    return out


# ---------------------------------------------------------------- avoid

def avoid_rows(root: Path, disturbed: bool = False) -> list[dict]:
    """멈춘 signer 피하기의 표. disturbed가 참이면 방해받음으로 남은 작업만 센다. 둘은 섞지 않는다."""
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for cell in cells(root / "avoid"):
        mark = disturbance(cell)
        if (mark is not None) != disturbed:
            continue
        c = load(cell)
        c["mark"] = mark
        meta = c["meta"]
        state, location = c["cell"].parts[-4], c["cell"].parts[-2]
        groups[(state, location, meta["scheme"], meta["policy"])].append(c)
    rows = []
    for (state, location, scheme, policy), runs in sorted(groups.items()):
        row = {"state": state, "location": location, "scheme": scheme, "policy": policy, "runs": len(runs)}
        before, after, last_failure, rescued, retried = [], [], [], 0, 0
        for c in runs:
            stop = stop_time_ns(c["meta"])
            if stop is None:
                continue
            before += [r for r in c["records"] if r["start_unix_ns"] < stop - GRACE_S * 1e9]
            late = [r for r in c["records"] if r["start_unix_ns"] >= stop]
            after += late
            failed = [r["start_unix_ns"] - stop for r in late if not r["ok"]]
            last_failure.append(max(failed) / 1e9 if failed else 0.0)
            tail = [t for t in c["traces"] if t["start_unix_ns"] >= stop]
            rescued += sum(bool(t.get("rescued")) for t in tail)
            retried += sum(t.get("retries", 0) for t in tail)
        for name, part in (("before", before), ("after", after)):
            ok = [r["t_hs_ms"] for r in part if r["ok"]]
            row.update({f"{name}_n": len(part), f"{name}_ok": len(ok), f"{name}_p50": med(ok),
                        f"{name}_p99": percentile(ok, 99) if ok else None})
        row.update(last_failure_s=med(last_failure), rescued=rescued, retries=retried,
                   others_worst_window_cores=max((c["mark"]["others_worst_window_cores"] for c in runs if c["mark"]), default=None))
        rows.append(row)
    return rows


# ---------------------------------------------------------------- decomp

def decomp_rows(root: Path) -> list[dict]:
    rows = []
    for c in map(load, cells(root / "decomp")):
        stats = round_stats(c["traces"])
        d_sign = [t["total_ns"] / 1e6 for t in c["traces"]]
        rows.append({"name": c["cell"].parts[-2], "n": len(d_sign), "sign_p50": med(d_sign), "outside": stats["outside"],
                     "share_compute": stats["share_compute"], "last_rtt": stats["last_rtt"], "last_compute": stats["last_compute"],
                     "transport": (stats["last_rtt"] - stats["last_compute"]) if stats["last_rtt"] is not None else None})
    return rows


# ---------------------------------------------------------------- 출력

def write_csv(path: Path, rows: list[dict]) -> None:
    if rows:
        with path.open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows({k: ("" if v is None else (round(v, 4) if isinstance(v, float) else v)) for k, v in r.items()} for r in rows)


def md(headers: list[str], body: list[list[str]]) -> list[str]:
    return ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"] + [
        "| " + " | ".join(r) + " |" for r in body] + [""]


def report(root: Path, tables: Path) -> str:
    lines = []
    rsa, frost, avoid, decomp = rsa_rows(root), frost_rows(root), avoid_rows(root), decomp_rows(root)
    frost_dist = frost_rows(root, disturbed=True)
    avoid_dist = avoid_rows(root, disturbed=True)
    write_csv(tables / "avoid_disturbed.csv", avoid_dist)
    write_csv(tables / "frost_disturbed_by_location.csv", frost_dist)
    write_csv(tables / "rsa_by_location.csv", rsa)
    write_csv(tables / "rsa.csv", rsa_summary(rsa))
    write_csv(tables / "frost_by_location.csv", frost)
    write_csv(tables / "frost.csv", frost_summary(frost))
    write_csv(tables / "avoid.csv", avoid)
    write_csv(tables / "decomp.csv", decomp)
    if rsa:
        lines += ["## threshold RSA 여섯 조합", "", "사용자 위치별 중앙값의 평균이다. 단위는 ms다.", ""]
        lines += md(["조합", "위치", "연결 수", "성공", "연결 시간 중앙값", "서명 지연 중앙값", "c", "조각 계산(signer 보고)",
                     "라운드 밖(합치기, 검증)", "서명당 signer CPU", "조각당 signer CPU"],
                    [[r["combo"], str(r["locations"]), str(r["n"]), str(r["ok"]), fmt(r["conn_p50"]), fmt(r["sign_p50"]), fmt(r["c"]),
                      fmt(r["share_compute"]), fmt(r["outside"]), fmt(r["cpu_per_sig"]), fmt(r["cpu_per_share"], 3)]
                     for r in rsa_summary(rsa)])
    if frost:
        lines += ["## FROST 세 정책", "", "사용자 위치 세 곳의 값의 평균이다. 연결 시간은 단위가 ms다.", ""]
        lines += md(["정책", "손실(%)", "연결 수", "성공", "연결 시간 중앙값", "p99", "되풀이별 p99 최소", "최대", "서명당 조각 계산 수",
                     "넓힌 비율", "서명당 signer CPU(ms)"],
                    [[r["policy"], f"{r['loss']:g}", str(r["n"]), str(r["ok"]), fmt(r["conn_p50"]), fmt(r["conn_p99"]), fmt(r["p99_min"]),
                      fmt(r["p99_max"]), fmt(r["shares_per_sig"]), fmt(r["hedge_fired"], 3), fmt(r["cpu_per_sig"], 3)]
                     for r in frost_summary(frost)])
    if frost:
        lines += ["## FROST 위치별(깨끗한 값만)", "", "되풀이는 위치마다 다르다. 연결 시간은 단위가 ms다.", ""]
        lines += md(["위치", "정책", "손실(%)", "되풀이", "연결 수", "성공", "연결 시간 중앙값", "p99", "서명당 조각 계산 수", "넓힌 비율"],
                    [[r["location"], r["policy"], f"{r['loss']:g}", str(r["runs"]), str(r["n"]), str(r["ok"]), fmt(r["conn_p50"]),
                      fmt(r["conn_p99"]), fmt(r["shares_per_sig"]), fmt(r["hedge_fired"], 3)] for r in frost])
    if frost_dist:
        lines += ["## FROST 방해받은 값(깨끗한 값과 섞지 않았다)", "",
                  "재측정을 해도 다른 사용자의 작업이 CPU를 썼다. 마지막 시도의 5초 평균 중 가장 큰 값(코어 수)을 함께 적는다.", ""]
        lines += md(["위치", "정책", "손실(%)", "연결 수", "성공", "연결 시간 중앙값", "p99", "서명당 조각 계산 수", "방해(코어)"],
                    [[r["location"], r["policy"], f"{r['loss']:g}", str(r["n"]), str(r["ok"]), fmt(r["conn_p50"]), fmt(r["conn_p99"]),
                      fmt(r["shares_per_sig"]), fmt(r["others_worst_window_cores"], 2)] for r in frost_dist])
    if avoid:
        lines += ["## 멈춘 signer 피하기(깨끗한 값만)", "", "측정 시작 15초 뒤에 가장 가까운 signer를 멈췄다. 같은 위치의 되풀이는 합쳤다. 옵션 on과 off는 같은 되풀이가 모두 깨끗할 때만 짝이 맞는다.", ""]
        lines += md(["옵션", "위치", "서명 방식", "정책", "멈추기 전 성공", "중앙값", "멈춘 뒤 성공", "중앙값", "p99", "마지막 실패(멈춘 뒤 초)",
                     "구제", "다시 시작"],
                    [[r["state"], r["location"], r["scheme"], r["policy"], f"{r['before_ok']}/{r['before_n']}", fmt(r["before_p50"], 1),
                      f"{r['after_ok']}/{r['after_n']}", fmt(r["after_p50"], 1), fmt(r["after_p99"], 1), fmt(r["last_failure_s"], 1),
                      str(r["rescued"]), str(r["retries"])] for r in avoid])
    if avoid_dist:
        lines += ["## 멈춘 signer 피하기: 방해받은 값(깨끗한 값과 섞지 않았다)", "",
                  "재측정 상한에 닿아 방해받음으로 남은 작업이다. 방해(코어)는 마지막 시도의 5초 평균 중 가장 큰 값이다.", ""]
        lines += md(["옵션", "위치", "서명 방식", "정책", "되풀이", "멈추기 전 성공", "중앙값", "멈춘 뒤 성공", "중앙값", "p99", "구제", "다시 시작", "방해(코어)"],
                    [[r["state"], r["location"], r["scheme"], r["policy"], str(r["runs"]), f"{r['before_ok']}/{r['before_n']}",
                      fmt(r["before_p50"], 1), f"{r['after_ok']}/{r['after_n']}", fmt(r["after_p50"], 1), fmt(r["after_p99"], 1),
                      str(r["rescued"]), str(r["retries"]), fmt(r["others_worst_window_cores"], 2)] for r in avoid_dist])
    if decomp:
        lines += ["## signer 왕복 0 ms에서의 시간 분해", ""]
        lines += md(["조건", "서명 수", "서명 지연 중앙값", "라운드 밖", "조각 계산", "가장 늦은 응답의 왕복", "그 응답의 계산", "전송(왕복-계산)"],
                    [[r["name"], str(r["n"]), fmt(r["sign_p50"], 3), fmt(r["outside"], 3), fmt(r["share_compute"], 3), fmt(r["last_rtt"], 3),
                      fmt(r["last_compute"], 3), fmt(r["transport"], 3)] for r in decomp])
    return "\n".join(lines)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("root", type=Path, help="tuning_campaign.py의 --out")
    p.add_argument("--tables", type=Path, default=None, help="표를 쓸 폴더. 기본은 root/tables")
    args = p.parse_args()
    tables = args.tables or args.root / "tables"
    tables.mkdir(parents=True, exist_ok=True)
    text = report(args.root, tables)
    (tables / "report.md").write_text(text)
    sys.stdout.write(text)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""geo_campaign.py가 만든 결과 폴더를 읽어 표 하나로 모은다.

결과 폴더는 OUT/<실험>이다. predictions.csv가 있고, 그 안의 조건마다 실행기가
만든 폴더가 있다. 이 도구는 predictions.csv의 조건을 하나씩 찾아 읽는다.

- 연결 시간은 client.jsonl(또는 .gz)의 t_hs_ms다. 예열 연결은 뺀다.
- 서명 지연은 server-trace.jsonl(또는 .gz)의 total_ns다. 일반 서버는 없다.
- 되풀이(run1, run2, ...)는 표본을 합쳐 한 조건으로 본다.
- E5는 meta.json의 events와 client_started_unix로 멈춘 시각을 구하고, 연결의 start_unix_ns로 앞뒤를 나눈다.
- 조건 폴더에 meta.json이 없으면 아직 끝나지 않은 조건이다. 횟수 0으로 적는다.

출력은 표(table.csv)와 보고서(report.md)다. 보고서에는 구성별 평균과 최댓값,
계획서의 판정 기준에 대한 결과가 있다. 평균과 최댓값은 사용자 위치별 중앙값의
평균과 최댓값이다. 예측값은 계산이고, 측정값과 섞지 않는다.
"""

import argparse
import csv
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments"))
import geo_quiet  # noqa: E402
import placement  # noqa: E402
from analyze import percentile, read_lines

DEFAULT_CSV = Path(__file__).resolve().parent.parent / "data" / "geo" / "rtt_azure.csv"

CONFIG_NAMES = {"plain": "일반 서버", "near": "근처 서버 + 키 서버", "split": "쪼갬", "replicated": "일반 서버 복사"}
COLUMNS = [
    "실험", "구성", "구현체", "사용자 위치", "서명 방식", "t", "정책", "손실(%)", "동시 연결", "구간", "횟수", "성공 수",
    "연결 시간 중앙값(ms)", "연결 시간 p95(ms)", "연결 시간 p99(ms)", "서명 지연 중앙값(ms)", "계산 예측값(ms)",
    "측정-예측(ms)", "방해받음",
]
# 모든 지역에 signer를 둔 구성의 signer 수. geo_campaign.SIGNERS와 같다.
FULL_SIGNERS = 9
# E5에서 멈춘 시각 직전에 시작한 연결은 서명 도중에 signer가 죽을 수 있다. 멈추기 GRACE_S초 전부터
# 멈출 때까지 시작한 연결은 어느 구간에도 넣지 않는다. 연결 하나가 0.3초 안에 끝나는 조건이다.
GRACE_S = 1.0
# E5에서 멈춘 시각을 기준으로 나누는 구간 이름.
BEFORE, AFTER = "멈추기 전", "멈춘 뒤"
# 서명 방식이 같은 일반 서버와 비교한다. 같은 쪽: Ed25519 일반 서버 대 FROST, RSA 일반 서버 대 threshold RSA.
FAMILY = {"p256": "p256", "ed25519": "ed25519", "rsa": "rsa", "frost-pre": "ed25519", "frost": "ed25519",
          "plain-ed25519": "ed25519", "plain-rsa": "rsa"}
# 판정 기준. 계획서와 같다.
E1_MIN_GAIN = 0.30
E1_MATCH_MS = 5.0
E2_NEAR = 0.10


def config_label(row: dict) -> str:
    """구성 이름. 쪼갬은 t를, 복사는 곳 수를 붙인다."""
    name = CONFIG_NAMES[row["config"]]
    if row["config"] == "split":
        n = row.get("n", "")
        # 모든 지역(9곳)에 signer를 둔 구성은 n을 적지 않는다.
        return f"{name} t={row['t']}" + (f" n={n}" if n not in ("", None, str(FULL_SIGNERS)) else "")
    if row["config"] == "replicated":
        return f"{name} {row['k']}곳"
    return name


def stop_time_ns(meta: dict) -> float | None:
    """meta.json의 events와 client_started_unix에서 첫 번째 정지·멈춤 사건의 시각(ns). 없으면 None."""
    started = meta.get("client_started_unix")
    for item in filter(None, str(meta.get("events", "")).split(";")):
        fields = item.split(":")
        if started and fields[1] in ("stop", "pause"):
            return (started + float(fields[0])) * 1e9
    return None


def read_samples(cell: Path) -> dict | None:
    """조건 폴더 하나의 표본. 끝나지 않았으면 None.

    records는 (시작 시각 ns, 성공 여부, 연결 시간 ms), traces는 (시작 시각 ns, 서명 지연 ms)이다."""
    if not (cell / "meta.json").exists():
        return None
    try:
        records = [json.loads(line) for line in read_lines(cell / "client.jsonl")]
    except FileNotFoundError:
        return None
    meta = json.loads((cell / "meta.json").read_text())
    measured = [(r["start_unix_ns"], r["ok"], r["t_hs_ms"]) for r in records if not r["warmup"]]
    traces = []
    try:
        for line in read_lines(cell / "server-trace.jsonl"):
            t = json.loads(line)
            if "error" not in t:
                traces.append((t.get("start_unix_ns", 0), t["total_ns"] / 1e6))
    except FileNotFoundError:
        pass
    mark = None
    # 표시 파일은 작업 폴더(조건 폴더의 부모)에 있다. geo_campaign.py --accept-disturbed가 쓴다.
    if (cell.parent / "DISTURBED.json").exists():
        mark = json.loads((cell.parent / "DISTURBED.json").read_text())
    return {"records": measured, "traces": traces, "stop_ns": stop_time_ns(meta), "disturbed": mark}


def find_cell(folder: Path, p: dict) -> Path:
    """predictions.csv가 가리키는 조건 폴더. 일반 서버는 실행기가 이름을 조금 다르게 지었어도 찾는다."""
    cell = folder / p["cell"]
    if (cell / "meta.json").exists() or p["config"] not in ("plain", "replicated"):
        return cell
    prefix, conc = f"{p['impl']}_rtt{float(p['client_rtt_ms']):g}_", f"_c{p['conc']}"
    found = [d for d in cell.parent.glob("*") if d.name.startswith(prefix) and (conc + "_") in d.name + "_"
             and (d / "meta.json").exists()]
    return found[0] if len(found) == 1 else cell


def r1(value) -> str:
    return "" if value is None else f"{value:.1f}"


def periods(p: dict) -> list[str]:
    """E5의 조건은 멈춘 시각 앞뒤 두 구간으로 나눈다. 나머지는 구간이 없다."""
    return [BEFORE, AFTER] if p.get("stop_at_s") not in (None, "") else [""]


def split_samples(samples: dict, period: str) -> tuple[list, list]:
    """구간에 드는 연결 기록과 서명 기록. 멈춘 시각 이후에 시작한 것이 '멈춘 뒤'다.
    멈추기 GRACE_S초 전부터 멈출 때까지 시작한 연결은 어느 구간에도 넣지 않는다."""
    stop = samples["stop_ns"]
    if not period or stop is None:
        return (samples["records"], samples["traces"]) if not period else ([], [])
    keep = (lambda t: t < stop - GRACE_S * 1e9) if period == BEFORE else (lambda t: t >= stop)
    return [r for r in samples["records"] if keep(r[0])], [t for t in samples["traces"] if keep(t[0])]


def load_rows(folders: list[Path]) -> list[dict]:
    """predictions.csv의 조건마다 측정 표본을 합쳐 표의 한 줄로 만든다."""
    pooled: dict[tuple, dict] = {}
    for folder in folders:
        with (folder / "predictions.csv").open(newline="") as f:
            predictions = list(csv.DictReader(f))
        for p in predictions:
            samples = read_samples(find_cell(folder, p))
            for period in periods(p):
                key = (p["exp"], p["config"], p["impl"], p["location"], p["scheme"], p["t"], p.get("n", ""), p["k"], p["policy"],
                       float(p["loss_pct"]), int(p["conc"]), period)
                entry = pooled.setdefault(key, {"p": p, "n": 0, "ok": [], "d_sign": [], "cells": 0, "done": 0, "disturbed": []})
                entry["cells"] += 1
                if samples:
                    records, traces = split_samples(samples, period)
                    entry["done"] += 1
                    entry["n"] += len(records)
                    entry["ok"] += [t for _, ok, t in records if ok]
                    entry["d_sign"] += [d for _, d in traces]
                    if samples.get("disturbed"):
                        entry["disturbed"].append(samples["disturbed"])
    rows = []
    for key, entry in pooled.items():
        p, ok, period = entry["p"], entry["ok"], key[-1]
        after = period == AFTER
        raw = p.get("predicted_after_ms", "") if after else p["predicted_ms"]
        predicted = float(raw) if raw not in ("", None) else None
        median = percentile(ok, 50) if ok else None
        rows.append({
            **p,
            "label": config_label(p),
            "signers": p.get("n", ""),
            "loss": float(p["loss_pct"]),
            "conc": int(p["conc"]),
            "period": period,
            "predicted": predicted,
            "expect_after": p.get("expect_after", "") if after else "",
            "n": entry["n"], "ok_count": len(ok), "cells": entry["cells"], "done": entry["done"],
            "p50": median,
            "p95": percentile(ok, 95) if ok else None,
            "p99": percentile(ok, 99) if ok else None,
            "d_sign_p50": percentile(entry["d_sign"], 50) if entry["d_sign"] else None,
            "diff": None if median is None or predicted is None else median - predicted,
            "disturbed": entry["disturbed"],
        })
    order = {"plain": 0, "near": 1, "split": 2, "replicated": 3}
    rows.sort(key=lambda r: (r["exp"], order[r["config"]], r["label"], r["impl"], r["scheme"], r["policy"], r["loss"],
                             r["conc"], r["location"], r["period"] != AFTER))
    return rows


def table_rows(rows: list[dict]) -> list[list[str]]:
    out = []
    for r in rows:
        out.append([
            r["exp"], r["label"], r["impl"], r["location"], r["scheme"], r["t"], r["policy"], f"{r['loss']:g}",
            str(r["conc"]), r["period"], str(r["n"]), str(r["ok_count"]), r1(r["p50"]), r1(r["p95"]), r1(r["p99"]),
            r1(r["d_sign_p50"]), r1(r["predicted"]), "" if r["diff"] is None else f"{r['diff']:+.1f}",
            "예" if r.get("disturbed") else "",
        ])
    return out


def group_key(r: dict) -> tuple:
    return (r["exp"], r["config"], r["label"], r["impl"], r["scheme"], r["policy"], r["loss"], r["conc"], r["period"])


def decompose(done: list[dict]) -> dict:
    """연결 시간 중앙값을 client 왕복, 서명 지연 중앙값, 나머지로 나눈다. 사용자 위치별 값의 평균이다.

    client 왕복은 predictions.csv의 client_rtt_ms다. 쪼갬과 근처 서버는 L이고 일반 서버는 L + d다.
    서명 지연은 서버 추적의 total_ns 중앙값이고, 일반 서버는 서명 지연이 없어 0으로 둔다.
    나머지는 측정 연결 시간 - client 왕복 - 서명 지연이다. 음수가 될 수 있다. 서명 지연의 중앙값과 연결 시간의
    중앙값은 서로 다른 표본의 중앙값이고, 서명 지연에는 예열 연결의 서명이 들어 있기 때문이다.
    c는 쪼갬의 서명 지연에서 t번째로 가까운 signer까지의 왕복(계산)을 뺀 값이다. 조각 서명과 합치기에 드는 추가 시간이다."""
    if not done:
        return {"client_mean": None, "sign_mean": None, "rest_mean": None, "c_mean": None, "has_sign": False}
    client = [float(m["client_rtt_ms"]) for m in done]
    sign = [m["d_sign_p50"] or 0.0 for m in done]
    rest = [m["p50"] - c - d for m, c, d in zip(done, client, sign)]
    has_sign = all(m["d_sign_p50"] is not None for m in done)
    c_mean = None
    if has_sign and done[0]["config"] == "split" and all(m["predicted"] is not None and not m["period"] for m in done):
        c_mean = statistics.fmean(d - (m["predicted"] - c) for m, c, d in zip(done, client, sign))
    return {"client_mean": statistics.fmean(client), "sign_mean": statistics.fmean(sign), "rest_mean": statistics.fmean(rest),
            "c_mean": c_mean, "has_sign": has_sign}


def summarize_groups(rows: list[dict], total_locations: int | None = None) -> list[dict]:
    """구성별 평균과 최댓값. 사용자 위치별 중앙값에서 구한다.

    total_locations는 왕복 시간 표의 지역 수다. 그보다 적은 위치만 측정한 구성은 완전하지 않다."""
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        groups[group_key(r)].append(r)
    out = []
    for key, members in groups.items():
        done = [m for m in members if m["p50"] is not None]
        complete = len(done) == len(members) and len(members) >= (total_locations or 0)
        out.append({
            "key": key, "exp": key[0], "config": key[1], "label": key[2], "impl": key[3], "scheme": key[4],
            "policy": key[5], "loss": key[6], "conc": key[7], "period": key[8],
            "locations": len(members), "measured": len(done), "complete": complete,
            "mean": statistics.fmean(m["p50"] for m in done) if done else None,
            "max": max(m["p50"] for m in done) if done else None,
            "pred_mean": statistics.fmean(m["predicted"] for m in members if m["predicted"] is not None)
            if any(m["predicted"] is not None for m in members) else None,
            "pred_max": max((m["predicted"] for m in members if m["predicted"] is not None), default=None),
            "p99_mean": statistics.fmean(m["p99"] for m in done) if done else None,
            **decompose(done),
            "fail": sum(m["n"] - m["ok_count"] for m in members),
            "n": sum(m["n"] for m in members),
        })
    return out


def md_table(headers: list[str], body: list[list[str]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + " --- |" * len(headers)]
    lines += ["| " + " | ".join(row) + " |" for row in body]
    return lines


def verdict_word(passed: bool | None) -> str:
    return "판정할 수 없다" if passed is None else "성립" if passed else "성립하지 않는다"


def pick(groups: list[dict], **conds) -> dict | None:
    for g in groups:
        if all(g[k] == v for k, v in conds.items()):
            return g
    return None


def baseline(groups: list[dict], exp: str, impl: str, scheme: str) -> tuple[dict | None, str]:
    """쪼갬의 서명 방식과 같은 방식의 일반 서버 구성. 없으면 P-256 일반 서버(서명 방식이 다르다)."""
    same = pick(groups, exp=exp, config="plain", impl=impl, scheme=FAMILY[scheme])
    if same:
        return same, same["scheme"]
    other = pick(groups, exp=exp, config="plain", impl=impl, scheme="p256")
    return other, "p256 (서명 방식이 다르다)" if other else ""


def judge_e1(groups: list[dict], rows: list[dict]) -> list[str]:
    lines = ["## E1", "", f"기준: 쪼갬(t=3)의 평균이 일반 서버(키 한 곳)의 평균보다 {E1_MIN_GAIN:.0%} 이상 짧다. "
             f"측정 중앙값이 계산값과 {E1_MATCH_MS:g} ms 안에서 맞는지도 본다.", ""]
    body, passed_all = [], []
    for g in [g for g in groups if g["exp"] == "E1" and g["label"] == "쪼갬 t=3"]:
        base, base_scheme = baseline(groups, "E1", g["impl"], g["scheme"])
        ok = base and base["complete"] and g["complete"] and base["mean"] and g["mean"] is not None
        gain = 1 - g["mean"] / base["mean"] if ok else None
        passed = None if gain is None else gain >= E1_MIN_GAIN
        passed_all.append(passed)
        cells = [r for r in rows if r["exp"] == "E1" and group_key(r) == g["key"] and r["diff"] is not None]
        near = sum(1 for r in cells if abs(r["diff"]) <= E1_MATCH_MS)
        body.append([
            g["impl"], g["scheme"], base_scheme, r1(base["mean"]) if base else "", r1(g["mean"]),
            "" if gain is None else f"{gain:.1%}", f"{near}/{len(g_rows(rows, g))}", verdict_word(passed),
        ])
    if not body:
        return lines + ["E1 결과가 없다.", ""]
    lines += md_table(["구현체", "쪼갬의 서명 방식", "비교한 일반 서버", "일반 서버 평균(ms)", "쪼갬 평균(ms)", "짧아진 비율",
                       f"계산값과 {E1_MATCH_MS:g} ms 안인 위치", "판정"], body)
    lines += ["", conclusion("E1", passed_all)]
    return lines


def g_rows(rows: list[dict], g: dict) -> list[dict]:
    return [r for r in rows if group_key(r) == g["key"]]


def conclusion(exp: str, passed: list[bool | None]) -> str:
    if not passed or any(p is None for p in passed):
        return f"{exp} 결론: 사용자 위치가 모두 측정되지 않아 전체를 판정할 수 없다."
    if all(passed):
        return f"{exp} 결론: 모든 조건에서 성립했다."
    return f"{exp} 결론: 기준을 채우지 못한 조건이 있다. 계획서에 따라 주장을 철회하고 원인을 보고한다."


def judge_e2(groups: list[dict]) -> list[str]:
    lines = ["## E2", "", f"기준: 쪼갬 4곳 협력(t=4)의 평균이 일반 서버와 {E2_NEAR:.0%} 안으로 비슷하다. "
             "5곳 협력(t=5)에서는 일반 서버가 더 빠르다(역전).", ""]
    body, passed_all = [], []
    for g4 in [g for g in groups if g["exp"] == "E2" and g["label"] == "쪼갬 t=4"]:
        base, base_scheme = baseline(groups, "E2", g4["impl"], g4["scheme"])
        g5 = pick(groups, exp="E2", label="쪼갬 t=5", impl=g4["impl"], scheme=g4["scheme"])
        ready = base and g5 and all(x["complete"] and x["mean"] is not None for x in (base, g4, g5))
        near = abs(g4["mean"] / base["mean"] - 1) <= E2_NEAR if ready else None
        flip = g5["mean"] > base["mean"] if ready else None
        passed = None if not ready else near and flip
        passed_all.append(passed)
        body.append([
            g4["impl"], g4["scheme"], base_scheme, r1(base["mean"]) if base else "", r1(g4["mean"]),
            r1(g5["mean"]) if g5 else "",
            "" if not ready else f"{g4['mean'] / base['mean'] - 1:+.1%}", "" if near is None else "예" if near else "아니오",
            "" if flip is None else "예" if flip else "아니오", verdict_word(passed),
        ])
    if not body:
        return lines + ["E2 결과가 없다.", ""]
    lines += md_table(["구현체", "서명 방식", "비교한 일반 서버", "일반 서버 평균(ms)", "t=4 평균(ms)", "t=5 평균(ms)", "t=4와 일반 서버의 차이",
                       "t=4가 10% 안", "t=5에서 역전", "판정"], body)
    lines += ["", conclusion("E2", passed_all)]
    return lines


def judge_e3(rows: list[dict]) -> list[str]:
    lines = ["## E3", "", "기준: 여유 signer 1대를 두면 99번째 백분위수(p99)가 여유가 없을 때보다 줄어든다. "
             "손실이 있는 조건(1%와 2%)에서 모든 구현체와 사용자 위치가 줄어야 성립한다.", ""]
    pairs = defaultdict(dict)
    for r in rows:
        if r["exp"] == "E3" and r["config"] == "split":
            pairs[(r["impl"], r["location"], r["scheme"], r["t"], r["loss"])][r["policy"]] = r
    body = []
    by_loss = defaultdict(list)
    for (impl, loc, scheme, t, loss), policies in sorted(pairs.items()):
        spare0 = policies.get("fastest")
        spare1 = next((v for k, v in policies.items() if k.startswith("hedge")), None)
        ready = spare0 and spare1 and spare0["p99"] is not None and spare1["p99"] is not None
        reduced = spare1["p99"] < spare0["p99"] if ready else None
        if loss > 0:
            by_loss[loss].append(reduced)
        body.append([
            impl, loc, scheme, f"{loss:g}", r1(spare0["p99"]) if spare0 else "", r1(spare1["p99"]) if spare1 else "",
            "" if not ready else f"{spare1['p99'] - spare0['p99']:+.1f}", "" if reduced is None else "예" if reduced else "아니오",
        ])
    if not body:
        return lines + ["E3 결과가 없다.", ""]
    lines += md_table(["구현체", "사용자 위치", "서명 방식", "손실(%)", "여유 0대 p99(ms)", "여유 1대 p99(ms)", "차이(ms)",
                       "줄었다"], body)
    lines += [""]
    passed_all = []
    for loss, flags in sorted(by_loss.items()):
        passed = None if any(f is None for f in flags) else all(flags)
        passed_all.append(passed)
        lines.append(f"- 손실 {loss:g}%: {sum(1 for f in flags if f)}/{len(flags)}곳에서 줄었다. {verdict_word(passed)}.")
    lines += ["", conclusion("E3", passed_all) if passed_all else "손실이 있는 조건이 없어 판정할 수 없다."]
    return lines


def pct(ok: int, n: int) -> str:
    return "" if not n else f"{ok / n:.1%}"


def judge_e5(rows: list[dict]) -> list[str]:
    lines = ["## E5", "",
             "기준: signer 한 대를 멈춘 뒤에도 성공률이 100%다. 쪼갬은 사용자에게 가장 가까운 signer를, 근처 서버 + 키 서버는 "
             "키 서버를 멈춘다. 멈춘 시각 이후에 시작한 연결이 '멈춘 뒤'다. 멈추기 1초 전부터 멈출 때까지 시작한 연결은 서명 도중에 signer가 죽을 수 있어 두 구간에서 뺐다. 판정은 여유 signer를 쓰는 정책"
             "(FROST는 hedge, threshold RSA는 first)의 쪼갬에만 한다. fastest는 멈춘 signer를 계속 골라 실패하는 것이 "
             "이전 단계의 결과다. 근처 서버 + 키 서버는 실패가 예상이다.", ""]
    e5 = [r for r in rows if r["exp"] == "E5"]
    if not e5:
        return lines + ["E5 결과가 없다.", ""]
    by = defaultdict(dict)
    for r in e5:
        by[(r["config"], r["impl"], r["location"], r["scheme"], r["policy"])][r["period"]] = r
    body, passed_all = [], []
    for (config, impl, loc, scheme, policy), parts in sorted(by.items()):
        b, a = parts.get(BEFORE), parts.get(AFTER)
        judged = config == "split" and policy != "fastest"
        ready = bool(a and a["n"])
        passed = (a["ok_count"] == a["n"]) if ready else None
        if judged:
            passed_all.append(passed)
        expect = a["expect_after"] if a else ""
        body.append([
            CONFIG_NAMES[config], impl, loc, scheme, policy,
            f"{b['ok_count']}/{b['n']}" if b else "", r1(b["p50"]) if b else "", r1(b["predicted"]) if b else "",
            f"{a['ok_count']}/{a['n']}" if a else "", pct(a["ok_count"], a["n"]) if a else "",
            r1(a["p50"]) if a else "", r1(a["predicted"]) if a else "", expect,
            verdict_word(passed) if judged else "판정 대상이 아니다",
        ])
    lines += md_table(["구성", "구현체", "사용자 위치", "서명 방식", "정책", "전: 성공/횟수", "전: 중앙값(ms)", "전: 계산(ms)",
                       "후: 성공/횟수", "후: 성공률", "후: 중앙값(ms)", "후: 계산(ms)", "후: 예상", "판정"], body)
    lines += ["", conclusion("E5", passed_all) if passed_all else "여유 signer를 쓰는 쪼갬 조건이 없어 판정할 수 없다.", ""]
    return lines


def success_note(rows: list[dict]) -> list[str]:
    plain = [r for r in rows if r["exp"] != "E5"]
    total = sum(r["n"] for r in plain)
    fail = sum(r["n"] - r["ok_count"] for r in plain)
    return ["## 성공률", "",
            f"E5를 뺀 모든 조건에서 연결 {total}회 중 {fail}회가 실패했다." if total else "측정한 연결이 없다.", ""]


def cert_kind_table(rows: list[dict]) -> list[str]:
    """일반 서버의 인증서 종류에 따른 연결 시간. 서명 방식이 다른 비교의 오차 크기를 보인다.

    구현체마다, 사용자 위치마다 종류별 중앙값을 놓고 가장 큰 값과 가장 작은 값의 차이를 구한다."""
    lines = ["## 일반 서버의 인증서 종류", "",
             "같은 구현체에서 인증서 종류만 바꿨을 때 연결 시간 중앙값의 차이다. 서명 방식이 다른 두 구성을 비교할 때 "
             "생기는 오차의 크기를 보여 준다. 단위는 ms다. 값은 측정값이다.", ""]
    kinds_by_impl = defaultdict(set)
    value = {}
    for r in rows:
        if r["config"] == "plain" and r["exp"] == "E1" and r["p50"] is not None:
            kinds_by_impl[r["impl"]].add(r["scheme"])
            value[(r["impl"], r["location"], r["scheme"])] = r["p50"]
    body = []
    for impl in sorted(kinds_by_impl):
        kinds = sorted(kinds_by_impl[impl], key=lambda k: ["p256", "ed25519", "rsa"].index(k) if k in ("p256", "ed25519", "rsa") else 9)
        if len(kinds) < 2:
            continue
        locations = sorted({loc for (i, loc, _) in value if i == impl})
        spreads = []
        for loc in locations:
            got = [value[(impl, loc, k)] for k in kinds if (impl, loc, k) in value]
            if len(got) == len(kinds):
                spreads.append(max(got) - min(got))
        means = [statistics.fmean(value[(impl, loc, k)] for loc in locations if (impl, loc, k) in value) for k in kinds]
        body.append([impl, ", ".join(kinds), ", ".join(f"{m:.1f}" for m in means), f"{statistics.fmean(spreads):.2f}" if spreads else "",
                     f"{max(spreads):.2f}" if spreads else "", str(len(spreads))])
    if not body:
        return lines + ["인증서 종류가 둘 이상인 구현체가 없다.", ""]
    lines += md_table(["구현체", "종류", "위치별 중앙값의 평균 (종류 순서대로)", "위치별 최대-최소 차이의 평균", "위치별 최대-최소 차이의 최댓값",
                       "비교한 위치 수"], body)
    lines += ["", "위치별 값이다.", ""]
    rows_out = []
    for impl in sorted(kinds_by_impl):
        kinds = sorted(kinds_by_impl[impl], key=lambda k: ["p256", "ed25519", "rsa"].index(k) if k in ("p256", "ed25519", "rsa") else 9)
        if len(kinds) < 2:
            continue
        for loc in sorted({l for (i, l, _) in value if i == impl}):
            got = {k: value[(impl, loc, k)] for k in kinds if (impl, loc, k) in value}
            spread = f"{max(got.values()) - min(got.values()):.2f}" if len(got) == len(kinds) else ""
            rows_out.append([impl, loc, ", ".join(f"{k} {v:.1f}" for k, v in got.items()), spread])
    lines += md_table(["구현체", "사용자 위치", "종류별 중앙값", "최대-최소"], rows_out) + [""]
    return lines


def signer_count_table(groups: list[dict]) -> list[str]:
    lines = ["## signer를 둔 지역 수", "",
             "E2에서 signer를 둔 지역 수 n을 바꾼 결과다. 평균과 최댓값은 사용자 위치별 중앙값에서 구했다. 계산값은 "
             "`placement.py signers`와 같은 모델이다. 일반 서버는 쪼갬과 서명 방식이 같은 것과 비교한다.", ""]
    body = []
    for g in sorted([g for g in groups if g["exp"] == "E2" and g["config"] == "split" and not g["period"]],
                    key=lambda g: (g["impl"], g["scheme"], g["label"])):
        n = g["label"].split("n=")[1] if "n=" in g["label"] else str(FULL_SIGNERS)
        t = g["label"].split("t=")[1].split()[0]
        base, _ = baseline(groups, "E2", g["impl"], g["scheme"])
        gain = None if not (base and base["mean"] and g["mean"] is not None) else 1 - g["mean"] / base["mean"]
        body.append([
            g["impl"], g["scheme"], t, n, f"{g['measured']}/{g['locations']}", r1(g["mean"]), r1(g["max"]),
            r1(g["pred_mean"]), r1(g["pred_max"]), r1(base["mean"]) if base else "",
            "" if gain is None else f"{gain:+.1%}",
        ])
    if not body:
        return lines + ["E2 결과가 없다.", ""]
    body.sort(key=lambda r: (r[0], r[1], int(r[2]), int(r[3])))
    return lines + md_table(["구현체", "서명 방식", "t", "n", "측정한 위치", "측정 평균(ms)", "측정 최댓값(ms)", "계산 평균(ms)",
                             "계산 최댓값(ms)", "일반 서버 평균(ms)", "일반 서버보다 짧아진 비율"], body) + [""]


def decomposition_table(groups: list[dict]) -> list[str]:
    lines = ["## 시간 분해", "",
             "연결 시간 중앙값을 client 왕복, 서명 지연 중앙값, 나머지로 나눴다. 사용자 위치별 값의 평균이다. 단위는 ms다.",
             "- client 왕복은 쪼갬과 근처 서버는 `L`, 일반 서버는 `L + d`다.",
             "- 일반 서버는 서명 지연이 없다. 0으로 둔다.",
             "- 나머지는 연결 시간 - client 왕복 - 서명 지연이다. 음수가 될 수 있다. 서명 지연 중앙값과 연결 시간 중앙값은 "
             "서로 다른 표본의 중앙값이고, 서명 지연에는 예열 연결의 서명이 들어 있기 때문이다. 서명이 client 왕복과 겹쳐 "
             "진행되는 부분이 있으면 나머지가 작아진다.",
             "- c는 쪼갬의 서명 지연에서 t번째로 가까운 signer까지의 왕복(계산)을 뺀 값이다. 조각 서명과 합치기에 드는 "
             "추가 시간이다. 이기는 조건 `d_(t)(i) + c < d(i, K)`의 c다.", ""]
    body = []
    for g in sorted([g for g in groups if g["measured"] and not g["period"]],
                    key=lambda g: (g["exp"], g["label"], g["impl"], g["scheme"], g["policy"], g["loss"], g["conc"])):
        body.append([
            g["exp"], g["label"], g["impl"], g["scheme"], g["policy"], f"{g['loss']:g}", str(g["conc"]),
            f"{g['measured']}/{g['locations']}", r1(g["client_mean"]), r1(g["sign_mean"]) if g["has_sign"] else "없음",
            r1(g["rest_mean"]), r1(g["mean"]), r1(g["c_mean"]),
        ])
    if not body:
        return lines + ["측정한 조건이 없다.", ""]
    return lines + md_table(["실험", "구성", "구현체", "서명 방식", "정책", "손실(%)", "동시 연결", "측정한 위치", "client 왕복",
                             "서명 지연", "나머지", "연결 시간 (합)", "c"], body) + [""]


def disturbed_table(rows: list[dict]) -> list[str]:
    """재측정 횟수를 다 쓰고도 방해받아 그대로 쓴 조건. 남의 CPU 사용의 크기(코어 수)를 적는다.
    geo_campaign.py --accept-disturbed가 작업 폴더에 DISTURBED.json을 남긴 경우만 나온다."""
    marked = [r for r in rows if r.get("disturbed")]
    if not marked:
        return []
    body = []
    for r in marked:
        marks = r["disturbed"]
        body.append([
            r["exp"], r["label"], r["impl"], r["scheme"], r["location"], str(len(marks)),
            f"{statistics.fmean(m['others_mean_cores'] for m in marks):.2f}",
            f"{max(m['others_worst_window_cores'] for m in marks):.2f}",
            ", ".join(sorted({m.get("top_process", "") for m in marks if m.get("top_process")})),
        ])
    return ["## 방해받은 조건", "",
            f"재측정 횟수를 다 쓰고도 연속한 {geo_quiet.WINDOW}초 평균이 {geo_quiet.DISTURB_CORES} 코어를 넘어 "
            f"방해받은 조건 {len(marked)}개다. 결과는 그대로 썼다. 남의 CPU 사용은 코어 수다.", ""] + md_table(
        ["실험", "구성", "구현체", "서명 방식", "사용자 위치", "방해받은 조건", "남의 CPU 평균(코어)",
         "가장 높은 5초 평균(코어)", "가장 많이 쓴 프로세스"], body) + [""]


def report(folders: list[Path], rows: list[dict], total_locations: int | None = None) -> str:
    groups = summarize_groups(rows, total_locations)
    done = sum(1 for r in rows if r["p50"] is not None)
    out = ["# 다지역 배치 실험 결과", "",
           "결과 폴더: " + ", ".join(f"`{f.name}`" for f in folders) + " (측정 서버의 결과 폴더 아래)", "",
           f"조건 {len(rows)}개 중 {done}개를 측정했다." + (" 나머지는 아직 측정하지 않았다." if done < len(rows) else ""), "",
           "측정값은 연결 시간(ms)이다. 계산 예측값은 `analysis/placement.py`의 모델이다. 둘을 섞지 않았다.", "",
           "## 구성별 평균과 최댓값", "",
           "평균과 최댓값은 사용자 위치별 중앙값에서 구했다. 판정은 사용자 위치가 모두 측정된 구성에만 한다.", ""]
    body = []
    for g in sorted(groups, key=lambda g: (g["exp"], g["label"], g["impl"], g["scheme"], g["policy"], g["loss"], g["conc"],
                                          g["period"] != BEFORE)):
        body.append([
            g["exp"], g["label"], g["impl"], g["scheme"], g["policy"], f"{g['loss']:g}", str(g["conc"]), g["period"],
            f"{g['measured']}/{g['locations']}", r1(g["mean"]), r1(g["max"]), r1(g["pred_mean"]), r1(g["pred_max"]),
            "" if g["mean"] is None or g["pred_mean"] is None else f"{g['mean'] - g['pred_mean']:+.1f}",
        ])
    out += md_table(["실험", "구성", "구현체", "서명 방식", "정책", "손실(%)", "동시 연결", "구간", "측정한 위치", "측정 평균",
                     "측정 최댓값", "계산 평균", "계산 최댓값", "평균 차이"], body)
    out += [""]
    out += disturbed_table(rows)
    out += decomposition_table(groups) + cert_kind_table(rows) + signer_count_table(groups)
    out += ["# 판정", ""]
    out += judge_e1(groups, rows) + [""] + judge_e2(groups) + [""] + judge_e3(rows) + [""] + judge_e5(rows) + success_note(rows)
    out += ["## 전체 표", "", "표는 `table.csv`와 같다.", ""]
    out += md_table(COLUMNS, table_rows(rows))
    return "\n".join(out) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folders", nargs="+", type=Path, help="결과 폴더(OUT/E1 같은, predictions.csv가 있는 폴더)")
    parser.add_argument("--out", type=Path, help="table.csv와 report.md를 쓸 폴더. 기본값은 첫 결과 폴더")
    parser.add_argument("--rtt-csv", type=Path, default=DEFAULT_CSV, help="지역 수를 읽을 왕복 시간 CSV")
    args = parser.parse_args()
    for folder in args.folders:
        if not (folder / "predictions.csv").exists():
            sys.exit(f"{folder}에 predictions.csv가 없다")
    rows = load_rows(args.folders)
    out = args.out or args.folders[0]
    out.mkdir(parents=True, exist_ok=True)
    with (out / "table.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(COLUMNS)
        writer.writerows(table_rows(rows))
    text = report(args.folders, rows, len(placement.load_rtt(args.rtt_csv)[0]))
    (out / "report.md").write_text(text)
    sys.stdout.write(text)


if __name__ == "__main__":
    main()

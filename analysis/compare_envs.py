#!/usr/bin/env python3
"""두 실행 환경(local 중계 프로그램과 docker tc netem)의 연결 시간 중앙값을 조건별로 나란히 놓는다.

입력은 analyze_geo.py가 만든 table.csv 두 개다. 구성, 구현체, 사용자 위치, 서명 방식, 정책이 같은 행끼리 짝짓는다.
일반 서버는 docker의 run.py가 P-256만 만들므로 local의 p256 행과 짝짓는다.
차이는 docker - local이다. 한 환경에만 있는 조건은 뺀다.
"""

import argparse
import csv
import statistics
from pathlib import Path

LIMIT_MS = 1.5


def read(path: Path) -> dict[tuple, dict]:
    with path.open(newline="") as f:
        rows = list(csv.DictReader(f))
    return {(r["구성"], r["구현체"], r["사용자 위치"], r["서명 방식"], r["정책"]): r for r in rows if r["구간"] == ""}


def compare(local: dict, docker: dict) -> list[dict]:
    out = []
    for key in sorted(set(local) & set(docker)):
        a, b = local[key], docker[key]
        if not a["연결 시간 중앙값(ms)"] or not b["연결 시간 중앙값(ms)"]:
            continue
        la, db = float(a["연결 시간 중앙값(ms)"]), float(b["연결 시간 중앙값(ms)"])
        out.append({"구성": key[0], "구현체": key[1], "위치": key[2], "서명 방식": key[3], "정책": key[4],
                    "local": la, "docker": db, "차이": db - la, "예측": float(a["계산 예측값(ms)"] or "nan"),
                    "local 성공": f"{a['성공 수']}/{a['횟수']}", "docker 성공": f"{b['성공 수']}/{b['횟수']}"})
    return out


def markdown(rows: list[dict]) -> str:
    out = ["| 구성 | 구현체 | 사용자 위치 | 서명 방식 | 계산 (ms) | local 중앙값 (ms) | docker 중앙값 (ms) | 차이 docker - local (ms) | 성공 local / docker |",
           "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in rows:
        out.append(f"| {r['구성']} | {r['구현체']} | {r['위치']} | {r['서명 방식']} | {r['예측']:.1f} | {r['local']:.1f} | "
                   f"{r['docker']:.1f} | {r['차이']:+.2f} | {r['local 성공']} / {r['docker 성공']} |")
    diffs = [r["차이"] for r in rows]
    over = [r for r in rows if abs(r["차이"]) > LIMIT_MS]
    out += ["", f"조건 {len(rows)}개. 차이의 평균 {statistics.fmean(diffs):+.2f} ms, 가장 작은 {min(diffs):+.2f} ms, "
                f"가장 큰 {max(diffs):+.2f} ms. 차이가 {LIMIT_MS} ms를 넘는 조건은 {len(over)}개다."]
    return "\n".join(out) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("local", type=Path, help="local의 table.csv")
    parser.add_argument("docker", type=Path, help="docker의 table.csv")
    parser.add_argument("--out", type=Path, help="Markdown을 쓸 파일")
    args = parser.parse_args()
    text = markdown(compare(read(args.local), read(args.docker)))
    if args.out:
        args.out.write_text(text)
    print(text, end="")


if __name__ == "__main__":
    main()

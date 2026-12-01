#!/usr/bin/env python3
"""지역 간 왕복 시간으로 연결 시간을 계산한다. 측정이 아니라 계산이다.

사용자는 지역마다 한 명씩 있다고 둔다. L은 사용자에서 가장 가까운 지역까지의
왕복 시간이다. 같은 지역 안의 signer까지는 same ms로 둔다.

구성별 연결 시간은 다음과 같다.

  일반 서버(키가 K에만 있음)    L + d(i,K). i가 K이면 L
  근처 서버 + 키 서버 한 대     L + d(i,K). i가 K이면 L + same
  쪼갬(지역마다 signer 한 대)   L + d_(t)(i). 같은 지역의 same이 거리 목록에 들어간다
  일반 서버를 k곳에 복사        L + min_k d(i,k)

하위 명령은 둘이다.

  configs  네 구성의 사용자 위치별 연결 시간과 평균, 최댓값을 낸다.
  sweep    조각 n개를 지역에 나누는 모든 경우를 훑어 t별로 가장 좋은 배치를 낸다.
  signers  signer를 n개 지역에만 둘 때, 크기 n인 지역 부분집합 가운데 평균이 가장 작은 것을 고른다.
  load     지역마다 signer 한 대일 때 signer마다 받는 요청 몫을 계산한다.

표준 라이브러리만 쓴다.
"""

import argparse
import csv
import itertools
import sys
from pathlib import Path

DEFAULT_L = 20.0
DEFAULT_SAME = 2.0


def load_rtt(path: Path) -> tuple[list[str], list[list[float]]]:
    """왕복 시간 CSV를 읽는다. 첫 행은 헤더이고 첫 열은 지역 이름이다."""
    with Path(path).open(newline="") as f:
        rows = [row for row in csv.reader(f) if row]
    names = rows[0][1:]
    matrix = [[float(v) for v in row[1:]] for row in rows[1:]]
    if [row[0] for row in rows[1:]] != names:
        raise ValueError("행과 열의 지역 순서가 같아야 한다")
    if any(len(row) != len(names) for row in matrix):
        raise ValueError("왕복 시간 표가 정사각형이 아니다")
    return names, matrix


def mean(values: list[float]) -> float:
    return sum(values) / len(values)


def continents(n_regions: int) -> list[list[int]]:
    """지역을 CSV 순서대로 세 곳씩 묶어 대륙으로 본다(지역 0~2, 3~5, 6~8)."""
    if n_regions % 3:
        raise ValueError("지역 수가 3의 배수여야 대륙을 나눌 수 있다")
    return [list(range(i, i + 3)) for i in range(0, n_regions, 3)]


class Model:
    """왕복 시간 표 하나와 L, same으로 정해지는 계산 모델."""

    def __init__(self, names: list[str], rtt: list[list[float]], l_ms: float = DEFAULT_L, same_ms: float = DEFAULT_SAME):
        self.names = names
        self.rtt = rtt
        self.l = l_ms
        self.same = same_ms
        self.n = len(names)

    def index(self, name: str) -> int:
        """지역 이름이나 번호로 지역 번호를 찾는다."""
        if name in self.names:
            return self.names.index(name)
        if name.isdigit() and int(name) < self.n:
            return int(name)
        raise KeyError(f"지역을 찾을 수 없다: {name}")

    def distance(self, i: int, j: int) -> float:
        """지역 i의 서버에서 지역 j의 signer까지의 왕복 시간."""
        return self.same if i == j else self.rtt[i][j]

    def plain(self, key: int) -> list[float]:
        """일반 서버. 키는 지역 key에만 있다."""
        return [self.l + (0 if i == key else self.rtt[i][key]) for i in range(self.n)]

    def near(self, key: int) -> list[float]:
        """근처 서버와 키 서버 한 대. 같은 지역이어도 서버 사이 왕복이 한 번 든다."""
        return [self.l + self.distance(i, key) for i in range(self.n)]

    def split(self, t: int, counts: list[int] | None = None) -> list[float]:
        """쪼갬. counts[j]는 지역 j의 조각 수이고, 없으면 지역마다 한 조각이다."""
        counts = counts or [1] * self.n
        return [self.l + self.nth_distance(i, t, counts) for i in range(self.n)]

    def nth_distance(self, i: int, t: int, counts: list[int]) -> float:
        """지역 i에서 t번째로 가까운 조각까지의 왕복 시간."""
        seen = 0
        for j in sorted(range(self.n), key=lambda j: self.distance(i, j)):
            seen += counts[j]
            if seen >= t:
                return self.distance(i, j)
        raise ValueError(f"조각이 {sum(counts)}개뿐이라 t={t}를 채울 수 없다")

    def replicate(self, keys: tuple[int, ...]) -> list[float]:
        """일반 서버를 keys 지역에 복사한다. 가장 가까운 복사본을 쓴다."""
        return [self.l + min(0 if i == k else self.rtt[i][k] for k in keys) for i in range(self.n)]

    def split_subset(self, t: int, regions: tuple[int, ...]) -> list[float]:
        """signer를 regions 지역에만 한 대씩 둔다. 사용자와 서버는 모든 지역에 있다.
        자기 지역에 signer가 없으면 2 ms 항목이 없다."""
        return self.split(t, [1 if j in regions else 0 for j in range(self.n)])

    def best_subset(self, n: int, t: int) -> tuple[int, ...]:
        """크기 n인 지역 부분집합을 모두 훑어 평균이 가장 작은 것을 고른다.
        평균이 같으면 최댓값이 작은 쪽, 그래도 같으면 지역 번호 목록이 앞선 쪽이다."""
        if not t <= n <= self.n:
            raise ValueError(f"t={t}, n={n}은 가능한 값이 아니다")
        best = None
        for regions in itertools.combinations(range(self.n), n):
            times = self.split_subset(t, regions)
            score = (round(mean(times), 9), max(times), regions)
            if best is None or score < best:
                best = score
        return best[2]

    def request_shares(self, t: int) -> list[float]:
        """지역마다 signer 한 대, 사용자는 지역마다 한 명, 정책은 가까운 t곳.
        signer마다 사용자 몇 명의 요청을 받는지(0~사용자 수)를 센다. 거리가 같으면 지역 번호가 앞선 signer를 고른다."""
        counts = [0] * self.n
        for i in range(self.n):
            for j in sorted(range(self.n), key=lambda j: (self.distance(i, j), j))[:t]:
                counts[j] += 1
        return counts

    def best_key(self) -> int:
        """평균이 가장 작은 키 위치. 같으면 번호가 작은 쪽이다."""
        return min(range(self.n), key=lambda k: (mean(self.plain(k)), k))

    def best_replicas(self, k: int) -> tuple[int, ...]:
        """복사할 지역 k곳을 고른다.

        k가 대륙 수 이하이면 k개 대륙에서 한 곳씩 골라 평균이 가장 작은 조합이다.
        k가 대륙 수보다 크면 대륙 제약 없이 크기 k인 지역 부분집합 가운데 평균이 가장 작은 것이다
        (같으면 최댓값이 작은 쪽, 그래도 같으면 지역 번호 목록이 앞선 쪽. 쪼갬의 best_subset과 같은 규칙).
        k가 지역 수와 같으면 모든 지역이다."""
        groups = continents(self.n)
        if not 1 <= k <= self.n:
            raise ValueError(f"복사 수는 1~{self.n}여야 한다")
        if k > len(groups):
            best = None
            for keys in itertools.combinations(range(self.n), k):
                times = self.replicate(keys)
                score = (round(mean(times), 9), max(times), keys)
                if best is None or score < best:
                    best = score
            return best[2]
        best = None
        for chosen in itertools.combinations(groups, k):
            for keys in itertools.product(*chosen):
                score = (mean(self.replicate(keys)), keys)
                if best is None or score < best:
                    best = score
        return best[1]


def fmt(value: float) -> str:
    return f"{value:.1f}"


def configs_table(model: Model, ts: list[int], replicas: int, key: int | None) -> list[dict]:
    """네 구성의 사용자 위치별 연결 시간. 한 구성이 한 줄이다."""
    key = model.best_key() if key is None else key
    rows = [
        {"구성": "일반 서버, 키 한 곳", "t": "", "키 위치": model.names[key], "시간": model.plain(key)},
        {"구성": "근처 서버 + 키 서버 한 대", "t": "", "키 위치": model.names[key], "시간": model.near(key)},
    ]
    for t in ts:
        rows.append({"구성": "쪼갬", "t": t, "키 위치": f"{model.n}곳", "시간": model.split(t)})
    keys = model.best_replicas(replicas)
    rows.append({
        "구성": f"일반 서버 {replicas}곳", "t": "", "키 위치": ", ".join(model.names[k] for k in keys),
        "시간": model.replicate(keys),
    })
    for row in rows:
        row["평균"] = mean(row["시간"])
        row["최댓값"] = max(row["시간"])
    return rows


def configs_markdown(model: Model, rows: list[dict]) -> str:
    out = [
        f"계산값이다. L={model.l:g} ms, 같은 지역 signer 왕복 {model.same:g} ms. 사용자는 {model.n}개 지역에 한 명씩 있다.",
        "",
        "| 구성 | t | 키 위치 | 평균 (ms) | 최댓값 (ms) |",
        "| --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        out.append(f"| {r['구성']} | {r['t']} | {r['키 위치']} | {fmt(r['평균'])} | {fmt(r['최댓값'])} |")
    out += ["", "사용자 위치별 연결 시간 (ms)", "", "| 사용자 위치 | " + " | ".join(
        r["구성"] + (f" t={r['t']}" if r["t"] != "" else "") for r in rows) + " |",
        "| --- |" + " --- |" * len(rows)]
    for i, name in enumerate(model.names):
        out.append(f"| {name} | " + " | ".join(fmt(r["시간"][i]) for r in rows) + " |")
    return "\n".join(out) + "\n"


def configs_csv(model: Model, rows: list[dict], f) -> None:
    writer = csv.writer(f, lineterminator="\n")
    writer.writerow(["config", "t", "key_places", "mean_ms", "max_ms", *model.names])
    for r in rows:
        writer.writerow([r["구성"], r["t"], r["키 위치"], fmt(r["평균"]), fmt(r["최댓값"]), *(fmt(v) for v in r["시간"])])


def compositions(total: int, parts: int):
    """합이 total인 음이 아닌 정수 parts개를 모두 만든다."""
    if parts == 1:
        yield (total,)
        return
    for first in range(total + 1):
        for rest in compositions(total - first, parts - 1):
            yield (first, *rest)


def feasible(counts: tuple[int, ...], t: int) -> bool:
    """어느 지역도 t개 이상을 갖지 않고, 한 지역이 멈춰도 t개가 남아야 한다."""
    n = sum(counts)
    return all(c < t and n - c >= t for c in counts)


def sweep(model: Model, n: int, ts: list[int]) -> list[dict]:
    """t별로 조건을 만족하는 모든 배치를 훑어 평균이 가장 작은 배치를 고른다.

    평균이 같으면 최댓값이 작은 쪽, 그래도 같으면 조각 수 목록이 앞선 쪽이다.
    """
    rows = []
    # 지역 i에서 가까운 순서를 한 번만 구한다.
    order = [sorted(range(model.n), key=lambda j: model.distance(i, j)) for i in range(model.n)]
    dist = [[model.distance(i, j) for j in range(model.n)] for i in range(model.n)]
    placements = list(compositions(n, model.n))
    for t in ts:
        best, count = None, 0
        for counts in placements:
            if not feasible(counts, t):
                continue
            count += 1
            times = []
            for i in range(model.n):
                seen = 0
                for j in order[i]:
                    seen += counts[j]
                    if seen >= t:
                        times.append(model.l + dist[i][j])
                        break
            score = (round(mean(times), 9), max(times), counts)
            if best is None or score < best[0]:
                best = (score, times)
        if best is None:
            rows.append({"t": t, "n": n, "배치 수": 0})
            continue
        (avg, worst, counts), times = best
        one_each = model.split(t) if n == model.n else None
        rows.append({
            "t": t, "n": n, "배치 수": count, "배치": counts, "평균": avg, "최댓값": worst, "시간": times,
            "지역마다 한 조각": None if one_each is None else mean(one_each),
        })
    return rows


def placement_label(model: Model, counts: tuple[int, ...]) -> str:
    return ", ".join(f"{model.names[j]} {c}" for j, c in enumerate(counts) if c)


def sweep_markdown(model: Model, rows: list[dict]) -> str:
    n = rows[0]["n"]
    out = [
        f"계산값이다. 조각 {n}개를 {model.n}개 지역에 나눈다. L={model.l:g} ms, 같은 지역 signer 왕복 {model.same:g} ms.",
        "조건은 두 가지다. 어느 지역도 조각 t개 이상을 갖지 않는다. 한 지역이 멈춰도 t개가 남는다.",
        "",
        "| t | 가능한 배치 수 | 가장 좋은 배치 (지역 조각 수) | 평균 (ms) | 최댓값 (ms) | 지역마다 한 조각일 때 평균 (ms) |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        if not r["배치 수"]:
            out.append(f"| {r['t']} | 0 | 조건을 만족하는 배치가 없다 | | | |")
            continue
        one = "" if r["지역마다 한 조각"] is None else fmt(r["지역마다 한 조각"])
        out.append(f"| {r['t']} | {r['배치 수']} | {placement_label(model, r['배치'])} | {fmt(r['평균'])} | {fmt(r['최댓값'])} | {one} |")
    return "\n".join(out) + "\n"


def sweep_csv(model: Model, rows: list[dict], f) -> None:
    writer = csv.writer(f, lineterminator="\n")
    writer.writerow(["t", "n", "placements", "best_placement", "mean_ms", "max_ms", "one_per_region_mean_ms", *model.names])
    for r in rows:
        if not r["배치 수"]:
            writer.writerow([r["t"], r["n"], 0])
            continue
        one = "" if r["지역마다 한 조각"] is None else fmt(r["지역마다 한 조각"])
        writer.writerow([r["t"], r["n"], r["배치 수"], placement_label(model, r["배치"]), fmt(r["평균"]), fmt(r["최댓값"]), one,
                         *(str(c) for c in r["배치"])])


def subset_rows(model: Model, ns: list[int], ts: list[int]) -> list[dict]:
    rows = []
    for n in ns:
        for t in ts:
            if t > n:
                continue
            regions = model.best_subset(n, t)
            times = model.split_subset(t, regions)
            rows.append({"n": n, "t": t, "지역": regions, "평균": mean(times), "최댓값": max(times), "시간": times})
    return rows


def subset_markdown(model: Model, rows: list[dict]) -> str:
    out = [
        f"계산값이다. signer를 n개 지역에만 한 대씩 둔다. 사용자와 키 없는 서버는 {model.n}개 지역 모두에 있다. "
        f"L={model.l:g} ms, 같은 지역 signer 왕복 {model.same:g} ms.",
        "크기 n인 지역 부분집합을 모두 훑어 평균이 가장 작은 것을 골랐다. 자기 지역에 signer가 없으면 2 ms 항목이 없다.",
        "",
        "| n | t | signer를 둔 지역 | 평균 (ms) | 최댓값 (ms) |",
        "| --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        out.append(f"| {r['n']} | {r['t']} | {', '.join(model.names[j] for j in r['지역'])} | {fmt(r['평균'])} | {fmt(r['최댓값'])} |")
    return "\n".join(out) + "\n"


def subset_csv(model: Model, rows: list[dict], f) -> None:
    writer = csv.writer(f, lineterminator="\n")
    writer.writerow(["n", "t", "regions", "mean_ms", "max_ms", *model.names])
    for r in rows:
        writer.writerow([r["n"], r["t"], "+".join(model.names[j] for j in r["지역"]), fmt(r["평균"]), fmt(r["최댓값"]),
                         *(fmt(v) for v in r["시간"])])


def load_rows_table(model: Model, ts: list[int]) -> list[dict]:
    rows = []
    for t in ts:
        counts = model.request_shares(t)
        rows.append({"t": t, "counts": counts, "몫": [100 * c / model.n for c in counts], "최대": max(counts),
                     "최소": min(counts)})
    return rows


def ratio_text(r: dict) -> str:
    return f"{r['최대'] / r['최소']:.1f}" if r["최소"] else "무한대 (받지 않는 signer가 있다)"


def load_markdown(model: Model, rows: list[dict]) -> str:
    out = [
        f"계산값이다. 지역마다 signer 한 대, 사용자는 {model.n}개 지역에 한 명씩, 정책은 가까운 t곳이다.",
        "표의 값은 handshake 가운데 그 signer에게 요청이 가는 것의 비율(%)이다. 한 handshake가 t곳에 요청하므로 한 줄의 합은 t x 100%다.",
        "거리가 같으면 지역 번호가 앞선 signer를 고른다.",
        "",
        "| t | " + " | ".join(model.names) + " | 가장 많이 받는 / 가장 적게 받는 |",
        "| --- |" + " --- |" * (model.n + 1),
    ]
    for r in rows:
        out.append(f"| {r['t']} | " + " | ".join(f"{v:.0f}" for v in r["몫"]) + f" | {ratio_text(r)} |")
    return "\n".join(out) + "\n"


def load_csv(model: Model, rows: list[dict], f) -> None:
    writer = csv.writer(f, lineterminator="\n")
    writer.writerow(["t", *model.names, "max_over_min"])
    for r in rows:
        writer.writerow([r["t"], *(f"{v:.1f}" for v in r["몫"]), ratio_text(r) if r["최소"] else "inf"])


def parse_ints(spec: str) -> list[int]:
    return [int(v) for v in spec.split(",") if v]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("csv", type=Path, help="지역 간 왕복 시간 CSV (예: data/geo/rtt_azure.csv)")
    parser.add_argument("--l", type=float, default=DEFAULT_L, help="사용자에서 가장 가까운 지역까지의 왕복 시간(ms)")
    parser.add_argument("--same", type=float, default=DEFAULT_SAME, help="같은 지역 안의 signer까지의 왕복 시간(ms)")
    parser.add_argument("--format", choices=["md", "csv"], default="md", help="표준 출력 형식")
    parser.add_argument("--out", type=Path, help="이 폴더에 CSV와 Markdown을 둘 다 쓴다")
    sub = parser.add_subparsers(dest="command", required=True)

    p_conf = sub.add_parser("configs", help="네 구성의 연결 시간")
    p_conf.add_argument("--ts", default="2,3,4,5", help="쪼갬의 t 목록")
    p_conf.add_argument("--replicas", type=int, default=3, help="일반 서버를 복사할 대륙 수")
    p_conf.add_argument("--key", help="키 위치(이름이나 번호). 없으면 평균이 가장 작은 곳")

    p_sweep = sub.add_parser("sweep", help="조각 배치 전수 탐색")
    p_sweep.add_argument("--n", type=int, default=9, help="조각 수")
    p_sweep.add_argument("--ts", default="2,3,4,5", help="t 목록")

    p_sub = sub.add_parser("signers", help="signer를 둔 지역 수 n을 바꾼다")
    p_sub.add_argument("--ns", default="3,5,7,9", help="signer를 둔 지역 수 목록")
    p_sub.add_argument("--ts", default="2,3", help="t 목록")

    p_load = sub.add_parser("load", help="signer별 요청 몫")
    p_load.add_argument("--ts", default="2,3,4,5", help="t 목록")

    args = parser.parse_args()
    model = Model(*load_rtt(args.csv), l_ms=args.l, same_ms=args.same)
    if args.command == "configs":
        rows = configs_table(model, parse_ints(args.ts), args.replicas, None if args.key is None else model.index(args.key))
        text, writer, stem = configs_markdown(model, rows), configs_csv, "configs"
    elif args.command == "signers":
        rows = subset_rows(model, parse_ints(args.ns), parse_ints(args.ts))
        text, writer, stem = subset_markdown(model, rows), subset_csv, "signers"
    elif args.command == "load":
        rows = load_rows_table(model, parse_ints(args.ts))
        text, writer, stem = load_markdown(model, rows), load_csv, "load"
    else:
        rows = sweep(model, args.n, parse_ints(args.ts))
        text, writer, stem = sweep_markdown(model, rows), sweep_csv, "sweep"
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / f"{stem}.md").write_text(text)
        with (args.out / f"{stem}.csv").open("w", newline="") as f:
            writer(model, rows, f)
    if args.format == "md":
        sys.stdout.write(text)
    else:
        writer(model, rows, sys.stdout)


if __name__ == "__main__":
    main()

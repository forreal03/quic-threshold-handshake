#!/usr/bin/env python3
"""측정 결과 폴더(OUT/<실험>)에서 저장소에 넣을 것만 results/geo/<실험>/으로 복사한다.

항상 복사하는 것: table.csv, report.md, predictions.csv, campaign-log.jsonl, 조건마다 meta.json,
netproxy 통계(netproxy/*.json), 방해받은 채 쓴 작업의 DISTURBED.json. 연결 기록과 서명 기록(*.jsonl.gz)은 실험 하나의 크기가 MAX_MB를 넘지 않을 때만
함께 복사한다. 넘으면 복사하지 않고 위치를 README.md에 적는다.
"""

import argparse
import shutil
from pathlib import Path

MAX_MB = 50
ALWAYS = ("table.csv", "report.md", "predictions.csv", "campaign-log.jsonl", "meta.json", "DISTURBED.json")
DATA = ("client.jsonl.gz", "server-trace.jsonl.gz", "sign.jsonl.gz")


def files_of(source: Path):
    for path in sorted(source.rglob("*")):
        if path.is_file():
            yield path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="측정 결과 폴더 OUT/<실험>")
    parser.add_argument("dest", type=Path, help="저장소의 results/geo")
    parser.add_argument("--max-mb", type=float, default=MAX_MB)
    args = parser.parse_args()
    exp = args.source.name
    target = args.dest / exp

    base = [p for p in files_of(args.source) if p.name in ALWAYS or p.parent.name == "netproxy" and p.suffix == ".json"]
    data = [p for p in files_of(args.source) if p.name in DATA]
    data_mb = sum(p.stat().st_size for p in data) / 1e6
    base_mb = sum(p.stat().st_size for p in base) / 1e6
    with_data = base_mb + data_mb <= args.max_mb
    chosen = base + (data if with_data else [])
    if target.exists():
        shutil.rmtree(target)
    for path in chosen:
        out = target / path.relative_to(args.source)
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, out)
    note = (f"# {exp}\n\n복사한 파일 {len(chosen)}개, {base_mb + (data_mb if with_data else 0):.1f} MB.\n\n"
            + (f"연결 기록과 서명 기록(`*.jsonl.gz`, {data_mb:.1f} MB)을 함께 넣었다.\n" if with_data else
               f"연결 기록과 서명 기록(`*.jsonl.gz`)은 {data_mb:.1f} MB라서 넣지 않았다. 측정 서버의 결과 폴더에 있다.\n"))
    (target / "README.md").write_text(note)
    print(f"{exp}: {len(chosen)} files, base {base_mb:.1f} MB, data {data_mb:.1f} MB, with data: {with_data}")


if __name__ == "__main__":
    main()

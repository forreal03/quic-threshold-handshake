"""측정 조건 하나의 결과 폴더(cell)를 다루는 함수. geo_campaign.py와 tuning_campaign.py가 같이 쓴다."""

import gzip
import shutil
from pathlib import Path


def shrink(cell: Path, keep_qlog: bool = False) -> None:
    """큰 파일을 줄인다. qlog는 연결마다 파일이 하나씩 생기고 분석에 쓰지 않으므로 지운다.
    연결 기록과 서명 기록은 gzip으로 압축한다(analyze.py의 read_lines가 .gz를 읽는다)."""
    if not keep_qlog:
        for name in ("qlog", "signer-qlog"):
            shutil.rmtree(cell / name, ignore_errors=True)
    for name in ("client.jsonl", "server-trace.jsonl", "sign.jsonl"):
        path = cell / name
        if path.exists():
            with path.open("rb") as src, gzip.open(str(path) + ".gz", "wb") as dst:
                shutil.copyfileobj(src, dst)
            path.unlink()

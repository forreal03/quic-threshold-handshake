# 2026-11-30 signer scaling

`harness/campaigns/scaling.sh`가 만든 기록이다. 분석은 [docs/results-phase3-scaling.md](../../docs/results-phase3-scaling.md)에 있다.

## 회차

| directory | 시각 | 요약에 포함 |
| --- | --- | --- |
| run1~run4 | 02:07~04:23, control 단계는 05:00~05:27 | 포함 |
| run5 | 04:23~04:59, control 단계는 05:27~05:35 | 제외 |
| run6 | 05:39~06:20 | 포함 |

run5는 base 단계와 hedge 단계의 일부가 측정과 무관한 부하의 영향을 받았다. 조건을 시작하기 전의 1분 load average가 최대 30.4였고, 나머지 회차는 11.6 이하였다. "조건을 시작하기 전의 1분 load average가 12를 넘은 조건이 하나라도 있으면 그 회차를 뺀다"는 규칙을 run5의 결과를 본 뒤에 정했고, run6은 그 규칙을 정한 뒤에 쟀다. `limits.csv`, `limits-summary.csv`, `rate-cells.csv`, `pool-cells.csv`는 run1~run4와 run6으로 만들었다.

```
python3 harness/analyze_scaling.py results/2026-11-30-signer-scaling/run{1,2,3,4,6}
```

control 단계와 control-coord 단계는 run1의 나머지 단계를 본 뒤에 더했다.

## 기록의 축소

rate를 정한 조건의 요청 기록은 `harness/thin_traces.py`로 줄였다. 기록 file마다 일정한 간격으로 골라 coordinator의 `sign-N.jsonl`은 100개, `client.jsonl`과 `server-trace.jsonl`은 1,000개까지 남겼다. 유지 여부(`verdict.json`), 실패 수와 CPU 시간(`meta.json`), lock의 계측(`signer-N-B.stats.json`)은 줄이기 전에 측정 host에서 모든 기록으로 만든 값이다. 묶음 조건(burst 단계와 control 단계의 `*_burst100`)의 기록은 줄이지 않았다.

## file

- `runN/STAGE/CELL/meta.json`: 조건, process별 CPU 시간, signer별 lock 계측의 합.
- `runN/STAGE/CELL/verdict.json`: rate를 정한 조건의 판정.
- `runN/STAGE/NAME.limit.json`: 한 구성의 탐색이 끝난 구간.
- `campaign*.log`: script의 출력.

# Phase 3 결과: signer의 CPU 수에 따른 처리율과 commitment pool

측정일은 2026년 11월 29일이다. 용어와 기호는 [problem-definition.md](problem-definition.md) 2절을 따른다. 측정 전의 예측은 [worklog.md](worklog.md)의 "signer의 CPU 수와 commitment pool: 계획과 예측"과 "첫 결과와 batch 측정의 예측"에 있다. 원자료는 `archive/results/2026-11-29-signer-cores/`에 있고, 표의 값은 `archive/scripts/analyze_scaling.py`가 만든 `rate-cells.csv`, `limits.csv`, `pool-cells.csv`에서 옮겼다. 같은 host에서 다섯 번 반복하고 handshake까지 잰 뒤의 측정은 [results-phase3-scaling.md](results-phase3-scaling.md)에 있다.

## 1. 배경과 방법

[results-phase3-load.md](results-phase3-load.md)는 signer의 수를 늘릴 때의 처리율을 쟀다. 이 문서는 signer 하나를 본다. 질문은 세 가지다.

1. signer 하나에 CPU를 더 주면 유지되는 서명 rate가 그만큼 느는가(strong scaling).
2. FROST signer는 library 호출 전체를 lock 하나로 감싼다. 이 lock이 CPU를 더 주는 효과를 얼마나 막고, process를 나누면 풀리는가.
3. precomputation FROST의 coordinator는 commitment를 미리 받아 pool에 둔다. pool을 키우면 서명이 몰릴 때의 지연이 주는가.

### 1.1 측정 환경

host와 실행 방식은 [results-phase3-load.md](results-phase3-load.md) 1.2절과 같다. CPU가 16 core, 32 thread인 host에서 process를 `taskset`으로 CPU에 고정했다. signer에는 물리 core만 주고 그 core의 다른 thread는 비웠다. 측정을 시작할 때 1분 load average는 1.9였다.

이 측정에는 QUIC front server와 client가 없다. coordinator(`qth-signbench`)가 서명 요청을 직접 만든다. 따라서 이 문서의 rate는 handshake가 아닌 서명의 rate이고, 지연은 T_hs가 아닌 D_sign이다. signer 연결은 signer당 QUIC 연결 4개다. 조건마다 process별 CPU 시간(user와 system의 합)을 기록했다. 전체를 두 번 측정했다(`archive/scripts/run_bench_procs.py`, `archive/scripts/campaigns/cores.sh`).

### 1.2 rate 단계

signer는 2개이고 t = 2다. signer의 지연은 0 ms다. coordinator process는 8개이고 물리 core를 하나씩 쓴다. coordinator마다 같은 rate로 10초 동안 서명을 시작하며, 시작 시각은 앞선 서명의 완료와 무관하다.

| 단계 | 구성 | signer의 CPU | signer process |
| --- | --- | --- | --- |
| rsa | threshold RSA (2, 2) | 1, 2, 4개 | 하나 |
| frost | precomputation FROST (2, 2), pool 1,024 | 1, 2, 4개 | 하나 |
| frost | 같음 | 2, 4개 | CPU마다 하나 |

FROST library(`bytemare/frost`)는 thread에 안전하지 않다. signer process는 commitment 생성과 share 계산을 process 전체에 하나뿐인 lock(`frostMu`) 안에서 한다. process를 CPU마다 나눈 조건에서는 lock도 process마다 따로다. signer가 만든 nonce는 그 process 안에만 있으므로, coordinator마다 signer의 process 하나를 정해 쓰게 했다(coordinator 8개를 process에 고르게 나눔).

한계는 탐색으로 찾았다. CPU당 정한 시작 rate에서 1.5배씩 올리다가 유지되지 않는 rate를 만나면, 유지된 rate와의 사이를 둘의 비가 1.06 이하가 될 때까지 좁혔다. 유지의 기준은 [results-phase3-load.md](results-phase3-load.md)와 같다. 서명이 모두 성공하고, 마지막 2초에 시작한 서명의 D_sign 중앙값이 처음 2초보다 50 ms 넘게 길지 않아야 한다. 요청을 만드는 쪽이 일정을 0.3초 넘게 놓친 조건은 유지로 보지 않는다. 그런 조건은 없었다(가장 늦은 시작이 일정보다 0.024초 뒤).

### 1.3 pool 단계

precomputation FROST (3, 5)이고 signer의 지연은 5/5/20/20/80 ms다. signer마다 물리 core 하나를 주었고 coordinator process는 하나다(물리 core 8개). 서명 B개를 한꺼번에 시작하고, 모두 끝나면 100 ms 뒤에 다음 묶음을 시작한다. 묶음은 조건마다 30회다.

| 변인 | 값 |
| --- | --- |
| B | 10, 100, 300 |
| pool(signer당 commitment 수) | 64, 256, 1,024, 4,096 |
| 정책 | fastest(가까운 3개), hedge(5개 전부) |

coordinator는 pool이 절반 이하가 되면 refill 요청을 보낸다. refill 요청 하나는 pool 크기의 1/4을 요구한다. hedge는 서명 하나에 signer마다 commitment 6개를 쓰고 fastest는 1개를 쓴다. pool에 commitment가 모자라면 그 서명 안에서 signer에 요청해 받는다.

batch 단계는 pool 4,096에서 refill 요청의 크기만 64개로 줄인 것이다. pool 단계의 결과를 본 뒤에 더했다.

### 1.4 지표

- 한계: 탐색이 끝났을 때 유지된 가장 큰 rate와 유지되지 않은 가장 작은 rate. 실제 한계는 그 사이에 있다.
- speedup: 같은 서명 방식에서 CPU 1개, process 하나일 때 유지된 rate에 대한 비. efficiency는 speedup을 CPU 수로 나눈 값이다.
- CPU 사용: process의 CPU 시간을 첫 서명의 시작부터 마지막 서명의 끝까지의 시간으로 나눈 값이다. 단위는 CPU 개수다. signer는 두 signer의 평균이고 coordinator는 8개의 합이다.
- 서명당 CPU 시간: signer 하나의 CPU 시간을 서명 수로 나눈 값이다. 측정 전에 pool을 채운 시간이 들어 있다.
- pool이 모자란 서명: 가까운 signer 셋(5, 5, 20 ms) 가운데 하나라도 pool에 commitment가 없어 서명 안에서 받아 온 서명의 비율이다.

## 2. 요약

1. threshold RSA signer는 CPU를 준 만큼 처리했다. 유지된 rate가 CPU 1, 2, 4개에서 초당 264, 512, 976개였다. speedup은 1.94와 3.70이고 efficiency는 0.97과 0.92다.
2. threshold RSA의 한계는 서명당 CPU 시간의 역수였다. CPU 1개에서 서명당 3.78 ms를 썼고 그 역수가 초당 265개다. CPU 4개에서는 서명당 CPU 시간이 3.94 ms로 4% 늘었다.
3. FROST signer는 process가 하나이면 CPU를 더 주어도 처리율이 늘지 않았다. 유지된 rate가 CPU 1, 2, 4개에서 초당 7,096, 7,352, 7,232개였다. 차이는 탐색의 간격(6%) 안이다. CPU 4개를 받은 signer가 쓴 CPU는 1.24개였다.
4. process를 CPU마다 나누자 FROST도 CPU를 준 만큼 처리했다. 유지된 rate가 CPU 2개에서 초당 13,504개, 4개에서 27,000개였다. speedup은 1.90과 3.80이고 efficiency는 0.95다.
5. pool이 모자란 서명의 비율은 pool 크기와 묶음 크기로 예측한 대로였다. hedge는 pool이 12 × B 이상이면 0%였고 6 × B 미만이면 57~98%였다.
6. 그러나 pool을 키워도 hedge의 D_sign 중앙값은 줄지 않았다. B = 100에서 pool 64~4,096의 중앙값이 67.2~73.1 ms였고 fastest는 pool 256 이상에서 28.1~30.2 ms였다. hedge는 signer가 요청 하나에 share 6개를 lock 안에서 계산한다(0.80 ms, fastest는 0.11~0.14 ms). 서명 100개가 한꺼번에 오면 이 계산이 차례로 밀린다.
7. pool을 키우면 꼬리가 길어졌다. fastest, B = 100의 p99가 pool 256에서 39.4~40.7 ms, pool 4,096에서 85.8~87.3 ms였다. refill 요청의 크기를 1,024개에서 64개로 줄이자 40.2~40.9 ms로 돌아왔다. signer가 refill 요청 하나의 commitment를 lock을 쥔 채 모두 만들기 때문이다.
8. refill 요청이 작으면 큰 묶음을 따라가지 못했다. hedge, B = 300에서 pool이 모자란 서명이 요청 1,024개일 때 0.0%, 64개일 때 73.8%였다.

## 3. signer의 CPU 수와 처리율

두 번의 측정에서 탐색이 같은 rate를 거쳤고 한계의 구간이 모두 같았다. 범위로 적은 값은 두 측정의 값이다.

| 구성 | CPU | process | 유지된 rate | 유지되지 않은 rate | speedup | efficiency | signer의 CPU 사용 | coordinator의 CPU 사용 합 | signer의 서명당 CPU 시간 (ms) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| threshold RSA | 1 | 1 | 264 | 272 | 1.00 | 1.00 | 1.00 | 0.13 | 3.78~3.79 |
| threshold RSA | 2 | 1 | 512 | 528 | 1.94 | 0.97 | 1.93 | 0.19 | 3.80 |
| threshold RSA | 4 | 1 | 976 | 1,024 | 3.70 | 0.92 | 3.84~3.85 | 0.28 | 3.94~3.95 |
| FROST | 1 | 1 | 7,096 | 7,464 | 1.00 | 1.00 | 1.00~1.02 | 1.29~1.33 | 0.145 |
| FROST | 2 | 1 | 7,352 | 7,736 | 1.04 | 0.52 | 1.17 | 1.52~1.53 | 0.159 |
| FROST | 4 | 1 | 7,232 | 7,608 | 1.02 | 0.25 | 1.24 | 1.50~1.51 | 0.173 |
| FROST | 2 | 2 | 13,504 | 14,208 | 1.90 | 0.95 | 1.95~1.96 | 2.58 | 0.146 |
| FROST | 4 | 4 | 27,000 | 28,400 | 3.80 | 0.95 | 4.01 | 5.62~5.63 | 0.149 |

rate의 단위는 초당 서명 수다. speedup은 유지된 rate끼리의 비다. 한계가 구간이므로 speedup도 구간이다. threshold RSA는 CPU 2개에서 1.88~2.00, 4개에서 3.59~3.88이다. FROST는 process가 하나일 때 0.98~1.09와 0.97~1.07, 나누었을 때 1.81~2.00과 3.62~4.00이다.

### 3.1 threshold RSA

share 계산은 서로 독립이고 signer 안에 lock이 없다. signer는 한계에서 받은 CPU의 0.96~1.00배를 썼다. coordinator 8개가 쓴 CPU는 합쳐 0.13~0.28개여서 coordinator는 한계를 정하지 않았다.

CPU 1개의 한계는 서명당 CPU 시간의 역수와 같았다. 서명당 3.78 ms의 역수는 초당 265개이고, 264개가 유지됐고 272개는 유지되지 않았다. signer가 보고한 share 계산 시간의 중앙값은 3.68~3.69 ms였다. 나머지 0.1 ms가 QUIC 연결의 처리다.

CPU 4개에서 efficiency가 0.92로 내려간 것은 서명당 CPU 시간이 3.94 ms로 4% 늘어난 것과, 한계에서 CPU 사용이 3.85개(받은 것의 0.96배)에 그친 것으로 나뉜다. 서명당 CPU 시간이 늘어난 원인은 나누어 확인하지 않았다.

### 3.2 FROST, process 하나

CPU를 2개, 4개로 늘려도 유지된 rate가 초당 7,096개에서 7,352개와 7,232개로, 탐색의 간격 안에서 같았다. CPU 4개를 받은 signer가 한계에서 쓴 CPU는 1.24개였다. 나머지 CPU는 일이 없어 쉬었다.

밀린 곳이 signer의 lock이라는 근거는 signer가 보고한 계산 시간이다. 이 시간은 lock을 기다린 시간을 포함한다. process가 하나이고 CPU가 4개인 조건에서 중앙값이 rate가 낮을 때 0.20 ms, 한계에서 47 ms였다. process를 나눈 조건에서는 한계에서도 0.08 ms였다.

CPU를 더 주면 서명당 CPU 시간이 오히려 늘었다. 0.145 ms에서 CPU 2개일 때 0.159 ms, 4개일 때 0.173 ms다. lock을 두고 thread가 다투는 비용으로 보이나 나누어 재지 않았다.

### 3.3 FROST, CPU마다 process 하나

process를 나누자 유지된 rate가 CPU 수에 비례했다. CPU 4개에서 process 하나일 때의 3.73배다. signer는 받은 CPU를 모두 썼고(4.01개), 서명당 CPU 시간은 0.146~0.149 ms로 CPU 1개일 때와 같았다.

coordinator 8개가 쓴 CPU는 CPU 4개 조건의 한계에서 합쳐 5.6개였다. coordinator에 준 물리 core는 8개다. signer에 CPU를 더 주는 조건은 이 배치에서 coordinator가 먼저 한계에 닿을 수 있어 재지 않았다.

### 3.4 lock 구간의 비율로 계산한 speedup

측정 전에 lock을 쥔 시간의 비율 s를 "signer가 보고한 계산 시간 ÷ signer의 서명당 CPU 시간"으로 정하고, 1 / (s + (1 − s) / p)가 실측과 15% 안에서 맞는다고 예측했다. CPU 1개에서 rate가 가장 낮은 조건(초당 2,000개)의 값은 계산 시간 0.0745~0.0748 ms, 서명당 CPU 시간 0.164~0.166 ms이고 s는 0.45다. 식의 값은 CPU 2개에서 1.38, 4개에서 1.69~1.70이다. 실측은 1.04와 1.02여서 예측이 틀렸다.

이 s에는 commitment를 만드는 시간이 빠져 있다. signer는 commitment도 같은 lock 안에서 만들고, 서명 하나는 commitment 하나를 쓴다. 그 시간은 서명의 기록에 남지 않는다. pool 단계에서 pool만 다른 두 조건(fastest, B = 10, pool 1,024와 4,096)의 signer CPU 시간 차이를 commitment 수의 차이 2,048개로 나누면 commitment 하나에 0.055~0.056 ms다. 이 값은 두 조건이 만든 commitment 수를 refill 규칙으로 계산해 얻은 어림이며 직접 잰 값이 아니다.

이 어림을 더하면 서명 하나에 lock을 쥐는 시간은 약 0.13 ms이고, 한계에서의 서명당 CPU 시간 0.145 ms의 약 0.9배다. 식의 값은 CPU 2개에서 1.05, 4개에서 1.08이 된다. lock을 쥔 시간의 역수는 초당 약 7,700개이고 실측 한계는 7,096~7,736개 사이다. 이 계산은 결과를 본 뒤에 한 것이다.

이 값들은 뒤에 signer가 직접 센 값으로 확인했다. 서명 하나에 lock을 쥔 시간은 0.136~0.137 ms, signer CPU 시간에 대한 비는 0.94, CPU 2개와 4개에서의 speedup은 1.05 ± 0.01이었다([results-phase3-scaling.md](results-phase3-scaling.md) 4.2절).

## 4. commitment pool과 묶음

### 4.1 pool이 모자란 서명

가까운 signer 셋 가운데 하나라도 pool이 모자랐던 서명의 비율(%)이다.

| 정책 | B | pool 64 | pool 256 | pool 1,024 | pool 4,096 |
| --- | --- | --- | --- | --- | --- |
| fastest | 10 | 0.0 | 0.0 | 0.0 | 0.0 |
| fastest | 100 | 52.2 | 0.0 | 0.0 | 0.0 |
| fastest | 300 | 84.1 | 36.1 | 0.0 | 0.0 |
| hedge | 10 | 21.3~22.0 | 0.0 | 0.0 | 0.0 |
| hedge | 100 | 92.1~92.2 | 68.3 | 0.8 | 0.0 |
| hedge | 300 | 97.4~97.5 | 89.4 | 57.4~57.5 | 0.0 |

채운 뒤의 pool에는 크기의 절반에서 3/4 사이의 commitment가 있다. 한 묶음은 signer마다 fastest에서 B개, hedge에서 6 × B개를 쓴다. hedge는 pool이 12 × B 이상인 다섯 조건에서 0.0%였고, 6 × B 미만인 다섯 조건에서 57.4~97.5%였다.

### 4.2 D_sign 중앙값

단위는 ms다.

| 정책 | B | pool 64 | pool 256 | pool 1,024 | pool 4,096 |
| --- | --- | --- | --- | --- | --- |
| fastest | 10 | 22.6 | 22.6 | 22.5 | 22.4 |
| fastest | 100 | 43.0 | 29.9~30.2 | 29.5~30.0 | 28.1~28.3 |
| fastest | 300 | 57.9~58.1 | 48.1~48.2 | 59.5~59.7 | 50.3~50.9 |
| hedge | 10 | 24.9~25.1 | 26.7~27.2 | 25.1~25.5 | 24.4~24.6 |
| hedge | 100 | 67.2~67.3 | 69.7~69.8 | 71.9~73.1 | 69.6~69.9 |
| hedge | 300 | 212.6~215.6 | 209.8~211.1 | 196.7~199.0 | 177.1~178.1 |

- fastest는 pool이 모자라면 느려졌다. B = 100에서 pool 64(모자란 서명 52.2%)의 중앙값이 43.0 ms이고 pool 256 이상은 28.1~30.2 ms다.
- hedge는 pool과 거의 무관했다. B = 100에서 모자란 서명이 92%인 pool 64가 67.2~67.3 ms, 0.0%인 pool 4,096이 69.6~69.9 ms다. fastest와의 차이는 pool 256에서 39.6~39.8 ms, pool 4,096에서 41.6~41.7 ms다.
- hedge가 느린 원인으로 보는 것은 signer의 계산이다. signer가 보고한 계산 시간의 중앙값은 B = 10에서 hedge 0.80 ms, fastest 0.14 ms였다. hedge의 요청 하나는 signer 집합 6개에 대한 share 6개를 계산한다. 서명 100개가 한꺼번에 오면 signer마다 lock 안의 계산이 hedge에서 약 80 ms, fastest에서 11~14 ms 쌓인다. 서명 하나가 기다리는 시간의 중앙은 그 절반쯤이고, 두 정책의 중앙값 차이 약 40 ms와 크기가 맞는다. 이 설명은 계산 시간으로 추론한 것이며 lock을 기다린 시간을 따로 재지 않았다.
- 위 설명은 뒤의 측정에서 일부만 맞았다. signer의 CPU가 1개인 이 조건에서 sign 요청이 lock을 기다린 시간의 평균은 13.9~16.8 ms였고, 대기의 대부분은 요청이 처리를 시작하기 전에 생겼다. CPU를 2개 주면 대기가 lock으로 옮겨 가고(45.6~48.0 ms), process를 둘로 나누어야 줄었다([results-phase3-scaling.md](results-phase3-scaling.md) 6절). 뒤의 측정은 pool과 refill 요청, coordinator의 CPU 수가 이 절과 다르다.
- B = 10에서도 hedge가 fastest보다 1.9~4.6 ms 길었다.
- fastest, B = 300의 중앙값은 pool 크기와 단조 관계가 없었다(57.9~58.1, 48.1~48.2, 59.5~59.7, 50.3~50.9 ms). pool 1,024가 pool 256보다 느린 원인은 확인하지 않았다.

### 4.3 꼬리와 refill 요청의 크기

D_sign의 p99다. 단위는 ms다. B = 10의 조건은 서명이 300개여서 p99가 가장 느린 3개로 정해진다.

| 정책 | B | pool 64 | pool 256 | pool 1,024 | pool 4,096 |
| --- | --- | --- | --- | --- | --- |
| fastest | 10 | 24.4~24.6 | 27.3~27.5 | 40.2~40.9 | 23.6~23.9 |
| fastest | 100 | 52.9~53.8 | 39.4~40.7 | 47.6 | 85.8~87.3 |
| fastest | 300 | 77.2~78.4 | 77.9~78.3 | 82.3~83.3 | 112.2~112.6 |
| hedge | 10 | 46.9~47.1 | 33.3~33.5 | 43.7~45.3 | 77.0~87.0 |
| hedge | 100 | 87.1~87.6 | 89.7~90.9 | 95.5 | 133.1~136.2 |
| hedge | 300 | 276.8~276.9 | 274.0~276.7 | 278.4~282.2 | 278.2~280.5 |

pool 4,096은 pool이 모자란 서명이 없는데도 B = 10과 100에서 p99가 가장 길었다. pool 4,096의 refill 요청은 commitment 1,024개를 요구한다. 3.4절의 어림(commitment 하나에 0.055 ms)으로는 signer가 lock을 약 56 ms 쥔다. 그 사이에 도착한 서명 요청은 기다린다.

pool 단계는 pool 크기와 refill 요청의 크기를 함께 바꾸었으므로 둘을 가르지 못한다. batch 단계에서 pool을 4,096으로 두고 refill 요청만 64개로 줄였다.

| 정책 | B | refill 요청 | 중앙값 | p90 | p99 | pool이 모자란 서명 (%) | 서명당 share 계산 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| fastest | 10 | 1,024 | 22.4 | 23.1 | 23.6~23.9 | 0.0 | 3.0 |
| fastest | 10 | 64 | 22.5 | 23.5 | 27.3~28.0 | 0.0 | 3.0 |
| fastest | 100 | 1,024 | 28.1~28.3 | 33.2~33.4 | 85.8~87.3 | 0.0 | 3.0 |
| fastest | 100 | 64 | 29.4~30.1 | 37.2~37.3 | 40.2~40.9 | 0.0 | 3.0 |
| fastest | 300 | 1,024 | 50.3~50.9 | 99.0~102.1 | 112.2~112.6 | 0.0 | 3.0 |
| fastest | 300 | 64 | 49.4~49.7 | 61.3~61.4 | 66.5~68.9 | 0.0 | 3.0 |
| hedge | 10 | 1,024 | 24.4~24.6 | 28.3~28.4 | 77.0~87.0 | 0.0 | 30.0 |
| hedge | 10 | 64 | 26.2~26.8 | 31.3~31.5 | 33.3~33.8 | 0.0 | 30.0 |
| hedge | 100 | 1,024 | 69.6~69.9 | 121.1~122.5 | 133.1~136.2 | 0.0 | 30.0 |
| hedge | 100 | 64 | 44.6~44.9 | 71.7~71.8 | 82.9~85.5 | 21.9~22.6 | 17.3~17.5 |
| hedge | 300 | 1,024 | 177.1~178.1 | 240.8~243.1 | 278.2~280.5 | 0.0 | 29.5~29.6 |
| hedge | 300 | 64 | 161.4~162.6 | 207.2~209.1 | 229.3~230.3 | 73.8 | 23.6~23.7 |

- refill 요청을 줄이자 꼬리가 짧아졌다. fastest의 p99가 B = 100에서 85.8~87.3 ms에서 40.2~40.9 ms로, B = 300에서 112.2~112.6 ms에서 66.5~68.9 ms로 줄었다. hedge, B = 10의 p99는 77.0~87.0 ms에서 33.3~33.8 ms가 됐다. 같은 pool 크기에서 refill 요청의 크기만 바꾼 결과이므로, 4.3절 첫 표의 긴 꼬리는 pool 크기가 아닌 refill 요청의 크기에서 왔다.
- 작은 refill 요청은 큰 묶음을 따라가지 못했다. hedge, B = 300에서 한 묶음은 signer마다 commitment 1,800개를 쓴다. pool이 모자란 서명이 0.0%에서 73.8%가 됐다. B = 100에서도 21.9~22.6%였다.
- hedge, B = 100의 중앙값은 refill 요청이 64개일 때 44.6~44.9 ms로, 1,024개일 때보다 약 25 ms 짧았다. 서명당 share 계산이 30개에서 17.3~17.5개로 줄었다. commitment가 모자라 일부 signer 집합이 늦게 시작되거나 시작되지 않았고, 그만큼 signer의 lock 안에서 밀리는 계산이 준 것으로 본다. 이 해석은 따로 확인하지 않았다.

### 4.4 pool이 쓰는 memory와 계산

commitment 하나는 encoding했을 때 75 byte다. pool 4,096은 signer 5개에 commitment 20,480개이고 encoding 기준 약 1.5 MB다. process의 memory 사용량은 재지 않았다.

pool을 채우는 비용은 signer의 계산으로 나타났다. fastest, B = 10(서명 300개)에서 signer의 서명당 CPU 시간이 pool 64일 때 0.21~0.22 ms, pool 4,096일 때 0.73 ms였다. 이 조건은 서명이 300개뿐이어서 처음에 pool을 채운 계산이 대부분 쓰이지 않고 남는다.

## 5. 예측과 판정

측정 전에 적은 예측이다.

| 예측 | 결과 | 판정 |
| --- | --- | --- |
| 1. threshold RSA의 CPU 1개 한계는 초당 250~275개다. | 264개 유지, 272개에서 밀림 | 맞음 |
| 2. threshold RSA의 speedup은 CPU 2개에서 1.8~2.0, 4개에서 3.5~4.0이고 efficiency가 0.87 이상이다. | 1.94와 3.70, efficiency 0.97과 0.92 | 맞음 |
| 3. threshold RSA의 한계에서 signer의 CPU 사용은 준 CPU의 0.9배 이상이고 coordinator의 CPU 사용 합은 4개에 못 미친다. | 0.96~1.00배, 0.13~0.28개 | 맞음 |
| 4. FROST에서 process가 하나이면 CPU 4개의 speedup이 2.2 이하다. s(계산 시간 ÷ 서명당 CPU 시간, 0.3~0.6으로 봄)를 넣은 식의 값과 실측이 15% 안에서 맞는다. | speedup 1.02. s는 0.45였고 식의 값은 1.38과 1.69~1.70, 실측은 1.04와 1.02 | 앞부분은 맞음. 식과의 일치는 틀림. s에 commitment 생성이 빠졌다(3.4절). |
| 5. FROST에서 process를 나누면 speedup이 CPU 2개에서 1.6 이상, 4개에서 3.2 이상이다(coordinator의 CPU 사용 합이 7개를 넘으면 판정하지 않음). | 1.90과 3.80. coordinator는 2.6개와 5.6개 | 맞음 |
| 6. CPU 4개에서 process를 나눈 쪽의 한계가 하나인 쪽의 1.5배 이상이다. | 3.73배 | 맞음 |
| 7. hedge에서 pool이 12 × B 이상이면 pool이 모자란 서명이 5% 미만이고, 6 × B 미만이면 50%를 넘는다. | 0.0%(다섯 조건), 57.4~97.5%(다섯 조건) | 맞음 |
| 8. B = 100, pool 256에서 hedge의 D_sign 중앙값은 fastest보다 10 ms 이상 길다. | 39.6~39.8 ms 길었다. | 맞음 |
| 9. pool을 4,096으로 늘려도 B = 100에서 두 정책의 중앙값 차이는 pool 256일 때의 40% 이상 남는다. | 41.6~41.7 ms로 줄지 않았다(pool 256일 때의 1.04~1.05배). | 맞음 |
| 10. B = 10에서 pool이 256 이상이면 hedge의 중앙값이 fastest보다 3 ms 넘게 길지 않다. | pool 256에서 4.1~4.6 ms, 1,024에서 2.6~3.0 ms, 4,096에서 1.9~2.2 ms | pool 256에서 틀림 |
| 11. pool 4,096은 약 1.5 MB이고, pool의 비용은 memory가 아니라 signer가 미리 계산하는 양과 채우는 왕복이다. | memory는 재지 않았다. 비용은 signer의 계산으로 나타났으나, 큰 refill 요청이 lock을 쥐어 꼬리를 늘린다는 것은 예측에 없었다. | 판정하지 않음 |

batch 단계의 예측은 pool 단계의 결과를 본 뒤에 적었다.

| 예측 | 결과 | 판정 |
| --- | --- | --- |
| 12. refill 요청을 64개로 줄이면 fastest, B = 100의 p99가 55 ms 이하, hedge, B = 10의 p99가 45 ms 이하, hedge, B = 100의 p90이 95 ms 이하다. | 40.2~40.9, 33.3~33.8, 71.7~71.8 ms | 맞음 |
| 13. B = 10과 100의 중앙값은 두 정책 모두 요청 1,024개일 때와 3 ms 넘게 다르지 않다. | fastest는 0.1~2.1 ms, hedge의 B = 10은 1.8~2.2 ms 차이. hedge의 B = 100은 약 25 ms 짧아졌다. | hedge, B = 100에서 틀림 |
| 14. hedge, B = 300에서 pool이 모자란 서명이 30%를 넘는다. | 73.8% | 맞음 |

## 6. 한계

- host 한 대의 loopback에서 쟀다. signer의 지연은 답을 늦추는 방식이고 loss가 없다.
- rate 단계는 (2, 2) 구성 하나, 조건마다 10초다. 한계는 구간으로만 알고 구간의 폭은 3~6%다. 두 측정의 탐색 경로가 같아 구간도 같았으며, 구간보다 작은 차이는 드러나지 않는다.
- CPU는 4개까지만 쟀다. 그보다 많은 CPU에서 threshold RSA의 efficiency가 어떻게 되는지는 알지 못한다.
- lock은 이 구현이 쓴 FROST library가 thread에 안전하지 않아서 둔 것이다. thread에 안전한 library에서는 결과가 다를 수 있다.
- process를 나눈 조건은 coordinator 8개를 signer의 process에 미리 나누어 붙였다. coordinator가 하나인 front server에서 쓰려면 commitment를 만든 process로 서명 요청을 보내는 routing이 필요하고, 이것은 만들지 않았다. hedge와 묶음 조건에서 process를 나누는 것도 재지 않았다.
- lock을 쥔 시간과 lock을 기다린 시간을 직접 재지 않았다. 3.4절과 4.2절의 설명은 signer가 보고한 계산 시간과 CPU 시간으로 추론한 것이다.
- pool 단계의 묶음은 조건마다 30회다. B = 10의 p99는 서명 3개로 정해진다.
- process의 memory 사용량을 재지 않았다.

## 7. 설계에 주는 영향

- threshold RSA signer는 CPU를 늘리는 것으로 처리율을 올릴 수 있다. signer 수를 늘리는 것([results-phase3-load.md](results-phase3-load.md))과 달리 선택 정책을 바꿀 필요가 없다.
- 이 구현의 FROST signer는 CPU를 늘려도 소용이 없고 process를 늘려야 한다. 한 process의 처리율은 서명 하나에 lock을 쥐는 시간이 정한다.
- hedge가 서명이 몰릴 때 느려지는 주된 원인은 pool이 아닌 signer의 계산이다. pool을 키우는 것으로는 줄지 않았다. handshake 100개가 동시에 시작될 때 처음부터 모든 signer 집합을 시작하는 hedge가 fastest의 1.7~2.7배였고 필요할 때만 넓히는 hedge는 2.0 ms 안이었던 결과([results-phase3-adaptive.md](results-phase3-adaptive.md))와 같은 방향이다.
- refill 요청의 크기는 두 방향으로 값을 치른다. 크면 signer가 lock을 오래 쥐어 꼬리가 길어지고, 작으면 왕복마다 받는 양이 적어 큰 묶음을 따라가지 못한다. 이 측정의 범위에서 fastest는 pool 4,096에 요청 64개가 가장 나았다. hedge는 B = 300에서 어느 쪽도 pool이 모자라거나 꼬리가 길었다.

# Phase 3 결과: 키 분산의 계산 비용과 signer의 확장

측정일은 2026년 11월 30일이다. 용어와 기호는 [problem-definition.md](problem-definition.md) 2절을 따른다. 측정 전의 예측은 [worklog.md](worklog.md)의 "처리율 결과를 논문에 넣을 수준으로 올리기: 계획과 예측"과 "처리율 측정: 첫 회차와 control 단계의 예측"에 있다. 원자료는 `archive/results/2026-11-30-signer-scaling/`에 있고, 표의 값은 `archive/scripts/analyze_scaling.py`가 만든 `limits.csv`, `limits-summary.csv`, `rate-cells.csv`, `pool-cells.csv`에서 옮겼다.

## 1. 배경과 방법

[results-phase3-cores.md](results-phase3-cores.md)의 측정은 네 가지가 모자랐다. 키가 한 곳에 있는 signer와 견준 값이 없었고, FROST signer의 process를 나눈 조건은 coordinator를 process에 미리 붙여 쟀으며, lock을 기다린 시간과 쥔 시간을 재지 않았고, handshake로 잰 값 없이 두 번만 쟀다. 이 문서는 그 넷을 채운다. 질문은 네 가지다.

1. 키를 나누면 서명 하나에 signer의 CPU 시간이 얼마나 더 드는가.
2. signer의 CPU를 늘린 효과가 handshake에서도 같은가.
3. FROST signer의 process를 나눈 구조를 front server 하나가 쓸 수 있는가.
4. hedge는 꼬리 지연을 줄이는 대신 처리율을 얼마나 낮추는가. 낮추는 것은 lock인가 CPU인가.

### 1.1 더한 구현

- signer의 process 분할과 routing. signer 하나를 share가 같은 process 여러 개로 띄운다. coordinator는 한 signer의 주소를 여러 개 받아(`-signers`에서 `|`로 잇는다) 서명마다 process 하나를 차례로 고른다. FROST의 nonce는 commitment를 만든 process에만 있으므로, 한 서명의 commitment와 sign 요청은 같은 process로 보낸다. commitment pool은 process마다 따로 둔다. coordinator가 process를 고르는 기준은 순서뿐이며 process에 걸린 요청 수는 보지 않는다(`src/internal/tsig/transport.go`, `coordinator.go`, `hedge.go`).
- lock의 계측. FROST signer는 요청 종류(commitment 생성, sign)마다 요청 수, lock을 기다린 시간의 합, lock을 쥔 시간의 합을 세고 종료할 때 file에 적는다(`cmd/signer`의 `-stats`).
- handshake로 재는 한계 탐색. `archive/scripts/run_bench_procs.py`의 limit가 quic-go front server와 client로도 돈다(`--front`). coordinator는 front server process 안에 있다.

### 1.2 측정 환경

host와 실행 방식은 [results-phase3-load.md](results-phase3-load.md) 1.2절과 같다. CPU는 AMD Ryzen 9 9950X3D(16 core, 32 thread)이고 운영체제는 Ubuntu 26.04(kernel 7.0)다. 실행 file은 Go 1.27.2로 만들었고 quic-go는 0.65.0이다. process를 `taskset`으로 CPU에 고정했다. signer에는 물리 core만 주고 그 core의 다른 thread는 비웠다. signer까지의 왕복은 signer가 답을 그만큼 늦게 보내는 방식으로 넣었다. client와 front server 사이에는 지연을 넣지 않았고 loss는 없다. signer 연결은 signer의 process마다 QUIC 연결 4개다. 측정을 시작할 때 1분 load average는 3.3이었다(직전에 harness를 확인하는 조건을 돌렸다).

이 문서의 값은 다른 host에서 잰 [results-summary.md](results-summary.md)의 지연 값들과 직접 비교하지 않는다.

### 1.3 단계

| 단계 | 요청 | 구성 | signer의 CPU와 배치 |
| --- | --- | --- | --- |
| base | 서명(coordinator process 8개) | plain RSA (1, 1), plain Ed25519 (1, 1) | 1개 |
| base | 서명(coordinator process 8개) | threshold RSA (2, 2) | 1, 2, 4개, process 하나 |
| base | 서명(coordinator process 8개) | precomputation FROST (2, 2), pool 1,024 | 1, 2, 4개에 process 하나. 2, 4개에 CPU마다 process 하나 |
| hedge | 서명(coordinator process 하나) | precomputation FROST (3, 5), 지연 5/5/20/20/80 ms, fastest와 hedge(5), pool 4,096, refill 요청 512개 | 1개. 2개에 CPU마다 process 하나 |
| front | handshake | hedge 단계와 같은 구성 | hedge 단계와 같음 |
| front | handshake | threshold RSA (2, 2), 지연 0 ms | 1, 2, 4개, process 하나 |
| burst | 서명 100개씩의 묶음 30회 | hedge 단계와 같은 구성 | hedge 단계와 같음 |
| control | 서명, handshake, 묶음 | hedge 단계와 같은 구성, hedge | 2개에 process 하나 |
| control | 서명(coordinator process 둘) | hedge 단계와 같은 구성, fastest | 1개. 2개에 CPU마다 process 하나 |

plain은 signer 하나가 키 전체를 갖는 구성이다. coordinator가 요청 하나를 보내고 signer가 서명한다. process를 나눈 조건에서는 모든 coordinator가 signer의 process 전부를 쓴다.

CPU 배치는 다음과 같다. base 단계는 signer 둘이 물리 core 0~3과 4~7을 쓰고 coordinator 8개가 core를 하나씩(두 thread 모두) 쓴다. (3, 5) 구성의 단계는 signer 5개가 core 0~9를 둘씩 쓴다. coordinator process는 core 10~15를 쓰고, front 단계에서는 front server가 core 10~12, client가 core 13~15를 쓴다. threshold RSA의 front 단계는 front server가 core 8~11, client가 core 12~15를 쓴다.

control 단계는 첫 회차를 본 뒤에 더했다.

### 1.4 한계의 탐색과 반복

요청을 정해진 rate로 10초 동안 시작하며, 시작 시각은 앞선 요청의 완료와 무관하다. 조건이 유지됐다는 기준은 앞의 문서들과 같다. 요청이 모두 성공하고, 요청을 만드는 쪽이 일정을 0.3초 넘게 놓치지 않고, 마지막 2초에 시작한 요청의 시간 중앙값이 처음 2초보다 50 ms 넘게 길지 않아야 한다. 시간은 서명에서 D_sign, handshake에서 T_hs다.

rate를 1.5배씩 올리다가 유지되지 않는 rate를 만나면, 유지된 rate와의 사이를 둘의 비가 1.04 이하가 될 때까지 좁혔다. 회차마다 탐색의 첫 rate를 seed로 ±12% 안에서 옮겨, 회차가 서로 다른 rate를 거치게 했다. 한계는 회차마다 유지된 가장 큰 rate다. 유지되지 않은 가장 작은 rate는 그보다 1.6~3.3% 높다.

여섯 회차를 쟀고 다섯을 쓴다. 다섯째 회차는 base 단계와 hedge 단계의 일부에서 조건을 시작하기 전의 1분 load average가 최대 30.4였다(나머지 회차는 11.6 이하). 이 회차에서 FROST (2, 2)의 CPU 1개 한계가 초당 2,672개(나머지 회차 7,048~7,184개), hedge의 서명 한계가 402개(나머지 회차 1,105~1,121개)로 나왔다. 탐색은 유지되지 않은 조건 하나로 구간을 정하므로, 한 조건이 방해받으면 그 구성의 한계 전체가 낮아진다. 측정과 무관한 부하의 영향으로 보고, "조건을 시작하기 전의 1분 load average가 12를 넘은 조건이 하나라도 있으면 그 회차를 뺀다"는 규칙을 이 결과를 본 뒤에 정했다. 다섯째 회차를 빼고 같은 script로 여섯째 회차를 더 쟀다. 부하를 낸 process는 기록하지 않았다.

표에는 1~4회차와 6회차의 평균과 95% 신뢰구간(Student-t)을 적었다. 구간은 회차 사이의 변동이다. 범위로 적은 값은 다섯 회차의 최솟값과 최댓값이다. 다섯 회차의 조건은 rate를 정한 것이 837개, 묶음이 30개이고, 유지된 조건 479개에서 실패한 요청은 없었다.

### 1.5 지표

- speedup: 같은 단계, 같은 구성, 같은 정책에서 signer의 CPU가 1개일 때 유지된 rate에 대한 비다. 회차마다 구해 평균했다. efficiency는 speedup을 CPU 수로 나눈 값이다.
- CPU 사용: process의 CPU 시간(user와 system의 합)을 첫 요청의 시작부터 마지막 요청의 끝까지의 시간으로 나눈 값이다. 단위는 CPU 개수다.
- 서명당 CPU 시간: signer의 CPU 시간을 요청 수로 나눈 값이다. 가장 바쁜 signer의 값과 모든 signer의 합을 따로 적는다. 측정 전에 pool을 채운 시간이 들어 있다.
- lock을 쥔 시간: 가장 바쁜 signer에서 commitment 생성과 sign이 lock을 쥔 시간의 합이다. 요청 수로 나눈 값과, 측정 시간에 process 수를 곱한 값으로 나눈 값(lock 점유율)을 적는다. 점유율이 1이면 lock이 쉬지 않았다는 뜻이다. lock을 쥔 시간에는 측정 전에 pool을 채운 시간이 들어 있어 점유율이 1을 조금 넘을 수 있다.
- lock을 기다린 시간: sign 요청 하나가 lock을 얻을 때까지 기다린 시간의 평균이다. 묶음 조건에서만 적는다. 한계의 rate에서는 이 값이 회차마다 크게 달라 적지 않는다.

### 1.6 기록의 축소

rate를 정한 조건은 요청 기록이 많아 저장소에 그대로 두지 못한다. 측정 host에서 판정(유지 여부, 실패 수, 일정에서 밀린 시간)을 모든 기록으로 계산해 `verdict.json`과 `meta.json`에 적은 뒤, 기록 file마다 일정한 간격으로 골라 coordinator의 서명 기록은 100개, client와 front server의 기록은 1,000개까지만 남겼다(`archive/scripts/thin_traces.py`). 묶음 조건의 기록은 줄이지 않았다. 이 문서는 rate를 정한 조건의 지연 분포를 보고하지 않는다.

## 2. 요약

1. 키를 나누면 서명 하나에 드는 signer의 CPU 시간이 늘어난다. plain RSA signer는 서명 하나에 0.56 ms를 썼고 threshold RSA signer는 share 하나에 3.86 ms를 썼다(6.9배). t = 3이면 signer들의 합이 plain RSA의 20.6배다. CPU 1개의 한계는 plain RSA가 초당 1,781 ± 18개, threshold RSA가 264개였다.
2. FROST는 배수는 크고 절댓값은 작다. plain Ed25519 signer는 서명 하나에 0.0175 ms를 썼다. FROST signer들의 합은 (2, 2)에서 0.29 ms(16.6배), (3, 5)의 fastest에서 0.54~0.55 ms(31배), hedge(5)에서 4.53~4.57 ms(260배)였다.
3. threshold RSA signer는 handshake로 재도 CPU를 준 만큼 처리했다. 서명의 한계는 CPU 1, 2, 4개에서 초당 264, 496 ± 16, 989 ± 5개였고(speedup 1.88 ± 0.06, 3.75 ± 0.02), handshake의 한계는 261 ± 3, 513 ± 22, 990 ± 6개였다(1.97 ± 0.08, 3.79 ± 0.06).
4. FROST signer의 한계를 정한 것이 lock임을 직접 쟀다. process가 하나이면 CPU 1개에서 초당 7,091 ± 70개, 2개와 4개에서 7,422 ± 46개였다. 서명 하나에 lock을 쥔 시간은 0.136~0.137 ms로 signer CPU 시간의 0.94배였고, CPU 2개와 4개에서 lock 점유율이 1.00~1.02였다.
5. coordinator가 signer의 process 전부를 쓰는 구조에서도 process 수만큼 처리했다. CPU마다 process를 하나씩 두면 초당 14,042 ± 92개와 26,432 ± 369개였다(speedup 1.98 ± 0.03, 3.73 ± 0.06). coordinator를 process에 미리 붙였던 앞선 측정(13,504개, 27,000개)과 같은 수준이다.
6. hedge는 처리율을 약 5분의 1로 낮췄다. (3, 5) 구성에서 fastest의 handshake 한계는 초당 5,661 ± 108개, hedge(5)는 1,119 ± 18개였다. 서명 하나에 signer가 lock을 쥔 시간이 0.17 ms에서 0.89~0.91 ms로 늘었고, hedge의 한계에서 lock 점유율이 1.00이었다.
7. 낮춘 것은 CPU가 아닌 lock이다. signer에 CPU를 2개 주고 process를 하나로 두면 hedge의 handshake 한계가 1,090 ± 8개(0.97 ± 0.01배)로 그대로였고, process 둘로 나누면 2,172 ± 15개(1.94 ± 0.03배)가 됐다.
8. fastest의 handshake 한계도 CPU 1개에서는 signer의 lock이 정했다(lock 점유율 0.94~0.97, 서명 한계의 0.99~1.02배). process 둘로 나누면 6,648 ± 43개(1.17 ± 0.03배)였고 이때 signer의 lock 점유율은 0.57~0.58이었다. 병목이 signer 밖으로 옮겨 갔다. 서명만 재면 coordinator process 하나로 9,565 ± 62개(1.69배), 둘로 11,024 ± 150개(1.96 ± 0.03배)였다.
9. 서명 100개가 한꺼번에 올 때 hedge의 D_sign 중앙값은 CPU 1개에서 80.4~86.0 ms, CPU 2개에 process 하나에서 70.7~76.0 ms, process 둘에서 44.9~46.4 ms였다. sign 요청이 lock을 기다린 시간의 평균은 13.9~16.8 ms, 45.6~48.0 ms, 3.6~4.5 ms였다. CPU가 1개이면 요청이 lock에 닿기 전에 CPU를 기다리고, CPU를 더 주면 그 대기가 lock으로 옮겨 간다.
10. 측정 전에 적은 예측 15개 가운데 10개가 맞았고 2개가 틀렸으며 3개는 일부만 맞았다(7절).

## 3. 키를 나누는 계산 비용

signer에 CPU 1개를 주고 유지되는 서명 rate를 찾았다. CPU 시간은 유지된 가장 큰 rate의 조건에서 잰 값이다.

| 구성 | 유지된 rate (개/초) | 범위 | signer 하나의 서명당 CPU 시간 (ms) | signer 전체의 서명당 CPU 시간 (ms) |
| --- | --- | --- | --- | --- |
| plain RSA (1, 1) | 1,781 ± 18 | 1,768~1,800 | 0.560~0.564 | 0.560~0.564 |
| threshold RSA (2, 2) | 264 ± 0 | 264 | 3.857~3.868 | 7.687~7.715 |
| plain Ed25519 (1, 1) | 57,474 ± 828 | 56,832~58,416 | 0.017~0.018 | 0.017~0.018 |
| precomputation FROST (2, 2) | 7,091 ± 70 | 7,048~7,184 | 0.145 | 0.289~0.291 |

- threshold RSA의 share 하나는 plain RSA 서명의 6.83~6.89배의 CPU 시간을 썼다. 서명 하나에는 share가 t개 필요하므로 signer 전체의 CPU 시간은 t = 2에서 13.6~13.8배, t = 3에서 20.5~20.7배다. t = 3의 값은 share 하나의 시간에 3을 곱한 계산값이다.
- signer 한 대가 CPU 1개로 유지한 rate는 plain RSA의 0.15배다. threshold RSA의 한계는 서명당 CPU 시간의 역수(초당 259개)와 같은 수준이었다.
- plain Ed25519는 서명 계산이 작아 signer의 CPU 시간 대부분이 QUIC 연결의 처리다. FROST (2, 2)의 signer 둘이 쓴 CPU 시간의 합은 그 16.4~16.8배다. (3, 5) 구성에서는 fastest가 30.6~31.4배, hedge(5)가 257~263배다(5절의 조건에서 잰 값).
- 배수는 FROST가 크지만 절댓값은 threshold RSA가 크다. signer 한 대의 한계는 FROST (2, 2)가 초당 7,091개, threshold RSA가 264개다.

이 비교의 CPU 시간에는 coordinator의 몫이 없다. plain의 coordinator는 요청을 전달만 하고, threshold의 coordinator는 share를 결합한다.

## 4. signer의 CPU 수

| 구성 | 요청 | CPU | process | 유지된 rate (개/초) | 범위 | speedup | efficiency | signer의 CPU 사용 | lock 점유율 | signer 하나의 서명당 CPU 시간 (ms) | lock을 쥔 시간 (ms/서명) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| threshold RSA (2, 2) | 서명 | 1 | 1 | 264 ± 0 | 264 | 1.00 | 1.00 | 1.01 | - | 3.857~3.868 | - |
| threshold RSA (2, 2) | 서명 | 2 | 1 | 496 ± 16 | 480~512 | 1.88 ± 0.06 | 0.94 | 1.85~1.98 | - | 3.871~3.880 | - |
| threshold RSA (2, 2) | 서명 | 4 | 1 | 989 ± 5 | 984~992 | 3.75 ± 0.02 | 0.94 | 3.95~3.99 | - | 4.022~4.027 | - |
| threshold RSA (2, 2) | handshake | 1 | 1 | 261 ± 3 | 259~265 | 1.00 | 1.00 | 0.98~1.00 | - | 3.800~3.815 | - |
| threshold RSA (2, 2) | handshake | 2 | 1 | 513 ± 22 | 482~524 | 1.97 ± 0.08 | 0.98 | 1.84~2.00 | - | 3.824~3.843 | - |
| threshold RSA (2, 2) | handshake | 4 | 1 | 990 ± 6 | 983~996 | 3.79 ± 0.06 | 0.95 | 3.92~3.98 | - | 3.993~4.009 | - |
| FROST (2, 2) | 서명 | 1 | 1 | 7,091 ± 70 | 7,048~7,184 | 1.00 | 1.00 | 1.00~1.02 | 0.94~0.96 | 0.145 | 0.136~0.137 |
| FROST (2, 2) | 서명 | 2 | 1 | 7,422 ± 46 | 7,368~7,472 | 1.05 ± 0.01 | 0.52 | 1.18~1.19 | 1.00~1.01 | 0.160~0.161 | 0.136~0.137 |
| FROST (2, 2) | 서명 | 4 | 1 | 7,422 ± 46 | 7,368~7,472 | 1.05 ± 0.01 | 0.26 | 1.27~1.29 | 1.00~1.02 | 0.173~0.174 | 0.137~0.138 |
| FROST (2, 2) | 서명 | 2 | 2 | 14,042 ± 92 | 13,936~14,144 | 1.98 ± 0.03 | 0.99 | 1.96~2.02 | 0.92~0.95 | 0.146~0.148 | 0.138~0.139 |
| FROST (2, 2) | 서명 | 4 | 4 | 26,432 ± 369 | 26,040~26,720 | 3.73 ± 0.06 | 0.93 | 3.75~3.89 | 0.87~0.92 | 0.155~0.156 | 0.145~0.146 |

signer의 CPU 사용, lock 점유율, CPU 시간, lock을 쥔 시간은 회차마다 유지된 가장 큰 rate의 조건에서 잰 값의 범위다. FROST는 pool이 1,024개인 precomputation FROST다.

### 4.1 threshold RSA

서명의 한계와 handshake의 한계가 같았다. 회차마다의 비(handshake ÷ 서명)는 CPU 1개에서 0.98~1.00, 2개에서 1.00~1.07, 4개에서 1.00~1.01이다. front server와 client는 한계에서 CPU를 0.7개 이하로 썼다. threshold RSA에서는 QUIC front server를 붙여도 signer의 CPU가 handshake rate를 정한다.

CPU 2개의 한계는 회차에 따라 서명에서 480~512개, handshake에서 482~524개였다. 다른 조건보다 회차 사이의 차이가 컸고 원인은 확인하지 않았다.

### 4.2 FROST signer의 lock

[results-phase3-cores.md](results-phase3-cores.md) 3.4절은 lock을 쥔 시간을 재지 못해 계산 시간과 CPU 시간으로 추론했다. 이번에는 signer가 직접 센 값이다.

- process 하나, CPU 1개의 한계에서 서명 하나에 lock을 쥔 시간은 0.136~0.137 ms였다. signer의 서명당 CPU 시간 0.145 ms의 0.94배다. 앞선 문서가 계산 시간만으로 구한 0.45는 commitment 생성을 빠뜨린 값이었고, 어림으로 고친 0.9가 실측에 가깝다.
- lock을 쥔 시간의 역수는 초당 7,310~7,340개다. CPU 2개와 4개의 한계(7,368~7,472개)에서 lock 점유율이 1.00~1.02였다. lock이 쉬지 않았다.
- CPU를 1개에서 2개로 늘리면 한계가 1.05 ± 0.01배가 됐고 4개로 늘려도 같았다. lock 밖의 일이 signer CPU 시간의 0.06배뿐이어서 CPU를 더 주어 나눌 수 있는 몫이 그만큼이다.
- CPU를 늘리면 서명당 CPU 시간이 0.145 ms에서 0.160~0.161 ms, 0.173~0.174 ms로 늘었다. lock을 쥔 시간은 0.136~0.138 ms로 같았다. 늘어난 것은 lock 밖의 시간이다. lock을 기다리는 thread의 비용으로 보이나 나누어 재지 않았다.

### 4.3 process를 나누고 coordinator가 전부 쓰는 구조

CPU마다 process를 하나씩 두고 coordinator 8개가 모든 process를 쓰게 했을 때, 유지된 rate는 CPU 2개에서 초당 14,042 ± 92개, 4개에서 26,432 ± 369개였다. process 하나에 CPU 4개를 준 조건(7,422개)의 3.51~3.60배다.

앞선 측정은 coordinator마다 process 하나를 정해 붙였고 유지된 rate가 13,504개와 27,000개였다. 두 측정은 탐색의 간격과 회차 수가 달라 수치를 직접 견주지 않는다. 같은 수준이라는 것만 말한다. 서명마다 process를 고르고 그 process의 pool에서 commitment를 꺼내는 방식으로도 process 수만큼 처리한다는 것이 이번에 확인한 점이다.

CPU 4개 조건에서 lock 점유율은 0.87~0.92였고 coordinator 8개가 쓴 CPU는 합쳐 5.0~5.3개였다. 이 조건의 efficiency(0.93)가 2개 조건(0.99)보다 낮은 이유는 나누어 확인하지 않았다.

## 5. hedge의 처리율 비용

precomputation FROST (3, 5), signer의 지연 5/5/20/20/80 ms에서 fastest와 hedge(5)의 한계를 쟀다. 이 구성은 [results-phase3-repeat.md](results-phase3-repeat.md)가 꼬리 지연을 잰 구성과 같다(손실은 없다). hedge(5)는 서명 하나에 signer 5개 모두가 share를 6개씩, 모두 30개를 계산한다. fastest는 가까운 signer 셋이 하나씩 계산한다.

| 정책 | 요청 | signer의 배치 | 유지된 rate (개/초) | 범위 | CPU 1개에 대한 비 | 가장 바쁜 signer의 CPU 사용 | lock 점유율 | lock을 쥔 시간 (ms/서명) | signer 전체의 서명당 CPU 시간 (ms) | front server의 CPU 사용 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| fastest | 서명 | CPU 1개 | 5,653 ± 77 | 5,572~5,713 | 1.00 | 1.00~1.01 | 0.94~0.97 | 0.170~0.172 | 0.54~0.55 | - |
| fastest | 서명 | CPU 2개, process 둘 | 9,565 ± 62 | 9,492~9,633 | 1.69 ± 0.03 | 1.75~1.78 | 0.81~0.83 | 0.172~0.173 | 0.56 | - |
| fastest | handshake | CPU 1개 | 5,661 ± 108 | 5,525~5,760 | 1.00 | 0.99~1.01 | 0.94~0.97 | 0.171~0.172 | 0.54~0.55 | 3.66~3.85 |
| fastest | handshake | CPU 2개, process 둘 | 6,648 ± 43 | 6,597~6,695 | 1.17 ± 0.03 | 1.25~1.27 | 0.57~0.58 | 0.173~0.175 | 0.58 | 4.46~4.53 |
| hedge | 서명 | CPU 1개 | 1,113 ± 7 | 1,105~1,121 | 1.00 | 1.02 | 0.99~1.00 | 0.898~0.910 | 4.53~4.57 | - |
| hedge | 서명 | CPU 2개, process 하나 | 1,096 ± 10 | 1,089~1,109 | 0.98 ± 0.01 | 1.05~1.06 | 1.01 | 0.920~0.928 | 4.73~4.76 | - |
| hedge | 서명 | CPU 2개, process 둘 | 2,161 ± 22 | 2,132~2,175 | 1.94 ± 0.03 | 1.96~2.03 | 0.95~1.00 | 0.922~0.962 | 4.66~4.89 | - |
| hedge | handshake | CPU 1개 | 1,119 ± 18 | 1,105~1,142 | 1.00 | 1.02~1.03 | 1.00 | 0.890~0.912 | 4.50~4.60 | 1.57~1.65 |
| hedge | handshake | CPU 2개, process 하나 | 1,090 ± 8 | 1,081~1,098 | 0.97 ± 0.01 | 1.05~1.06 | 1.00~1.01 | 0.929~0.932 | 4.78~4.80 | 1.53~1.56 |
| hedge | handshake | CPU 2개, process 둘 | 2,172 ± 15 | 2,154~2,187 | 1.94 ± 0.03 | 2.02~2.05 | 0.99~1.00 | 0.928~0.936 | 4.71~4.76 | 3.25~3.36 |

front server에는 물리 core 3개(thread 6개)를 주었다. "CPU 2개, process 하나"는 control 단계이며 hedge만 쟀다.

### 5.1 fastest와 hedge

- signer마다 process가 하나이고 CPU가 1개일 때 hedge의 한계는 fastest의 약 5분의 1이었다. 회차마다의 비(fastest ÷ hedge)는 서명에서 5.00~5.14다. handshake에서는 hedge가 fastest의 0.19~0.21배다.
- 한계를 정한 것은 서명 하나에 signer가 lock을 쥐는 시간이다. fastest는 0.170~0.172 ms, hedge는 0.898~0.910 ms였고, 그 역수는 초당 5,820~5,890개와 1,100~1,110개다. 두 정책 모두 한계에서 lock 점유율이 0.94 이상이었다.
- hedge에서는 signer 5개가 모두 같은 일을 한다. fastest에서는 가까운 셋만 일한다. signer 전체의 서명당 CPU 시간은 hedge가 fastest의 8.3~8.4배다.
- handshake의 한계는 서명의 한계와 같았다(hedge에서 1.00~1.03배, fastest에서 0.99~1.02배). CPU가 1개인 signer에서는 두 정책 모두 signer가 handshake rate를 정했다.

### 5.2 CPU를 늘린 것과 process를 늘린 것

signer에 CPU를 2개 주고 process를 하나로 두면 hedge의 한계는 그대로였다. 서명에서 0.98 ± 0.01배, handshake에서 0.97 ± 0.01배다. lock 점유율은 1.00~1.01이었고 signer가 쓴 CPU는 1.05~1.06개였다. 둘째 CPU는 거의 쓰이지 않았다.

process 둘로 나누면 1.94 ± 0.03배가 됐다. handshake의 한계는 초당 2,172 ± 15개이고, CPU가 1개일 때 fastest가 유지한 5,661개의 0.37~0.39배다.

### 5.3 fastest의 병목이 옮겨 간 곳

fastest는 process를 나누었을 때 hedge만큼 늘지 않았다.

- handshake의 한계는 1.17 ± 0.03배(6,648 ± 43개)였다. 이때 signer의 lock 점유율이 0.57~0.58로 내려갔고 front server가 thread 6개 가운데 4.5개분의 CPU를 썼다. signer는 한계를 정하지 않았다. front server와 client 가운데 어느 쪽이 정했는지는 가르지 않았다.
- 서명의 한계는 coordinator process가 하나일 때 1.69 ± 0.03배(9,565 ± 62개)였고 lock 점유율이 0.81~0.83이었다. coordinator process는 물리 core 6개 가운데 CPU 2.4개분을 썼다. coordinator process를 둘로 늘리면(control 단계) 11,024 ± 150개, 1.96 ± 0.03배였고 lock 점유율이 0.95~0.97이었다. coordinator process 하나가 초당 약 9,500개에서 막힌다. coordinator도 share를 결합할 때 FROST library를 lock 하나로 감싸는데, 막힌 곳이 그 lock인지는 재지 않았다.

## 6. 서명이 한꺼번에 몰릴 때

서명 100개를 한꺼번에 시작하고, 모두 끝나면 100 ms 뒤에 다음 묶음을 시작했다(30회). pool은 process마다 4,096개이고 모든 조건에서 pool이 모자란 서명은 없었다.

| 정책 | signer의 배치 | D_sign 중앙값 (ms) | p90 (ms) | p99 (ms) | lock을 기다린 시간의 평균 (ms) | 마지막 응답: signer가 보고한 시간 (ms) | 마지막 응답: 그 밖의 시간 (ms) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| fastest | CPU 1개 | 28.9~29.2 | 45.3~53.2 | 60.3~61.2 | 0.3~0.7 | 0.1 | 7.8~7.9 |
| fastest | CPU 2개, process 하나 | 28.2~28.9 | 42.1~44.2 | 60.4~61.3 | 6.4~8.4 | 5.4~6.0 | 1.0~1.1 |
| fastest | CPU 2개, process 둘 | 27.6~27.9 | 32.8~33.3 | 55.8~57.7 | 0.2~0.5 | 0.1 | 4.2~4.4 |
| hedge | CPU 1개 | 80.4~86.0 | 98.5~100.6 | 112.7~115.7 | 13.9~16.8 | 0.7~14.1 | 35.3~43.4 |
| hedge | CPU 2개, process 하나 | 70.7~76.0 | 99.8~101.6 | 110.0~111.2 | 45.6~48.0 | 51.2~55.7 | 0.5 |
| hedge | CPU 2개, process 둘 | 44.9~46.4 | 67.7~69.9 | 78.8~79.7 | 3.6~4.5 | 0.7 | 22.1~23.2 |

"lock을 기다린 시간"은 가까운 signer 셋에서 sign 요청 하나가 기다린 시간의 평균이다. "마지막 응답"은 서명을 완성한 signer 집합에서 가장 늦게 온 응답이고, 두 열은 그 응답의 중앙값이다. signer가 보고한 시간은 요청을 처리하기 시작해서 끝낼 때까지이며 lock 대기와 계산이 들어 있다. 그 밖의 시간은 coordinator가 잰 왕복에서 signer가 보고한 시간과 signer의 지연을 뺀 값이다. 요청이 signer에 닿아 처리가 시작되기 전의 대기와 응답이 돌아오는 시간이 여기에 든다.

- hedge의 중앙값은 fastest보다 CPU 1개에서 51.5~57.1 ms, CPU 2개에 process 하나에서 42.2~47.7 ms, process 둘에서 17.0~18.7 ms 길었다.
- CPU가 1개이면 대기는 lock 밖에서 생겼다. lock을 기다린 시간의 평균은 13.9~16.8 ms인데, 마지막 응답의 그 밖의 시간이 35.3~43.4 ms였다. signer process가 CPU 1개로 QUIC 연결의 처리와 share 계산을 함께 하므로, 요청이 처리를 시작하기도 전에 CPU를 기다린 것으로 본다.
- CPU를 2개 주고 process를 하나로 두면 대기가 lock으로 옮겨 갔다. 그 밖의 시간이 0.5 ms로 줄고 signer가 보고한 시간이 51.2~55.7 ms가 됐다. lock을 기다린 시간의 평균은 45.6~48.0 ms였다. 중앙값은 70.7~76.0 ms로 CPU 1개일 때보다 약 10 ms 짧았다.
- process 둘로 나누면 lock 대기가 3.6~4.5 ms로 줄고 중앙값이 44.9~46.4 ms가 됐다. CPU 2개에 process 하나인 조건보다 25.1~30.3 ms 짧다.
- fastest는 배치에 따른 차이가 1.0~1.4 ms였다.

[results-phase3-cores.md](results-phase3-cores.md) 4.2절은 hedge가 몰릴 때 느린 원인을 "lock 안의 계산이 차례로 밀린다"로 추론했다. 그 측정의 signer는 CPU가 1개였다. 이번 값으로 보면 그 조건에서 대기의 대부분은 lock에 닿기 전에 생긴다. signer 하나가 서명 100개의 share를 차례로 계산해야 한다는 점은 같고, 대기가 나타나는 곳이 다르다. CPU를 더 주면 lock이 남고, lock은 process를 나누어야 풀린다.

이 단계의 pool은 4,096개, refill 요청은 512개다. 앞선 문서의 묶음 측정(refill 요청 64개 또는 1,024개, coordinator에 물리 core 8개)과 조건이 달라 중앙값을 직접 견주지 않는다.

## 7. 예측과 판정

측정 전에 적은 예측이다. 3과 4는 같은 구성을 이미 본 뒤에 적었다.

| 예측 | 결과 | 판정 |
| --- | --- | --- |
| 1. plain RSA signer의 서명당 CPU 시간은 0.45~0.75 ms, CPU 1개의 한계는 초당 1,300~2,200개다. threshold RSA는 t = 3일 때 signer CPU 시간이 plain RSA의 15~25배다. | 0.560~0.564 ms, 1,781 ± 18개, 20.5~20.7배 | 맞음 |
| 2. plain Ed25519 signer의 서명당 CPU 시간은 0.03~0.08 ms다. FROST (2, 2)의 signer CPU 시간 합은 그 4~10배다. | 0.017~0.018 ms, 16.4~16.8배 | 틀림 |
| 3. coordinator가 process 전부를 쓰는 배치의 한계는 CPU 2개에서 초당 12,700~15,100개, 4개에서 25,400~30,100개다. | 14,042 ± 92개, 26,432 ± 369개 | 맞음 |
| 4. FROST (2, 2), process 하나, CPU 1개의 한계에서 서명 하나에 lock을 쥔 시간은 0.115~0.145 ms이고 signer CPU 시간의 0.8배 이상이다. CPU 4개에 process 하나이면 lock 점유율이 0.9 이상이다. | 0.136~0.137 ms, 0.94배, 1.00~1.02 | 맞음 |
| 5. hedge(5)의 서명 한계는 초당 700~1,000개, fastest는 3,800~5,600개이고 hedge의 4~7배다. | 1,113 ± 7개, 5,653 ± 77개, 5.00~5.14배 | 비만 맞음. 두 한계는 범위보다 높았다. 서명 하나에 lock을 쥐는 시간을 hedge 1.13 ms로 어림했는데 0.90 ms였다. |
| 6. signer마다 process 둘로 나누면 hedge와 fastest의 한계가 1.7~2.0배가 된다. | hedge 1.94 ± 0.03배, fastest 1.69 ± 0.03배(coordinator의 CPU 사용 2.4개) | hedge는 맞음. fastest는 범위에 조금 못 미쳤다. |
| 7. hedge의 handshake 한계는 process가 하나일 때 서명 한계와 15% 안에서 같고, 둘로 나누면 1.6배 이상이다. | 1.00~1.03배, 1.94 ± 0.03배. front server는 thread 6개 가운데 3.3개분, client는 1.0개분을 썼다. | 맞음 |
| 8. fastest의 handshake 한계는 signer가 정하지 않는다. 가장 바쁜 signer의 CPU 사용이 0.6개 미만이고 process를 나누어도 10% 넘게 달라지지 않는다. | signer의 CPU 사용 0.99~1.01개, lock 점유율 0.94~0.97. process를 나누면 1.17배 | 틀림. CPU 1개에서는 signer가 정했다. |
| 9. process가 하나일 때 hedge의 handshake 한계는 fastest의 절반 이하다. | 0.19~0.21배 | 맞음 |
| 10. threshold RSA (2, 2)의 handshake 한계는 CPU 1, 2, 4개에서 서명 한계와 10% 안에서 같다. | 0.98~1.00배, 1.00~1.07배, 1.00~1.01배 | 맞음 |
| 11. hedge, 서명 100개 묶음의 중앙값은 process가 하나일 때 62~76 ms, 둘이면 40~54 ms다. lock을 기다린 시간의 평균은 process가 하나일 때 30~50 ms이고 둘이면 그 0.6배 이하다. | 80.4~86.0 ms, 44.9~46.4 ms. 13.9~16.8 ms, 그 0.26~0.29배 | process 둘의 중앙값과 비는 맞음. process 하나의 중앙값과 lock 대기는 틀림. CPU 1개에서는 대기가 lock 밖에서 생겼다. |
| 12. fastest, 서명 100개 묶음의 중앙값은 process가 하나일 때 27~32 ms이고 둘이어도 4 ms 넘게 달라지지 않는다. | 28.9~29.2 ms, 차이 1.0~1.4 ms | 맞음 |

control 단계의 예측은 첫 회차를 본 뒤에 적었다.

| 예측 | 결과 | 판정 |
| --- | --- | --- |
| 13. hedge의 서명 한계와 handshake 한계는 CPU 2개에 process 하나일 때 CPU 1개일 때의 0.9~1.1배다. lock 점유율은 0.9 이상이다. | 0.98 ± 0.01배, 0.97 ± 0.01배, 1.00~1.01 | 맞음 |
| 14. hedge, 서명 100개 묶음의 중앙값은 CPU 2개에 process 하나일 때 62~85 ms이고 process 둘보다 15 ms 이상 길다. lock을 기다린 시간의 평균은 25 ms 이상이다. | 70.7~76.0 ms, 25.1~30.3 ms 길다, 45.6~48.0 ms | 맞음 |
| 15. fastest의 서명 한계는 coordinator process가 둘이면, signer의 process를 나누었을 때 초당 10,500~11,700개다(process 하나일 때의 1.85~2.0배). | 11,024 ± 150개, 1.96 ± 0.03배 | 맞음 |

## 8. 한계

- host 한 대의 loopback에서 쟀다. signer의 지연은 답을 늦추는 방식이고 loss가 없다. client와 front server 사이에 지연이 없다.
- 조건은 10초다. 한계는 유지된 rate와 유지되지 않은 rate 사이에 있으며 그 간격이 1.6~3.3%다.
- 다섯째 회차를 뺀 규칙은 결과를 본 뒤에 정했다. 뺀 회차의 기록은 저장소에 있다.
- signer의 CPU는 threshold RSA와 FROST (2, 2)에서 4개까지, (3, 5) 구성에서 2개까지 쟀다. host의 물리 core가 16개여서 signer 5개에 4개씩 줄 수 없었다.
- lock은 이 구현이 쓴 FROST library가 thread에 안전하지 않아서 둔 것이다. thread에 안전한 구현에서는 4.2절과 5절의 결과가 달라진다.
- coordinator는 signer의 process를 순서대로 고른다. process마다 걸린 요청 수를 보지 않으며, process 하나가 멈췄을 때의 동작을 재지 않았다. 같은 share를 process 여러 개가 가지므로 nonce 관리와 침해 범위의 분석이 따로 필요하고, 이것은 하지 않았다.
- fastest의 handshake 한계(process 둘)와 coordinator process 하나의 서명 한계를 정한 곳을 가르지 않았다.
- 묶음 조건에서 "그 밖의 시간"을 CPU 대기로 본 것은 CPU를 2개 준 조건과의 비교에 따른 추론이다. signer 안에서 요청이 처리를 시작하기 전에 기다린 시간을 직접 재지 않았다.
- 서명당 CPU 시간은 한계의 rate에서 잰 값이다. rate가 낮으면 pool을 채운 시간의 몫이 커진다.
- hedge는 손실이 없는 조건에서 쟀다. 꼬리 지연을 줄이는 효과와 처리율의 비용을 같은 조건에서 함께 재지 않았다.

## 9. 설계에 주는 영향

- 키를 나누면 signer의 계산이 handshake rate의 상한이 된다. threshold RSA는 signer 한 대가 CPU 1개로 초당 264개를 유지했고, 같은 CPU로 plain RSA는 1,781개를 유지했다. threshold RSA의 signer는 CPU를 늘린 만큼 처리한다.
- hedge를 쓰려면 signer의 여유를 약 5배로 잡는다. hedge(5)는 꼬리 지연을 줄이지만([results-phase3-repeat.md](results-phase3-repeat.md)) signer마다 서명 하나에 share 6개를 계산해, 이 구현에서 signer 한 대의 한계가 초당 5,653개에서 1,113개로 내려갔다.
- 이 구현의 FROST signer는 CPU가 아닌 process를 늘려야 한다. coordinator가 한 서명의 commitment와 sign 요청을 같은 process로 보내면 front server 하나로도 process 수만큼 처리한다.
- signer를 늘리면 병목이 옮겨 간다. fastest에서는 signer의 process를 둘로 나누자 front server 쪽이, 서명만 잴 때는 coordinator process가 한계를 정했다.

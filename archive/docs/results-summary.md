# 결과 종합

이 문서는 결과 문서들의 결론을 연구 질문별로 모은다. 용어와 기호는 [problem-definition.md](problem-definition.md) 2절을 따른다. 각 수치의 조건과 한계는 인용한 문서에 있다. 여기의 수치는 모두 한 host의 emulation 테스트베드에서 잰 값이다.

기호는 다음과 같다. T_hs는 client가 잰 handshake 시간, D_sign은 front server가 서명을 요청해 받기까지의 시간, RTT_c는 client와 front server 사이의 왕복 시간, RTT_s는 front server와 signer 사이의 왕복 시간이다. (t, n)은 signer n개 가운데 t개가 협력해야 서명이 만들어지는 구성이다.

## 1. 측정한 범위

| 항목 | 측정한 것 |
| --- | --- |
| 서버 구현체 | quic-go, aioquic, Cloudflare quiche, s2n-quic |
| client 구현체 | quic-go, s2n-quic |
| signature scheme | FROST(Ed25519), Shoup threshold RSA-2048, threshold ECDSA P-256(GG20). 비교 기준으로 원격 signer 하나의 Ed25519와 RSA |
| (t, n) | (1, 1), (2, 3), (3, 5), (2, 5), (4, 5) |
| signer 선택 정책 | fixed, fastest, first, hedge, 지연 hedge, hedge 예산, ping nudge |
| signer 연결 | TCP, TLS 1.3, QUIC. 유지하는 연결과 요청마다 맺는 연결, 연결 수 1~64 |
| 네트워크 | RTT_c 1·20·100 ms, RTT_s 0~200 ms, 두 link의 loss 0~5%, RTT_s의 jitter |
| 시스템 | front server의 CPU 1·2·4개, signer의 CPU 1·2개(다른 host에서 1·2·4개), 동시 handshake 1~300개, 초당 20~1,600개의 rate |
| 장애 | signer 하나를 죽임, 멈춤, 느리게 함 |

## 2. 연구 질문별 결론

### RQ1. 구현체는 서명을 기다리는 동안 무엇을 하는가

서명을 기다리는 방식은 구현체마다 달랐고, 그 차이는 handshake가 겹칠 때만 T_hs에 나타났다.

| 서버 | 서명 hook | 서명을 기다리는 동안 | 지연 50 ms, 동시 100개의 T_hs 중앙값 | 처리율의 상한 |
| --- | --- | --- | --- | --- |
| quic-go | 동기형. 연결마다 goroutine | client에 아무것도 보내지 않는다. | 74 ms | 초당 1,600개까지 없음 |
| quiche | 비동기형 | ACK와 ServerHello를 먼저 보낸다. | 73 ms | 초당 1,600개에서 T_hs가 2.5~3.3 ms 늘어남 |
| s2n-quic | 비동기형 | ACK를 먼저 보낸다. | 72 ms | 초당 1,600개까지 없음 |
| aioquic | 동기형. event loop 하나 | ACK를 먼저 보내고, 서명하는 동안 다른 연결을 처리하지 못한다. | 3,228 ms | "1 / (지연 + 1.6 ms)". 지연 20 ms에서 초당 47개 |

- 동기형이어도 연결마다 실행 단위가 따로 있으면(quic-go) 서명 지연이 다른 handshake를 막지 않았다. 가르는 것은 hook의 종류가 아니라 실행 단위를 공유하는지다.
- coordinator를 서버 밖의 daemon으로 두는 비용은 동시 handshake 100개에서 0.4~3.3 ms였다. TLS library가 서명을 밖으로 넘길 수 있으면 서버 구현체를 고치지 않고 threshold signing을 붙일 수 있다.

근거: [results-phase1-pilot.md](results-phase1-pilot.md), [results-phase1-grid.md](results-phase1-grid.md) 5절, [results-phase1-s2n.md](results-phase1-s2n.md) 3절, [results-phase2-implementations.md](results-phase2-implementations.md).

### RQ2. 서명 지연은 무엇으로 이루어지는가

D_sign의 중앙값은 "요청 round 수 × t번째로 가까운 signer의 RTT_s + signer의 계산 시간"이었다.

| scheme | 요청 round | signer의 계산 | RTT_s 5 ms, (3, 5)의 D_sign 중앙값 | signer의 CPU 하나가 지속하는 서명 rate |
| --- | --- | --- | --- | --- |
| precomputation FROST | 1 | 0.1~0.3 ms | 5.5 ms | 초당 1,600개에서 밀리지 않음 |
| FROST | 2 | 0.1~0.3 ms | 10.8 ms | 측정하지 않음 |
| threshold RSA | 1 | 4.9 ms | 10.3~12.2 ms | 초당 약 200개 |
| precomputation threshold ECDSA | 1 | 14~36 ms | 41.0 ms | 초당 2~4개 |
| threshold ECDSA | 6 | 222~697 ms | 529.9 ms | 측정하지 않음 |

- signer link에 loss가 있으면 손실을 겪은 응답이 "2 × RTT_s + c" 뒤에 왔다. c는 QUIC에서 27 ms, TCP에서 약 210 ms다. 서명이 손실을 겪을 확률은 round 수와 기다리는 signer 수에 따라 는다.
- handshake가 겹치면 signer의 계산 대기가 D_sign을 정했다. threshold RSA (3, 5)의 D_sign 중앙값은 동시 handshake 1, 10, 100개에서 9.6, 45.1, 375.4 ms였다.
- threshold ECDSA의 precomputation은 서명 지연을 줄이지만 presignature 하나에 signer의 CPU 시간이 0.23~0.45초 든다. presignature는 signer 집합에 묶여 있어, 집합이 바뀌면 그 효과가 사라지고 handshake가 실패하기도 했다.
- signer 연결은 유지하는 QUIC 연결 4개로 충분했다. 동시 handshake 300개, loss 5%, RTT_s 50 ms까지 확인했다. TCP는 연결 16개와 nudge가 함께 있어야 같은 결과가 났다.

근거: [results-phase2-signer.md](results-phase2-signer.md), [results-phase2-environment.md](results-phase2-environment.md), [results-phase2-ecdsa.md](results-phase2-ecdsa.md), [results-phase3-signer-transport.md](results-phase3-signer-transport.md), [results-phase3-robustness.md](results-phase3-robustness.md) 3절.

### RQ3. 서명 지연은 handshake 시간으로 어떻게 전달되는가

handshake를 하나씩 할 때 T_hs 중앙값은 "RTT_c + D_sign + 약 1 ms"였다. 단순 덧셈보다 커지는 조건은 세 가지였다.

- 덧셈이 성립한 범위: 주입한 지연 0~1,200 ms, RTT_c 1·20·100 ms, 서버 구현체 4개, client 구현체 2개에서 차이가 1 ms 안이었다. 실제 signer를 붙인 72개 조건에서 T_hs에서 D_sign과 RTT_c를 뺀 값은 0.75~1.27 ms였다. D_sign이 client의 probe timeout보다 길면 client가 probe를 보냈지만 T_hs는 늘지 않았다.
- 커지는 조건 1, 실행 단위를 공유하는 서버: aioquic은 D_sign 50 ms, 동시 handshake 10개에서 T_hs 중앙값이 283~290 ms였다(다른 서버 71~74 ms).
- 커지는 조건 2, signer의 계산 대기: threshold RSA는 동시 handshake 100개에서 T_hs가 0.4~0.6초였다. 서버 구현체와 무관했다.
- 커지는 조건 3, client link의 loss: 서명 지연과 별개로 구현체의 손실 복구가 꼬리를 정했다. loss 2%, RTT_c 20 ms에서 늦어지는 크기는 quiche 약 60 ms, quic-go 약 200 ms, s2n-quic 약 1초였다. RTT 표본을 얻기 전에 기다리는 시간의 초깃값이 구현체마다 다르기 때문이다.
- front server의 CPU 수는 동시 handshake 100개에서만 나타났다. T_hs에서 D_sign을 뺀 값이 handshake를 하나씩 할 때보다 CPU 1, 2, 4개에서 7.0~10.3, 3.5~4.9, 1.6~2.8 ms 길었다.

근거: [results-phase1-pilot.md](results-phase1-pilot.md), [results-phase1-grid.md](results-phase1-grid.md), [results-phase1-s2n.md](results-phase1-s2n.md), [results-phase2-environment.md](results-phase2-environment.md), [results-phase2-implementations.md](results-phase2-implementations.md).

### RQ4. 어떤 구성이 지연을 가장 낮추는가

signer 5개를 RTT_s가 5, 20, 80 ms인 세 region에 두고 정책을 전수 측정했다. signer link의 loss는 2%다.

| 보안 조건 | 구성 | D_sign 중앙값 | D_sign p99 |
| --- | --- | --- | --- |
| t = 2. region 하나의 침해로 key가 넘어간다. | 5/5/5/20/80, hedge4 | 5.6 ms | 9.5 ms |
| t = 3. region 하나의 침해로 key가 넘어간다. | 5/5/5/20/80, hedge5 | 6.6 ms | 22.0 ms |
| t = 3. region 하나가 침해되어도 안전하고, region 하나가 사라져도 서명한다. | 5/5/20/20/80, hedge5 | 21.5 ms | 26.5 ± 0.1 ms (5회) |
| 위와 같은 조건, threshold RSA | 5/5/20/20/80, first + nudge | 24.3 ms | 25.7 ± 1.1 ms (5회) |
| t = 4. region 하나가 사라지면 서명하지 못한다. | 5/5/5/20/80, fastest + nudge | 20.6 ms | 74.0 ms |

- 중앙값은 t번째로 가까운 signer의 RTT_s가 정한다. 정책에 따른 차이는 1.2 ms 안이었다.
- 꼬리는 여유 signer의 위치가 정한다. 가장 낮은 p99는 "(t + 1)번째로 가까운 signer의 RTT_s"와 "2 × t번째 signer의 RTT_s + 27 ms" 가운데 작은 값에 가까웠다.
- region 안전성의 비용은 중앙값이다. 가장 가까운 region의 RTT_s(5 ms)에서 두 번째로 가까운 region의 RTT_s(20 ms)로 오른다.
- 정책을 고르지 않고 fastest만 쓰면 region 안전한 구성의 p99가 70.7 ± 2.0 ms다(5회 반복). hedge5는 26.5 ± 0.1 ms, hedge4는 28.6 ± 6.9 ms다. hedge4의 p99는 꼬리의 비율이 1% 근처여서 회마다 25.5~38.5 ms로 달랐다. 표의 나머지 행은 한 번 잰 값이다.
- 고른 구성을 실제 handshake로 5회 쟀을 때 T_hs의 p99는 FROST의 fastest 91.3 ± 1.0 ms, hedge4 55.5 ± 8.5 ms, hedge5 57.1 ± 5.9 ms, threshold RSA의 fastest 95.8 ± 0.2 ms, first + nudge 48.6 ± 0.3 ms였다(RTT_c 20 ms).
- "여유 signer" 규칙을 쓰지 않았던 배치 두 가지로 검증했을 때 6개 묶음 가운데 4개에서만 성립해, 미리 정한 기준(5개 이상)을 충족하지 못했다. 규칙은 어림값으로만 쓴다.
- signer 하나가 응답하지 않으면 fixed와 fastest는 handshake가 모두 실패했다. hedge, 지연 hedge, first는 모두 성공했고 T_hs가 다음으로 가까운 signer의 RTT_s만큼 늘었다. hedge 예산 0.2는 장애 때 성공률을 21%로 떨어뜨렸다.
- threshold RSA에서 유지되는 handshake rate는 signer를 고르는 방식에 달렸다. fastest와 first는 signer를 3개에서 7개로 늘려도 같은 rate에서 밀렸다. signer에 걸린 요청 수를 보고 고르는 load는 (3, 3) 초당 260~270개, (3, 5) 425개, (3, 7) 590개를 유지해 n / t의 0.94~0.98배로 늘었다. 이 측정은 다른 host에서 loss 없이 잰 것이어서 위의 값들과 직접 비교하지 않는다.
- 키를 나누면 서명 하나에 드는 signer의 CPU 시간이 는다. 같은 host에서 plain RSA signer는 서명 하나에 0.56 ms, threshold RSA signer는 share 하나에 3.86 ms를 썼다. t = 3이면 signer들의 합이 plain RSA의 20.6배다. CPU 1개로 유지한 서명 rate는 plain RSA가 초당 1,781 ± 18개, threshold RSA가 264개였다. FROST (2, 2)의 signer들은 plain Ed25519(0.0175 ms)의 16.6배를 썼다.
- signer 하나의 처리율은 threshold RSA에서 CPU 수에 비례했다. handshake rate의 한계가 CPU 1, 2, 4개에서 초당 261 ± 3, 513 ± 22, 990 ± 6개였다(speedup 1.97 ± 0.08, 3.79 ± 0.06, 다섯 회차의 평균과 95% 신뢰구간). FROST signer는 library 호출을 lock 하나로 감싸므로 process가 하나이면 CPU를 늘려도 서명 rate가 초당 7,091 ± 70개에서 7,422 ± 46개가 될 뿐이었고(lock 점유율 1.00~1.02), process를 CPU마다 나누면 14,042 ± 92개와 26,432 ± 369개가 됐다(speedup 1.98 ± 0.03, 3.73 ± 0.06). 이 측정들은 다른 host에서 잰 것이다.
- hedge는 꼬리 지연을 줄이는 대신 처리율을 낮춘다. (3, 5) 구성에서 handshake rate의 한계가 fastest 5,661 ± 108개, hedge(5) 1,119 ± 18개였다. signer가 서명 하나에 lock을 쥐는 시간이 0.17 ms에서 0.90 ms로 늘어서다. signer에 CPU를 더 주어도 그대로였고(0.97 ± 0.01배), signer마다 process 둘로 나누면 2,172 ± 15개(1.94 ± 0.03배)가 됐다.
- commitment pool을 키우면 pool이 모자란 서명은 사라졌으나, 서명 100개가 한꺼번에 올 때 hedge의 D_sign 중앙값은 줄지 않았다(67.2~73.1 ms). signer 하나가 서명 100개의 share를 차례로 계산하기 때문이다. 조건을 바꾼 뒤의 측정에서, signer의 CPU가 1개이면 요청이 CPU를 기다렸고 2개이면 lock을 기다렸으며, process 둘로 나누면 중앙값이 80.4~86.0 ms에서 44.9~46.4 ms가 됐다. refill 요청이 commitment 1,024개이면 signer가 lock을 오래 쥐어 fastest의 p99가 39.4~40.7 ms에서 85.8~87.3 ms로 늘었고, 64개로 줄이면 40.2~40.9 ms였다.

근거: [results-phase3-optimization.md](results-phase3-optimization.md), [results-phase3-repeat.md](results-phase3-repeat.md), [results-phase3-robustness.md](results-phase3-robustness.md) 4절, [results-phase3-hedging.md](results-phase3-hedging.md), [results-phase3-adaptive.md](results-phase3-adaptive.md), [results-phase3-load.md](results-phase3-load.md), [results-phase3-cores.md](results-phase3-cores.md), [results-phase3-scaling.md](results-phase3-scaling.md).

## 3. 가설의 판정

| 가설 | 판정 | 근거 |
| --- | --- | --- |
| H1. 실행 단위를 공유하는 동기형 hook 구현체에서는 동시 handshake 수에 비례해 T_hs가 늘고, 비동기형에서는 유지된다. | 맞음. 동기형이어도 실행 단위를 공유하지 않는 quic-go는 유지됐다. | 지연 50 ms에서 동시 1·10·100개의 중앙값이 aioquic 71.6·277.2·3,228.4 ms, quiche 71.2·71.6·72.7 ms, s2n-quic 72.0·72.1·72.3 ms |
| H2. RTT_s가 수십 ms 이상이면 D_sign은 왕복 횟수에 좌우된다. precomputation을 켠 FROST의 증가량은 켜지 않은 것의 절반이다. | 맞음. "RTT_s가 1 ms 미만이면 계산 시간에 좌우된다"는 scheme에 따라 달랐다. | RTT_s 0 → 50 ms에서 증가량이 FROST 100.1 ms, precomputation FROST 50.0 ms, threshold RSA 50.9 ms |
| H3. D_sign이 client의 PTO보다 짧으면 T_hs는 D_sign만큼 늘고, 길면 증가량이 D_sign과 달라진다. | 앞부분 맞음, 뒷부분 기각. PTO보다 길어도 증가량은 D_sign과 1 ms 안에서 같았다. | 지연 0~1,200 ms, RTT_c 1·20·100 ms, 서버 4개, client 2개 |
| H4. p99를 최소화하는 구성은 signer 배치와 선택 정책으로 결정되고, order statistic 모델이 실측 순위를 재현한다. | 앞부분 맞음, 뒷부분 일부만 맞음. 첫 판정 기준은 너무 넓었고, 기준을 좁힌 두 번째 검증에서 모델은 가장 좋은 정책을 골랐다. | 첫 측정: 모델의 1순위가 실측 최저 정책과 일치한 묶음이 24개 중 11개. 새 배치: 모델의 1순위 안에 실측 최저 정책이 6개 묶음 모두에서 들었고, 그중 2개는 1순위가 정책의 절반을 넘는다. 중앙값의 오차는 2.6 ms 이내, loss가 있을 때의 p99는 132개 조건 중 52개에서 10 ms 넘게 낮게 잡음 |

## 4. 권고 구성

측정한 범위 안에서 다음 구성을 권한다. 실제 배치의 근거로 쓰려면 5절의 한계를 먼저 풀어야 한다.

1. 서버 구현체는 서명을 기다리는 동안 다른 연결을 처리할 수 있어야 한다. quic-go, quiche, s2n-quic이 해당한다. loss가 있는 client link에서는 quiche의 꼬리가 가장 짧았다.
2. coordinator와 signer 사이는 signer당 QUIC 연결 4개를 유지한다.
3. scheme은 PKI에 따라 고른다. 사설 PKI이면 precomputation을 쓰는 FROST가 가장 빠르다. 공개 WebPKI이면 threshold RSA를 쓰고, signer의 CPU 하나당 초당 약 200개인 서명 rate를 handshake rate의 상한으로 잡는다. 측정한 threshold ECDSA(GG20)는 서명 rate와 집합 전환 비용 때문에 권하지 않는다. 브라우저가 쓰는 TLS 스택은 threshold RSA 인증서의 서버에 연결됐고 FROST(Ed25519) 인증서의 서버에는 서명 방식 협상에서 실패했다([archive/results/2026-11-29-browser-check](../results/2026-11-29-browser-check/README.md)).
4. signer 5개를 세 region에 둔다면 t = 3, region별 signer 수 2, 2, 1로 두고 가까운 두 region에 2개씩 둔다. 정책은 FROST에서 hedge, threshold RSA에서 nudge를 더한 first다. hedge의 폭은 4개이면 share 12개, 5개이면 30개를 계산하며, 5개일 때 p99가 더 일정했다.
5. fixed와 fastest를 그대로 쓰지 않는다. signer 하나의 장애로 모든 handshake가 실패한다. hedge 예산은 장애가 의심될 때 풀어야 한다.
6. threshold RSA의 handshake rate가 signer 한 묶음의 한계에 가까우면 signer를 늘리고 load로 고른다. load는 여유 signer를 쓰지 않으므로 loss가 있는 link의 꼬리 지연은 first보다 길 것이며, 두 정책을 합친 것은 측정하지 않았다.
7. signer 하나의 처리율이 모자라면 threshold RSA는 CPU를 늘리고, 이 구현의 FROST는 signer process를 늘린다. coordinator는 한 서명의 commitment와 sign 요청을 같은 process로 보낸다. FROST의 refill 요청은 작게 둔다. 큰 요청은 signer가 lock을 쥐는 시간을 늘려 꼬리 지연을 키웠다. hedge를 쓰는 서명이 수백 개씩 몰리면 작은 요청으로는 pool을 채우지 못했다.
8. hedge를 쓰면 signer의 처리율을 fastest의 약 5분의 1로 잡는다. handshake rate가 그 한계에 가까우면 signer의 process를 늘리거나 hedge의 폭을 줄인다. 폭을 줄였을 때의 처리율은 재지 않았다.

## 5. 예측과 달랐던 것

측정 전에 적은 예측 가운데 틀린 것과, 예측에 없던 결과다.

| 예측 | 실제 |
| --- | --- |
| D_sign이 PTO보다 길면 T_hs의 증가량이 D_sign과 달라진다. | 1 ms 안에서 같았다. |
| loss가 있을 때 필요한 QUIC 연결 수는 동시 100개에서 4~5개, 300개에서 13개다. | 2개와 4개였다. |
| signer의 CPU가 2개이면 처리율이 2배다. | 1.5배였다. signer들의 CPU가 물리 core를 나누어 썼다. 물리 core를 하나씩 준 다른 host에서는 서명 1.88 ± 0.06배, handshake 1.97 ± 0.08배였다(5회). |
| signer가 죽으면 TCP에서는 곧바로 실패한다. | 다시 연결하는 시도가 5초를 채운 뒤 실패했다. |
| hedge는 signer의 RTT_s 변화에 영향받지 않는다. | 세 번째로 가까운 signer가 바뀌어 30 ms 늘었다. |
| 여유 signer가 멀면 지연 hedge가 가장 낮다. | hedge가 가장 낮았다. 모델이 지연 hedge를 잘못 계산했다. |
| fastest의 p99는 "2r + 27 ms"다. | p95가 그 값이었고 p99는 그보다 길었다. 같은 조건을 두 번 잰 p99가 51 ms까지 달랐다. |
| 두 번째 client에서 quiche는 RTT_c의 3배쯤만 늦어진다. | 네 서버 모두 handshake의 1~3.5%가 약 1초 늦어졌다. |
| FROST signer의 lock 구간 비율을 계산 시간으로 구하면 CPU 4개의 speedup이 1.7이다. | 1.02였고, 5회 다시 잰 값은 1.05 ± 0.01이었다. 계산한 비율에 commitment 생성이 빠져 있었다. 직접 센 비율은 0.94였다. |
| fastest의 handshake rate는 signer가 아닌 front server가 정한다. | signer의 CPU가 1개일 때는 signer의 lock이 정했다(lock 점유율 0.94~0.97). |
| 서명 100개가 몰릴 때 hedge의 sign 요청은 lock을 평균 30~50 ms 기다린다. | CPU가 1개인 signer에서는 13.9~16.8 ms였고 대기의 대부분이 lock 밖에서 생겼다. CPU를 2개 주자 45.6~48.0 ms가 됐다. |
| plain Ed25519 signer는 서명 하나에 CPU를 0.03~0.08 ms 쓴다. | 0.017~0.018 ms였다. FROST와의 배수가 예측(4~10배)보다 컸다(16.4~16.8배). |
| pool이 넉넉하면 서명 10개씩의 묶음에서 hedge가 fastest보다 3 ms 넘게 길지 않다. | pool 256에서 4.1~4.6 ms 길었다. |
| (예측 없음) | hedge 예산이 signer 장애 때 성공률을 21%로 떨어뜨렸다. |
| (예측 없음) | threshold ECDSA는 signer 집합이 바뀌면 handshake가 실패했다. |
| (예측 없음) | s2n-quic 서버는 손실된 ServerHello를 약 1초 뒤에 다시 보냈다. |
| (예측 없음) | 두 번째 client로 handshake 100개를 함께 시작하면 loss가 없어도 quiche 서버에서 49%가 약 1.09초 걸렸다. 원인은 확인하지 못했다. |
| (예측 없음) | commitment pool을 키우자 꼬리 지연이 늘었다. refill 요청이 함께 커져 signer가 lock을 오래 쥐었다. |

## 6. 한계

- 모든 container가 한 host에 있고, host에서 실험과 무관한 process가 CPU를 쓰고 있었다. signer 5개 가운데 둘은 같은 물리 core의 thread를 썼다.
- 링크는 `tc netem`의 지연과 서로 독립인 loss다. 실제 WAN에서 재지 않았다.
- p99는 조건마다 표본 1~50개로 정해진다. 5회 반복한 것은 region 안전 구성의 정책 18개와 handshake 5개 조건뿐이다([results-phase3-repeat.md](results-phase3-repeat.md)). 반복했을 때 fastest의 p99는 앞서 한 번 잰 값보다 11~31 ms 낮았고, hedge4와 first의 p99는 회마다 13~17 ms 달랐다. 다른 문서의 한 번 잰 p99는 크기의 정도로 읽어야 한다.
- Phase 3의 배치는 signer 5개, region 3개이고 RTT_s는 5·20·80 ms와 10·40·120 ms 두 조합이다.
- threshold ECDSA는 갱신이 멈춘 library의 GG20이다. 더 새로운 protocol은 재지 않았다.
- key는 dealer가 나누었다. 분산 key 생성, signer와 coordinator의 상호 인증, nonce commitment와 presignature의 장애 뒤 관리는 구현하지 않았다.
- hedge가 FROST의 동시 세션 안전성에 기대는 부분은 검토받지 않았다.
- 응답 없는 signer를 선택에서 빼고 다시 확인하는 기능이 없다. signer 둘 이상의 장애와 region 전체의 장애는 재지 않았다.
- 인증서 chain의 크기, session resumption, client 인증은 다루지 않았다.

## 7. 남은 일

- 응답 없는 signer의 감지와 복귀, 장애 때 hedge 예산을 푸는 규칙을 구현하고 측정한다.
- 모델에 QUIC의 긴 손실 복구와 TCP의 연쇄 지연을 넣는다. 꼬리의 비율이 1%를 넘는 구성에서 "여유 signer" 규칙이 틀리는 조건을 정리한다.
- threshold ECDSA를 CGGMP21이나 DKLs23 구현으로 다시 잰다.
- s2n-quic 서버가 손실된 ServerHello를 늦게 다시 보내는 원인과, 두 번째 client에서 handshake가 겹칠 때 1초가 걸리는 원인을 packet 단위로 확인한다.
- 대표 구성 하나를 실제 WAN에서 잰다.

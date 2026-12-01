# 다지역 배치 실험 결과

결과 폴더: `E1` (측정 서버의 결과 폴더 아래)

조건 333개 중 333개를 측정했다.

측정값은 연결 시간(ms)이다. 계산 예측값은 `harness/placement.py`의 모델이다. 둘을 섞지 않았다.

## 구성별 평균과 최댓값

평균과 최댓값은 사용자 위치별 중앙값에서 구했다. 판정은 사용자 위치가 모두 측정된 구성에만 한다.

| 실험 | 구성 | 구현체 | 서명 방식 | 정책 | 손실(%) | 동시 연결 | 구간 | 측정한 위치 | 측정 평균 | 측정 최댓값 | 계산 평균 | 계산 최댓값 | 평균 차이 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| E1 | 근처 서버 + 키 서버 | aioquic | plain-ed25519 | fastest | 0 | 1 |  | 9/9 | 124.7 | 246.4 | 121.3 | 242.5 | +3.4 |
| E1 | 근처 서버 + 키 서버 | aioquic | plain-rsa | fastest | 0 | 1 |  | 9/9 | 125.5 | 247.1 | 121.3 | 242.5 | +4.2 |
| E1 | 근처 서버 + 키 서버 | quic-go | plain-ed25519 | fastest | 0 | 1 |  | 9/9 | 123.7 | 245.0 | 121.3 | 242.5 | +2.4 |
| E1 | 근처 서버 + 키 서버 | quic-go | plain-rsa | fastest | 0 | 1 |  | 9/9 | 124.5 | 245.8 | 121.3 | 242.5 | +3.2 |
| E1 | 근처 서버 + 키 서버 | quiche | plain-ed25519 | fastest | 0 | 1 |  | 9/9 | 123.1 | 244.5 | 121.3 | 242.5 | +1.8 |
| E1 | 근처 서버 + 키 서버 | quiche | plain-rsa | fastest | 0 | 1 |  | 9/9 | 123.9 | 245.3 | 121.3 | 242.5 | +2.6 |
| E1 | 근처 서버 + 키 서버 | s2n-quic | plain-ed25519 | fastest | 0 | 1 |  | 9/9 | 123.7 | 245.0 | 121.3 | 242.5 | +2.4 |
| E1 | 근처 서버 + 키 서버 | s2n-quic | plain-rsa | fastest | 0 | 1 |  | 9/9 | 124.2 | 245.6 | 121.3 | 242.5 | +2.9 |
| E1 | 일반 서버 | aioquic | p256 |  | 0 | 1 |  | 9/9 | 123.6 | 245.1 | 121.1 | 242.5 | +2.5 |
| E1 | 일반 서버 | quic-go | ed25519 |  | 0 | 1 |  | 9/9 | 122.9 | 244.4 | 121.1 | 242.5 | +1.9 |
| E1 | 일반 서버 | quic-go | p256 |  | 0 | 1 |  | 9/9 | 123.0 | 244.4 | 121.1 | 242.5 | +1.9 |
| E1 | 일반 서버 | quic-go | rsa |  | 0 | 1 |  | 9/9 | 123.6 | 245.1 | 121.1 | 242.5 | +2.6 |
| E1 | 일반 서버 | quiche | p256 |  | 0 | 1 |  | 9/9 | 122.6 | 244.1 | 121.1 | 242.5 | +1.5 |
| E1 | 일반 서버 | s2n-quic | p256 |  | 0 | 1 |  | 9/9 | 123.4 | 244.9 | 121.1 | 242.5 | +2.4 |
| E1 | 일반 서버 | s2n-quic | rsa |  | 0 | 1 |  | 9/9 | 123.6 | 245.1 | 121.1 | 242.5 | +2.6 |
| E1 | 일반 서버 복사 3곳 | aioquic | p256 |  | 0 | 1 |  | 9/9 | 46.0 | 90.6 | 43.4 | 88.0 | +2.5 |
| E1 | 일반 서버 복사 3곳 | quic-go | ed25519 |  | 0 | 1 |  | 9/9 | 45.2 | 90.0 | 43.4 | 88.0 | +1.8 |
| E1 | 일반 서버 복사 3곳 | quic-go | p256 |  | 0 | 1 |  | 9/9 | 45.3 | 90.0 | 43.4 | 88.0 | +1.8 |
| E1 | 일반 서버 복사 3곳 | quic-go | rsa |  | 0 | 1 |  | 9/9 | 46.0 | 90.7 | 43.4 | 88.0 | +2.5 |
| E1 | 일반 서버 복사 3곳 | quiche | p256 |  | 0 | 1 |  | 9/9 | 44.9 | 89.5 | 43.4 | 88.0 | +1.4 |
| E1 | 일반 서버 복사 3곳 | s2n-quic | p256 |  | 0 | 1 |  | 9/9 | 45.9 | 90.5 | 43.4 | 88.0 | +2.4 |
| E1 | 일반 서버 복사 3곳 | s2n-quic | rsa |  | 0 | 1 |  | 9/9 | 46.1 | 90.7 | 43.4 | 88.0 | +2.6 |
| E1 | 일반 서버 복사 9곳 | aioquic | p256 |  | 0 | 1 |  | 9/9 | 21.7 | 21.7 | 20.0 | 20.0 | +1.7 |
| E1 | 일반 서버 복사 9곳 | quic-go | ed25519 |  | 0 | 1 |  | 9/9 | 21.1 | 21.2 | 20.0 | 20.0 | +1.1 |
| E1 | 일반 서버 복사 9곳 | quic-go | p256 |  | 0 | 1 |  | 9/9 | 21.2 | 21.2 | 20.0 | 20.0 | +1.2 |
| E1 | 일반 서버 복사 9곳 | quic-go | rsa |  | 0 | 1 |  | 9/9 | 21.8 | 21.8 | 20.0 | 20.0 | +1.8 |
| E1 | 일반 서버 복사 9곳 | quiche | p256 |  | 0 | 1 |  | 9/9 | 21.0 | 21.0 | 20.0 | 20.0 | +1.0 |
| E1 | 일반 서버 복사 9곳 | s2n-quic | p256 |  | 0 | 1 |  | 9/9 | 21.8 | 21.8 | 20.0 | 20.0 | +1.8 |
| E1 | 일반 서버 복사 9곳 | s2n-quic | rsa |  | 0 | 1 |  | 9/9 | 22.1 | 22.1 | 20.0 | 20.0 | +2.1 |
| E1 | 쪼갬 t=3 | aioquic | frost-pre | fastest | 0 | 1 |  | 9/9 | 77.9 | 95.4 | 74.7 | 92.0 | +3.2 |
| E1 | 쪼갬 t=3 | aioquic | rsa | fastest | 0 | 1 |  | 9/9 | 82.7 | 100.2 | 74.7 | 92.0 | +8.0 |
| E1 | 쪼갬 t=3 | quic-go | frost-pre | fastest | 0 | 1 |  | 9/9 | 77.0 | 94.5 | 74.7 | 92.0 | +2.3 |
| E1 | 쪼갬 t=3 | quic-go | rsa | fastest | 0 | 1 |  | 9/9 | 81.9 | 99.4 | 74.7 | 92.0 | +7.2 |
| E1 | 쪼갬 t=3 | quiche | frost-pre | fastest | 0 | 1 |  | 9/9 | 76.6 | 94.0 | 74.7 | 92.0 | +1.8 |
| E1 | 쪼갬 t=3 | quiche | rsa | fastest | 0 | 1 |  | 9/9 | 81.4 | 98.9 | 74.7 | 92.0 | +6.7 |
| E1 | 쪼갬 t=3 | s2n-quic | frost-pre | fastest | 0 | 1 |  | 9/9 | 77.1 | 94.6 | 74.7 | 92.0 | +2.4 |
| E1 | 쪼갬 t=3 | s2n-quic | rsa | fastest | 0 | 1 |  | 9/9 | 81.6 | 99.1 | 74.7 | 92.0 | +6.9 |

## 방해받은 조건

재측정 횟수를 다 쓰고도 연속한 5초 평균이 0.8 코어를 넘어 방해받은 조건 63개다. 결과는 그대로 썼다. 남의 CPU 사용은 코어 수다.

| 실험 | 구성 | 구현체 | 서명 방식 | 사용자 위치 | 방해받은 조건 | 남의 CPU 평균(코어) | 가장 높은 5초 평균(코어) | 가장 많이 쓴 프로세스 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| E1 | 일반 서버 복사 9곳 | aioquic | p256 | Canada Central | 1 | 1.39 | 1.51 | python |
| E1 | 일반 서버 복사 9곳 | aioquic | p256 | East US | 1 | 1.39 | 1.53 | python |
| E1 | 일반 서버 복사 9곳 | aioquic | p256 | France Central | 1 | 1.36 | 1.43 | python |
| E1 | 일반 서버 복사 9곳 | aioquic | p256 | Germany West Central | 1 | 1.40 | 1.46 | python |
| E1 | 일반 서버 복사 9곳 | aioquic | p256 | Japan East | 1 | 1.37 | 1.44 | python |
| E1 | 일반 서버 복사 9곳 | aioquic | p256 | Korea Central | 1 | 1.34 | 1.40 | python |
| E1 | 일반 서버 복사 9곳 | aioquic | p256 | North Europe | 1 | 3.14 | 10.04 | python |
| E1 | 일반 서버 복사 9곳 | aioquic | p256 | Southeast Asia | 1 | 1.51 | 1.88 | python |
| E1 | 일반 서버 복사 9곳 | aioquic | p256 | West US 2 | 1 | 1.47 | 1.53 | python |
| E1 | 일반 서버 복사 9곳 | quic-go | ed25519 | Canada Central | 1 | 1.34 | 1.41 | python |
| E1 | 일반 서버 복사 9곳 | quic-go | ed25519 | East US | 1 | 1.30 | 1.33 | python |
| E1 | 일반 서버 복사 9곳 | quic-go | ed25519 | France Central | 1 | 1.36 | 1.47 | python |
| E1 | 일반 서버 복사 9곳 | quic-go | ed25519 | Germany West Central | 1 | 1.78 | 3.12 | python |
| E1 | 일반 서버 복사 9곳 | quic-go | ed25519 | Japan East | 1 | 1.31 | 1.33 | python |
| E1 | 일반 서버 복사 9곳 | quic-go | ed25519 | Korea Central | 1 | 1.35 | 1.47 | python |
| E1 | 일반 서버 복사 9곳 | quic-go | ed25519 | North Europe | 1 | 1.33 | 1.37 | python |
| E1 | 일반 서버 복사 9곳 | quic-go | ed25519 | Southeast Asia | 1 | 1.32 | 1.37 | python |
| E1 | 일반 서버 복사 9곳 | quic-go | ed25519 | West US 2 | 1 | 1.33 | 1.39 | python |
| E1 | 일반 서버 복사 9곳 | quic-go | p256 | Canada Central | 1 | 1.36 | 1.41 | python |
| E1 | 일반 서버 복사 9곳 | quic-go | p256 | East US | 1 | 1.20 | 1.23 | python |
| E1 | 일반 서버 복사 9곳 | quic-go | p256 | France Central | 1 | 1.32 | 1.35 | python |
| E1 | 일반 서버 복사 9곳 | quic-go | p256 | Germany West Central | 1 | 1.29 | 1.49 | python |
| E1 | 일반 서버 복사 9곳 | quic-go | p256 | Japan East | 1 | 1.31 | 1.34 | python |
| E1 | 일반 서버 복사 9곳 | quic-go | p256 | Korea Central | 1 | 1.39 | 1.42 | python |
| E1 | 일반 서버 복사 9곳 | quic-go | p256 | North Europe | 1 | 1.31 | 1.38 | python |
| E1 | 일반 서버 복사 9곳 | quic-go | p256 | Southeast Asia | 1 | 1.35 | 1.45 | python |
| E1 | 일반 서버 복사 9곳 | quic-go | p256 | West US 2 | 1 | 1.34 | 1.37 | python |
| E1 | 일반 서버 복사 9곳 | quic-go | rsa | Canada Central | 1 | 1.32 | 1.38 | python |
| E1 | 일반 서버 복사 9곳 | quic-go | rsa | East US | 1 | 1.31 | 1.38 | python |
| E1 | 일반 서버 복사 9곳 | quic-go | rsa | France Central | 1 | 1.30 | 1.34 | python |
| E1 | 일반 서버 복사 9곳 | quic-go | rsa | Germany West Central | 1 | 1.32 | 1.41 | python |
| E1 | 일반 서버 복사 9곳 | quic-go | rsa | Japan East | 1 | 1.32 | 1.40 | python |
| E1 | 일반 서버 복사 9곳 | quic-go | rsa | Korea Central | 1 | 1.32 | 1.39 | python |
| E1 | 일반 서버 복사 9곳 | quic-go | rsa | North Europe | 1 | 1.31 | 1.33 | python |
| E1 | 일반 서버 복사 9곳 | quic-go | rsa | Southeast Asia | 1 | 1.30 | 1.31 | python |
| E1 | 일반 서버 복사 9곳 | quic-go | rsa | West US 2 | 1 | 1.33 | 1.50 | python |
| E1 | 일반 서버 복사 9곳 | quiche | p256 | Canada Central | 1 | 1.30 | 1.35 | python |
| E1 | 일반 서버 복사 9곳 | quiche | p256 | East US | 1 | 1.36 | 1.43 | python |
| E1 | 일반 서버 복사 9곳 | quiche | p256 | France Central | 1 | 1.31 | 1.34 | python |
| E1 | 일반 서버 복사 9곳 | quiche | p256 | Germany West Central | 1 | 1.33 | 1.36 | python |
| E1 | 일반 서버 복사 9곳 | quiche | p256 | Japan East | 1 | 1.33 | 1.41 | python |
| E1 | 일반 서버 복사 9곳 | quiche | p256 | Korea Central | 1 | 1.33 | 1.42 | python |
| E1 | 일반 서버 복사 9곳 | quiche | p256 | North Europe | 1 | 1.30 | 1.34 | python |
| E1 | 일반 서버 복사 9곳 | quiche | p256 | Southeast Asia | 1 | 1.32 | 1.35 | python |
| E1 | 일반 서버 복사 9곳 | quiche | p256 | West US 2 | 1 | 1.33 | 1.39 | python |
| E1 | 일반 서버 복사 9곳 | s2n-quic | p256 | Canada Central | 1 | 1.33 | 1.34 | python |
| E1 | 일반 서버 복사 9곳 | s2n-quic | p256 | East US | 1 | 1.30 | 1.34 | python |
| E1 | 일반 서버 복사 9곳 | s2n-quic | p256 | France Central | 1 | 1.30 | 1.33 | python |
| E1 | 일반 서버 복사 9곳 | s2n-quic | p256 | Germany West Central | 1 | 1.31 | 1.38 | python |
| E1 | 일반 서버 복사 9곳 | s2n-quic | p256 | Japan East | 1 | 1.33 | 1.39 | python |
| E1 | 일반 서버 복사 9곳 | s2n-quic | p256 | Korea Central | 1 | 1.33 | 1.41 | python |
| E1 | 일반 서버 복사 9곳 | s2n-quic | p256 | North Europe | 1 | 1.30 | 1.34 | python |
| E1 | 일반 서버 복사 9곳 | s2n-quic | p256 | Southeast Asia | 1 | 1.37 | 1.48 | python |
| E1 | 일반 서버 복사 9곳 | s2n-quic | p256 | West US 2 | 1 | 1.32 | 1.40 | python |
| E1 | 일반 서버 복사 9곳 | s2n-quic | rsa | Canada Central | 1 | 1.32 | 1.36 | python |
| E1 | 일반 서버 복사 9곳 | s2n-quic | rsa | East US | 1 | 1.35 | 1.40 | python |
| E1 | 일반 서버 복사 9곳 | s2n-quic | rsa | France Central | 1 | 1.32 | 1.37 | python |
| E1 | 일반 서버 복사 9곳 | s2n-quic | rsa | Germany West Central | 1 | 1.36 | 1.47 | python |
| E1 | 일반 서버 복사 9곳 | s2n-quic | rsa | Japan East | 1 | 1.35 | 1.48 | python |
| E1 | 일반 서버 복사 9곳 | s2n-quic | rsa | Korea Central | 1 | 1.42 | 1.52 | python |
| E1 | 일반 서버 복사 9곳 | s2n-quic | rsa | North Europe | 1 | 1.35 | 1.42 | python |
| E1 | 일반 서버 복사 9곳 | s2n-quic | rsa | Southeast Asia | 1 | 1.37 | 1.42 | python |
| E1 | 일반 서버 복사 9곳 | s2n-quic | rsa | West US 2 | 1 | 1.36 | 1.47 | python |

## 시간 분해

연결 시간 중앙값을 client 왕복, 서명 지연 중앙값, 나머지로 나눴다. 사용자 위치별 값의 평균이다. 단위는 ms다.
- client 왕복은 쪼갬과 근처 서버는 `L`, 일반 서버는 `L + d`다.
- 일반 서버는 서명 지연이 없다. 0으로 둔다.
- 나머지는 연결 시간 - client 왕복 - 서명 지연이다. 음수가 될 수 있다. 서명 지연 중앙값과 연결 시간 중앙값은 서로 다른 표본의 중앙값이고, 서명 지연에는 예열 연결의 서명이 들어 있기 때문이다. 서명이 client 왕복과 겹쳐 진행되는 부분이 있으면 나머지가 작아진다.
- c는 쪼갬의 서명 지연에서 t번째로 가까운 signer까지의 왕복(계산)을 뺀 값이다. 조각 서명과 합치기에 드는 추가 시간이다. 이기는 조건 `d_(t)(i) + c < d(i, K)`의 c다.

| 실험 | 구성 | 구현체 | 서명 방식 | 정책 | 손실(%) | 동시 연결 | 측정한 위치 | client 왕복 | 서명 지연 | 나머지 | 연결 시간 (합) | c |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| E1 | 근처 서버 + 키 서버 | aioquic | plain-ed25519 | fastest | 0 | 1 | 9/9 | 20.0 | 101.9 | 2.8 | 124.7 |  |
| E1 | 근처 서버 + 키 서버 | aioquic | plain-rsa | fastest | 0 | 1 | 9/9 | 20.0 | 102.7 | 2.8 | 125.5 |  |
| E1 | 근처 서버 + 키 서버 | quic-go | plain-ed25519 | fastest | 0 | 1 | 9/9 | 20.0 | 101.9 | 1.8 | 123.7 |  |
| E1 | 근처 서버 + 키 서버 | quic-go | plain-rsa | fastest | 0 | 1 | 9/9 | 20.0 | 102.7 | 1.8 | 124.5 |  |
| E1 | 근처 서버 + 키 서버 | quiche | plain-ed25519 | fastest | 0 | 1 | 9/9 | 20.0 | 101.8 | 1.3 | 123.1 |  |
| E1 | 근처 서버 + 키 서버 | quiche | plain-rsa | fastest | 0 | 1 | 9/9 | 20.0 | 102.6 | 1.3 | 123.9 |  |
| E1 | 근처 서버 + 키 서버 | s2n-quic | plain-ed25519 | fastest | 0 | 1 | 9/9 | 20.0 | 101.9 | 1.8 | 123.7 |  |
| E1 | 근처 서버 + 키 서버 | s2n-quic | plain-rsa | fastest | 0 | 1 | 9/9 | 20.0 | 102.7 | 1.5 | 124.2 |  |
| E1 | 일반 서버 | aioquic | p256 |  | 0 | 1 | 9/9 | 121.1 | 없음 | 2.5 | 123.6 |  |
| E1 | 일반 서버 | quic-go | ed25519 |  | 0 | 1 | 9/9 | 121.1 | 없음 | 1.9 | 122.9 |  |
| E1 | 일반 서버 | quic-go | p256 |  | 0 | 1 | 9/9 | 121.1 | 없음 | 1.9 | 123.0 |  |
| E1 | 일반 서버 | quic-go | rsa |  | 0 | 1 | 9/9 | 121.1 | 없음 | 2.6 | 123.6 |  |
| E1 | 일반 서버 | quiche | p256 |  | 0 | 1 | 9/9 | 121.1 | 없음 | 1.5 | 122.6 |  |
| E1 | 일반 서버 | s2n-quic | p256 |  | 0 | 1 | 9/9 | 121.1 | 없음 | 2.4 | 123.4 |  |
| E1 | 일반 서버 | s2n-quic | rsa |  | 0 | 1 | 9/9 | 121.1 | 없음 | 2.6 | 123.6 |  |
| E1 | 일반 서버 복사 3곳 | aioquic | p256 |  | 0 | 1 | 9/9 | 43.4 | 없음 | 2.5 | 46.0 |  |
| E1 | 일반 서버 복사 3곳 | quic-go | ed25519 |  | 0 | 1 | 9/9 | 43.4 | 없음 | 1.8 | 45.2 |  |
| E1 | 일반 서버 복사 3곳 | quic-go | p256 |  | 0 | 1 | 9/9 | 43.4 | 없음 | 1.8 | 45.3 |  |
| E1 | 일반 서버 복사 3곳 | quic-go | rsa |  | 0 | 1 | 9/9 | 43.4 | 없음 | 2.5 | 46.0 |  |
| E1 | 일반 서버 복사 3곳 | quiche | p256 |  | 0 | 1 | 9/9 | 43.4 | 없음 | 1.4 | 44.9 |  |
| E1 | 일반 서버 복사 3곳 | s2n-quic | p256 |  | 0 | 1 | 9/9 | 43.4 | 없음 | 2.4 | 45.9 |  |
| E1 | 일반 서버 복사 3곳 | s2n-quic | rsa |  | 0 | 1 | 9/9 | 43.4 | 없음 | 2.6 | 46.1 |  |
| E1 | 일반 서버 복사 9곳 | aioquic | p256 |  | 0 | 1 | 9/9 | 20.0 | 없음 | 1.7 | 21.7 |  |
| E1 | 일반 서버 복사 9곳 | quic-go | ed25519 |  | 0 | 1 | 9/9 | 20.0 | 없음 | 1.1 | 21.1 |  |
| E1 | 일반 서버 복사 9곳 | quic-go | p256 |  | 0 | 1 | 9/9 | 20.0 | 없음 | 1.2 | 21.2 |  |
| E1 | 일반 서버 복사 9곳 | quic-go | rsa |  | 0 | 1 | 9/9 | 20.0 | 없음 | 1.8 | 21.8 |  |
| E1 | 일반 서버 복사 9곳 | quiche | p256 |  | 0 | 1 | 9/9 | 20.0 | 없음 | 1.0 | 21.0 |  |
| E1 | 일반 서버 복사 9곳 | s2n-quic | p256 |  | 0 | 1 | 9/9 | 20.0 | 없음 | 1.8 | 21.8 |  |
| E1 | 일반 서버 복사 9곳 | s2n-quic | rsa |  | 0 | 1 | 9/9 | 20.0 | 없음 | 2.1 | 22.1 |  |
| E1 | 쪼갬 t=3 | aioquic | frost-pre | fastest | 0 | 1 | 9/9 | 20.0 | 55.6 | 2.3 | 77.9 | 0.8 |
| E1 | 쪼갬 t=3 | aioquic | rsa | fastest | 0 | 1 | 9/9 | 20.0 | 60.4 | 2.3 | 82.7 | 5.7 |
| E1 | 쪼갬 t=3 | quic-go | frost-pre | fastest | 0 | 1 | 9/9 | 20.0 | 55.6 | 1.4 | 77.0 | 0.8 |
| E1 | 쪼갬 t=3 | quic-go | rsa | fastest | 0 | 1 | 9/9 | 20.0 | 60.4 | 1.5 | 81.9 | 5.7 |
| E1 | 쪼갬 t=3 | quiche | frost-pre | fastest | 0 | 1 | 9/9 | 20.0 | 55.6 | 1.0 | 76.6 | 0.8 |
| E1 | 쪼갬 t=3 | quiche | rsa | fastest | 0 | 1 | 9/9 | 20.0 | 60.4 | 1.1 | 81.4 | 5.7 |
| E1 | 쪼갬 t=3 | s2n-quic | frost-pre | fastest | 0 | 1 | 9/9 | 20.0 | 55.6 | 1.5 | 77.1 | 0.9 |
| E1 | 쪼갬 t=3 | s2n-quic | rsa | fastest | 0 | 1 | 9/9 | 20.0 | 60.4 | 1.2 | 81.6 | 5.7 |

## 일반 서버의 인증서 종류

같은 구현체에서 인증서 종류만 바꿨을 때 연결 시간 중앙값의 차이다. 서명 방식이 다른 두 구성을 비교할 때 생기는 오차의 크기를 보여 준다. 단위는 ms다. 값은 측정값이다.

| 구현체 | 종류 | 위치별 중앙값의 평균 (종류 순서대로) | 위치별 최대-최소 차이의 평균 | 위치별 최대-최소 차이의 최댓값 | 비교한 위치 수 |
| --- | --- | --- | --- | --- | --- |
| quic-go | p256, ed25519, rsa | 123.0, 122.9, 123.6 | 0.69 | 0.74 | 9 |
| s2n-quic | p256, rsa | 123.4, 123.6 | 0.20 | 0.29 | 9 |

위치별 값이다.

| 구현체 | 사용자 위치 | 종류별 중앙값 | 최대-최소 |
| --- | --- | --- | --- |
| quic-go | Canada Central | p256 21.7, ed25519 21.7, rsa 22.4 | 0.74 |
| quic-go | East US | p256 39.8, ed25519 39.7, rsa 40.4 | 0.70 |
| quic-go | France Central | p256 111.0, ed25519 110.9, rsa 111.6 | 0.71 |
| quic-go | Germany West Central | p256 118.9, ed25519 118.9, rsa 119.6 | 0.65 |
| quic-go | Japan East | p256 182.4, ed25519 182.5, rsa 183.1 | 0.67 |
| quic-go | Korea Central | p256 203.9, ed25519 203.9, rsa 204.6 | 0.71 |
| quic-go | North Europe | p256 98.5, ed25519 98.5, rsa 99.2 | 0.70 |
| quic-go | Southeast Asia | p256 244.4, ed25519 244.4, rsa 245.1 | 0.66 |
| quic-go | West US 2 | p256 86.0, ed25519 85.9, rsa 86.6 | 0.70 |
| s2n-quic | Canada Central | p256 22.4, rsa 22.5 | 0.18 |
| s2n-quic | East US | p256 40.4, rsa 40.6 | 0.17 |
| s2n-quic | France Central | p256 111.4, rsa 111.6 | 0.14 |
| s2n-quic | Germany West Central | p256 119.4, rsa 119.6 | 0.24 |
| s2n-quic | Japan East | p256 182.9, rsa 183.1 | 0.18 |
| s2n-quic | Korea Central | p256 204.3, rsa 204.6 | 0.29 |
| s2n-quic | North Europe | p256 98.9, rsa 99.1 | 0.14 |
| s2n-quic | Southeast Asia | p256 244.9, rsa 245.1 | 0.24 |
| s2n-quic | West US 2 | p256 86.4, rsa 86.6 | 0.20 |

## signer를 둔 지역 수

E2에서 signer를 둔 지역 수 n을 바꾼 결과다. 평균과 최댓값은 사용자 위치별 중앙값에서 구했다. 계산값은 `placement.py signers`와 같은 모델이다. 일반 서버는 쪼갬과 서명 방식이 같은 것과 비교한다.

E2 결과가 없다.

# 판정

## E1

기준: 쪼갬(t=3)의 평균이 일반 서버(키 한 곳)의 평균보다 30% 이상 짧다. 측정 중앙값이 계산값과 5 ms 안에서 맞는지도 본다.

| 구현체 | 쪼갬의 서명 방식 | 비교한 일반 서버 | 일반 서버 평균(ms) | 쪼갬 평균(ms) | 짧아진 비율 | 계산값과 5 ms 안인 위치 | 판정 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| aioquic | frost-pre | p256 (서명 방식이 다르다) | 123.6 | 77.9 | 37.0% | 9/9 | 성립 |
| aioquic | rsa | p256 (서명 방식이 다르다) | 123.6 | 82.7 | 33.1% | 0/9 | 성립 |
| quic-go | frost-pre | ed25519 | 122.9 | 77.0 | 37.4% | 9/9 | 성립 |
| quic-go | rsa | rsa | 123.6 | 81.9 | 33.7% | 0/9 | 성립 |
| quiche | frost-pre | p256 (서명 방식이 다르다) | 122.6 | 76.6 | 37.6% | 9/9 | 성립 |
| quiche | rsa | p256 (서명 방식이 다르다) | 122.6 | 81.4 | 33.6% | 0/9 | 성립 |
| s2n-quic | frost-pre | p256 (서명 방식이 다르다) | 123.4 | 77.1 | 37.5% | 9/9 | 성립 |
| s2n-quic | rsa | rsa | 123.6 | 81.6 | 34.0% | 0/9 | 성립 |

E1 결론: 모든 조건에서 성립했다.

## E2

기준: 쪼갬 4곳 협력(t=4)의 평균이 일반 서버와 10% 안으로 비슷하다. 5곳 협력(t=5)에서는 일반 서버가 더 빠르다(역전).

E2 결과가 없다.


## E3

기준: 여유 signer 1대를 두면 99번째 백분위수(p99)가 여유가 없을 때보다 줄어든다. 손실이 있는 조건(1%와 2%)에서 모든 구현체와 사용자 위치가 줄어야 성립한다.

E3 결과가 없다.


## E5

기준: signer 한 대를 멈춘 뒤에도 성공률이 100%다. 쪼갬은 사용자에게 가장 가까운 signer를, 근처 서버 + 키 서버는 키 서버를 멈춘다. 멈춘 시각 이후에 시작한 연결이 '멈춘 뒤'다. 멈추기 1초 전부터 멈출 때까지 시작한 연결은 서명 도중에 signer가 죽을 수 있어 두 구간에서 뺐다. 판정은 여유 signer를 쓰는 정책(FROST는 hedge, threshold RSA는 first)의 쪼갬에만 한다. fastest는 멈춘 signer를 계속 골라 실패하는 것이 이전 단계의 결과다. 근처 서버 + 키 서버는 실패가 예상이다.

E5 결과가 없다.

## 성공률

E5를 뺀 모든 조건에서 연결 66600회 중 0회가 실패했다.

## 전체 표

표는 `table.csv`와 같다.

| 실험 | 구성 | 구현체 | 사용자 위치 | 서명 방식 | t | 정책 | 손실(%) | 동시 연결 | 구간 | 횟수 | 성공 수 | 연결 시간 중앙값(ms) | 연결 시간 p95(ms) | 연결 시간 p99(ms) | 서명 지연 중앙값(ms) | 계산 예측값(ms) | 측정-예측(ms) | 방해받음 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| E1 | 일반 서버 | aioquic | Canada Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 22.5 | 22.9 | 27.1 |  | 20.0 | +2.5 |  |
| E1 | 일반 서버 | aioquic | East US | p256 |  |  | 0 | 1 |  | 200 | 200 | 40.6 | 40.9 | 45.1 |  | 38.0 | +2.6 |  |
| E1 | 일반 서버 | aioquic | France Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 111.6 | 112.0 | 112.2 |  | 109.0 | +2.6 |  |
| E1 | 일반 서버 | aioquic | Germany West Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 119.6 | 119.9 | 124.9 |  | 117.0 | +2.6 |  |
| E1 | 일반 서버 | aioquic | Japan East | p256 |  |  | 0 | 1 |  | 200 | 200 | 182.9 | 183.3 | 183.8 |  | 180.5 | +2.4 |  |
| E1 | 일반 서버 | aioquic | Korea Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 204.5 | 204.9 | 209.4 |  | 202.0 | +2.5 |  |
| E1 | 일반 서버 | aioquic | North Europe | p256 |  |  | 0 | 1 |  | 200 | 200 | 99.0 | 99.4 | 103.5 |  | 96.5 | +2.5 |  |
| E1 | 일반 서버 | aioquic | Southeast Asia | p256 |  |  | 0 | 1 |  | 200 | 200 | 245.1 | 245.5 | 247.5 |  | 242.5 | +2.6 |  |
| E1 | 일반 서버 | aioquic | West US 2 | p256 |  |  | 0 | 1 |  | 200 | 200 | 86.6 | 86.9 | 91.6 |  | 84.0 | +2.6 |  |
| E1 | 일반 서버 | quic-go | Canada Central | ed25519 |  |  | 0 | 1 |  | 200 | 200 | 21.7 | 22.0 | 22.5 |  | 20.0 | +1.7 |  |
| E1 | 일반 서버 | quic-go | East US | ed25519 |  |  | 0 | 1 |  | 200 | 200 | 39.7 | 40.2 | 42.0 |  | 38.0 | +1.7 |  |
| E1 | 일반 서버 | quic-go | France Central | ed25519 |  |  | 0 | 1 |  | 200 | 200 | 110.9 | 111.3 | 111.9 |  | 109.0 | +1.9 |  |
| E1 | 일반 서버 | quic-go | Germany West Central | ed25519 |  |  | 0 | 1 |  | 200 | 200 | 118.9 | 119.3 | 121.6 |  | 117.0 | +1.9 |  |
| E1 | 일반 서버 | quic-go | Japan East | ed25519 |  |  | 0 | 1 |  | 200 | 200 | 182.5 | 182.8 | 183.0 |  | 180.5 | +2.0 |  |
| E1 | 일반 서버 | quic-go | Korea Central | ed25519 |  |  | 0 | 1 |  | 200 | 200 | 203.9 | 204.3 | 206.3 |  | 202.0 | +1.9 |  |
| E1 | 일반 서버 | quic-go | North Europe | ed25519 |  |  | 0 | 1 |  | 200 | 200 | 98.5 | 98.9 | 99.2 |  | 96.5 | +2.0 |  |
| E1 | 일반 서버 | quic-go | Southeast Asia | ed25519 |  |  | 0 | 1 |  | 200 | 200 | 244.4 | 244.8 | 245.7 |  | 242.5 | +1.9 |  |
| E1 | 일반 서버 | quic-go | West US 2 | ed25519 |  |  | 0 | 1 |  | 200 | 200 | 85.9 | 86.3 | 87.8 |  | 84.0 | +1.9 |  |
| E1 | 일반 서버 | quic-go | Canada Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.7 | 22.2 | 22.4 |  | 20.0 | +1.7 |  |
| E1 | 일반 서버 | quic-go | East US | p256 |  |  | 0 | 1 |  | 200 | 200 | 39.8 | 40.2 | 40.9 |  | 38.0 | +1.8 |  |
| E1 | 일반 서버 | quic-go | France Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 111.0 | 111.3 | 111.7 |  | 109.0 | +2.0 |  |
| E1 | 일반 서버 | quic-go | Germany West Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 118.9 | 119.3 | 119.7 |  | 117.0 | +1.9 |  |
| E1 | 일반 서버 | quic-go | Japan East | p256 |  |  | 0 | 1 |  | 200 | 200 | 182.4 | 182.8 | 184.2 |  | 180.5 | +1.9 |  |
| E1 | 일반 서버 | quic-go | Korea Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 203.9 | 204.2 | 204.5 |  | 202.0 | +1.9 |  |
| E1 | 일반 서버 | quic-go | North Europe | p256 |  |  | 0 | 1 |  | 200 | 200 | 98.5 | 98.8 | 99.1 |  | 96.5 | +2.0 |  |
| E1 | 일반 서버 | quic-go | Southeast Asia | p256 |  |  | 0 | 1 |  | 200 | 200 | 244.4 | 244.8 | 245.6 |  | 242.5 | +1.9 |  |
| E1 | 일반 서버 | quic-go | West US 2 | p256 |  |  | 0 | 1 |  | 200 | 200 | 86.0 | 86.4 | 87.1 |  | 84.0 | +2.0 |  |
| E1 | 일반 서버 | quic-go | Canada Central | rsa |  |  | 0 | 1 |  | 200 | 200 | 22.4 | 22.9 | 23.1 |  | 20.0 | +2.4 |  |
| E1 | 일반 서버 | quic-go | East US | rsa |  |  | 0 | 1 |  | 200 | 200 | 40.4 | 40.9 | 41.0 |  | 38.0 | +2.4 |  |
| E1 | 일반 서버 | quic-go | France Central | rsa |  |  | 0 | 1 |  | 200 | 200 | 111.6 | 112.0 | 112.4 |  | 109.0 | +2.6 |  |
| E1 | 일반 서버 | quic-go | Germany West Central | rsa |  |  | 0 | 1 |  | 200 | 200 | 119.6 | 120.0 | 120.2 |  | 117.0 | +2.6 |  |
| E1 | 일반 서버 | quic-go | Japan East | rsa |  |  | 0 | 1 |  | 200 | 200 | 183.1 | 183.5 | 184.2 |  | 180.5 | +2.6 |  |
| E1 | 일반 서버 | quic-go | Korea Central | rsa |  |  | 0 | 1 |  | 200 | 200 | 204.6 | 205.0 | 205.1 |  | 202.0 | +2.6 |  |
| E1 | 일반 서버 | quic-go | North Europe | rsa |  |  | 0 | 1 |  | 200 | 200 | 99.2 | 99.5 | 100.5 |  | 96.5 | +2.7 |  |
| E1 | 일반 서버 | quic-go | Southeast Asia | rsa |  |  | 0 | 1 |  | 200 | 200 | 245.1 | 245.6 | 245.9 |  | 242.5 | +2.6 |  |
| E1 | 일반 서버 | quic-go | West US 2 | rsa |  |  | 0 | 1 |  | 200 | 200 | 86.6 | 87.1 | 87.3 |  | 84.0 | +2.6 |  |
| E1 | 일반 서버 | quiche | Canada Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.3 | 21.7 | 22.0 |  | 20.0 | +1.3 |  |
| E1 | 일반 서버 | quiche | East US | p256 |  |  | 0 | 1 |  | 200 | 200 | 39.5 | 39.9 | 40.3 |  | 38.0 | +1.5 |  |
| E1 | 일반 서버 | quiche | France Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 110.6 | 111.0 | 111.7 |  | 109.0 | +1.6 |  |
| E1 | 일반 서버 | quiche | Germany West Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 118.6 | 119.1 | 119.5 |  | 117.0 | +1.6 |  |
| E1 | 일반 서버 | quiche | Japan East | p256 |  |  | 0 | 1 |  | 200 | 200 | 182.2 | 182.5 | 183.0 |  | 180.5 | +1.7 |  |
| E1 | 일반 서버 | quiche | Korea Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 203.5 | 203.8 | 204.1 |  | 202.0 | +1.5 |  |
| E1 | 일반 서버 | quiche | North Europe | p256 |  |  | 0 | 1 |  | 200 | 200 | 98.1 | 98.5 | 100.9 |  | 96.5 | +1.6 |  |
| E1 | 일반 서버 | quiche | Southeast Asia | p256 |  |  | 0 | 1 |  | 200 | 200 | 244.1 | 244.5 | 244.8 |  | 242.5 | +1.6 |  |
| E1 | 일반 서버 | quiche | West US 2 | p256 |  |  | 0 | 1 |  | 200 | 200 | 85.5 | 86.0 | 86.3 |  | 84.0 | +1.5 |  |
| E1 | 일반 서버 | s2n-quic | Canada Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 22.4 | 22.6 | 22.9 |  | 20.0 | +2.4 |  |
| E1 | 일반 서버 | s2n-quic | East US | p256 |  |  | 0 | 1 |  | 200 | 200 | 40.4 | 40.6 | 40.9 |  | 38.0 | +2.4 |  |
| E1 | 일반 서버 | s2n-quic | France Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 111.4 | 111.7 | 111.9 |  | 109.0 | +2.4 |  |
| E1 | 일반 서버 | s2n-quic | Germany West Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 119.4 | 119.6 | 120.1 |  | 117.0 | +2.4 |  |
| E1 | 일반 서버 | s2n-quic | Japan East | p256 |  |  | 0 | 1 |  | 200 | 200 | 182.9 | 183.1 | 186.7 |  | 180.5 | +2.4 |  |
| E1 | 일반 서버 | s2n-quic | Korea Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 204.3 | 204.6 | 204.8 |  | 202.0 | +2.3 |  |
| E1 | 일반 서버 | s2n-quic | North Europe | p256 |  |  | 0 | 1 |  | 200 | 200 | 98.9 | 99.2 | 100.3 |  | 96.5 | +2.4 |  |
| E1 | 일반 서버 | s2n-quic | Southeast Asia | p256 |  |  | 0 | 1 |  | 200 | 200 | 244.9 | 245.2 | 245.5 |  | 242.5 | +2.4 |  |
| E1 | 일반 서버 | s2n-quic | West US 2 | p256 |  |  | 0 | 1 |  | 200 | 200 | 86.4 | 86.6 | 86.7 |  | 84.0 | +2.4 |  |
| E1 | 일반 서버 | s2n-quic | Canada Central | rsa |  |  | 0 | 1 |  | 200 | 200 | 22.5 | 22.9 | 23.0 |  | 20.0 | +2.5 |  |
| E1 | 일반 서버 | s2n-quic | East US | rsa |  |  | 0 | 1 |  | 200 | 200 | 40.6 | 40.9 | 43.3 |  | 38.0 | +2.6 |  |
| E1 | 일반 서버 | s2n-quic | France Central | rsa |  |  | 0 | 1 |  | 200 | 200 | 111.6 | 111.9 | 112.1 |  | 109.0 | +2.6 |  |
| E1 | 일반 서버 | s2n-quic | Germany West Central | rsa |  |  | 0 | 1 |  | 200 | 200 | 119.6 | 119.9 | 120.1 |  | 117.0 | +2.6 |  |
| E1 | 일반 서버 | s2n-quic | Japan East | rsa |  |  | 0 | 1 |  | 200 | 200 | 183.1 | 183.4 | 184.8 |  | 180.5 | +2.6 |  |
| E1 | 일반 서버 | s2n-quic | Korea Central | rsa |  |  | 0 | 1 |  | 200 | 200 | 204.6 | 204.9 | 205.3 |  | 202.0 | +2.6 |  |
| E1 | 일반 서버 | s2n-quic | North Europe | rsa |  |  | 0 | 1 |  | 200 | 200 | 99.1 | 99.5 | 102.5 |  | 96.5 | +2.6 |  |
| E1 | 일반 서버 | s2n-quic | Southeast Asia | rsa |  |  | 0 | 1 |  | 200 | 200 | 245.1 | 245.5 | 248.6 |  | 242.5 | +2.6 |  |
| E1 | 일반 서버 | s2n-quic | West US 2 | rsa |  |  | 0 | 1 |  | 200 | 200 | 86.6 | 87.0 | 89.7 |  | 84.0 | +2.6 |  |
| E1 | 근처 서버 + 키 서버 | aioquic | Canada Central | plain-ed25519 |  | fastest | 0 | 1 |  | 200 | 200 | 25.3 | 25.8 | 30.1 | 2.6 | 22.0 | +3.3 |  |
| E1 | 근처 서버 + 키 서버 | aioquic | East US | plain-ed25519 |  | fastest | 0 | 1 |  | 200 | 200 | 41.1 | 41.6 | 45.9 | 18.5 | 38.0 | +3.1 |  |
| E1 | 근처 서버 + 키 서버 | aioquic | France Central | plain-ed25519 |  | fastest | 0 | 1 |  | 200 | 200 | 112.4 | 113.1 | 113.5 | 89.6 | 109.0 | +3.4 |  |
| E1 | 근처 서버 + 키 서버 | aioquic | Germany West Central | plain-ed25519 |  | fastest | 0 | 1 |  | 200 | 200 | 120.5 | 121.1 | 125.5 | 97.6 | 117.0 | +3.5 |  |
| E1 | 근처 서버 + 키 서버 | aioquic | Japan East | plain-ed25519 |  | fastest | 0 | 1 |  | 200 | 200 | 184.4 | 184.8 | 187.8 | 161.2 | 180.5 | +3.9 |  |
| E1 | 근처 서버 + 키 서버 | aioquic | Korea Central | plain-ed25519 |  | fastest | 0 | 1 |  | 200 | 200 | 205.7 | 206.2 | 211.1 | 182.7 | 202.0 | +3.7 |  |
| E1 | 근처 서버 + 키 서버 | aioquic | North Europe | plain-ed25519 |  | fastest | 0 | 1 |  | 200 | 200 | 99.8 | 100.5 | 101.6 | 77.1 | 96.5 | +3.3 |  |
| E1 | 근처 서버 + 키 서버 | aioquic | Southeast Asia | plain-ed25519 |  | fastest | 0 | 1 |  | 200 | 200 | 246.4 | 246.8 | 250.9 | 223.3 | 242.5 | +3.9 |  |
| E1 | 근처 서버 + 키 서버 | aioquic | West US 2 | plain-ed25519 |  | fastest | 0 | 1 |  | 200 | 200 | 87.1 | 87.8 | 91.7 | 64.5 | 84.0 | +3.1 |  |
| E1 | 근처 서버 + 키 서버 | aioquic | Canada Central | plain-rsa |  | fastest | 0 | 1 |  | 200 | 200 | 26.2 | 26.7 | 30.6 | 3.5 | 22.0 | +4.2 |  |
| E1 | 근처 서버 + 키 서버 | aioquic | East US | plain-rsa |  | fastest | 0 | 1 |  | 200 | 200 | 41.9 | 42.5 | 46.8 | 19.3 | 38.0 | +3.9 |  |
| E1 | 근처 서버 + 키 서버 | aioquic | France Central | plain-rsa |  | fastest | 0 | 1 |  | 200 | 200 | 113.1 | 113.9 | 118.0 | 90.4 | 109.0 | +4.1 |  |
| E1 | 근처 서버 + 키 서버 | aioquic | Germany West Central | plain-rsa |  | fastest | 0 | 1 |  | 200 | 200 | 121.3 | 122.0 | 126.8 | 98.5 | 117.0 | +4.3 |  |
| E1 | 근처 서버 + 키 서버 | aioquic | Japan East | plain-rsa |  | fastest | 0 | 1 |  | 200 | 200 | 185.1 | 185.7 | 190.4 | 162.0 | 180.5 | +4.6 |  |
| E1 | 근처 서버 + 키 서버 | aioquic | Korea Central | plain-rsa |  | fastest | 0 | 1 |  | 200 | 200 | 206.5 | 207.1 | 212.4 | 183.5 | 202.0 | +4.5 |  |
| E1 | 근처 서버 + 키 서버 | aioquic | North Europe | plain-rsa |  | fastest | 0 | 1 |  | 200 | 200 | 100.5 | 101.1 | 105.4 | 77.8 | 96.5 | +4.0 |  |
| E1 | 근처 서버 + 키 서버 | aioquic | Southeast Asia | plain-rsa |  | fastest | 0 | 1 |  | 200 | 200 | 247.1 | 247.8 | 248.1 | 224.0 | 242.5 | +4.6 |  |
| E1 | 근처 서버 + 키 서버 | aioquic | West US 2 | plain-rsa |  | fastest | 0 | 1 |  | 200 | 200 | 87.8 | 88.6 | 92.7 | 65.2 | 84.0 | +3.8 |  |
| E1 | 근처 서버 + 키 서버 | quic-go | Canada Central | plain-ed25519 |  | fastest | 0 | 1 |  | 200 | 200 | 24.2 | 24.7 | 26.5 | 2.5 | 22.0 | +2.2 |  |
| E1 | 근처 서버 + 키 서버 | quic-go | East US | plain-ed25519 |  | fastest | 0 | 1 |  | 200 | 200 | 40.3 | 40.7 | 41.5 | 18.5 | 38.0 | +2.3 |  |
| E1 | 근처 서버 + 키 서버 | quic-go | France Central | plain-ed25519 |  | fastest | 0 | 1 |  | 200 | 200 | 111.4 | 112.0 | 113.1 | 89.6 | 109.0 | +2.4 |  |
| E1 | 근처 서버 + 키 서버 | quic-go | Germany West Central | plain-ed25519 |  | fastest | 0 | 1 |  | 200 | 200 | 119.5 | 120.1 | 121.1 | 97.7 | 117.0 | +2.5 |  |
| E1 | 근처 서버 + 키 서버 | quic-go | Japan East | plain-ed25519 |  | fastest | 0 | 1 |  | 200 | 200 | 183.1 | 183.4 | 183.9 | 161.2 | 180.5 | +2.6 |  |
| E1 | 근처 서버 + 키 서버 | quic-go | Korea Central | plain-ed25519 |  | fastest | 0 | 1 |  | 200 | 200 | 204.6 | 205.0 | 206.0 | 182.7 | 202.0 | +2.6 |  |
| E1 | 근처 서버 + 키 서버 | quic-go | North Europe | plain-ed25519 |  | fastest | 0 | 1 |  | 200 | 200 | 98.9 | 99.4 | 99.7 | 77.1 | 96.5 | +2.4 |  |
| E1 | 근처 서버 + 키 서버 | quic-go | Southeast Asia | plain-ed25519 |  | fastest | 0 | 1 |  | 200 | 200 | 245.0 | 245.4 | 246.3 | 223.2 | 242.5 | +2.5 |  |
| E1 | 근처 서버 + 키 서버 | quic-go | West US 2 | plain-ed25519 |  | fastest | 0 | 1 |  | 200 | 200 | 86.2 | 86.8 | 87.4 | 64.5 | 84.0 | +2.2 |  |
| E1 | 근처 서버 + 키 서버 | quic-go | Canada Central | plain-rsa |  | fastest | 0 | 1 |  | 200 | 200 | 25.1 | 25.7 | 26.0 | 3.4 | 22.0 | +3.1 |  |
| E1 | 근처 서버 + 키 서버 | quic-go | East US | plain-rsa |  | fastest | 0 | 1 |  | 200 | 200 | 41.0 | 41.6 | 42.2 | 19.3 | 38.0 | +3.0 |  |
| E1 | 근처 서버 + 키 서버 | quic-go | France Central | plain-rsa |  | fastest | 0 | 1 |  | 200 | 200 | 112.2 | 112.8 | 113.2 | 90.4 | 109.0 | +3.2 |  |
| E1 | 근처 서버 + 키 서버 | quic-go | Germany West Central | plain-rsa |  | fastest | 0 | 1 |  | 200 | 200 | 120.3 | 120.8 | 121.3 | 98.4 | 117.0 | +3.3 |  |
| E1 | 근처 서버 + 키 서버 | quic-go | Japan East | plain-rsa |  | fastest | 0 | 1 |  | 200 | 200 | 183.9 | 184.4 | 184.6 | 162.0 | 180.5 | +3.4 |  |
| E1 | 근처 서버 + 키 서버 | quic-go | Korea Central | plain-rsa |  | fastest | 0 | 1 |  | 200 | 200 | 205.3 | 205.8 | 208.0 | 183.4 | 202.0 | +3.3 |  |
| E1 | 근처 서버 + 키 서버 | quic-go | North Europe | plain-rsa |  | fastest | 0 | 1 |  | 200 | 200 | 99.7 | 100.3 | 101.0 | 78.0 | 96.5 | +3.2 |  |
| E1 | 근처 서버 + 키 서버 | quic-go | Southeast Asia | plain-rsa |  | fastest | 0 | 1 |  | 200 | 200 | 245.8 | 246.3 | 247.0 | 224.0 | 242.5 | +3.3 |  |
| E1 | 근처 서버 + 키 서버 | quic-go | West US 2 | plain-rsa |  | fastest | 0 | 1 |  | 200 | 200 | 87.0 | 87.7 | 88.2 | 65.3 | 84.0 | +3.0 |  |
| E1 | 근처 서버 + 키 서버 | quiche | Canada Central | plain-ed25519 |  | fastest | 0 | 1 |  | 200 | 200 | 23.6 | 24.2 | 25.0 | 2.5 | 22.0 | +1.6 |  |
| E1 | 근처 서버 + 키 서버 | quiche | East US | plain-ed25519 |  | fastest | 0 | 1 |  | 200 | 200 | 39.7 | 40.1 | 40.8 | 18.4 | 38.0 | +1.7 |  |
| E1 | 근처 서버 + 키 서버 | quiche | France Central | plain-ed25519 |  | fastest | 0 | 1 |  | 200 | 200 | 110.7 | 111.2 | 111.8 | 89.5 | 109.0 | +1.7 |  |
| E1 | 근처 서버 + 키 서버 | quiche | Germany West Central | plain-ed25519 |  | fastest | 0 | 1 |  | 200 | 200 | 118.7 | 119.3 | 119.7 | 97.5 | 117.0 | +1.7 |  |
| E1 | 근처 서버 + 키 서버 | quiche | Japan East | plain-ed25519 |  | fastest | 0 | 1 |  | 200 | 200 | 182.5 | 182.9 | 185.9 | 161.1 | 180.5 | +2.0 |  |
| E1 | 근처 서버 + 키 서버 | quiche | Korea Central | plain-ed25519 |  | fastest | 0 | 1 |  | 200 | 200 | 204.1 | 204.5 | 204.8 | 182.6 | 202.0 | +2.1 |  |
| E1 | 근처 서버 + 키 서버 | quiche | North Europe | plain-ed25519 |  | fastest | 0 | 1 |  | 200 | 200 | 98.3 | 98.8 | 99.0 | 77.0 | 96.5 | +1.8 |  |
| E1 | 근처 서버 + 키 서버 | quiche | Southeast Asia | plain-ed25519 |  | fastest | 0 | 1 |  | 200 | 200 | 244.5 | 244.9 | 246.2 | 223.1 | 242.5 | +2.0 |  |
| E1 | 근처 서버 + 키 서버 | quiche | West US 2 | plain-ed25519 |  | fastest | 0 | 1 |  | 200 | 200 | 85.6 | 86.2 | 87.6 | 64.4 | 84.0 | +1.6 |  |
| E1 | 근처 서버 + 키 서버 | quiche | Canada Central | plain-rsa |  | fastest | 0 | 1 |  | 200 | 200 | 24.6 | 25.1 | 26.5 | 3.3 | 22.0 | +2.6 |  |
| E1 | 근처 서버 + 키 서버 | quiche | East US | plain-rsa |  | fastest | 0 | 1 |  | 200 | 200 | 40.1 | 40.9 | 42.4 | 19.1 | 38.0 | +2.1 |  |
| E1 | 근처 서버 + 키 서버 | quiche | France Central | plain-rsa |  | fastest | 0 | 1 |  | 200 | 200 | 111.5 | 112.0 | 115.4 | 90.3 | 109.0 | +2.5 |  |
| E1 | 근처 서버 + 키 서버 | quiche | Germany West Central | plain-rsa |  | fastest | 0 | 1 |  | 200 | 200 | 119.6 | 120.1 | 120.2 | 98.4 | 117.0 | +2.6 |  |
| E1 | 근처 서버 + 키 서버 | quiche | Japan East | plain-rsa |  | fastest | 0 | 1 |  | 200 | 200 | 183.3 | 183.8 | 185.0 | 161.8 | 180.5 | +2.8 |  |
| E1 | 근처 서버 + 키 서버 | quiche | Korea Central | plain-rsa |  | fastest | 0 | 1 |  | 200 | 200 | 204.8 | 205.3 | 206.1 | 183.3 | 202.0 | +2.8 |  |
| E1 | 근처 서버 + 키 서버 | quiche | North Europe | plain-rsa |  | fastest | 0 | 1 |  | 200 | 200 | 99.0 | 99.7 | 100.1 | 77.7 | 96.5 | +2.5 |  |
| E1 | 근처 서버 + 키 서버 | quiche | Southeast Asia | plain-rsa |  | fastest | 0 | 1 |  | 200 | 200 | 245.3 | 245.8 | 248.9 | 223.9 | 242.5 | +2.8 |  |
| E1 | 근처 서버 + 키 서버 | quiche | West US 2 | plain-rsa |  | fastest | 0 | 1 |  | 200 | 200 | 86.4 | 86.9 | 87.2 | 65.2 | 84.0 | +2.4 |  |
| E1 | 근처 서버 + 키 서버 | s2n-quic | Canada Central | plain-ed25519 |  | fastest | 0 | 1 |  | 200 | 200 | 24.4 | 24.8 | 27.8 | 2.6 | 22.0 | +2.4 |  |
| E1 | 근처 서버 + 키 서버 | s2n-quic | East US | plain-ed25519 |  | fastest | 0 | 1 |  | 200 | 200 | 40.3 | 40.7 | 43.2 | 18.5 | 38.0 | +2.3 |  |
| E1 | 근처 서버 + 키 서버 | s2n-quic | France Central | plain-ed25519 |  | fastest | 0 | 1 |  | 200 | 200 | 111.4 | 111.9 | 112.4 | 89.6 | 109.0 | +2.4 |  |
| E1 | 근처 서버 + 키 서버 | s2n-quic | Germany West Central | plain-ed25519 |  | fastest | 0 | 1 |  | 200 | 200 | 119.4 | 119.9 | 121.9 | 97.7 | 117.0 | +2.4 |  |
| E1 | 근처 서버 + 키 서버 | s2n-quic | Japan East | plain-ed25519 |  | fastest | 0 | 1 |  | 200 | 200 | 183.2 | 183.6 | 185.2 | 161.2 | 180.5 | +2.7 |  |
| E1 | 근처 서버 + 키 서버 | s2n-quic | Korea Central | plain-ed25519 |  | fastest | 0 | 1 |  | 200 | 200 | 204.6 | 205.1 | 207.0 | 182.6 | 202.0 | +2.6 |  |
| E1 | 근처 서버 + 키 서버 | s2n-quic | North Europe | plain-ed25519 |  | fastest | 0 | 1 |  | 200 | 200 | 99.0 | 99.4 | 99.6 | 77.2 | 96.5 | +2.5 |  |
| E1 | 근처 서버 + 키 서버 | s2n-quic | Southeast Asia | plain-ed25519 |  | fastest | 0 | 1 |  | 200 | 200 | 245.0 | 245.5 | 247.1 | 223.1 | 242.5 | +2.5 |  |
| E1 | 근처 서버 + 키 서버 | s2n-quic | West US 2 | plain-ed25519 |  | fastest | 0 | 1 |  | 200 | 200 | 86.3 | 87.0 | 88.0 | 64.5 | 84.0 | +2.3 |  |
| E1 | 근처 서버 + 키 서버 | s2n-quic | Canada Central | plain-rsa |  | fastest | 0 | 1 |  | 200 | 200 | 24.8 | 25.4 | 25.9 | 3.4 | 22.0 | +2.8 |  |
| E1 | 근처 서버 + 키 서버 | s2n-quic | East US | plain-rsa |  | fastest | 0 | 1 |  | 200 | 200 | 40.7 | 41.1 | 43.2 | 19.3 | 38.0 | +2.7 |  |
| E1 | 근처 서버 + 키 서버 | s2n-quic | France Central | plain-rsa |  | fastest | 0 | 1 |  | 200 | 200 | 111.8 | 112.4 | 113.3 | 90.4 | 109.0 | +2.8 |  |
| E1 | 근처 서버 + 키 서버 | s2n-quic | Germany West Central | plain-rsa |  | fastest | 0 | 1 |  | 200 | 200 | 119.9 | 120.3 | 120.7 | 98.4 | 117.0 | +2.9 |  |
| E1 | 근처 서버 + 키 서버 | s2n-quic | Japan East | plain-rsa |  | fastest | 0 | 1 |  | 200 | 200 | 183.6 | 184.1 | 184.3 | 162.0 | 180.5 | +3.1 |  |
| E1 | 근처 서버 + 키 서버 | s2n-quic | Korea Central | plain-rsa |  | fastest | 0 | 1 |  | 200 | 200 | 205.1 | 205.5 | 205.8 | 183.4 | 202.0 | +3.1 |  |
| E1 | 근처 서버 + 키 서버 | s2n-quic | North Europe | plain-rsa |  | fastest | 0 | 1 |  | 200 | 200 | 99.3 | 99.8 | 100.0 | 77.9 | 96.5 | +2.8 |  |
| E1 | 근처 서버 + 키 서버 | s2n-quic | Southeast Asia | plain-rsa |  | fastest | 0 | 1 |  | 200 | 200 | 245.6 | 246.1 | 247.3 | 224.0 | 242.5 | +3.1 |  |
| E1 | 근처 서버 + 키 서버 | s2n-quic | West US 2 | plain-rsa |  | fastest | 0 | 1 |  | 200 | 200 | 86.6 | 87.2 | 88.1 | 65.3 | 84.0 | +2.6 |  |
| E1 | 쪼갬 t=3 | aioquic | Canada Central | frost-pre | 3 | fastest | 0 | 1 |  | 200 | 200 | 87.4 | 88.1 | 93.0 | 64.9 | 84.0 | +3.4 |  |
| E1 | 쪼갬 t=3 | aioquic | East US | frost-pre | 3 | fastest | 0 | 1 |  | 200 | 200 | 95.4 | 96.0 | 100.2 | 72.9 | 92.0 | +3.4 |  |
| E1 | 쪼갬 t=3 | aioquic | France Central | frost-pre | 3 | fastest | 0 | 1 |  | 200 | 200 | 42.3 | 43.5 | 47.0 | 20.3 | 39.5 | +2.8 |  |
| E1 | 쪼갬 t=3 | aioquic | Germany West Central | frost-pre | 3 | fastest | 0 | 1 |  | 200 | 200 | 49.9 | 50.6 | 54.8 | 27.3 | 46.5 | +3.4 |  |
| E1 | 쪼갬 t=3 | aioquic | Japan East | frost-pre | 3 | fastest | 0 | 1 |  | 200 | 200 | 95.4 | 96.0 | 99.9 | 72.9 | 92.0 | +3.4 |  |
| E1 | 쪼갬 t=3 | aioquic | Korea Central | frost-pre | 3 | fastest | 0 | 1 |  | 200 | 200 | 91.1 | 91.9 | 95.9 | 68.7 | 88.0 | +3.1 |  |
| E1 | 쪼갬 t=3 | aioquic | North Europe | frost-pre | 3 | fastest | 0 | 1 |  | 200 | 200 | 49.4 | 50.7 | 54.1 | 27.4 | 46.5 | +2.9 |  |
| E1 | 쪼갬 t=3 | aioquic | Southeast Asia | frost-pre | 3 | fastest | 0 | 1 |  | 200 | 200 | 95.3 | 96.0 | 100.6 | 72.9 | 92.0 | +3.3 |  |
| E1 | 쪼갬 t=3 | aioquic | West US 2 | frost-pre | 3 | fastest | 0 | 1 |  | 200 | 200 | 94.7 | 95.8 | 99.8 | 72.8 | 92.0 | +2.7 |  |
| E1 | 쪼갬 t=3 | aioquic | Canada Central | rsa | 3 | fastest | 0 | 1 |  | 200 | 200 | 92.1 | 93.0 | 97.2 | 69.6 | 84.0 | +8.1 |  |
| E1 | 쪼갬 t=3 | aioquic | East US | rsa | 3 | fastest | 0 | 1 |  | 200 | 200 | 100.2 | 101.0 | 106.4 | 77.7 | 92.0 | +8.2 |  |
| E1 | 쪼갬 t=3 | aioquic | France Central | rsa | 3 | fastest | 0 | 1 |  | 200 | 200 | 47.5 | 48.4 | 51.6 | 25.2 | 39.5 | +8.0 |  |
| E1 | 쪼갬 t=3 | aioquic | Germany West Central | rsa | 3 | fastest | 0 | 1 |  | 200 | 200 | 54.4 | 55.5 | 59.6 | 32.1 | 46.5 | +7.9 |  |
| E1 | 쪼갬 t=3 | aioquic | Japan East | rsa | 3 | fastest | 0 | 1 |  | 200 | 200 | 100.0 | 101.4 | 104.8 | 77.8 | 92.0 | +8.0 |  |
| E1 | 쪼갬 t=3 | aioquic | Korea Central | rsa | 3 | fastest | 0 | 1 |  | 200 | 200 | 95.9 | 96.8 | 97.3 | 73.5 | 88.0 | +7.9 |  |
| E1 | 쪼갬 t=3 | aioquic | North Europe | rsa | 3 | fastest | 0 | 1 |  | 200 | 200 | 54.3 | 55.6 | 59.5 | 32.3 | 46.5 | +7.8 |  |
| E1 | 쪼갬 t=3 | aioquic | Southeast Asia | rsa | 3 | fastest | 0 | 1 |  | 200 | 200 | 99.9 | 101.0 | 105.2 | 77.8 | 92.0 | +7.9 |  |
| E1 | 쪼갬 t=3 | aioquic | West US 2 | rsa | 3 | fastest | 0 | 1 |  | 200 | 200 | 99.7 | 100.6 | 105.7 | 77.7 | 92.0 | +7.7 |  |
| E1 | 쪼갬 t=3 | quic-go | Canada Central | frost-pre | 3 | fastest | 0 | 1 |  | 200 | 200 | 86.3 | 86.9 | 90.5 | 64.8 | 84.0 | +2.3 |  |
| E1 | 쪼갬 t=3 | quic-go | East US | frost-pre | 3 | fastest | 0 | 1 |  | 200 | 200 | 94.5 | 95.3 | 98.8 | 72.9 | 92.0 | +2.5 |  |
| E1 | 쪼갬 t=3 | quic-go | France Central | frost-pre | 3 | fastest | 0 | 1 |  | 200 | 200 | 41.5 | 42.4 | 42.7 | 20.2 | 39.5 | +2.0 |  |
| E1 | 쪼갬 t=3 | quic-go | Germany West Central | frost-pre | 3 | fastest | 0 | 1 |  | 200 | 200 | 48.9 | 49.5 | 52.3 | 27.3 | 46.5 | +2.4 |  |
| E1 | 쪼갬 t=3 | quic-go | Japan East | frost-pre | 3 | fastest | 0 | 1 |  | 200 | 200 | 94.3 | 95.2 | 98.9 | 72.9 | 92.0 | +2.3 |  |
| E1 | 쪼갬 t=3 | quic-go | Korea Central | frost-pre | 3 | fastest | 0 | 1 |  | 200 | 200 | 90.2 | 91.0 | 92.5 | 68.8 | 88.0 | +2.2 |  |
| E1 | 쪼갬 t=3 | quic-go | North Europe | frost-pre | 3 | fastest | 0 | 1 |  | 200 | 200 | 48.6 | 49.5 | 53.5 | 27.4 | 46.5 | +2.1 |  |
| E1 | 쪼갬 t=3 | quic-go | Southeast Asia | frost-pre | 3 | fastest | 0 | 1 |  | 200 | 200 | 94.4 | 95.0 | 98.2 | 72.9 | 92.0 | +2.4 |  |
| E1 | 쪼갬 t=3 | quic-go | West US 2 | frost-pre | 3 | fastest | 0 | 1 |  | 200 | 200 | 94.1 | 94.8 | 98.7 | 72.8 | 92.0 | +2.1 |  |
| E1 | 쪼갬 t=3 | quic-go | Canada Central | rsa | 3 | fastest | 0 | 1 |  | 200 | 200 | 91.1 | 91.8 | 94.3 | 69.6 | 84.0 | +7.1 |  |
| E1 | 쪼갬 t=3 | quic-go | East US | rsa | 3 | fastest | 0 | 1 |  | 200 | 200 | 99.4 | 100.0 | 100.6 | 77.7 | 92.0 | +7.4 |  |
| E1 | 쪼갬 t=3 | quic-go | France Central | rsa | 3 | fastest | 0 | 1 |  | 200 | 200 | 46.8 | 47.6 | 48.3 | 25.2 | 39.5 | +7.3 |  |
| E1 | 쪼갬 t=3 | quic-go | Germany West Central | rsa | 3 | fastest | 0 | 1 |  | 200 | 200 | 53.7 | 54.5 | 56.0 | 32.1 | 46.5 | +7.2 |  |
| E1 | 쪼갬 t=3 | quic-go | Japan East | rsa | 3 | fastest | 0 | 1 |  | 200 | 200 | 99.4 | 100.1 | 102.2 | 77.8 | 92.0 | +7.4 |  |
| E1 | 쪼갬 t=3 | quic-go | Korea Central | rsa | 3 | fastest | 0 | 1 |  | 200 | 200 | 95.0 | 95.8 | 99.6 | 73.5 | 88.0 | +7.0 |  |
| E1 | 쪼갬 t=3 | quic-go | North Europe | rsa | 3 | fastest | 0 | 1 |  | 200 | 200 | 53.6 | 54.4 | 55.0 | 32.3 | 46.5 | +7.1 |  |
| E1 | 쪼갬 t=3 | quic-go | Southeast Asia | rsa | 3 | fastest | 0 | 1 |  | 200 | 200 | 99.3 | 100.0 | 100.9 | 77.8 | 92.0 | +7.3 |  |
| E1 | 쪼갬 t=3 | quic-go | West US 2 | rsa | 3 | fastest | 0 | 1 |  | 200 | 200 | 99.0 | 99.9 | 100.8 | 77.6 | 92.0 | +7.0 |  |
| E1 | 쪼갬 t=3 | quiche | Canada Central | frost-pre | 3 | fastest | 0 | 1 |  | 200 | 200 | 85.7 | 86.3 | 91.3 | 64.8 | 84.0 | +1.7 |  |
| E1 | 쪼갬 t=3 | quiche | East US | frost-pre | 3 | fastest | 0 | 1 |  | 200 | 200 | 93.9 | 94.6 | 96.3 | 72.9 | 92.0 | +1.9 |  |
| E1 | 쪼갬 t=3 | quiche | France Central | frost-pre | 3 | fastest | 0 | 1 |  | 200 | 200 | 41.3 | 42.1 | 45.8 | 20.2 | 39.5 | +1.8 |  |
| E1 | 쪼갬 t=3 | quiche | Germany West Central | frost-pre | 3 | fastest | 0 | 1 |  | 200 | 200 | 48.3 | 49.0 | 52.7 | 27.3 | 46.5 | +1.8 |  |
| E1 | 쪼갬 t=3 | quiche | Japan East | frost-pre | 3 | fastest | 0 | 1 |  | 200 | 200 | 93.9 | 94.4 | 96.9 | 72.9 | 92.0 | +1.9 |  |
| E1 | 쪼갬 t=3 | quiche | Korea Central | frost-pre | 3 | fastest | 0 | 1 |  | 200 | 200 | 89.8 | 90.4 | 94.8 | 68.8 | 88.0 | +1.8 |  |
| E1 | 쪼갬 t=3 | quiche | North Europe | frost-pre | 3 | fastest | 0 | 1 |  | 200 | 200 | 48.3 | 48.9 | 50.2 | 27.4 | 46.5 | +1.8 |  |
| E1 | 쪼갬 t=3 | quiche | Southeast Asia | frost-pre | 3 | fastest | 0 | 1 |  | 200 | 200 | 94.0 | 94.5 | 98.6 | 72.9 | 92.0 | +2.0 |  |
| E1 | 쪼갬 t=3 | quiche | West US 2 | frost-pre | 3 | fastest | 0 | 1 |  | 200 | 200 | 93.7 | 94.2 | 98.0 | 72.8 | 92.0 | +1.7 |  |
| E1 | 쪼갬 t=3 | quiche | Canada Central | rsa | 3 | fastest | 0 | 1 |  | 200 | 200 | 90.5 | 91.2 | 94.6 | 69.5 | 84.0 | +6.5 |  |
| E1 | 쪼갬 t=3 | quiche | East US | rsa | 3 | fastest | 0 | 1 |  | 200 | 200 | 98.9 | 99.7 | 101.4 | 77.7 | 92.0 | +6.9 |  |
| E1 | 쪼갬 t=3 | quiche | France Central | rsa | 3 | fastest | 0 | 1 |  | 200 | 200 | 46.1 | 46.9 | 49.6 | 25.0 | 39.5 | +6.6 |  |
| E1 | 쪼갬 t=3 | quiche | Germany West Central | rsa | 3 | fastest | 0 | 1 |  | 200 | 200 | 53.2 | 53.9 | 57.5 | 32.1 | 46.5 | +6.7 |  |
| E1 | 쪼갬 t=3 | quiche | Japan East | rsa | 3 | fastest | 0 | 1 |  | 200 | 200 | 98.9 | 99.6 | 100.5 | 77.8 | 92.0 | +6.9 |  |
| E1 | 쪼갬 t=3 | quiche | Korea Central | rsa | 3 | fastest | 0 | 1 |  | 200 | 200 | 94.7 | 95.5 | 97.5 | 73.6 | 88.0 | +6.7 |  |
| E1 | 쪼갬 t=3 | quiche | North Europe | rsa | 3 | fastest | 0 | 1 |  | 200 | 200 | 53.2 | 53.8 | 54.7 | 32.3 | 46.5 | +6.7 |  |
| E1 | 쪼갬 t=3 | quiche | Southeast Asia | rsa | 3 | fastest | 0 | 1 |  | 200 | 200 | 98.8 | 99.6 | 102.0 | 77.8 | 92.0 | +6.8 |  |
| E1 | 쪼갬 t=3 | quiche | West US 2 | rsa | 3 | fastest | 0 | 1 |  | 200 | 200 | 98.7 | 99.3 | 99.7 | 77.7 | 92.0 | +6.7 |  |
| E1 | 쪼갬 t=3 | s2n-quic | Canada Central | frost-pre | 3 | fastest | 0 | 1 |  | 200 | 200 | 86.4 | 87.3 | 91.3 | 64.8 | 84.0 | +2.4 |  |
| E1 | 쪼갬 t=3 | s2n-quic | East US | frost-pre | 3 | fastest | 0 | 1 |  | 200 | 200 | 94.6 | 95.1 | 99.0 | 73.0 | 92.0 | +2.6 |  |
| E1 | 쪼갬 t=3 | s2n-quic | France Central | frost-pre | 3 | fastest | 0 | 1 |  | 200 | 200 | 41.8 | 42.6 | 46.2 | 20.3 | 39.5 | +2.3 |  |
| E1 | 쪼갬 t=3 | s2n-quic | Germany West Central | frost-pre | 3 | fastest | 0 | 1 |  | 200 | 200 | 48.9 | 49.9 | 53.8 | 27.3 | 46.5 | +2.4 |  |
| E1 | 쪼갬 t=3 | s2n-quic | Japan East | frost-pre | 3 | fastest | 0 | 1 |  | 200 | 200 | 94.6 | 95.4 | 99.5 | 73.0 | 92.0 | +2.6 |  |
| E1 | 쪼갬 t=3 | s2n-quic | Korea Central | frost-pre | 3 | fastest | 0 | 1 |  | 200 | 200 | 90.3 | 91.1 | 94.8 | 68.8 | 88.0 | +2.3 |  |
| E1 | 쪼갬 t=3 | s2n-quic | North Europe | frost-pre | 3 | fastest | 0 | 1 |  | 200 | 200 | 48.6 | 49.6 | 53.2 | 27.4 | 46.5 | +2.1 |  |
| E1 | 쪼갬 t=3 | s2n-quic | Southeast Asia | frost-pre | 3 | fastest | 0 | 1 |  | 200 | 200 | 94.4 | 95.3 | 99.6 | 73.0 | 92.0 | +2.4 |  |
| E1 | 쪼갬 t=3 | s2n-quic | West US 2 | frost-pre | 3 | fastest | 0 | 1 |  | 200 | 200 | 94.1 | 94.9 | 99.3 | 72.8 | 92.0 | +2.1 |  |
| E1 | 쪼갬 t=3 | s2n-quic | Canada Central | rsa | 3 | fastest | 0 | 1 |  | 200 | 200 | 90.8 | 91.5 | 94.5 | 69.5 | 84.0 | +6.8 |  |
| E1 | 쪼갬 t=3 | s2n-quic | East US | rsa | 3 | fastest | 0 | 1 |  | 200 | 200 | 99.1 | 99.8 | 100.0 | 77.8 | 92.0 | +7.1 |  |
| E1 | 쪼갬 t=3 | s2n-quic | France Central | rsa | 3 | fastest | 0 | 1 |  | 200 | 200 | 46.3 | 47.1 | 48.9 | 25.1 | 39.5 | +6.8 |  |
| E1 | 쪼갬 t=3 | s2n-quic | Germany West Central | rsa | 3 | fastest | 0 | 1 |  | 200 | 200 | 53.3 | 54.0 | 54.4 | 32.1 | 46.5 | +6.8 |  |
| E1 | 쪼갬 t=3 | s2n-quic | Japan East | rsa | 3 | fastest | 0 | 1 |  | 200 | 200 | 99.1 | 99.8 | 101.5 | 77.8 | 92.0 | +7.1 |  |
| E1 | 쪼갬 t=3 | s2n-quic | Korea Central | rsa | 3 | fastest | 0 | 1 |  | 200 | 200 | 94.8 | 95.6 | 97.7 | 73.6 | 88.0 | +6.8 |  |
| E1 | 쪼갬 t=3 | s2n-quic | North Europe | rsa | 3 | fastest | 0 | 1 |  | 200 | 200 | 53.4 | 54.2 | 57.8 | 32.3 | 46.5 | +6.9 |  |
| E1 | 쪼갬 t=3 | s2n-quic | Southeast Asia | rsa | 3 | fastest | 0 | 1 |  | 200 | 200 | 98.9 | 99.6 | 100.4 | 77.9 | 92.0 | +6.9 |  |
| E1 | 쪼갬 t=3 | s2n-quic | West US 2 | rsa | 3 | fastest | 0 | 1 |  | 200 | 200 | 98.8 | 99.7 | 102.2 | 77.7 | 92.0 | +6.8 |  |
| E1 | 일반 서버 복사 3곳 | aioquic | Canada Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 22.5 | 22.8 | 28.7 |  | 20.0 | +2.5 |  |
| E1 | 일반 서버 복사 3곳 | aioquic | East US | p256 |  |  | 0 | 1 |  | 200 | 200 | 40.5 | 41.0 | 45.2 |  | 38.0 | +2.5 |  |
| E1 | 일반 서버 복사 3곳 | aioquic | France Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 22.5 | 22.9 | 28.4 |  | 20.0 | +2.5 |  |
| E1 | 일반 서버 복사 3곳 | aioquic | Germany West Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 34.6 | 35.1 | 39.5 |  | 32.0 | +2.6 |  |
| E1 | 일반 서버 복사 3곳 | aioquic | Japan East | p256 |  |  | 0 | 1 |  | 200 | 200 | 52.1 | 52.4 | 57.1 |  | 49.5 | +2.6 |  |
| E1 | 일반 서버 복사 3곳 | aioquic | Korea Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 22.5 | 22.9 | 27.7 |  | 20.0 | +2.5 |  |
| E1 | 일반 서버 복사 3곳 | aioquic | North Europe | p256 |  |  | 0 | 1 |  | 200 | 200 | 42.1 | 42.4 | 47.3 |  | 39.5 | +2.6 |  |
| E1 | 일반 서버 복사 3곳 | aioquic | Southeast Asia | p256 |  |  | 0 | 1 |  | 200 | 200 | 90.6 | 90.9 | 95.7 |  | 88.0 | +2.6 |  |
| E1 | 일반 서버 복사 3곳 | aioquic | West US 2 | p256 |  |  | 0 | 1 |  | 200 | 200 | 86.6 | 86.9 | 91.5 |  | 84.0 | +2.6 |  |
| E1 | 일반 서버 복사 3곳 | quic-go | Canada Central | ed25519 |  |  | 0 | 1 |  | 200 | 200 | 21.7 | 22.1 | 22.5 |  | 20.0 | +1.7 |  |
| E1 | 일반 서버 복사 3곳 | quic-go | East US | ed25519 |  |  | 0 | 1 |  | 200 | 200 | 39.8 | 40.2 | 40.9 |  | 38.0 | +1.8 |  |
| E1 | 일반 서버 복사 3곳 | quic-go | France Central | ed25519 |  |  | 0 | 1 |  | 200 | 200 | 21.7 | 22.0 | 22.3 |  | 20.0 | +1.7 |  |
| E1 | 일반 서버 복사 3곳 | quic-go | Germany West Central | ed25519 |  |  | 0 | 1 |  | 200 | 200 | 33.7 | 34.1 | 34.4 |  | 32.0 | +1.7 |  |
| E1 | 일반 서버 복사 3곳 | quic-go | Japan East | ed25519 |  |  | 0 | 1 |  | 200 | 200 | 51.3 | 51.7 | 51.9 |  | 49.5 | +1.8 |  |
| E1 | 일반 서버 복사 3곳 | quic-go | Korea Central | ed25519 |  |  | 0 | 1 |  | 200 | 200 | 21.7 | 22.1 | 22.4 |  | 20.0 | +1.7 |  |
| E1 | 일반 서버 복사 3곳 | quic-go | North Europe | ed25519 |  |  | 0 | 1 |  | 200 | 200 | 41.3 | 41.7 | 42.4 |  | 39.5 | +1.8 |  |
| E1 | 일반 서버 복사 3곳 | quic-go | Southeast Asia | ed25519 |  |  | 0 | 1 |  | 200 | 200 | 90.0 | 90.3 | 90.4 |  | 88.0 | +2.0 |  |
| E1 | 일반 서버 복사 3곳 | quic-go | West US 2 | ed25519 |  |  | 0 | 1 |  | 200 | 200 | 86.0 | 86.3 | 86.5 |  | 84.0 | +2.0 |  |
| E1 | 일반 서버 복사 3곳 | quic-go | Canada Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.8 | 22.2 | 22.6 |  | 20.0 | +1.8 |  |
| E1 | 일반 서버 복사 3곳 | quic-go | East US | p256 |  |  | 0 | 1 |  | 200 | 200 | 39.8 | 40.2 | 42.4 |  | 38.0 | +1.8 |  |
| E1 | 일반 서버 복사 3곳 | quic-go | France Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.7 | 22.2 | 22.5 |  | 20.0 | +1.7 |  |
| E1 | 일반 서버 복사 3곳 | quic-go | Germany West Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 33.8 | 34.1 | 34.5 |  | 32.0 | +1.8 |  |
| E1 | 일반 서버 복사 3곳 | quic-go | Japan East | p256 |  |  | 0 | 1 |  | 200 | 200 | 51.4 | 51.8 | 52.0 |  | 49.5 | +1.9 |  |
| E1 | 일반 서버 복사 3곳 | quic-go | Korea Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.8 | 22.2 | 23.5 |  | 20.0 | +1.8 |  |
| E1 | 일반 서버 복사 3곳 | quic-go | North Europe | p256 |  |  | 0 | 1 |  | 200 | 200 | 41.3 | 41.8 | 42.1 |  | 39.5 | +1.8 |  |
| E1 | 일반 서버 복사 3곳 | quic-go | Southeast Asia | p256 |  |  | 0 | 1 |  | 200 | 200 | 90.0 | 90.4 | 90.6 |  | 88.0 | +2.0 |  |
| E1 | 일반 서버 복사 3곳 | quic-go | West US 2 | p256 |  |  | 0 | 1 |  | 200 | 200 | 86.0 | 86.4 | 86.6 |  | 84.0 | +2.0 |  |
| E1 | 일반 서버 복사 3곳 | quic-go | Canada Central | rsa |  |  | 0 | 1 |  | 200 | 200 | 22.4 | 22.9 | 23.2 |  | 20.0 | +2.4 |  |
| E1 | 일반 서버 복사 3곳 | quic-go | East US | rsa |  |  | 0 | 1 |  | 200 | 200 | 40.5 | 41.0 | 41.3 |  | 38.0 | +2.5 |  |
| E1 | 일반 서버 복사 3곳 | quic-go | France Central | rsa |  |  | 0 | 1 |  | 200 | 200 | 22.5 | 22.9 | 23.7 |  | 20.0 | +2.5 |  |
| E1 | 일반 서버 복사 3곳 | quic-go | Germany West Central | rsa |  |  | 0 | 1 |  | 200 | 200 | 34.4 | 34.9 | 35.2 |  | 32.0 | +2.4 |  |
| E1 | 일반 서버 복사 3곳 | quic-go | Japan East | rsa |  |  | 0 | 1 |  | 200 | 200 | 52.1 | 52.6 | 53.1 |  | 49.5 | +2.6 |  |
| E1 | 일반 서버 복사 3곳 | quic-go | Korea Central | rsa |  |  | 0 | 1 |  | 200 | 200 | 22.4 | 22.8 | 23.1 |  | 20.0 | +2.4 |  |
| E1 | 일반 서버 복사 3곳 | quic-go | North Europe | rsa |  |  | 0 | 1 |  | 200 | 200 | 42.0 | 42.5 | 43.1 |  | 39.5 | +2.5 |  |
| E1 | 일반 서버 복사 3곳 | quic-go | Southeast Asia | rsa |  |  | 0 | 1 |  | 200 | 200 | 90.7 | 91.1 | 91.5 |  | 88.0 | +2.7 |  |
| E1 | 일반 서버 복사 3곳 | quic-go | West US 2 | rsa |  |  | 0 | 1 |  | 200 | 200 | 86.7 | 87.1 | 87.3 |  | 84.0 | +2.7 |  |
| E1 | 일반 서버 복사 3곳 | quiche | Canada Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.3 | 21.7 | 22.3 |  | 20.0 | +1.3 |  |
| E1 | 일반 서버 복사 3곳 | quiche | East US | p256 |  |  | 0 | 1 |  | 200 | 200 | 39.5 | 39.9 | 42.5 |  | 38.0 | +1.5 |  |
| E1 | 일반 서버 복사 3곳 | quiche | France Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.3 | 21.7 | 21.9 |  | 20.0 | +1.3 |  |
| E1 | 일반 서버 복사 3곳 | quiche | Germany West Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 33.4 | 33.8 | 34.9 |  | 32.0 | +1.4 |  |
| E1 | 일반 서버 복사 3곳 | quiche | Japan East | p256 |  |  | 0 | 1 |  | 200 | 200 | 51.2 | 51.5 | 51.8 |  | 49.5 | +1.7 |  |
| E1 | 일반 서버 복사 3곳 | quiche | Korea Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.3 | 21.7 | 22.5 |  | 20.0 | +1.3 |  |
| E1 | 일반 서버 복사 3곳 | quiche | North Europe | p256 |  |  | 0 | 1 |  | 200 | 200 | 40.9 | 41.3 | 41.6 |  | 39.5 | +1.4 |  |
| E1 | 일반 서버 복사 3곳 | quiche | Southeast Asia | p256 |  |  | 0 | 1 |  | 200 | 200 | 89.5 | 89.9 | 90.4 |  | 88.0 | +1.5 |  |
| E1 | 일반 서버 복사 3곳 | quiche | West US 2 | p256 |  |  | 0 | 1 |  | 200 | 200 | 85.5 | 85.9 | 86.1 |  | 84.0 | +1.5 |  |
| E1 | 일반 서버 복사 3곳 | s2n-quic | Canada Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 22.4 | 22.6 | 25.6 |  | 20.0 | +2.4 |  |
| E1 | 일반 서버 복사 3곳 | s2n-quic | East US | p256 |  |  | 0 | 1 |  | 200 | 200 | 40.4 | 40.7 | 40.9 |  | 38.0 | +2.4 |  |
| E1 | 일반 서버 복사 3곳 | s2n-quic | France Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 22.4 | 22.6 | 24.1 |  | 20.0 | +2.4 |  |
| E1 | 일반 서버 복사 3곳 | s2n-quic | Germany West Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 34.4 | 34.6 | 34.8 |  | 32.0 | +2.4 |  |
| E1 | 일반 서버 복사 3곳 | s2n-quic | Japan East | p256 |  |  | 0 | 1 |  | 200 | 200 | 51.9 | 52.2 | 52.5 |  | 49.5 | +2.4 |  |
| E1 | 일반 서버 복사 3곳 | s2n-quic | Korea Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 22.4 | 22.7 | 23.7 |  | 20.0 | +2.4 |  |
| E1 | 일반 서버 복사 3곳 | s2n-quic | North Europe | p256 |  |  | 0 | 1 |  | 200 | 200 | 41.9 | 42.2 | 42.4 |  | 39.5 | +2.4 |  |
| E1 | 일반 서버 복사 3곳 | s2n-quic | Southeast Asia | p256 |  |  | 0 | 1 |  | 200 | 200 | 90.5 | 90.7 | 90.9 |  | 88.0 | +2.5 |  |
| E1 | 일반 서버 복사 3곳 | s2n-quic | West US 2 | p256 |  |  | 0 | 1 |  | 200 | 200 | 86.5 | 86.7 | 86.8 |  | 84.0 | +2.5 |  |
| E1 | 일반 서버 복사 3곳 | s2n-quic | Canada Central | rsa |  |  | 0 | 1 |  | 200 | 200 | 22.6 | 22.9 | 24.3 |  | 20.0 | +2.6 |  |
| E1 | 일반 서버 복사 3곳 | s2n-quic | East US | rsa |  |  | 0 | 1 |  | 200 | 200 | 40.6 | 41.0 | 41.3 |  | 38.0 | +2.6 |  |
| E1 | 일반 서버 복사 3곳 | s2n-quic | France Central | rsa |  |  | 0 | 1 |  | 200 | 200 | 22.6 | 23.0 | 24.4 |  | 20.0 | +2.6 |  |
| E1 | 일반 서버 복사 3곳 | s2n-quic | Germany West Central | rsa |  |  | 0 | 1 |  | 200 | 200 | 34.6 | 34.9 | 38.8 |  | 32.0 | +2.6 |  |
| E1 | 일반 서버 복사 3곳 | s2n-quic | Japan East | rsa |  |  | 0 | 1 |  | 200 | 200 | 52.1 | 52.4 | 54.0 |  | 49.5 | +2.6 |  |
| E1 | 일반 서버 복사 3곳 | s2n-quic | Korea Central | rsa |  |  | 0 | 1 |  | 200 | 200 | 22.6 | 22.9 | 23.1 |  | 20.0 | +2.6 |  |
| E1 | 일반 서버 복사 3곳 | s2n-quic | North Europe | rsa |  |  | 0 | 1 |  | 200 | 200 | 42.1 | 42.4 | 43.9 |  | 39.5 | +2.6 |  |
| E1 | 일반 서버 복사 3곳 | s2n-quic | Southeast Asia | rsa |  |  | 0 | 1 |  | 200 | 200 | 90.7 | 90.9 | 91.2 |  | 88.0 | +2.7 |  |
| E1 | 일반 서버 복사 3곳 | s2n-quic | West US 2 | rsa |  |  | 0 | 1 |  | 200 | 200 | 86.7 | 86.9 | 87.1 |  | 84.0 | +2.7 |  |
| E1 | 일반 서버 복사 9곳 | aioquic | Canada Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.7 | 22.0 | 26.8 |  | 20.0 | +1.7 | 예 |
| E1 | 일반 서버 복사 9곳 | aioquic | East US | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.7 | 22.0 | 26.6 |  | 20.0 | +1.7 | 예 |
| E1 | 일반 서버 복사 9곳 | aioquic | France Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.7 | 22.0 | 26.7 |  | 20.0 | +1.7 | 예 |
| E1 | 일반 서버 복사 9곳 | aioquic | Germany West Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.7 | 22.0 | 23.9 |  | 20.0 | +1.7 | 예 |
| E1 | 일반 서버 복사 9곳 | aioquic | Japan East | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.7 | 22.0 | 23.5 |  | 20.0 | +1.7 | 예 |
| E1 | 일반 서버 복사 9곳 | aioquic | Korea Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.7 | 22.0 | 27.1 |  | 20.0 | +1.7 | 예 |
| E1 | 일반 서버 복사 9곳 | aioquic | North Europe | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.7 | 23.7 | 26.7 |  | 20.0 | +1.7 | 예 |
| E1 | 일반 서버 복사 9곳 | aioquic | Southeast Asia | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.7 | 22.1 | 26.9 |  | 20.0 | +1.7 | 예 |
| E1 | 일반 서버 복사 9곳 | aioquic | West US 2 | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.7 | 22.0 | 26.5 |  | 20.0 | +1.7 | 예 |
| E1 | 일반 서버 복사 9곳 | quic-go | Canada Central | ed25519 |  |  | 0 | 1 |  | 200 | 200 | 21.1 | 21.4 | 22.2 |  | 20.0 | +1.1 | 예 |
| E1 | 일반 서버 복사 9곳 | quic-go | East US | ed25519 |  |  | 0 | 1 |  | 200 | 200 | 21.1 | 21.4 | 23.2 |  | 20.0 | +1.1 | 예 |
| E1 | 일반 서버 복사 9곳 | quic-go | France Central | ed25519 |  |  | 0 | 1 |  | 200 | 200 | 21.2 | 21.4 | 22.0 |  | 20.0 | +1.2 | 예 |
| E1 | 일반 서버 복사 9곳 | quic-go | Germany West Central | ed25519 |  |  | 0 | 1 |  | 200 | 200 | 21.1 | 21.8 | 26.0 |  | 20.0 | +1.1 | 예 |
| E1 | 일반 서버 복사 9곳 | quic-go | Japan East | ed25519 |  |  | 0 | 1 |  | 200 | 200 | 21.1 | 21.4 | 22.7 |  | 20.0 | +1.1 | 예 |
| E1 | 일반 서버 복사 9곳 | quic-go | Korea Central | ed25519 |  |  | 0 | 1 |  | 200 | 200 | 21.1 | 21.5 | 22.2 |  | 20.0 | +1.1 | 예 |
| E1 | 일반 서버 복사 9곳 | quic-go | North Europe | ed25519 |  |  | 0 | 1 |  | 200 | 200 | 21.1 | 21.4 | 22.7 |  | 20.0 | +1.1 | 예 |
| E1 | 일반 서버 복사 9곳 | quic-go | Southeast Asia | ed25519 |  |  | 0 | 1 |  | 200 | 200 | 21.1 | 21.5 | 21.9 |  | 20.0 | +1.1 | 예 |
| E1 | 일반 서버 복사 9곳 | quic-go | West US 2 | ed25519 |  |  | 0 | 1 |  | 200 | 200 | 21.1 | 21.4 | 21.8 |  | 20.0 | +1.1 | 예 |
| E1 | 일반 서버 복사 9곳 | quic-go | Canada Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.2 | 21.5 | 21.9 |  | 20.0 | +1.2 | 예 |
| E1 | 일반 서버 복사 9곳 | quic-go | East US | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.2 | 21.4 | 21.6 |  | 20.0 | +1.2 | 예 |
| E1 | 일반 서버 복사 9곳 | quic-go | France Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.2 | 21.4 | 23.0 |  | 20.0 | +1.2 | 예 |
| E1 | 일반 서버 복사 9곳 | quic-go | Germany West Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.2 | 21.7 | 22.1 |  | 20.0 | +1.2 | 예 |
| E1 | 일반 서버 복사 9곳 | quic-go | Japan East | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.2 | 21.5 | 22.4 |  | 20.0 | +1.2 | 예 |
| E1 | 일반 서버 복사 9곳 | quic-go | Korea Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.2 | 21.5 | 21.6 |  | 20.0 | +1.2 | 예 |
| E1 | 일반 서버 복사 9곳 | quic-go | North Europe | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.2 | 21.4 | 21.8 |  | 20.0 | +1.2 | 예 |
| E1 | 일반 서버 복사 9곳 | quic-go | Southeast Asia | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.2 | 21.5 | 23.0 |  | 20.0 | +1.2 | 예 |
| E1 | 일반 서버 복사 9곳 | quic-go | West US 2 | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.2 | 21.5 | 21.8 |  | 20.0 | +1.2 | 예 |
| E1 | 일반 서버 복사 9곳 | quic-go | Canada Central | rsa |  |  | 0 | 1 |  | 200 | 200 | 21.8 | 22.1 | 22.5 |  | 20.0 | +1.8 | 예 |
| E1 | 일반 서버 복사 9곳 | quic-go | East US | rsa |  |  | 0 | 1 |  | 200 | 200 | 21.8 | 22.1 | 22.7 |  | 20.0 | +1.8 | 예 |
| E1 | 일반 서버 복사 9곳 | quic-go | France Central | rsa |  |  | 0 | 1 |  | 200 | 200 | 21.8 | 22.2 | 22.3 |  | 20.0 | +1.8 | 예 |
| E1 | 일반 서버 복사 9곳 | quic-go | Germany West Central | rsa |  |  | 0 | 1 |  | 200 | 200 | 21.8 | 22.1 | 22.3 |  | 20.0 | +1.8 | 예 |
| E1 | 일반 서버 복사 9곳 | quic-go | Japan East | rsa |  |  | 0 | 1 |  | 200 | 200 | 21.8 | 22.2 | 22.4 |  | 20.0 | +1.8 | 예 |
| E1 | 일반 서버 복사 9곳 | quic-go | Korea Central | rsa |  |  | 0 | 1 |  | 200 | 200 | 21.8 | 22.2 | 24.4 |  | 20.0 | +1.8 | 예 |
| E1 | 일반 서버 복사 9곳 | quic-go | North Europe | rsa |  |  | 0 | 1 |  | 200 | 200 | 21.8 | 22.1 | 22.3 |  | 20.0 | +1.8 | 예 |
| E1 | 일반 서버 복사 9곳 | quic-go | Southeast Asia | rsa |  |  | 0 | 1 |  | 200 | 200 | 21.8 | 22.1 | 22.4 |  | 20.0 | +1.8 | 예 |
| E1 | 일반 서버 복사 9곳 | quic-go | West US 2 | rsa |  |  | 0 | 1 |  | 200 | 200 | 21.8 | 22.1 | 22.8 |  | 20.0 | +1.8 | 예 |
| E1 | 일반 서버 복사 9곳 | quiche | Canada Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.0 | 21.2 | 22.1 |  | 20.0 | +1.0 | 예 |
| E1 | 일반 서버 복사 9곳 | quiche | East US | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.0 | 21.2 | 21.6 |  | 20.0 | +1.0 | 예 |
| E1 | 일반 서버 복사 9곳 | quiche | France Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 20.9 | 21.1 | 21.4 |  | 20.0 | +0.9 | 예 |
| E1 | 일반 서버 복사 9곳 | quiche | Germany West Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.0 | 21.2 | 22.1 |  | 20.0 | +1.0 | 예 |
| E1 | 일반 서버 복사 9곳 | quiche | Japan East | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.0 | 21.2 | 21.6 |  | 20.0 | +1.0 | 예 |
| E1 | 일반 서버 복사 9곳 | quiche | Korea Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.0 | 21.2 | 21.4 |  | 20.0 | +1.0 | 예 |
| E1 | 일반 서버 복사 9곳 | quiche | North Europe | p256 |  |  | 0 | 1 |  | 200 | 200 | 20.9 | 21.2 | 22.3 |  | 20.0 | +0.9 | 예 |
| E1 | 일반 서버 복사 9곳 | quiche | Southeast Asia | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.0 | 21.2 | 21.7 |  | 20.0 | +1.0 | 예 |
| E1 | 일반 서버 복사 9곳 | quiche | West US 2 | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.0 | 21.2 | 21.5 |  | 20.0 | +1.0 | 예 |
| E1 | 일반 서버 복사 9곳 | s2n-quic | Canada Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.8 | 22.0 | 24.1 |  | 20.0 | +1.8 | 예 |
| E1 | 일반 서버 복사 9곳 | s2n-quic | East US | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.8 | 22.0 | 22.2 |  | 20.0 | +1.8 | 예 |
| E1 | 일반 서버 복사 9곳 | s2n-quic | France Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.8 | 22.0 | 22.4 |  | 20.0 | +1.8 | 예 |
| E1 | 일반 서버 복사 9곳 | s2n-quic | Germany West Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.8 | 22.0 | 22.4 |  | 20.0 | +1.8 | 예 |
| E1 | 일반 서버 복사 9곳 | s2n-quic | Japan East | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.8 | 22.0 | 24.0 |  | 20.0 | +1.8 | 예 |
| E1 | 일반 서버 복사 9곳 | s2n-quic | Korea Central | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.8 | 22.0 | 22.9 |  | 20.0 | +1.8 | 예 |
| E1 | 일반 서버 복사 9곳 | s2n-quic | North Europe | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.8 | 22.0 | 22.1 |  | 20.0 | +1.8 | 예 |
| E1 | 일반 서버 복사 9곳 | s2n-quic | Southeast Asia | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.8 | 22.0 | 23.2 |  | 20.0 | +1.8 | 예 |
| E1 | 일반 서버 복사 9곳 | s2n-quic | West US 2 | p256 |  |  | 0 | 1 |  | 200 | 200 | 21.8 | 22.0 | 23.9 |  | 20.0 | +1.8 | 예 |
| E1 | 일반 서버 복사 9곳 | s2n-quic | Canada Central | rsa |  |  | 0 | 1 |  | 200 | 200 | 22.1 | 22.3 | 22.5 |  | 20.0 | +2.1 | 예 |
| E1 | 일반 서버 복사 9곳 | s2n-quic | East US | rsa |  |  | 0 | 1 |  | 200 | 200 | 22.1 | 22.3 | 23.3 |  | 20.0 | +2.1 | 예 |
| E1 | 일반 서버 복사 9곳 | s2n-quic | France Central | rsa |  |  | 0 | 1 |  | 200 | 200 | 22.0 | 22.3 | 22.7 |  | 20.0 | +2.0 | 예 |
| E1 | 일반 서버 복사 9곳 | s2n-quic | Germany West Central | rsa |  |  | 0 | 1 |  | 200 | 200 | 22.1 | 22.3 | 24.2 |  | 20.0 | +2.1 | 예 |
| E1 | 일반 서버 복사 9곳 | s2n-quic | Japan East | rsa |  |  | 0 | 1 |  | 200 | 200 | 22.1 | 22.3 | 23.7 |  | 20.0 | +2.1 | 예 |
| E1 | 일반 서버 복사 9곳 | s2n-quic | Korea Central | rsa |  |  | 0 | 1 |  | 200 | 200 | 22.0 | 22.3 | 22.5 |  | 20.0 | +2.0 | 예 |
| E1 | 일반 서버 복사 9곳 | s2n-quic | North Europe | rsa |  |  | 0 | 1 |  | 200 | 200 | 22.1 | 22.4 | 24.5 |  | 20.0 | +2.1 | 예 |
| E1 | 일반 서버 복사 9곳 | s2n-quic | Southeast Asia | rsa |  |  | 0 | 1 |  | 200 | 200 | 22.1 | 22.3 | 23.1 |  | 20.0 | +2.1 | 예 |
| E1 | 일반 서버 복사 9곳 | s2n-quic | West US 2 | rsa |  |  | 0 | 1 |  | 200 | 200 | 22.1 | 22.3 | 23.4 |  | 20.0 | +2.1 | 예 |

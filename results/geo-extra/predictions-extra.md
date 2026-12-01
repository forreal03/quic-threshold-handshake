# 추가 측정의 예측 (측정 전에 계산, 2026-12-02)

## 1. L 민감도 (계산)

| L | 사용자 위치 | 일반 서버 | 쪼갬 t=3 | 줄어든 시간 | 줄어든 비율 |
|---|---|---|---|---|---|
| 5 | Canada Central | 5.0 | 69.0 | -64.0 | -1280.0% |
| 5 | Germany West Central | 102.0 | 31.5 | 70.5 | 69.1% |
| 5 | Southeast Asia | 227.5 | 77.0 | 150.5 | 66.2% |
| 20 | Canada Central | 20.0 | 84.0 | -64.0 | -320.0% |
| 20 | Germany West Central | 117.0 | 46.5 | 70.5 | 60.3% |
| 20 | Southeast Asia | 242.5 | 92.0 | 150.5 | 62.1% |
| 50 | Canada Central | 50.0 | 114.0 | -64.0 | -128.0% |
| 50 | Germany West Central | 147.0 | 76.5 | 70.5 | 48.0% |
| 50 | Southeast Asia | 272.5 | 122.0 | 150.5 | 55.2% |
| 100 | Canada Central | 100.0 | 164.0 | -64.0 | -64.0% |
| 100 | Germany West Central | 197.0 | 126.5 | 70.5 | 35.8% |
| 100 | Southeast Asia | 322.5 | 172.0 | 150.5 | 46.7% |

줄어든 시간은 L과 무관하다(L이 양쪽에 같이 들어간다). 비율은 L이 클수록 작아진다.

## 2. E1 여유 signer 1곳(hedge4), 사용자 위치별 (계산)

| 위치 | 3번째 signer | 4번째 signer | 계산 연결 시간 (fastest와 같다) |
|---|---|---|---|
| East US | 72.0 | 72.0 | 92.0 |
| West US 2 | 72.0 | 100.5 | 92.0 |
| Canada Central | 64.0 | 76.5 | 84.0 |
| North Europe | 26.5 | 72.0 | 46.5 |
| Germany West Central | 26.5 | 94.0 | 46.5 |
| France Central | 19.5 | 87.5 | 39.5 |
| Japan East | 72.0 | 100.5 | 92.0 |
| Korea Central | 68.0 | 124.0 | 88.0 |
| Southeast Asia | 72.0 | 162.0 | 92.0 |

예측: 중앙값이 fastest보다 0.4~0.5 ms 길다(E3 손실 0%의 Germany West Central 0.4, Southeast Asia 0.5 ms와 같은 크기). 아홉 위치 모두 +0.3~+1.0 ms 안.

## 3. E3 추가 위치, 손실 1% (이전 단계의 어림 규칙, 계산)

규칙: 가장 낮은 p99는 min(4번째 signer 왕복, 2 x 3번째 + 27 ms) (서명 지연). 연결 p99는 여기에 L=20을 더한다. 여유 0곳(fastest)은 2 x 3번째 + 27 ms에 가깝다고 본다.

| 위치 | 3번째 | 4번째 | 여유 0곳 p99 예측 | 여유 1곳 p99 예측 | 줄어듦 예측 |
|---|---|---|---|---|---|
| Japan East | 72.0 | 100.5 | 191.0 | 120.5 | +70.5 |
| France Central | 19.5 | 87.5 | 86.0 | 86.0 | +0.0 |
| Germany West Central | 26.5 | 94.0 | 100.0 | 100.0 | +0.0 |
| Southeast Asia | 72.0 | 162.0 | 191.0 | 182.0 | +9.0 |

(Germany West Central과 Southeast Asia는 이미 측정한 값(손실 1%: 103.4 → 104.4 ms, 194.1 → 185.0 ms)과 규칙을 대조하려고 넣었다.)

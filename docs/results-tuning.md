# 서명 다듬기 (threshold RSA와 FROST)

이 문서는 서명 단계를 다듬는 선택 옵션과, 그 옵션을 측정한 결과를 적는다. 무엇을 채택할지는 정하지 않는다. 옵션마다 얻는 것과 잃는 것을 나란히 적는다.

## 주인의 결정

주인이 threshold RSA의 다듬은 구성으로 **OpenSSL 상수 시간 거듭제곱에 블라인딩을 유지하는 조합(`openssl`)** 을 정했다.

| 항목 | 다듬기 전(`base`) | 채택한 조합(`openssl`) | 차이 |
| --- | --- | --- | --- |
| c (ms) | 5.66 | 4.12 | −1.54 |
| 연결 시간 (ms) | 81.18 | 79.71 | −1.47 |
| 서명당 signer CPU (ms) | 15.80 | 11.11 | −4.69 |

- 값은 세 위치 평균이고 위치마다 200회씩 측정했다. 아래 "threshold RSA 여섯 조합" 표에 모든 조합의 값을 그대로 남겼다.
- **채택하지 않은 조합.** 블라인딩을 끄는 조합(`noblind`, `openssl-noblind`, `vartime-noblind`)은 c를 2.3~3.3 ms 더 줄인다. 그러나 블라인딩을 끄면 응답 시간으로 조각을 추측하는 공격에 대한 보호를 잃는다. 이 보호를 잃는 값으로는 채택하지 않았다.
- **`vartime` 조합.** 지수에 대해 상수 시간이 아니어서 채택하지 않았다. 표에는 남긴다.
- **기본 동작은 그대로다.** 옵션의 기본값은 바꾸지 않았다. 옵션을 주지 않아도 계산 결과는 같다. restructure 전에는 `qth-signer`가 옵션 없이도 다듬은 코드 경로를 탔다. 지금은 옵션을 주지 않으면 CIRCL의 서명을 탄다(아래 "기본 동작이 그대로인 것을 확인한 방법" 참고). 채택한 조합은 아래 방법으로 켠다.
- 멈춘 signer 피하기(`-avoid-misses`, `-avoid-delay-factor`)의 값은 아직 정하지 않았다. 측정값은 아래 "멈춘 signer 피하기" 절에 있고, 주인이 정한다.

### 채택한 조합을 켜는 방법

1. signer를 cgo와 빌드 태그로 빌드한다. C 컴파일러와 OpenSSL 헤더가 필요하다.
   ```
   (cd src && CGO_ENABLED=1 go build -tags opensslexp -o <폴더>/qth-signer ./cmd/signer)
   ```
   `experiments/local/build_tuning.sh`가 `bin-tuning/`에 이 빌드를 한다.
2. signer를 `-rsa-exp openssl`로 실행한다. 블라인딩은 기본이 켜짐이라 따로 줄 옵션이 없다. `-rsa-blinding=false`를 주지 않는다.
   ```
   qth-signer ... -rsa-exp openssl
   ```
   `run_local.py sign`에서는 `--signer-flags='-rsa-exp openssl'`로 넘긴다.
3. 실행하는 곳에 `libcrypto.so.3`이 있어야 한다. 태그 없이 빌드한 signer에 `-rsa-exp openssl`을 주면 오류로 끝난다. 태그 없는 빌드는 cgo가 필요 없다.

## 무엇을 측정했고 무엇을 못 했나

| 묶음 | 상태 |
| --- | --- |
| Go 벤치마크(0단계 시간 분해) | 끝냈다 |
| threshold RSA 여섯 조합과 다듬기 전 프로그램 | 세 위치 모두, 조건마다 200회 측정했다 |
| FROST 세 정책 | 위치마다 1,000회씩 세 번 되풀이했다. 단 Southeast Asia의 2번째 되풀이는 다섯 번 모두 방해받아 따로 두었고, 이 위치의 깨끗한 값은 2번이다 |
| 멈춘 signer 피하기(E5 조건) | 위치마다 2번 되풀이했다. 깨끗한 값은 일부이고, 나머지는 방해받아 따로 두었다 |
| signer 왕복 0 ms에서의 시간 분해(`decomp`) | 끝냈다 |

- 방해 판정 기준은 geo 측정과 같다. 연속 5초 평균이 다른 사용자의 CPU 0.8코어를 넘으면 방해받았다고 본다. 그 기준은 바꾸지 않았다.
- 도구에는 방해받은 작업을 다시 측정하는 횟수의 상한(`--max-remeasure`, 기본 2)을 넣었다. 상한에 닿으면 마지막 결과를 지우지 않고 `DISTURBED.json`을 붙여 남긴다. 이 상한은 첫 측정을 시작한 뒤에 넣었다. 그래서 Southeast Asia의 FROST 2번째 되풀이는 상한보다 많은 다섯 번을 시도했고, 마지막 시도를 같은 방식으로 남겼다. 여섯 번째 시도는 중간에 멈춰 `stopped6/`에 두었다. 쓰지 않는다.
- 측정은 세 번에 나눠서 했다. 처음에는 다른 사용자의 `python` 프로세스가 CPU를 쓰는 동안 FROST가 방해받았다. 두 번째 측정(멈춘 signer 피하기와 `decomp`)은 작업마다 다른 사용자의 작업이 가라앉기를 기다렸다. 가장 길게 기다린 작업은 2시간 반이었다. 그중 일부는 방해받아 따로 두었다. 마지막으로 FROST 나머지 다섯 작업을 돌렸고 모두 첫 시도에 깨끗했다.
- 방해받은 값은 코어 수와 함께 따로 표로 적었고, 깨끗한 값과 섞어 평균하지 않았다.

## 출발점

- E1(quic-go, 사용자 위치 9곳)에서 측정한 연결 시간 평균은 일반 서버 122.9 ms, FROST 3/9 77.0 ms, threshold RSA 3/9 81.9 ms였다.
- c는 서명 지연의 중앙값에서 t번째로 가까운 signer까지의 왕복 시간을 뺀 값이다. E1에서 FROST는 0.8 ms, threshold RSA는 5.7 ms였다.
- 이 문서의 표는 위치 세 곳(Southeast Asia, Germany West Central, Canada Central)의 평균이다. E1의 아홉 곳 평균과 값이 다르다. 이 세 곳에서 일반 서버는 측정하지 않았다. 그래서 일반 서버와의 비교는 하지 않는다.

## 0단계: 5.7 ms는 어디서 나오나

### Go 벤치마크 (signer 조각과 coordinator 단계)

CPU 한 개에 묶고(`taskset`, `GOMAXPROCS=1`) 5번 되풀이한 중앙값이다. 단위는 ms다. 5번의 최소와 최대 차이는 0.01 ms 안이다. 다른 측정이 없을 때 돌렸다.

| 단계 | 구성 | 시간 |
| --- | --- | --- |
| signer 조각 | CIRCL, 블라인딩 켬 | 3.642 |
| signer 조각 | CIRCL, 블라인딩 끔 | 1.834 |
| signer 조각 | OpenSSL 상수 시간, 블라인딩 켬 | 2.425 |
| signer 조각 | OpenSSL 상수 시간, 블라인딩 끔 | 1.168 |
| signer 조각 | OpenSSL `vartime`, 블라인딩 켬 | 2.225 |
| signer 조각 | OpenSSL `vartime`, 블라인딩 끔 | 1.056 |
| coordinator | 채우기(pad) | 0.0007 |
| coordinator | 조각 풀기 | 0.0002 |
| coordinator | 합치기 | 0.221 |
| coordinator | 최종 검증(`VerifyPSS`) | 0.018 |
| FROST | commitment 만들기 | 0.054 |
| FROST | 조각 계산 | 0.108 |
| FROST | 합치기 | 0.091 |
| FROST | 검증 | 0.027 |

- 블라인딩을 켠 조각은 끈 조각의 1.99배다. 큰 거듭제곱이 2번이라서다. 이것은 CIRCL 소스에서 읽은 구조와 맞는다.
- 합치기(0.221 ms)와 검증(0.018 ms)은 1 ms보다 훨씬 작다. 그래서 합치기를 줄이는 변경은 하지 않았다.
- FROST의 signer 쪽 계산(commitment 0.054 ms, 조각 0.108 ms)은 RSA 조각보다 한 단위 이상 작다. FROST의 c가 0.8 ms인 것과 맞는다.

### 연결 중에 측정한 시간 분해 (다듬기 전 상태, 블라인딩 켬, 거듭제곱 `go`)

`base` 조합의 세 위치 평균이고, 단위는 ms다.

| 항목 | 값 | 출처 |
| --- | --- | --- |
| c | 5.66 | 서명 지연 중앙값 − t번째 signer 왕복 |
| 조각 계산 | 4.91 | signer가 보고한 `compute_ns`의 중앙값 |
| 라운드 밖(채우기, 합치기, 검증) | 0.42 | 서명 전체 − 요청 라운드 길이 |
| 나머지 | 0.33 | c에서 위 둘을 뺀 값이다. 계산값이다 |

- 벤치마크의 조각 3.64 ms보다 연결 중에 signer가 보고한 4.91 ms가 1.27 ms 크다. 왕복을 0 ms로 한 측정(아래)에서는 signer가 보고한 값이 3.67 ms로 벤치마크와 같다. 그래서 차이는 계산이 아니라 연결 조건에서 온다. 원인은 확인하지 못했다.
- 라운드 밖 0.42 ms는 벤치마크의 합치기와 검증(0.24 ms)보다 0.18 ms 크다. 왕복 0 ms 측정에서는 0.30 ms였다. 이것도 설명하지 못했다.

## threshold RSA 여섯 조합

각 위치에서 조건마다 200회, 모두 성공했다. 세 위치의 중앙값을 평균했다. 단위는 ms다. `old-bin`은 다듬기 전에 빌드한 `bin/`의 프로그램이다.

| 조합 | 블라인딩 | 거듭제곱 | 연결 시간 | 서명 지연 | c | 조각 계산(보고) | 서명당 signer CPU |
| --- | --- | --- | --- | --- | --- | --- | --- |
| old-bin | 켬 | Go | 81.23 | 59.84 | 5.67 | 4.90 | 측정하지 않음 |
| base | 켬 | Go | 81.18 | 59.83 | 5.66 | 4.91 | 15.80 |
| noblind | 끔 | Go | 78.93 | 57.54 | 3.37 | 2.57 | 8.82 |
| openssl | 켬 | OpenSSL 상수 시간 | 79.71 | 58.28 | 4.12 | 3.34 | 11.11 |
| openssl-noblind | 끔 | OpenSSL 상수 시간 | 78.09 | 56.67 | 2.51 | 1.72 | 6.33 |
| vartime | 켬 | OpenSSL `vartime` | 79.44 | 58.02 | 3.85 | 3.08 | 10.40 |
| vartime-noblind | 끔 | OpenSSL `vartime` | 77.91 | 56.56 | 2.40 | 1.59 | 5.89 |

- 서명당 signer CPU는 signer 아홉 프로세스가 준비된 뒤부터 쓴 사용자와 시스템 CPU 시간의 합을 서명 수로 나눈 값이다. 서명 한 번에 조각 3개를 계산하므로 조각 하나당은 `base`에서 5.27 ms다. signer 프로세스의 QUIC 처리가 들어 있어서 조각 계산(4.91 ms)보다 크다.
- 연결 시간의 위치별 값과 99번째 백분위수(p99)는 `results/geo/tuning/tables/rsa_by_location.csv`에 있다.

조합마다 `base`와의 차이다. 단위는 ms다.

| 조합 | 연결 시간 | c | 서명당 signer CPU |
| --- | --- | --- | --- |
| noblind | −2.25 | −2.29 | −6.98 |
| openssl | −1.47 | −1.54 | −4.69 |
| openssl-noblind | −3.09 | −3.15 | −9.47 |
| vartime | −1.74 | −1.81 | −5.40 |
| vartime-noblind | −3.27 | −3.26 | −9.91 |

- 연결 시간이 줄어드는 양은 c가 줄어드는 양과 거의 같다(차이 0.01~0.07 ms). 서명 외의 구간은 바뀌지 않았다.
- `base`와 `old-bin`은 연결 시간 0.05 ms, c 0.01 ms 차이다. 옵션을 주지 않은 새 프로그램은 다듬기 전과 같은 결과를 낸다.
- 상수 시간의 비용은 블라인딩 켬에서 c가 0.27 ms(4.12 대 3.85), 블라인딩 끔에서 0.11 ms(2.51 대 2.40)다. 벤치마크에서는 각각 0.20 ms, 0.11 ms였다.
- 가장 빠른 조합(`vartime-noblind`)도 c가 2.40 ms다. E1에서 FROST의 c가 0.8 ms였던 것에 닿지 못한다.
- 예상과 다른 것: 거듭제곱을 OpenSSL로 바꾼 이득이 작다. 블라인딩 끔에서 Go 조각이 1.83 ms, OpenSSL 상수 시간이 1.17 ms(벤치마크)로 0.67 ms 줄고, 연결 중 c는 3.37에서 2.51로 0.86 ms 줄었다. 반면 블라인딩을 끄는 것만으로 2.29 ms가 줄어서, 블라인딩이 가장 큰 항목이다.

## FROST 세 정책

fastest, 곧바로 넓히는 `hedge4`(가장 가까운 t+1곳), 늦게 넓히는 `hedge4d1.5`다. 위치마다 1,000회씩 세 번 되풀이했고(Southeast Asia는 깨끗한 값이 두 번), 모두 성공했다. 연결 시간은 단위가 ms다. 값은 세 위치 값의 평균이고 연결 수는 8,000개다. 되풀이별 p99의 최소와 최대는 위치마다 되풀이 사이의 흩어짐을 보인다.

| 정책 | 손실(%) | 연결 시간 중앙값 | p99 | 되풀이별 p99 최소 | 최대 | 서명당 조각 계산 수 | 넓힌 비율 | 서명당 signer CPU |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| fastest | 0 | 76.45 | 80.68 | 79.95 | 80.71 | 3.00 | 0 | 2.18 |
| hedge4 | 0 | 76.85 | 81.52 | 81.44 | 81.64 | 12.00 | 0 | 4.81 |
| hedge4d1.5 | 0 | 76.44 | 80.70 | 79.97 | 80.88 | 3.00 | 0 | 2.18 |
| fastest | 1 | 76.48 | 158.57 | 158.14 | 158.86 | 3.00 | 0 | 2.20 |
| hedge4 | 1 | 76.86 | 129.37 | 129.11 | 129.69 | 12.00 | 0 | 4.82 |
| hedge4d1.5 | 1 | 76.44 | 158.44 | 158.11 | 158.67 | 3.29 | 0.032 | 2.30 |
| fastest | 2 | 76.50 | 159.84 | 159.18 | 161.17 | 3.00 | 0 | 2.21 |
| hedge4 | 2 | 76.89 | 130.66 | 130.23 | 131.13 | 12.00 | 0 | 4.84 |
| hedge4d1.5 | 2 | 76.45 | 159.21 | 158.90 | 160.52 | 3.56 | 0.062 | 2.42 |

- 손실은 signer와의 연결에 건 값이다.
- `hedge4`의 서명당 조각 계산 수가 12인 것은 서명 세션 4개가 각각 3곳을 부르기 때문이다.
- 손실 0%에서는 세 정책의 연결 시간 중앙값이 0.4 ms 안에서 같다.
- 예상과 다른 것 하나: 손실 1%와 2%에서 `hedge4d1.5`의 p99(158.4, 159.2)가 fastest(158.6, 159.8)와 같다. 늦게 넓혀서 꼬리를 줄이리라 기대했지만 줄지 않았다. 넓힌 비율은 3.2%와 6.2%였다. 되풀이가 세 번이고 최소와 최대가 1~2 ms 안이라 측정의 흩어짐이 원인은 아니다. 이유는 조사하지 못했다.
- 예상과 다른 것 둘: 곧바로 넓히는 `hedge4`가 p99를 줄이는 정도가 위치마다 크게 다르다. 손실 1%에서 fastest와 `hedge4`의 p99는 Canada Central이 178.2 대 99.1 ms, Southeast Asia가 194.1 대 185.0 ms, Germany West Central이 103.4 대 104.0 ms다. Germany West Central은 줄지 않았다. 이 차이의 원인도 조사하지 못했다. `hedge4`는 조각 계산 4배, signer CPU 2.2배를 대가로 한다.
- 위치별 값은 `results/geo/tuning/tables/frost_by_location.csv`에 있다.

### 방해받은 값 (깨끗한 값과 섞지 않았다)

Southeast Asia의 2번째 되풀이는 다섯 번 시도했고 모두 방해받았다. 아래는 마지막(다섯 번째) 시도다. 방해의 크기는 그 시도에서 다른 사용자가 쓴 CPU의 5초 평균 중 가장 큰 값이다.

| 정책 | 손실(%) | 연결 시간 중앙값 | p99 | 방해(코어) |
| --- | --- | --- | --- | --- |
| fastest | 0 | 93.85 | 97.29 | 2.88 |
| hedge4 | 0 | 94.37 | 98.20 | 2.88 |
| hedge4d1.5 | 0 | 93.89 | 97.49 | 2.88 |
| fastest | 1 | 93.87 | 193.83 | 2.88 |
| hedge4 | 1 | 94.39 | 184.29 | 2.88 |
| hedge4d1.5 | 1 | 93.86 | 193.79 | 2.88 |
| fastest | 2 | 93.89 | 194.24 | 2.88 |
| hedge4 | 2 | 94.40 | 184.71 | 2.88 |
| hedge4d1.5 | 2 | 93.89 | 194.08 | 2.88 |

- 다섯 시도의 방해는 21.25, 17.29, 17.73, 2.91, 2.88코어였다.
- 같은 위치의 깨끗한 값(두 번의 평균)은 연결 시간 중앙값이 94.3~94.8 ms, p99가 손실 1%에서 fastest 194.10, `hedge4` 185.02, `hedge4d1.5` 194.16이다. 방해받은 값과 차이가 중앙값에서 0.5 ms, p99에서 0.8 ms 안이다. 방해가 이 측정에서는 값을 크게 바꾸지 않았다. 그래도 이 값은 깨끗한 값으로 세지 않는다.
- Germany West Central의 1번째 되풀이는 첫 시도가 방해받아(1.16코어) 두 번째 시도의 깨끗한 값을 썼다. threshold RSA의 `noblind`(Southeast Asia)도 첫 시도가 0.864코어로 방해받아 두 번째 시도(0.74코어)를 썼다. 방해받은 시도는 `disturbed1/`에 있다.

## 멈춘 signer 피하기 (E5 조건)

측정 시작 15초 뒤에 가장 가까운 signer를 멈춘다. 연결은 초당 20개, 위치마다 800개를 목표로 한다. 멈춘 뒤의 연결은 위치마다 약 500개다(되풀이 하나). 옵션을 켠 것은 `-avoid-misses 2 -avoid-delay-factor 3.0`이다. 아래 값은 멈춘 뒤에 시작한 연결만 센다. 단위는 ms다.

방해받지 않은 값(위치마다 되풀이 하나)이다. Canada Central은 옵션을 끈 조건이 두 번 모두 방해받아, 옵션을 켠 깨끗한 값만 있다.

| 위치 | 서명 방식 | 정책 | 옵션 | 멈춘 뒤 성공 | 중앙값 | p99 | 구제 | 다시 시작 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Germany West Central | FROST | fastest | 끔 | 0/503 | | | | |
| Germany West Central | FROST | fastest | 켬 | 503/503 | 115.8 | 120.4 | 0 | 2 |
| Germany West Central | FROST | hedge4d1.5 | 끔 | 503/503 | 158.2 | 163.2 | | |
| Germany West Central | FROST | hedge4d1.5 | 켬 | 503/503 | 115.8 | 120.2 | 0 | 0 |
| Germany West Central | FROST | hedge4(참고) | 끔 | 503/503 | 115.8 | 120.4 | | |
| Germany West Central | RSA | fastest | 끔 | 0/503 | | | | |
| Germany West Central | RSA | fastest | 켬 | 503/503 | 119.4 | 121.2 | 2 | 0 |
| Germany West Central | RSA | first(참고) | 끔 | 503/503 | 119.2 | 120.1 | | |
| Southeast Asia | FROST | fastest | 끔 | 0/503 | | | | |
| Southeast Asia | FROST | fastest | 켬 | 503/503 | 183.7 | 188.1 | 0 | 2 |
| Southeast Asia | FROST | hedge4d1.5 | 끔 | 503/503 | 294.4 | 299.5 | | |
| Southeast Asia | FROST | hedge4d1.5 | 켬 | 503/503 | 183.7 | 188.4 | 0 | 0 |
| Southeast Asia | FROST | hedge4(참고) | 끔 | 503/503 | 183.7 | 188.3 | | |
| Southeast Asia | RSA | fastest | 끔 | 0/504 | | | | |
| Southeast Asia | RSA | fastest | 켬 | 504/504 | 187.3 | 189.2 | 2 | 0 |
| Southeast Asia | RSA | first(참고) | 끔 | 504/504 | 187.4 | 188.7 | | |
| Canada Central | FROST | fastest | 켬 | 503/503 | 98.3 | 102.5 | 0 | 1 |
| Canada Central | FROST | hedge4d1.5 | 켬 | 503/503 | 98.4 | 102.7 | 0 | 0 |
| Canada Central | RSA | fastest | 켬 | 503/503 | 101.8 | 103.5 | 2 | 0 |

- "구제"는 threshold RSA에서 늦은 signer 대신 한 곳을 더 불러 서명을 건진 횟수다. "다시 시작"은 FROST에서 멈춘 signer를 빼고 서명을 처음부터 다시 한 횟수다. 둘 다 멈춘 뒤 한 위치의 되풀이 전체에서 센 값이다.
- 옵션을 끈 fastest는 멈춘 signer를 계속 골라서 멈춘 뒤의 연결이 모두 실패했다. FROST와 RSA 모두 마찬가지다. 마지막 실패는 멈춘 뒤 25초 근처였다. 측정이 끝날 때까지 실패했다는 뜻이다.
- 옵션을 켠 fastest는 멈춘 뒤 모두 성공했고, 중앙값과 p99가 같은 위치에서 곧바로 넓히는 `hedge4`(FROST)나 `first`(RSA)와 1 ms 안으로 같다. 이 정책들은 서명 요청을 처음부터 더 많이 보낸다. 옵션을 켠 fastest는 처음에는 3곳만 부른다.
- 옵션을 끈 늦게 넓히는 `hedge4d1.5`도 모두 성공했지만, 중앙값이 옵션을 켠 것보다 크다(Germany West Central 158.2 대 115.8, Southeast Asia 294.4 대 183.7). 멈춘 signer를 계속 골라서 매번 넓히기를 기다리기 때문으로 보이지만, 이 이유를 따로 확인하지는 않았다.
- 멈춘 직후의 비용은 연결 한두 개가 더 느린 것으로 나타난다. 옵션을 켠 FROST fastest에서 멈춘 뒤 가장 느린 연결은 Germany West Central 143 ms(중앙값 115.8), Southeast Asia 256 ms(중앙값 183.7), Canada Central 163 ms(중앙값 98.3)였다. 이런 연결은 위치마다 한두 개다. threshold RSA는 가장 느린 연결이 Germany West Central 140 ms, Southeast Asia 207 ms, Canada Central 122 ms였다.
- 멈추기 전에는 옵션을 켠 것과 끈 것의 중앙값이 같다(예: Germany West Central FROST fastest 48.3 대 48.2 ms). 옵션이 평소 연결 시간을 바꾸지 않는다.

### 방해받은 값 (깨끗한 값과 섞지 않았다)

방해받은 값은 `results/geo/tuning/tables/avoid_disturbed.csv`에 방해의 크기(코어 수)와 함께 있다. 같은 조건의 깨끗한 값과 비교하면 모두 1 ms 안으로 같고 결론이 같다. 예를 들어 Canada Central에서 옵션을 끈 FROST `hedge4`는 방해받은 값이 98.3 ms(방해 28.14코어)이고, 옵션을 켠 깨끗한 값은 98.3 ms다. 옵션을 끈 Canada Central 조건은 방해받은 값만 있다. 이 값에서도 fastest는 0/1006으로 멈춘 뒤 모두 실패했다.

## signer 왕복 0 ms에서의 시간 분해

signer 아홉 곳의 왕복을 0 ms로 하고 서명만 500번 돌렸다(`sign bench`). 단위는 ms다. 값은 중앙값이다.

| 조건 | 서명 지연 | 라운드 밖 | 조각 계산(signer 보고) | 가장 늦은 응답의 왕복 | 그 응답의 계산 | 전송(왕복−계산) |
| --- | --- | --- | --- | --- | --- | --- |
| FROST | 0.603 | 0.179 | 0.170 | 0.397 | 0.272 | 0.125 |
| RSA base | 4.431 | 0.297 | 3.671 | 4.049 | 3.931 | 0.117 |
| RSA noblind | 2.698 | 0.278 | 2.012 | 2.376 | 2.246 | 0.130 |
| RSA openssl | 3.015 | 0.259 | 2.406 | 2.747 | 2.618 | 0.129 |
| RSA openssl-noblind | 2.325 | 0.355 | 1.625 | 1.870 | 1.710 | 0.160 |
| RSA vartime | 2.949 | 0.284 | 2.221 | 2.662 | 2.526 | 0.136 |
| RSA vartime-noblind | 2.156 | 0.339 | 1.526 | 1.777 | 1.637 | 0.140 |

- 이 조건에서 조각 계산(RSA base 3.671 ms)이 벤치마크의 조각 3.642 ms와 같다. 연결 조건에서 측정한 4.91 ms보다 1.2 ms 작다. 같은 프로그램이 같은 조각을 계산하므로 차이는 계산이 아니라 실행 조건에서 온다. 연결 조건과 다른 점은 signer의 왕복 시간, 서버·client·netproxy의 CPU 사용, 신호가 오가는 간격이다. 어느 것이 원인인지는 확인하지 않았다.
- 서명 지연에서 조각 계산을 뺀 나머지(0.76 ms, RSA base)는 라운드 밖 0.30 ms와 전송 0.12 ms를 더해도 0.34 ms가 남는다. 이것은 계산값이고 설명하지 못했다.

## 각 옵션이 잃는 것

옵션은 모두 기본이 꺼짐이다. 옵션을 주지 않으면 결과는 기존과 같다. `qth-signer`가 옵션 없이 타는 코드 경로(restructure 전과 지금)는 "기본 동작이 그대로인 것을 확인한 방법"에 적었다.

| 옵션 | 얻는 것(c, 연결 시간) | 잃는 것 |
| --- | --- | --- |
| 블라인딩 끄기 | c −2.29 ms, 연결 시간 −2.25 ms, 서명당 signer CPU −6.98 ms | 아래 설명 |
| OpenSSL 상수 시간 | c −1.54 ms, 연결 시간 −1.47 ms | cgo와 `libcrypto` 의존. 아래 설명 |
| OpenSSL `vartime` | c −1.81 ms, 연결 시간 −1.74 ms | cgo와 `libcrypto` 의존. 지수에 대해 상수 시간이 아니다 |
| 블라인딩 끄기 + OpenSSL 상수 시간 | c −3.15 ms, 연결 시간 −3.09 ms | 위의 둘을 합친 것 |
| 블라인딩 끄기 + OpenSSL `vartime` | c −3.26 ms, 연결 시간 −3.27 ms | 위의 둘을 합친 것 |

- **블라인딩 끄기.** 블라인딩은 조각 계산 시간이 입력과 비밀 조각에 따라 달라지는 것을 가린다. 끄면 signer의 응답 시간을 재는 쪽이 조각에 대한 정보를 얻을 수 있다. 이 저장소는 그 공격이 실제로 가능한지 측정하지 않았다. 블라인딩 끔과 OpenSSL 상수 시간을 함께 쓰면 지수 쪽 시간 변화는 줄어들지만, 이것을 시간 측정으로 검증하지 않았다. OpenSSL이 문서에 적은 동작에 기댄 것이다.
- **OpenSSL 상수 시간과 `vartime`.** Go의 `math/big`은 지수에 대해 상수 시간이 아니다. 기존 코드가 이미 그렇다. `vartime`은 그것과 같은 수준이고 `openssl`은 한 단계 낫다. 상수 시간의 값은 c 0.11~0.27 ms다.
- **cgo 부담.** `-tags opensslexp`로 빌드해야 하고, 빌드에 C 컴파일러와 OpenSSL 헤더가 필요하며, 실행에는 `libcrypto.so.3`이 필요하다. 태그 없이 빌드하면 cgo가 필요 없고 `openssl` 값을 주면 오류로 끝난다. 이 환경에는 헤더가 있어서 관리자 권한 없이 빌드됐다.
- **결과는 같다.** 블라인딩은 조각의 값을 바꾸지 않는다. 다듬은 조각은 어느 조합에서든 CIRCL 조각과 바이트까지 같다(시험으로 확인했다).

### 옵션 (signer, `qth-signer`)

| 옵션 | 기본 | 뜻 |
| --- | --- | --- |
| `-rsa-blinding=false` | 켬 | threshold RSA 조각 계산에서 블라인딩을 끈다 |
| `-rsa-exp openssl` | `go` | 조각의 거듭제곱을 OpenSSL로 한다. 지수 쪽이 상수 시간이다 |
| `-rsa-exp openssl-vartime` | | 같은 OpenSSL이되 상수 시간이 아니다 |
| `-cpu-out <파일>` | 없음 | 종료할 때 signer의 사용자 CPU 시간, 시스템 CPU 시간, 처리한 요청 수를 JSON으로 쓴다 |

### 옵션 (coordinator, `qth-coordd`) — 멈춘 signer 피하기

| 옵션 | 기본 | 뜻 |
| --- | --- | --- |
| `-avoid-misses N` | 0(끔) | signer가 제때 답하지 못한 일이 N번 이어지면 후보에서 뺀다. 빠진 signer는 주기적으로 ping을 보내 답할 때까지 둔다 |
| `-avoid-delay-factor F` | 3.0 | 요청 뒤 (RTT 추정 + 계산 시간)의 F배가 지나면 늦었다고 센다 |
| `-avoid-probe D` | 500 ms | 빠진 signer에게 ping을 보내는 간격이다 |

- `fastest` 정책과, 늦게 넓히는 hedge(`HedgeDelayFactor`가 0보다 큼)에서만 켤 수 있다. 다른 정책에서 켜면 오류로 끝난다.
- threshold RSA의 `fastest`에서는 늦은 signer 대신 한 곳을 더 불러 서명을 건진다. FROST의 `fastest`에서는 멈춘 signer를 빼고 서명을 처음부터 다시 한다(최대 2번).
- 측정 조건은 `-avoid-misses 2 -avoid-delay-factor 3.0`으로 정했다. 이 값 하나만 측정했다. 다른 값과 비교하지는 않았다. 아래는 이유와 값을 바꿀 때의 변화이고, 둘 다 추론이다.
  - `misses 2`: 늦은 답 하나는 패킷 손실 한 번일 수 있다. 두 번 이어질 때 멈춤으로 본다. 1로 하면 손실 한 번에도 signer를 뺀다. 더 크게 하면 멈춘 signer 때문에 실패하는 서명이 그만큼 늘어난다.
  - `factor 3.0`: 예상 응답 시간의 3배가 지나야 늦었다고 센다. 작게 하면 흔들림만으로도 늦었다고 세고, 크게 하면 멈춘 signer를 알아채기까지 서명이 오래 걸린다.
- 이 옵션이 기본 동작을 바꾸지 않는 것과 멈춘 signer를 피하는 것은 시험으로 확인했다(아래). 연결 시간과 성공률에서의 효과는 위 "멈춘 signer 피하기" 절에 측정했다.

### `run_local.py sign`

- `--signer-flags`, `--coordinator-flags`는 각각 signer와 coordinator 명령에 인자를 넘긴다. `HedgeDelayFactor`와 `HedgeBudget`은 정책 문자열(`hedge4d1.5b0.2`)로 이미 넘어가고 있었다.
- `--signer-cpu-out`은 signer마다 `-cpu-out` 파일을 만든다.
- `meta.json`에 두 옵션 문자열이 남는다.

## 하지 않은 것

- **signer에서 진 세션 취소.** 하지 않았다. 취소 메시지는 이긴 답보다 적어도 왕복 한 번 늦게 signer에 닿는다. 그 사이 signer의 계산은 도착 뒤 약 1 ms 안에 끝난다. CPU 대기열이 길 때만 득이 된다. 구현이 작지 않아서 넣지 않았다.
- **합치기와 검증 줄이기.** 벤치마크에서 합치기가 0.221 ms, 검증이 0.018 ms라서 줄이지 않았다.
- **옵션 값을 바꿔 가며 비교하기.** `-avoid-misses`와 `-avoid-delay-factor`는 한 가지 값(2, 3.0)만 측정했다. 다른 값을 비교하지 않았다.

## 기본 동작이 그대로인 것을 확인한 방법

- 옵션을 주지 않은 새 프로그램(`base`)과 다듬기 전 프로그램(`old-bin`)의 측정 결과가 같다(`base`가 타는 경로는 아래 주의 참고). 세 위치 평균에서 연결 시간 81.18 대 81.23 ms, c 5.66 대 5.67 ms였다.
- `NewSigner`(옵션 없음)와 avoid 옵션의 0값은 기존 코드 경로를 탄다. `NewSigner`는 `SignerOptions{}`를 넘기고, 0값이면 CIRCL의 서명을 그대로 부른다.
- **주의: restructure 전에는 `qth-signer` 프로그램이 옵션을 주지 않아도 다듬은 경로를 탔다.** `-rsa-exp`의 기본값이 `go`라서 프로그램이 `SignerOptions{RSAExp: "go"}`를 넘기고, 이 값은 0값이 아니었다. 그래서 블라인딩을 켜고 엔진이 `go`인 기본 실행도 CIRCL의 서명이 아니라 `newTunedRSASigner`(`rsashare.go`)를 탔다. 이 문서의 측정은 모두 그때의 프로그램으로 했다. 계산 결과는 같다. 조각이 CIRCL과 바이트까지 같은 것을 시험으로 확인했다. 그래서 위의 `base` 대 `old-bin` 측정은 "옵션 없는 코드가 CIRCL 경로와 같다"가 아니라 "다듬은 경로의 Go 엔진, 블라인딩 켬이 CIRCL과 같은 시간을 쓴다"를 보인 것이다. 이 코드는 sign-tuning 브랜치에서 고치지 않았다. 측정 중인 프로그램이 바뀌면 안 되기 때문이다. restructure에서 고쳤다(`SignerOptions.tuned()`). 지금은 블라인딩 켬과 엔진 `go`(옵션 없음과 같다)이면 CIRCL의 서명을 탄다. 블라인딩을 끄거나 엔진을 `go`가 아닌 것으로 줄 때만 다듬은 경로를 탄다. `TestDefaultRSAOptionsUseCIRCL`이 이를 확인한다.
- `TestAvoidIsOffByDefault`가 통과한다.
- 기존 시험이 모두 통과한다(아래).

## 시험

모든 시험이 통과했다. 옵션이 없는 빌드와 `-tags opensslexp` 빌드에서 각각 돌렸다. 로그는 `results/geo/tuning/test-untagged.log`, `test-opensslexp.log`에 있다.

| 시험 | 확인하는 것 |
| --- | --- |
| `TestSignaturesVerifyWithStandardLibrary` | 기존 서명이 표준 라이브러리 검증을 통과한다 |
| `TestTunedRSASharesEqualCIRCL` | 다듬은 조각이 CIRCL 조각과 바이트까지 같다 |
| `TestTunedRSASignaturesVerifyWithStandardLibrary` | 다듬은 서명이 `rsa.VerifyPSS`를 통과한다 |
| `TestUnknownRSAEngineIsRefused`, `TestOpenSSLEngineNeedsTheBuildTag` | 모르는 엔진과 태그 없는 `openssl` 엔진을 거절한다 |
| `TestAvoidStalledSigner` | 멈춘 signer를 피한다(frost-fastest, frost-fastest-precompute, frost-hedge-delayed, rsa-fastest) |
| `TestAvoidIsOffByDefault`, `TestAvoidNeedsASupportedPolicy` | 기본이 꺼짐이고, 지원하지 않는 정책은 거절한다 |
| `TestFrostCommitmentsBelongToOneSession` | commitment(nonce)는 한 세션에서만 쓰이고, 새 세션은 다른 commitment를 쓴다. hedge, 미리 만들기, 다시 하기 경우 |
| 기존 시험 전부 | 기본 동작 |

- 시간은 옵션 없는 빌드에서 `internal/tsig` 242.6초, `cmd/netproxy` 35.5초, `-tags opensslexp`에서 `internal/tsig` 172.4초였다.
- `go vet ./...`와 `gofmt -l .`는 말이 없었다.

## 돌린 명령

```
source experiments/local/env.sh
cd src
go test -count=1 -timeout 30m ./...
go test -count=1 -timeout 30m -tags opensslexp ./internal/...
GOMAXPROCS=1 taskset -c 2 go test -count=5 -run '^$' -bench . -benchtime 500x -tags opensslexp ./internal/tsig
cd ..
experiments/local/build_tuning.sh
python3 experiments/tuning_campaign.py all --out /mnt/data8tb/jypark/qth/results/tuning --no-marker   # 처음 측정. 도중에 멈췄다
python3 experiments/tuning_campaign.py avoid decomp --out /mnt/data8tb/jypark/qth/results/tuning --no-marker
timeout 14400 python3 experiments/tuning_campaign.py frost --out /mnt/data8tb/jypark/qth/results/tuning --no-marker
python3 analysis/analyze_tuning.py /mnt/data8tb/jypark/qth/results/tuning
```

- 캠페인은 `MEASURING`을 내가 미리 잡은 상태로 돌려서 `--no-marker`를 줬다. 끝난 작업은 위 상태 표와 같다. 끝난 작업은 다시 돌리면 건너뛴다.
- 결과 표, `meta.json`, 캠페인 기록, 벤치마크와 시험 로그는 `results/geo/tuning/`에 있다. 방해받음으로 남은 작업의 기록은 `results/geo/tuning/disturbed/`에 있다.
- 원본 측정 폴더(`/mnt/data8tb/jypark/qth/results/tuning`)는 85 MB라 저장소에 넣지 않았다.

## 소유자가 정할 것

- `-avoid-misses`와 `-avoid-delay-factor`의 값. 값 (2, 3.0) 하나만 측정했고, 그 효과는 위 "멈춘 signer 피하기" 절에 있다.

# 서명 다듬기 (threshold RSA와 FROST)

이 문서는 서명 단계를 다듬는 선택 옵션과, 그 옵션을 확인한 범위를 적는다.

**측정은 하지 못했다.** `/mnt/data8tb/jypark/qth/MEASURING` 파일이 작업 시작부터 5시간이 넘도록 남아 있었다. 파일에는 geo campaign(E1~E4)이 측정 중이라고 적혀 있고, 마지막 확인 때도 E2의 client가 돌고 있었다. 지시에 따라 더 기다리지 않고 지금까지 한 일만 적는다. 이 문서의 모든 시간 숫자는 앞선 측정에서 가져온 값이다. 이 브랜치에서 새로 측정한 시간은 없다.

## 출발점

- E1(quic-go, 사용자 위치 9곳)에서 측정한 연결 시간 평균은 일반 서버 122.9 ms, FROST 3/9 77.0 ms, threshold RSA 3/9 81.9 ms였다.
- 계산값은 일반 서버 121.1 ms, 쪼갠 구성 74.7 ms였다.
- c는 서명 지연의 중앙값에서 t번째로 가까운 signer까지의 왕복 시간을 뺀 값이다. FROST는 0.8 ms, threshold RSA는 5.7 ms였다.
- 앞선 측정에서 Go `math/big`으로 2048비트 전체 길이 거듭제곱 한 번은 1.84 ms였고, OpenSSL 3.5의 RSA 서명(CRT)은 0.165 ms였다. threshold RSA 조각 하나는 3.86 ms였다.

## 0단계: threshold RSA의 5.7 ms는 어디서 나오나

CIRCL 소스(`tss/rsa`, v1.6.5)를 읽어 센 횟수다. 시간이 아니다.

| 단계 | 하는 일 | 큰 거듭제곱 횟수 |
| --- | --- | --- |
| signer 조각 계산(블라인딩 켬) | `x^(exp+r) · (x^r)^-1`을 계산한다. r은 N보다 작은 난수다 | 2회와 모듈러 역원 1회 |
| signer 조각 계산(블라인딩 끔) | `x^exp`를 계산한다 | 1회 |
| coordinator 합치기 | 지수가 약 26비트인 작은 거듭제곱 t개, `w^a`, `x^b`, 내부 확인 `y^e == x` | 0회(전부 작은 지수) |
| coordinator 최종 검증 | `rsa.VerifyPSS`, 공개 지수 65537 | 0회 |

- 블라인딩은 결과를 바꾸지 않는다. 조각은 블라인딩 여부와 상관없이 같은 값이다.
- 블라인딩을 켠 조각 계산이 큰 거듭제곱 2회라서 3.86 ms가 된다. 1.84 ms의 두 배는 3.68 ms이고, 나머지는 역원과 곱셈이다. 이 설명은 소스를 읽은 결과와 앞선 측정이 맞는다는 것이다. 이 브랜치에서 다시 측정한 값은 아니다.
- 합치기와 검증은 큰 거듭제곱이 없다. 그래서 합치기를 줄이는 변경은 하지 않았다. 벤치마크로 이 판단을 확인하지 못했다. 합치기가 1 ms 넘게 걸리는지는 남은 일이다.
- 직렬화와 전송은 코드에서 읽을 수 있는 부분이 아니다. `server-trace.jsonl`의 `compute_ns`로 가를 수 있고, 이 분해도 측정이 필요해 하지 못했다.

## 옵션

모든 옵션은 기본이 꺼짐이다. 옵션을 주지 않으면 기존 코드 경로를 그대로 탄다.

### signer (`qth-signer`)

| 옵션 | 기본 | 뜻 |
| --- | --- | --- |
| `-rsa-blinding=false` | 켬 | threshold RSA 조각 계산에서 블라인딩을 끈다 |
| `-rsa-exp openssl` | `go` | 조각의 거듭제곱을 OpenSSL로 한다. 지수 쪽이 상수 시간이다 |
| `-rsa-exp openssl-vartime` | | 같은 OpenSSL이되 `BN_mod_exp_mont`를 쓰고 상수 시간이 아니다 |
| `-cpu-out <파일>` | 없음 | 종료할 때 signer의 사용자 CPU 시간, 시스템 CPU 시간, 처리한 요청 수를 JSON으로 쓴다 |

- `openssl`과 `openssl-vartime`은 `-tags opensslexp`로 빌드한 signer에서만 된다. 태그 없이 빌드하면 cgo가 필요 없고, 이 값을 주면 오류로 끝난다.
- OpenSSL로 계산한 조각은 CIRCL이 낸 조각과 바이트까지 같다. 시험으로 확인했다(아래 참고).
- 상수 시간 여부는 정하지 않았다. 둘 다 만들어 두었다. 정할 근거인 시간 차이를 측정하지 못했다. 이 결정은 소유자의 몫이다.

### coordinator (`qth-coordd`)

| 옵션 | 기본 | 뜻 |
| --- | --- | --- |
| `-avoid-misses N` | 0(끔) | signer가 제때 답하지 못한 일이 N번 이어지면 후보에서 뺀다. 빠진 signer는 주기적으로 ping을 보내 답할 때까지 둔다 |
| `-avoid-delay-factor F` | 3.0 | 요청 뒤 (RTT 추정 + 계산 시간)의 F배가 지나면 늦었다고 센다 |
| `-avoid-probe D` | 500 ms | 빠진 signer에게 ping을 보내는 간격이다 |

- `fastest` 정책과, 늦게 넓히는 hedge(`HedgeDelayFactor`가 0보다 큼)에서만 켤 수 있다. 다른 정책에서 켜면 오류로 끝난다.
- threshold RSA의 `fastest`에서는 늦은 signer 대신 한 곳을 더 불러 서명을 건진다.
- FROST의 `fastest`에서는 멈춘 signer를 빼고 서명을 처음부터 다시 한다. 다시 하는 횟수는 최대 2번이다.
- 늦게 넓히는 hedge는 원래 넓히는 경로가 있어서, 그 경로의 실패를 센다.
- 서명 trace에 `Benched`, `Retries`, `Rescued`가 남는다.

### `run_local.py sign`

- `--signer-flags`, `--coordinator-flags`는 각각 signer와 coordinator 명령에 인자를 넘긴다. `HedgeDelayFactor`와 `HedgeBudget`은 정책 문자열(`hedge4d1.5b0.2`)로 이미 넘어가고 있었다.
- `--signer-cpu-out`은 signer마다 `-cpu-out` 파일을 만든다.
- `meta.json`에 두 옵션 문자열이 남는다.

## 각 옵션이 잃는 것

- **블라인딩 끄기.** 블라인딩은 조각 계산 시간이 비밀 조각에 따라 달라지는 것을 가린다. 끄면 signer의 응답 시간을 재는 공격자에게 이 보호가 사라진다. 켜고 끌지는 소유자가 정한다. 권하지 않고 비용만 적는다.
- **OpenSSL 거듭제곱.** 빌드에 cgo, C 컴파일러, `libcrypto` 헤더가 필요하다. 실행에는 `libcrypto.so.3`이 필요하다. 빌드 태그가 하나 더 생긴다. 이 환경에는 OpenSSL 헤더가 있어서 관리자 권한 없이 빌드됐다.
- **상수 시간과 아닌 것.** Go의 `math/big.Exp`는 지수에 대해 상수 시간이 아니다. 기존 코드가 이미 그렇다. 그래서 `openssl-vartime`은 보호 수준을 기존과 같게 둔다. `openssl`은 그보다 낫지만 더 느릴 수 있다. 얼마나 느린지는 측정하지 못했다.
- **멈춘 signer 피하기.** 기준을 너무 낮게 잡으면 느릴 뿐인 signer를 뺀다. 빠진 signer는 ping에 답하면 돌아온다. 빠진 동안 후보가 줄어 t+1곳 이상이 필요한 정책이 서명을 못 할 수 있다.

## 하지 않은 것

- **signer에서 진 세션 취소.** 하지 않았다. 취소 메시지는 이긴 답보다 적어도 왕복 한 번 늦게 signer에 닿는다. 그 사이 signer의 계산은 도착 뒤 약 1 ms 안에 끝난다. CPU 대기열이 길 때만 득이 된다. 구현이 작지 않아서 넣지 않았다.
- **합치기와 검증 줄이기.** 0단계에서 큰 거듭제곱이 없다는 것까지만 확인했다. 시간은 측정하지 못했다.
- **세 곳의 측정 전부.** E1, E3, E5 조건의 threshold RSA 네 조합, FROST 세 정책, 멈춘 signer 피하기 측정을 하지 못했다. Go 벤치마크도 돌리지 못했다.
- **긴 시험.** `TestSignaturesVerifyWithStandardLibrary`를 돌리지 못했다. 이 시험은 CPU를 오래 쓴다.

## 기본 동작이 그대로인 것을 확인한 방법

- `SignerOptions`와 avoid 옵션의 0값은 기존 코드 경로를 탄다. `NewSigner`는 옵션이 0값이면 CIRCL을 그대로 부른다.
- `TestAvoidIsOffByDefault`가 옵션 없이 통과한다.
- 기존 시험(`TestFrostFailsWhenChosenSignerIsDown` 등 7개)이 통과한다.

## 확인한 시험

아래는 `nice -n 19 taskset -c 28`, `GOMAXPROCS=1`, `go test -p 1`로 30초 안에 돌린 것이다. 다른 측정을 방해하지 않으려고 이 범위로 제한했다.

| 시험 | 확인하는 것 | 결과 |
| --- | --- | --- |
| `TestTunedRSASharesEqualCIRCL` | 다듬은 조각이 CIRCL 조각과 바이트까지 같다 | 통과 |
| `TestTunedRSASignaturesVerifyWithStandardLibrary` | 다듬은 서명이 `rsa.VerifyPSS`를 통과한다 | 통과 |
| `TestUnknownRSAEngineIsRefused` | 모르는 엔진 이름을 거절한다 | 통과 |
| `TestOpenSSLEngineNeedsTheBuildTag` | 태그 없는 빌드에서 `openssl` 엔진이 오류로 끝난다 | 통과 |
| `TestAvoidStalledSigner` | 멈춘 signer를 피한다. frost-fastest, frost-fastest-precompute, frost-hedge-delayed, rsa-fastest | 통과(태그 있는 빌드에서 확인) |
| `TestAvoidIsOffByDefault`, `TestAvoidNeedsASupportedPolicy` | 기본이 꺼짐이고, 지원하지 않는 정책은 거절한다 | 통과 |
| `TestFrostCommitmentsBelongToOneSession` | commitment(nonce)는 한 세션에서만 쓰이고, 새 세션은 다른 commitment를 쓴다. hedge, 미리 만들기, 다시 하기 경우 | 통과 |
| 기존 시험 7개 | 기본 동작 | 통과 |

- `go vet ./...`가 말 없이 끝났다. `gofmt -l .`도 비어 있다.
- 서명 검증은 다듬은 RSA 서명에만 표준 라이브러리 검증을 붙였다. Ed25519 쪽 새 경로는 없다. 멈춘 signer 피하기에서 나온 FROST 서명은 `TestAvoidStalledSigner`가 검증한다.

## 돌린 명령

```
source harness/local/env.sh
GOMAXPROCS=1 nice -n 19 taskset -c 28 timeout 30 go test -p 1 -count=1 -run 'TestTunedRSA|TestUnknownRSA|TestAvoidIsOff|TestAvoidNeeds|TestFrostCommitments' ./internal/tsig
GOMAXPROCS=1 nice -n 19 taskset -c 28 timeout 30 go test -p 1 -count=1 -tags opensslexp -run 'TestTunedRSA|TestUnknownRSA|TestOpenSSL|TestAvoid|TestFrostCommitments' ./internal/tsig
GOMAXPROCS=1 nice -n 19 taskset -c 28 timeout 30 go test -p 1 -count=1 -v -run 'TestFrostFailsWhenChosenSignerIsDown|TestRSAFirstPolicySurvivesMissingSigners|TestFrostHedgeSurvivesMissingSigner|TestFrostKeepsCommitmentAndSignOnOneShard|TestCombinations|TestDelayedHedgeWidensOnSignerError|TestQUICTransportsReuseWhatTheyHold' ./internal/tsig
GOMAXPROCS=1 nice -n 19 taskset -c 28 timeout 28 go test -p 1 -count=1 ./internal/coordd ./cmd/...
nice -n 19 taskset -c 28 harness/local/build_tuning.sh   # 앞선 단계에서 한 번, 3.5초
python3 harness/tuning_campaign.py <부분> --out /mnt/data8tb/jypark/qth/results/tuning --dry-run   # 측정 없이 명령만 출력
```

`./cmd/...`의 시험은 30초 안에 `internal/coordd`만 끝났다. `cmd/netproxy`의 시험은 이 브랜치가 건드리지 않은 코드이고, 시간 안에 끝나지 않아 결과가 없다.

## 측정 묶음(아직 돌리지 않았다)

`MEASURING`이 사라지면 아래를 돌릴 수 있다. 이 스크립트는 자기 측정 동안 같은 파일을 `sign-tuning`이라는 내용으로 만들고 끝나면 지운다.

```
harness/local/build_tuning.sh
python3 harness/tuning_campaign.py all --out /mnt/data8tb/jypark/qth/results/tuning
python3 harness/analyze_tuning.py /mnt/data8tb/jypark/qth/results/tuning
```

- `rsa`: threshold RSA 네 조합(기준, 블라인딩 끔, 빠른 거듭제곱, 둘 다), 조건마다 200회.
- `frost`: `fastest`, 곧바로 넓히는 `hedge4`, 늦게 넓히는 `hedge4d1.5`를 손실 0·1·2%로, 1,000회씩 3번 이상.
- `avoid`: E5 조건(시작 15초 뒤 가장 가까운 signer를 멈춘다)에서 옵션을 켠 것과 끈 것.
- `decomp`: signer 왕복 0 ms에서 서명 한 번의 시간 분해.
- 방해 감시는 `geo_quiet.py`를 가져다 쓴다. 측정 전에 남의 CPU 사용이 가라앉기를 기다리고, 측정 중 5초 평균이 0.8코어를 넘으면 그 결과를 따로 두고 다시 돌린다.
- Go 벤치마크(`BenchmarkRSAShare`, `BenchmarkRSACoordinator`, `BenchmarkFrost`)도 같은 때 돌린다. 이 벤치마크가 0단계의 시간 분해를 채운다.

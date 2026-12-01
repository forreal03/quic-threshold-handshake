# quic-threshold-handshake

키의 사본을 여러 곳에 둘 수 없는 서비스에서, 키가 있는 곳에서 먼 사용자는 키를 가진 일반 QUIC 서버보다 키를 쪼갠 구성에서 더 빨리 연결된다. 이 저장소는 그 주장을 네 가지 QUIC 구현체에서 측정으로 확인한다.

> 주제: 다양한 QUIC 구현체와 네트워크 및 시스템 환경에 따른 키 분산 서명 및 하위 서버간 핸드셰이크 지연시간 trade-off 최적화

## 한눈에

- **무엇을 하나.** 인증서 키를 n조각으로 나눠 여러 지역의 signer에 두고, 사용자 근처의 키 없는 QUIC 서버가 가까운 t곳의 응답으로 서명을 만든다. 이 구성과 일반 서버의 연결 시간을 아홉 지역의 왕복 시간으로 계산하고 측정해 비교한다.
- **결과는 어디에.** 판정과 수치는 [docs/results-geo.md](docs/results-geo.md), 측정 원자료는 `results/geo/`에 있다. 실험을 어떻게 했는지는 [docs/appendix-method.md](docs/appendix-method.md)에 있다.
- **어디에 무엇이.**

| 경로 | 내용 |
| --- | --- |
| `src/` | 구현. Go 모듈(signer, coordinator, dealer, client, quic-go 서버, 지연 중계), QUIC 서버 4개(`servers/`), s2n-quic client(`clients/`), Dockerfile(`docker/`) |
| `experiments/` | 실험을 돌리는 도구. 측정 명령 생성(`geo_campaign.py`), 실행기(`run_local.py`는 Docker 없이, `run.py`·`run_sign.py`는 Docker), 방해 감시(`geo_quiet.py`), 빌드(`local/build.sh`) |
| `analysis/` | 계산과 집계. 예측 모델(`placement.py`), 결과 표와 판정(`analyze_geo.py`), 두 환경 비교(`compare_envs.py`) |
| `tests/` | Python 도구의 단위 시험. Go 시험은 `src/` 안에 있다 |
| `data/geo/` | 입력 자료. 지역 간 왕복 시간과 출처 |
| `results/` | 측정 결과. `geo/`는 Docker 없이 잰 E1~E5와 서명 다듬기(`geo/tuning/`), `geo-docker/`는 Docker로 잰 E1의 일부 |
| `docs/` | 현재 단계의 문서. 실험 계획, 방법 부록, 결과, 실행 환경, 옛 경로 표([docs/paths.md](docs/paths.md)) |
| `archive/` | 이전 단계(키를 쪼갠 구성끼리의 비교)의 문서, 결과, 스크립트, 논문 초안, 발표 자료. [archive/README.md](archive/README.md) |
| `SCRIPT.md` | 발표 대본 |

- **결과를 다시 내려면.** 저장소 루트에서 아래 순서로 한다. 자세한 조건과 나머지 실험은 아래 "실행"과 [docs/appendix-method.md](docs/appendix-method.md)의 9절에 있다.

```sh
experiments/local/build.sh                                            # 프로그램 빌드 (QTH_ROOT 아래)
python3 analysis/placement.py data/geo/rtt_azure.csv configs          # 계산 예측값
python3 experiments/geo_campaign.py E1 --runner local --out "$OUT"    # 측정 (끝난 조건은 건너뛴다)
python3 analysis/analyze_geo.py "$OUT/E1"                             # 표와 판정
```

## 어떤 상황인가

- 사용자는 세계 여러 지역에 있다.
- 회사는 인증서 개인키의 사본을 여러 곳에 둘 수 없다. 규제나 보안 정책 때문이다. 이 저장소의 기본 상황은 키를 한 곳에만 두는 것이다.
- 키를 두 곳에 복사할 수 있다면 복사가 평균에서 더 빠르다(아래 표). 쪼갠 구성은 복사가 안 될 때의 방법이다.
- 실제로 이렇게 운영하는 서비스가 있다. Cloudflare는 이 경우 서명 한 번에 175 ms가 더 붙은 사례를 보고했다.

## 무엇이 문제인가

키를 가진 서버는 키를 둘 수 있는 곳에만 설 수 있다. 그래서 먼 사용자는 먼 거리를 왕복해야 한다.

$$
T_{hs}^{\text{일반}} \approx L + d(i, K)
$$

`L`은 사용자에서 가장 가까운 지역까지의 왕복 시간이고, `d(i, K)`는 그 지역에서 키가 있는 곳까지의 왕복 시간이다.

사용자 근처에 키 없는 서버를 두고 키 서버 한 대에 서명을 맡기는 방법이 있다. 예전에는 효과가 있었다. QUIC은 연결에 필요한 왕복을 한 번으로 줄였기 때문에, 이 방법의 연결 시간도 `L + d(i, K)`가 되어 이득이 없다.

## 어떻게 푸는가

키를 n조각으로 쪼개 지역마다 signer를 한 대씩 둔다. signer는 조각 하나를 가진 서버다. 사용자 근처의 키 없는 QUIC 서버가 가까운 t곳의 signer에게 동시에 요청하고, 그 t개의 응답으로 서명을 완성한다. 여유 signer를 쓰는 정책에서는 t+1곳 이상에 요청하고, 먼저 끝난 조합으로 서명을 완성한다.

$$
T_{hs}^{\text{쪼갬}} \approx L + d_{(t)}(i)
$$

`d_(t)(i)`는 t번째로 가까운 signer까지의 왕복 시간이다.

| 쓰는 분산 처리 기법 | 여기서의 역할 |
| --- | --- |
| 계산을 다른 서버에 맡김 | 서명을 signer에게 맡긴다. 그래서 키 없는 서버가 사용자 근처에 설 수 있다 |
| 문턱 규칙 (n곳 중 t곳) | 먼 한 곳 대신 가까운 t곳의 응답으로 끝낸다 |
| 배치 정하기 | 조각을 어느 지역에 몇 개 둘지, t를 얼마로 할지 정한다 |
| 요청 나누기 | 서버마다 자기 근처 signer를 쓰므로 요청이 지역별로 나뉜다. 고르게 나뉘지는 않는다 |
| 느린 응답 대처 | 여유 signer에 함께 요청해 손실로 늦는 응답을 피한다 |
| 장애 허용 | 여유 signer에 함께 요청하면 한 지역이 멈춰도 나머지로 서명한다 |

## 측정 전 예측

아래 값은 측정이 아니라 계산이다. 지역 간 왕복 시간은 Azure 공개값(2026년 7월, 세 대륙 아홉 지역)을 썼다. `L`은 20 ms이고, 사용자는 아홉 지역에 고르게 있다고 둔다.

| 구성 | 연결 시간 평균 (계산) | 가장 먼 사용자 (계산) | 키를 얻으려면 |
| --- | --- | --- | --- |
| 일반 서버, 키는 한 곳(캐나다) | 121 ms | 243 ms | 1곳 침해 |
| 근처 서버 + 키 서버 한 대 | 121 ms | 243 ms | 1곳 침해 |
| 쪼갬, 9곳 중 2곳 협력 | 50 ms | 88 ms | 2곳 동시에 |
| 쪼갬, 9곳 중 3곳 협력 | 75 ms | 92 ms | 3곳 동시에 |
| 쪼갬, 9곳 중 4곳 협력 | 119 ms | 182 ms | 4곳 동시에 |
| 쪼갬, 9곳 중 5곳 협력 | 139 ms | 202 ms | 5곳 동시에 |
| 일반 서버, 키를 세 대륙에 복사 | 43 ms | 88 ms | 3곳 중 아무 1곳 |

같은 구성을 측정한 값이다(quic-go, 사용자 위치마다 200회의 중앙값, FROST 쪼갬, 일반 서버는 P-256 인증서). 자세한 결과와 판정은 [docs/results-geo.md](docs/results-geo.md)에 있다.

| 구성 | 연결 시간 평균 (측정) | 가장 먼 사용자 (측정) |
| --- | --- | --- |
| 일반 서버, 키는 한 곳(캐나다) | 123.0 ms | 244.4 ms |
| 근처 서버 + 키 서버 한 대 (Ed25519) | 123.7 ms | 245.0 ms |
| 쪼갬, 9곳 중 2곳 협력 | 52.4 ms | 90.4 ms |
| 쪼갬, 9곳 중 3곳 협력 | 77.0 ms | 94.5 ms |
| 쪼갬, 9곳 중 4곳 협력 | 121.3 ms | 184.7 ms |
| 쪼갬, 9곳 중 5곳 협력 | 141.3 ms | 204.8 ms |
| 일반 서버, 키를 세 대륙에 복사 | 45.3 ms | 90.0 ms |

키를 복사할 수 있다면 복사가 더 빠르다. 두 곳에 복사하면 평균 65.9 ms로 쪼갠 구성(FROST, 77.0 ms)보다 빠르다. 가장 먼 사용자는 복사 두 곳이 122.4 ms, 쪼갠 구성이 94.5 ms로 쪼갠 구성이 더 짧다(quic-go, Ed25519 인증서). 아홉 지역 모두에 복사하면 21.1 ms다([결과](docs/results-geo.md)).

사용자 위치에 따라 이득과 손해가 갈린다. 일반 서버 열은 P-256 인증서 값이다.

| 사용자 위치 | 일반 서버 (키 한 곳), 계산 / 측정 | 쪼갬 (3곳 협력), 계산 / 측정 |
| --- | --- | --- |
| 캐나다 (키와 같은 지역) | 20 ms / 21.7 ms | 84 ms / 86.3 ms |
| 프랑크푸르트 | 117 ms / 118.9 ms | 47 ms / 48.9 ms |
| 싱가포르 | 243 ms / 244.4 ms | 92 ms / 94.4 ms |

## 실험

| 번호 | 주장 | 바꾸는 것 | 측정하는 것 |
| --- | --- | --- | --- |
| E1 | 키가 한 곳뿐이면 쪼갠 구성이 일반 서버보다 빠르다 | 사용자 위치 9곳, 구성 4가지, 구현체 4개 | 연결 시간 중앙값 |
| E2 | 이득에는 경계가 있다 | t를 2~5로, 키를 둘 수 있는 곳을 1~3곳으로, signer를 둔 지역 수를 3~9로 | 어디서 역전되는지 |
| E3 | 손실이 있어도 여유 signer로 느린 쪽을 막는다 | 링크 손실 0·1·2%, 여유 signer 0·1대 | 99번째 백분위수 |
| E4 | 몰릴 때는 구현체가 갈린다 | 동시 연결 1·10·100 | 구현체별 연결 시간 |
| E5 | 한 지역이 멈춰도 계속된다 | signer 한 대 정지, 키 서버 정지 | 성공률, 연결 시간 |
| E6 | 대가는 CPU다 | 정책별 | 서명당 CPU 시간, 버티는 처리율 |

- 구현체: quic-go, quiche, s2n-quic, aioquic
- 서명 방식: FROST(Ed25519)와 threshold RSA. 일반 서버와 키 서버는 보통의 Ed25519와 RSA를 쓴다.
- 반복: 중앙값 실험은 조건마다 200회, 꼬리 실험은 1,000회씩 5회
- 정확성: 모든 서명이 표준 검증을 통과하고 연결이 전부 성공해야 한다.

판정 기준과 측정 절차는 [docs/experiment-plan.md](docs/experiment-plan.md)에 있다. 실험을 어떻게 했는지(환경, 조건, 절차, 값의 정의, 한계, 다시 실행하는 명령)는 [docs/appendix-method.md](docs/appendix-method.md) 하나로 읽을 수 있다.

## 지금 어디까지 왔나

| 항목 | 상태 |
| --- | --- |
| 예측값 계산 | 끝남 |
| E1~E5 측정 | 끝남. E1, E2, E5는 성립했고 E3는 일부 위치에서 성립하지 않았다. 결과는 [docs/results-geo.md](docs/results-geo.md)에 있다 |
| E6의 근거가 되는 처리율 측정 | 이전 단계에서 끝남 (`archive/results/`) |

이전 단계에서는 키를 쪼갠 구성끼리 비교했다. signer 선택 방법, 여유 요청, signer 수와 CPU 수에 따른 처리율을 측정했고, 그 결과와 문서는 그대로 남아 있다. `archive/paper/`와 `archive/slides/`는 이전 단계의 내용이다.

## 저장소 구성

맨 위 "한눈에"의 표가 폴더 구성이다. 옛 경로(`harness/` 등)에서 새 경로로의 대응은 [docs/paths.md](docs/paths.md)에 있다.

| 문서 | 내용 |
| --- | --- |
| `docs/experiment-plan.md` | 실험 계획서. 상황, 문제, 예측, 판정 기준 |
| `docs/appendix-method.md` | 방법 부록. 실험을 어떻게 했는지 |
| `docs/results-geo.md` | E1~E5의 결과와 판정 |
| `docs/results-tuning.md` | 서명 다듬기(threshold RSA 계산 방식, 멈춘 signer 피하기)의 측정 |
| `docs/local-environment.md` | Docker 없는 실행기의 사용법과 한계 |
| `archive/docs/` | 이전 단계의 문제 정의, 실험 설계, 결과 문서, 작업 일지, 이전 README(`legacy-readme.md`) |
| `archive/paper/`, `archive/slides/` | 이전 단계의 논문 초안과 발표 자료 |

## 실행

측정에는 Linux, Docker, Python 3.10 이상이 필요하다. 지연과 손실은 컨테이너 안에서 `tc netem`으로 넣는다.

Docker 없이 측정하는 실행기(`experiments/run_local.py`)도 있다. 사용법과 한계는 [docs/local-environment.md](docs/local-environment.md)에 있다. `geo_campaign.py --runner local`이 그 실행기를 부르는 명령을 만든다.

아래 명령은 저장소 루트에서 실행한다. `OUT`은 결과를 둘 폴더다. 저장소 밖에 둔다.

```sh
OUT=/path/to/qth-geo-results
```

Docker가 필요 없는 명령이다. 직접 실행해 확인했다.

```sh
# 예측값 계산: 네 구성의 사용자 위치별 연결 시간
python3 analysis/placement.py data/geo/rtt_azure.csv configs

# 조각 배치 전수 탐색: t별로 평균이 가장 작은 배치 (CSV와 Markdown을 OUT에도 쓴다)
python3 analysis/placement.py data/geo/rtt_azure.csv --out "$OUT/placement" sweep

# signer를 둔 지역 수 n과 t를 바꾼 계산, signer별 요청 몫 계산
python3 analysis/placement.py data/geo/rtt_azure.csv signers
python3 analysis/placement.py data/geo/rtt_azure.csv load

# 측정 명령 확인: 실행하지 않고 명령과 예측값(predictions.csv)만 만든다
python3 experiments/geo_campaign.py E1 --out "$OUT" --dry-run
python3 experiments/geo_campaign.py E5 --out "$OUT" --dry-run

# 단위 시험
python3 -m unittest discover -s tests
```

Docker가 필요한 명령이다. `--runner docker`가 기본값이다. 이 서버에서 E1의 18개 조건을 Docker로도 측정했다(`results/geo-docker/E1/`). 나머지 측정은 local 실행기(`--runner local`)로 했다.

```sh
# E1 측정. 명령을 만들어 실행기를 차례로 부른다. 끝난 조건은 건너뛰므로 다시 실행해도 된다.
python3 experiments/geo_campaign.py E1 --out "$OUT"

# 한 구현체, 한 사용자 위치만
python3 experiments/geo_campaign.py E1 --out "$OUT" --impls quic-go --locations "Southeast Asia"

# CPU 코어가 8개인 장비. signer 9대가 CPU 0~3을 나눠 쓴다(기본값).
python3 experiments/geo_campaign.py E1 --out "$OUT" --server-cpus 4,5 --client-cpus 6,7 --signer-cpu-list 0,1,2,3

# E2(t와 복사 곳 수), E3(손실과 여유 signer), E4(동시 연결), E5(signer 정지)
python3 experiments/geo_campaign.py E2 --out "$OUT"
python3 experiments/geo_campaign.py E3 --out "$OUT"
python3 experiments/geo_campaign.py E4 --out "$OUT" --client-cpus 6,7,14,15
python3 experiments/geo_campaign.py E5 --out "$OUT"
```

`--runner docker`(기본값)의 일반 서버는 P-256 인증서를 쓴다. `run.py`가 그것만 만들기 때문이다. 결과 표의 서명 방식 열에 `p256`이라고 적히고, 쪼갬과 서명 방식이 다르다.

`--runner local`은 Docker 없이 돌리는 실행기를 고른다. CPU 옵션은 주지 않으면 실행기의 기본값을 쓴다. 일반 서버는 인증서 종류별로 따로 측정한다. 쪼갬과 서명 방식을 맞추기 위해서다. 키를 가진 서버가 쓸 수 있는 종류는 구현체마다 다르다. quic-go는 p256, ed25519, rsa, s2n-quic은 p256과 rsa, aioquic과 quiche는 p256이다. 이 서버에서 이 명령으로 E1~E5를 측정했다. Docker의 `tc netem`으로도 E1의 일부를 측정해 비교했다. 결과는 [docs/results-geo.md](docs/results-geo.md)에 있다.

이 서버는 여러 사람이 쓴다. 측정 도구는 조건을 시작하기 전에 서버가 한가해질 때까지 기다리고, 방해받은 조건은 따로 두고 다시 측정한다.

```sh
# 명령만 만든다 (직접 실행해 확인했다)
python3 experiments/geo_campaign.py E1 --runner local --out "$OUT" --dry-run
python3 experiments/geo_campaign.py E5 --runner local --out "$OUT" --dry-run

# 측정한다. 터미널이 끊겨도 돌도록 setsid nohup으로 띄운다. 끝난 조건은 건너뛰므로 멈추면 같은 명령을 다시 준다.
setsid nohup python3 experiments/geo_campaign.py E1 --runner local --impls quic-go --out "$OUT" > "$OUT/E1-quic-go.log" 2>&1 < /dev/null &

# E5: 측정 시작 15초 뒤에 signer 한 대를 멈춘다. 쪼갬은 사용자에게 가장 가까운 signer, 근처 서버는 키 서버다.
python3 experiments/geo_campaign.py E5 --runner local --out "$OUT" --stop-at 15 --rate 20
```

`--out`을 주지 않으면 환경 변수 `QTH_GEO_OUT`을 쓴다. 그것도 없으면 `/mnt/data8tb/jypark/qth/results/geo`가 있을 때 그곳에, 없으면 저장소 옆 `qth-geo-results`에 쓴다.

두 환경(local의 중계 프로그램과 Docker의 `tc netem`)의 값을 나란히 놓는다. Docker가 필요한 측정은 `--runner docker --sg-docker`로 한다(docker 그룹이 현재 셸에 반영되지 않았을 때).

```sh
python3 analysis/compare_envs.py "$OUT/E1/table.csv" "$OUT_DOCKER/E1/table.csv"
python3 experiments/export_geo.py "$OUT/E1" results/geo   # 저장소에 넣을 것만 복사한다
```

측정 결과를 표 하나로 모으고 판정 기준을 확인한다. 측정 결과가 있어야 한다. 단위 시험은 가짜 결과 폴더로 했고, 실제 측정 결과(`results/geo/`)로도 돌려 `table.csv`와 `report.md`를 만들었다.

```sh
python3 analysis/analyze_geo.py "$OUT/E1"   # table.csv와 report.md를 "$OUT/E1"에 쓴다
```

## 한계

- 전제가 있다. 키를 모든 지역에 둘 수 있는 서비스라면 일반 서버가 가장 빠르다.
- 키와 가까운 사용자는 느려진다. 이득은 먼 사용자에게서 나온다.
- 한 장비 안에서 지연과 손실을 인위적으로 넣는다. 실제 망의 크기가 아니라 구성 사이의 차이를 본다.
- 사용자가 고르게 퍼져 있다고 가정한다.
- 조각 계산은 보통 서명보다 무겁다. 속도 이득은 거리에서 나오고, CPU는 더 쓴다.
- coordinator와 signer 사이 인증이 아직 없다.
- FROST가 만드는 Ed25519 인증서는 브라우저가 받지 않는다. 공개 웹에 쓸 수 있는 쪽은 threshold RSA다.

## 자료 출처

- 지역 간 왕복 시간: Microsoft Learn, "Azure network round-trip latency statistics" (2026년 7월 30일까지의 30일, 중앙값)
- 확인용: cloudping.co의 AWS 지역 간 측정값

# quic-threshold-handshake

QUIC 서버의 TLS 인증 키를 여러 하위 서버에 나누어 두고 threshold signature로 handshake를 인증할 때, 키 분산 수준과 client가 겪는 handshake 지연시간 사이의 trade-off를 QUIC 구현체, 네트워크 환경, 시스템 환경별로 측정하고 최적 구성을 찾는 연구 저장소다.

> 주제 원문: 다양한 QUIC 구현체와 네트워크 및 시스템 환경에 따른 키 분산 서명 및 하위 서버 간 핸드셰이크 지연시간 trade-off 최적화

## 문제

QUIC handshake에서 서버는 TLS 1.3 CertificateVerify 메시지에 인증서 개인키로 서명한다. 개인키가 QUIC 연결을 종단하는 서버의 메모리에 있으면 그 서버 하나가 침해될 때 키가 유출된다. threshold signature는 키를 n개의 share로 나누어 서로 다른 하위 서버에 두고, t개 이상의 서버가 협력해야 서명이 만들어지게 한다. 어느 서버도 완전한 키를 갖지 않으므로 공격자는 t개 서버를 침해해야 한다.

이 보호에는 지연 비용이 따른다. 서명 하나를 만들려면 handshake 도중에 하위 서버 사이에서 메시지가 한 번 이상 오가야 한다. QUIC handshake는 1-RTT 완료를 전제로 loss recovery timer와 anti-amplification limit을 설계했기 때문에, 서명 지연이 handshake 시간에 그대로 더해지지 않고 재전송이나 대기를 추가로 유발할 수 있다. 서명 요청을 비동기로 처리하는지, 서명을 기다리는 동안 ServerHello나 ACK를 먼저 보내는지는 QUIC 구현체마다 다르다.

## 연구 질문

| 번호 | 질문 |
| --- | --- |
| RQ1 | 어떤 QUIC 구현체가 handshake를 막지 않고 외부 서명 서비스를 호출할 수 있으며, 서명을 기다리는 동안 각 구현체는 어떤 packet을 보내는가? |
| RQ2 | threshold 서명 지연은 signature scheme, (t, n), 하위 서버 간 RTT·loss, CPU 부하에 따라 어떻게 분해되는가? |
| RQ3 | 서명 지연은 client가 관측하는 handshake 시간으로 어떻게 전달되며, 어떤 조건에서 단순 덧셈보다 커지는가? |
| RQ4 | 침해 허용 서버 수와 가용성 제약이 주어졌을 때 handshake 지연시간의 중앙값과 p99를 최소화하는 구성은 무엇인가? |

## 문서

| 문서 | 내용 |
| --- | --- |
| [archive/docs/problem-definition.md](problem-definition.md) | 배경, 시스템 모델, 위협 모델, signature scheme 제약, 연구 질문과 가설, 범위, 미결정 사항 |
| [archive/docs/experiment-design.md](experiment-design.md) | 변인, 테스트베드, 측정 지표, 단계별 실험, 지연 모델과 최적화 문제, 타당성 위협 |
| [archive/docs/related-work.md](related-work.md) | 선행 연구, TLS 라이브러리와 QUIC 구현체의 서명 hook 조사표, 참고문헌 |
| [archive/docs/results-summary.md](results-summary.md) | 연구 질문과 가설별 결론, 권고 구성, 한계. 결과 문서들의 요약이다. |
| [archive/docs/results-phase1-pilot.md](results-phase1-pilot.md) | 서명 지연 주입 pilot 측정의 조건, 결과, 가설 판정 |
| [archive/docs/results-phase1-grid.md](results-phase1-grid.md) | 지연 주입 측정의 나머지 변인: RTT_c 1·100 ms, client link의 loss, 정해진 rate의 handshake |
| [archive/docs/results-phase1-s2n.md](results-phase1-s2n.md) | s2n-quic 서버와 두 번째 client(s2n-quic)의 지연 주입 측정 |
| [archive/docs/results-phase2-signer.md](results-phase2-signer.md) | threshold signer의 서명 지연 분해, signer 선택 정책, 실제 signer를 붙인 handshake 측정 |
| [archive/docs/results-phase2-environment.md](results-phase2-environment.md) | 실제 signer를 붙인 handshake의 네트워크 변인과 시스템 변인, signer의 처리율 |
| [archive/docs/results-phase2-implementations.md](results-phase2-implementations.md) | 같은 signer를 서버 구현체 4개에 붙인 handshake, coordinator를 daemon으로 뺀 비용 |
| [archive/docs/results-phase2-ecdsa.md](results-phase2-ecdsa.md) | threshold ECDSA P-256(GG20)의 서명 지연과 handshake, presignature의 비용 |
| [archive/docs/results-phase3-hedging.md](results-phase3-hedging.md) | FROST에서 여러 signer 집합의 세션을 동시에 진행하는 hedge 정책의 효과와 비용 |
| [archive/docs/results-phase3-adaptive.md](results-phase3-adaptive.md) | 필요할 때만 넓히는 지연 hedge, hedge 예산, signer 연결에 ping을 보내는 nudge의 측정 |
| [archive/docs/results-phase3-connections.md](results-phase3-connections.md) | signer마다 연결을 여러 개 둘 때 loss와 부하가 함께 있는 조건의 지연 |
| [archive/docs/results-phase3-signer-transport.md](results-phase3-signer-transport.md) | signer 연결에 TLS와 QUIC을 쓸 때의 손실 뒤 지연, 연결 수의 효과, 요청마다 연결을 맺는 비용 |
| [archive/docs/results-phase3-robustness.md](results-phase3-robustness.md) | QUIC 연결 수의 범위, signer 하나가 응답하지 않거나 느려질 때의 정책별 동작, RTT_s의 jitter |
| [archive/docs/results-phase3-optimization.md](results-phase3-optimization.md) | 지연 모델과 실측의 비교, 가설 H4의 판정, 보안 조건별 구성 비교 |
| [archive/docs/results-phase3-repeat.md](results-phase3-repeat.md) | 꼬리 지연의 5회 반복 측정, 쓰지 않았던 배치에서 규칙과 모델을 검증한 결과, client link loss의 2,000회 측정 |
| [archive/docs/results-phase3-load.md](results-phase3-load.md) | signer에 걸린 요청 수를 보고 고르는 정책과, signer 수를 3, 5, 7개로 늘릴 때 유지되는 handshake rate |
| [archive/docs/results-phase3-cores.md](results-phase3-cores.md) | signer 하나의 CPU를 1, 2, 4개로 늘릴 때의 speedup, FROST signer의 lock과 process 분할, commitment pool과 refill 요청의 크기 |
| [archive/docs/results-phase3-scaling.md](results-phase3-scaling.md) | 키를 나눈 signer와 나누지 않은 signer의 서명당 CPU 시간, signer의 CPU 수에 따른 handshake rate, FROST signer의 lock 계측과 process routing, hedge의 처리율 비용(5회 반복) |
| [archive/paper/paper.md](../paper/paper.md) | 논문 초안(국문). 그림은 `archive/paper/figures.py`가 그리고 `archive/paper/build.sh`가 읽기용 PDF를 만든다. |
| [SCRIPT.md](../../SCRIPT.md) | 10분 발표의 대본. 절마다 슬라이드에 넣을 내용, 말할 문장, 수치의 측정 조건, 예상 질문과 답 |
| [archive/slides/slides.pptx](../slides/slides.pptx) | 발표 자료 초안 14장. 대본의 절 순서를 따르며 `archive/slides/build.py`가 만든다. |
| [archive/results/2026-11-29-browser-check](../results/2026-11-29-browser-check/README.md) | threshold RSA와 FROST 인증서의 서버에 브라우저의 TLS 스택이 연결되는지 확인한 결과 |
| [archive/docs/worklog.md](worklog.md) | 날짜별 작업, 결정과 그 이유 |

## 실행

`experiments/`의 실행기는 QUIC 서버, client, threshold signer(`src/`)를 Docker container로 실행한다. Linux host에 Docker, Python 3.10 이상, OpenSSL이 있어야 하며, container 안에서 `tc netem`을 쓸 수 있어야 한다.

```bash
# Phase 1: 서명 지연 0·50·200 ms, RTT 20 ms에서 서버 3종을 handshake 50회씩 측정
python3 experiments/run.py --out results/example --servers quic-go,aioquic,quiche --delays 0,50,200 --rtts 20 --n 50
python3 analysis/analyze.py results/example

# Phase 2: signer RTT 0·50 ms에서 FROST (2, 3)과 threshold RSA (2, 3)의 서명 지연을 200회씩 측정
python3 experiments/run_sign.py bench --out results/example-sign --configs frost:2:3,frost:2:3:pre,rsa:2:3 --rtts 0,50 --n 200
python3 archive/scripts/analyze_sign.py results/example-sign

# Phase 2: 같은 signer를 quic-go 서버의 인증서 key로 붙여 handshake 시간을 측정
python3 experiments/run_sign.py handshake --out results/example-hs --configs frost:2:3:pre,rsa:2:3 --rtts 50 --n 50
python3 archive/scripts/analyze_sign.py results/example-hs

# Phase 3: signer 5개를 세 region에 둔 배치에서 정책별 서명 지연을 모델로 예측
python3 archive/scripts/model.py predict --placement 5/5/20/20/80 --t 3 --loss 2
```

측정 묶음을 다시 실행하는 script는 `archive/scripts/campaigns/`에 있다. 인자는 결과를 둘 directory다.

### 처리율과 process routing

signer의 처리율 측정은 Docker와 `tc netem` 없이 process로 실행한다. Linux host와 `taskset`, Go가 필요하다. binary를 `taskset`으로 CPU에 고정하고 loopback으로 연결하며, signer까지의 왕복 지연은 signer가 응답을 그만큼 늦게 보내는 방식으로 만든다.

FROST signer는 thread에 안전하지 않은 library를 lock 하나로 감싸므로, process가 하나이면 CPU를 더 주어도 처리율이 늘지 않는다. 그래서 signer를 CPU마다 process 하나로 나누고, coordinator가 한 서명의 commitment 요청과 sign 요청을 같은 process로 보내게 했다. 이 구성이 `--layout routed`다. 결과는 [archive/docs/results-phase3-scaling.md](results-phase3-scaling.md)의 4.3절과 5.2절에, 기록은 [archive/results/2026-11-30-signer-scaling](../results/2026-11-30-signer-scaling/README.md)에 있다.

| `--layout` | signer의 process | coordinator가 쓰는 process |
| --- | --- | --- |
| `one` | 하나 | 그 하나 |
| `split` | CPU마다 하나 | signer마다 정해진 하나 |
| `routed` | CPU마다 하나 | 전부. 한 서명의 요청은 같은 process로 보낸다. |

```bash
# binary를 만든다
(cd src && go build -o /tmp/qth-bin/ ./cmd/...)

# 2026-11-30 측정 묶음의 1회차를 실행한다. 물리 core 16개(CPU k와 k + 16이 같은 core)인 host에 맞춘 CPU 배치다.
# 인자: binary directory, 결과를 둘 directory, key directory, 기록할 commit, 회차
# 이미 meta.json이 있는 조건은 건너뛰므로 결과는 저장소의 results/ 밖에 둔다.
bash archive/scripts/campaigns/scaling.sh /tmp/qth-bin /tmp/qth-results /tmp/qth-keys "$(git rev-parse --short HEAD)" run1
python3 archive/scripts/analyze_scaling.py /tmp/qth-archive/results/2026-11-30-signer-scaling/run1

# 저장소에 있는 5회분을 다시 집계한다
python3 archive/scripts/analyze_scaling.py archive/results/2026-11-30-signer-scaling/run{1,2,3,4,6}
```

| 경로 | 내용 |
| --- | --- |
| `src/cmd/client` | quic-go client. handshake를 wave 단위로 동시에 시작하거나 정해진 rate로 시작하고, handshake마다 소요 시간과 qlog를 남긴다. |
| `src/clients/s2n-quic` | 두 번째 client. s2n-quic에 rustls를 붙였고 quic-go client와 같은 option과 기록 형식을 쓴다. |
| `src/cmd/server-quicgo` | quic-go 서버. 인증서 key는 서명 뒤 지정한 시간만큼 반환을 늦추는 local key이거나, 원격 signer에게서 서명을 받는 coordinator다. |
| `src/servers/aioquic` | aioquic 서버. 인증서 key의 `sign()`이 지정한 시간만큼 event loop를 멈추거나 coordinator daemon의 응답을 기다린다. |
| `src/servers/quiche` | Cloudflare quiche 서버. BoringSSL의 비동기 private key method로 지정한 시간 뒤에, 또는 coordinator daemon의 응답이 왔을 때 서명을 완료한다. |
| `src/servers/s2n-quic` | s2n-quic 서버. RSA와 P-256 key는 s2n-tls의 비동기 private key 연산을, Ed25519 key는 rustls를 쓴다. |
| `src/internal/tsig` | signer 서비스와 coordinator. FROST(Ed25519), Shoup threshold RSA, threshold ECDSA P-256(GG20)과 signer 선택 정책 fixed·fastest·first·hedge·load, 지연 hedge, hedge 예산, ping nudge를 지원한다. signer 연결은 TCP, TLS 1.3, QUIC 중에서 고르고, 유지하거나 요청마다 새로 맺는다. signer 하나가 process 여러 개이면 FROST 서명 하나의 요청을 같은 process로 보낸다. FROST signer는 lock을 기다린 시간과 쥔 시간을 센다. |
| `src/cmd/coordd`, `src/internal/coordd` | coordinator를 서버 밖에서 돌리는 daemon과 그 protocol. 서버가 넘긴 서명 요청을 signer들에게 보내고 서명을 돌려준다. |
| `src/cmd/dealer`, `src/cmd/signer`, `src/cmd/signbench` | key share 생성, signer 실행, QUIC 없이 서명 지연을 재는 benchmark |
| `experiments/run.py`, `analysis/analyze.py` | Phase 1 조건 격자 실행과 결과 집계 |
| `experiments/run_sign.py`, `archive/scripts/analyze_sign.py` | Phase 2와 Phase 3의 조건 격자 실행과 결과 집계. signer link의 loss와 jitter, signer를 죽이거나 느리게 하는 event를 지원한다. |
| `archive/scripts/analyze_timeline.py` | signer event 전후로 handshake의 성공 수와 T_hs를 시간 구간별로 집계 |
| `archive/scripts/analyze_signer_qlog.py` | coordinator가 signer와 맺은 QUIC 연결의 qlog에서 요청의 전송 대기와 congestion window를 집계 |
| `archive/scripts/model.py`, `archive/scripts/analyze_phase3.py` | 서명 지연 모델과, 모델의 예측을 Phase 3 측정과 비교하는 집계 |
| `archive/scripts/analyze_repeat.py` | 반복 측정의 회별 p99 평균과 신뢰구간, 새 배치의 판정, 늦어진 handshake의 비율 집계 |
| `experiments/run_procs.py`, `archive/scripts/analyze_load.py` | Docker 없이 process로 실행하는 handshake rate 측정과 집계. signer 수와 선택 정책에 따라 유지되는 rate를 잰다. |
| `archive/scripts/run_bench_procs.py`, `archive/scripts/analyze_scaling.py` | 같은 방식으로 signer의 CPU 수와 process 배치(`--layout one`, `split`, `routed`)에 따라 유지되는 서명 rate와 handshake rate를 재고, 회차별 한계와 평균, 95% 신뢰구간을 집계한다. |
| `archive/scripts/thin_traces.py` | rate를 정한 조건의 요청 기록을 일정한 간격으로 골라 저장소에 둘 크기로 줄인다. |
| `archive/scripts/campaigns/` | 측정 묶음의 실행 script. 2026-11-18, 2026-11-23의 Docker 측정과 2026-11-29의 `load.sh`, `cores.sh`, 2026-11-30의 `scaling.sh` |
| `archive/paper/` | 논문 초안, 그림을 그리는 script, PDF build script |
| `results/` | 측정 결과. 조건별 요약은 `summary.csv`, 서명·handshake별 기록은 gzip으로 압축한 `*.jsonl.gz`다. 집계 스크립트는 압축한 파일과 압축하지 않은 파일을 모두 읽는다. qlog 원본은 용량 때문에 저장소에 넣지 않는다. |

## 진행 상태

Phase 0~3의 측정을 마쳤다. 서버 구현체 4개(quic-go, aioquic, quiche, s2n-quic)와 client 구현체 2개(quic-go, s2n-quic), signature scheme 3개(FROST, threshold RSA, threshold ECDSA)를 측정했고, signer 5개를 세 region에 두는 배치에서 지연 모델을 실측과 비교했다. 꼬리 지연에 관한 주요 결과는 5회 반복 측정으로 다시 확인했다. threshold RSA에서는 signer 수를 늘릴 때 유지되는 handshake rate를 정책별로 쟀다. signer 하나의 CPU를 1, 2, 4개로 늘릴 때의 처리율은 5회 반복해 쟀고, FROST signer를 process로 나누어 coordinator가 routing하는 구성과 hedge의 처리율 비용을 함께 쟀다. 결론은 [archive/docs/results-summary.md](results-summary.md)에, 논문 초안은 [archive/paper/paper.md](../paper/paper.md)에 있다. 구현하지 않은 것은 signer와 coordinator의 상호 인증, 응답 없는 signer를 선택에서 빼는 기능, 분산 key 생성이다. 날짜별 진행은 [archive/docs/worklog.md](worklog.md)에, 팀이 결정해야 할 항목은 [archive/docs/problem-definition.md](problem-definition.md)의 "미결정 사항"에 있다.

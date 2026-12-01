# Docker 없이 측정하는 환경

이 문서는 Docker와 관리자 권한 없이 같은 측정을 하는 방법을 설명한다. 프로그램은 보통의 프로세스로 뜬다. 프로세스 사이의 지연과 손실은 중계 프로그램 `qth-netproxy`가 넣는다.

기존 실행기는 `experiments/run.py`와 `experiments/run_sign.py`다. 새 실행기는 `experiments/run_local.py`다. 옵션 이름과 결과 형식은 같다. 명령에서 스크립트 이름만 바꾸면 된다. 집계 스크립트 `analysis/analyze.py`와 `archive/scripts/analyze_sign.py`는 고치지 않고 그대로 읽는다.

## 1. 무엇을 띄우는가

한 조건(cell)마다 프로세스를 새로 띄우고, 끝나면 모두 정리한다. 모든 주소는 `127.0.0.1`이다. 포트는 20000~30000 사이에서 비어 있는 것을 조건마다 새로 받는다.

| 역할 | 프로그램 | 기존 Docker와의 대응 |
| --- | --- | --- |
| 서버 | `qth-server-quicgo`, `qth-server-aioquic`, `qth-server-quiche`, `qth-server-s2n` | 서버 컨테이너 |
| coordinator 데몬 | `qth-coordd` (`serve-with-coordd`가 서버 옆에 띄운다) | 같은 컨테이너 안의 데몬 |
| signer | `qth-signer` (signer마다 하나) | signer 컨테이너 |
| client | `qth-client`, `qth-client-s2n` | client 컨테이너 |
| 중계 | `qth-netproxy` (링크마다 하나) | `tc netem` |

quic-go는 coordinator가 서버 안에 있다. 나머지 세 서버는 `qth-coordd`를 옆에 띄우고 TCP로 서명을 요청한다. `serve-with-coordd`는 Docker 이미지에 들어가던 스크립트를 그대로 쓴다. 데몬이 준비되면 서버를 띄우고, 둘 중 하나가 끝나면 다른 하나도 멈춘다.

## 2. 지연과 손실을 넣는 곳

중계 프로그램은 두 프로세스 사이에 놓인다. 받는 쪽 주소는 중계 프로그램의 포트다. 보내는 쪽은 중계 프로그램이 있는 줄 모른다.

```
inject, sign handshake의 client 쪽 링크

  client ──UDP──► [netproxy] ──UDP──► 서버
  (CPU 6,7)        (CPU 13~15)        (CPU 4,5)
                   방향마다 R/2 지연과 손실


sign handshake (signer 9대일 때)

                              ┌─► [netproxy 1] ──► signer 1 (CPU 0)
  client ─► [netproxy] ─► 서버 ┼─► [netproxy 2] ──► signer 2 (CPU 1)
                        coordinator ...
                              └─► [netproxy 9] ──► signer 9 (CPU 12)
                                   signer마다 다른 R/2와 손실


sign bench

  signbench (CPU 4,5) ─► [netproxy i] ─► signer i
```

왕복 지연 R은 방향마다 R/2로 넣는다. 손실은 방향마다 같은 비율로 넣는다. `tc netem`을 R/2로 쓰던 방법과 같다.

중계 프로그램은 패킷이 도착할 때 보낼 시각(도착 시각 + 지연)을 정한다. 그 시각에 목적지로 보낸다. 패킷 경계는 유지한다. 보낸 쪽 주소마다 목적지로 가는 소켓을 따로 열어 두므로, 연결이 여러 개여도 돌아오는 길을 찾는다. 종료할 때 전달한 패킷 수와 버린 패킷 수를 JSON으로 남긴다.

signer 연결이 TCP나 TLS이면 UDP 대신 TCP를 중계한다. 이때는 지연만 넣는다. 손실은 넣을 수 없으므로 `--losses`가 0이 아니면 시작하기 전에 오류를 낸다. TCP 연결은 client의 `connect`가 바로 끝나므로, 연결의 첫 바이트에 왕복 한 번(R)을 더 붙인다. 실제 경로에서 TCP 연결을 맺는 시간이다.

## 3. CPU 배치

`taskset`으로 프로세스마다 CPU를 고정한다. 이 서버는 16코어 32스레드다. CPU 번호 c와 c+16이 한 코어를 나눈다. 기본 배치는 각 코어의 첫째 스레드(0~15)만 쓴다.

| 역할 | 기본 CPU | 옵션 |
| --- | --- | --- |
| 서버와 coordd | 4,5 | `--server-cpus` |
| client | 6,7 | `--client-cpus` |
| signer 9대 | 0,1,2,3,8,9,10,11,12 (한 대에 하나) | `--signer-cpu-list`, `--signer-cpus` |
| 중계 전부 | 13,14,15 | `--proxy-cpus` |

두 역할이 물리 코어를 나눠 쓰면 시작하기 전에 오류를 낸다. 일부러 나눌 때만 `--allow-shared-cores`를 준다.

동시 연결이 50 이상이면 client가 느려진다. `--client-cpus`를 주지 않으면 이때만 다른 역할이 쓰지 않는 코어를 client에 더 준다. `--client-cpus 6,7,14,15`처럼 직접 줄 수도 있다.

## 4. 빌드

```sh
experiments/local/build.sh
```

결과물은 한 디렉터리(기본 `/mnt/data8tb/jypark/qth/bin`)에 모인다. 다시 실행하면 바뀐 것만 갱신한다. 내용이 같은 파일은 건드리지 않는다.

- Go 프로그램 일곱 개: `qth-client`, `qth-server-quicgo`, `qth-dealer`, `qth-signer`, `qth-signbench`, `qth-coordd`, `qth-netproxy`.
- Rust 프로그램 세 개: `qth-server-quiche`, `qth-server-s2n`, `qth-client-s2n`. 각 `docker/*.Dockerfile`과 같이 `cargo build --release --locked`로 빌드한다.
- aioquic 서버: `qth-server-aioquic`는 가상환경(`/mnt/data8tb/jypark/venvs/qth-aioquic`)의 Python으로 `server.py`를 실행하는 짧은 스크립트다. 버전은 `docker/aioquic.Dockerfile`에서 읽는다(1.8.0). 이 서버의 Python 3.14에서 설치된다. 안 되면 `uv`로 Python 3.12를 받는다.

Dockerfile은 `clang`과 `libclang-dev`를 설치한다. 이 서버에는 `clang` 실행 파일이 없다. 대신 시스템에 `libclang-21`이 있다. `LIBCLANG_PATH=/usr/lib/llvm-21/lib`로 가리키면 된다. libclang이 표준 헤더(`stddef.h`)를 못 찾으므로 `BINDGEN_EXTRA_CLANG_ARGS`에 gcc의 헤더 디렉터리를 준다. 두 값은 `experiments/local/env.sh`가 정한다. 시스템에 libclang이 없으면 `build.sh`가 pip의 `libclang`을 가상환경에 받아 쓴다. 이 경로는 실행해 확인하지 않았다.

큰 파일은 모두 `QTH_ROOT`(기본 `/mnt/data8tb/jypark/qth`) 아래에 둔다. `GOPATH`, `GOCACHE`, `CARGO_TARGET_DIR`, `TMPDIR`, pip 캐시가 해당한다. Rust 툴체인은 `/mnt/data8tb/jypark/rust`의 것을 쓴다.

## 5. 실행

`run_local.py`에는 두 하위 명령이 있다. 옵션 이름은 기존 실행기와 같다.

```sh
# run.py와 같다: 키를 가진 서버와 client 사이에 중계를 둔다.
python3 experiments/run_local.py inject --out OUT --servers quic-go,aioquic,quiche,s2n-quic \
    --rtts 20 --losses 0 --n 10

# run_sign.py bench와 같다.
python3 experiments/run_local.py sign bench --out OUT --configs frost:3:5:pre \
    --policies fastest --transports quic --rtts 5/5/20/20/80 --losses 2 --n 200

# run_sign.py handshake와 같다. signer 9대, 고정 rate, 측정 도중 signer 변경.
python3 experiments/run_local.py sign handshake --out OUT --server quic-go --client quic-go \
    --configs frost:3:9:pre,rsa:3:9 --policies fastest,hedge4 --transports quic4 \
    --rtts 224/162.5/222.5/176/166.5/162/72/68/2 --client-rtt 20 --rate 20 --n 100 \
    --events "2:stop:9;3:pause:8;4:unpause:8;4.5:rtt:7:10;5:loss:6:2"
```

위 세 명령은 모두 실제로 실행해 끝까지 돌았다.

`--events`는 `stop`, `pause`, `unpause`, `rtt`, `loss`를 모두 받는다. 위 명령에서 다섯 가지를 모두 보냈고 오류 없이 끝났다. 이벤트가 링크에 준 효과는 `stop`만 결과로 확인했다(signer 9번이 멈춘 뒤 이 signer를 쓰는 연결이 실패했다). `stop`은 signer 프로세스를 죽인다. `pause`와 `unpause`는 `SIGSTOP`과 `SIGCONT`를 보낸다. `rtt`와 `loss`는 중계 프로그램의 표준 입력으로 새 값을 보낸다. TCP나 TLS signer에 손실 이벤트를 주면 오류를 낸다.

`inject`에는 `--cert-kind p256|ed25519|rsa`가 있다. 기본은 `p256`이고 `run.py`와 같은 인증서다. `rsa`는 2048비트다. `--certs`는 `cert.pem`과 `key.pem`이 있는 디렉터리다. 없으면 만든다. 기본값은 `QTH_ROOT/certs/<종류>`다. 이미 다른 종류의 인증서가 든 디렉터리를 주면 오류를 낸다. 종류는 `meta.json`의 `cert_kind`에 적힌다. 같은 `--out`에 다른 종류를 섞으면 오류를 낸다.

### 결과 형식

조건의 디렉터리 이름과 `meta.json`, `client.jsonl`, `server-trace.jsonl`, `sign.jsonl`의 이름과 필드는 기존 실행기와 같다. 다음이 더해진다.

- `meta.json`의 `"link": "netproxy"`. 지연과 손실을 중계 프로그램으로 넣었다는 표시다.
- `meta.json`의 `netproxy`: 링크별로 전달한 패킷 수와 버린 패킷 수. `netproxy_cpus`, `netproxy_seed`.
- `meta.json`의 `cert_kind` (`inject`).
- 조건 디렉터리의 `netproxy/<링크>.json`과 `.log`. `signers/signer-<i>.log`. `coordd.log`(데몬을 쓸 때).

signer의 `-reply-delay`를 쓰는 `run_procs.py`와 달리 연결 맺기와 재전송까지 지연의 영향을 받는다.

## 6. 중계 프로그램의 시험

`src/`에서 `go test ./cmd/netproxy`가 시험한다. 메아리 서버, 중계 프로그램, 보내는 쪽이 한 프로세스에 있다. 이 프로세스를 CPU 네 개(`taskset -c 8,9,10,11`)에 고정해 측정했다. 값은 설정한 왕복 지연과의 차이다.

| 왕복 지연 | 부하 | 중앙값 차이 | 99번째 백분위수(p99) 차이 | 기준 |
| --- | --- | --- | --- | --- |
| 5 ms | 초당 200패킷 | +0.150 ms | +0.201 ms | 중앙값 0.3 ms, p99 1 ms 안 |
| 20 ms | 초당 200패킷 | +0.133 ms | +0.171 ms | 같음 |
| 100 ms | 초당 200패킷 | +0.135 ms | +0.168 ms | 같음 |

기준 안에 든다. 패킷 600개씩 한 번 측정한 값이다.

손실 2%를 한 방향에 넣고 패킷 20,000개를 초당 4,000개로 보냈다. 실제 손실률은 앞 방향 2.110%, 뒤 방향 2.110%였다. 기준 1.5~2.5% 안이다. 두 방향의 값이 같은 것은 씨앗이 같기 때문이다.

부하가 있을 때(왕복 20 ms)의 값은 다음과 같다. 패킷을 3초 동안 보냈다.

| 부하 | 보낸 패킷 | 돌아온 패킷 | 중앙값 차이 | p99 차이 | 최댓값 차이 |
| --- | --- | --- | --- | --- | --- |
| 초당 1,000 | 3,000 | 3,000 | +0.119 ms | +0.136 ms | +1.854 ms |
| 초당 5,000 | 15,000 | 15,000 | +0.141 ms | +2.993 ms | +6.420 ms |
| 초당 20,000 | 60,000 | 60,000 | +0.213 ms | +2.965 ms | +6.650 ms |

중앙값은 부하와 상관없이 0.2 ms 안이다. p99는 초당 5,000패킷부터 흔들린다. 같은 시험을 한 번 더 돌렸을 때 초당 5,000패킷의 p99 차이는 +0.165 ms였다. 두 번 사이에 차이가 크다. 이 시험은 보내는 쪽, 메아리 서버, 중계가 CPU 네 개를 나눠 쓰므로 부하가 클수록 서로 방해한다. 실제 측정에서 중계는 전용 코어에 둔다. 이 시험의 p99는 상한으로만 읽는다. 초당 수천 패킷 이상을 지나는 조건은 먼저 중계의 지연을 확인한 뒤에 쓴다.

TCP 중계(왕복 20 ms)는 연결 맺기와 첫 교환의 중앙값이 40.216 ms(왕복 두 번)였다. 이후 교환은 20.149 ms(왕복 한 번)였다.

## 7. 검증: Docker로 측정한 값과의 비교

Docker로 측정한 기존 값과 같은 조건을 돌렸다. 연결 시간 T_hs의 중앙값 차이가 1.5 ms 안이면 통과다. client 왕복은 모두 20 ms이고 연결은 하나씩 열며 손실은 없다. 정책은 fastest이고 signer 연결은 QUIC 4개(`quic4`)다. 조건마다 200회다. `experiments/local/validate.py`가 실행하고 표를 만든다. 측정은 2026-12-01에 했다.

| # | 조건 | Docker (ms) | 로컬 (ms) | 차이 (ms) | 성공 | 판정 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | quic-go, 키를 서버에 둠, client 왕복 20 ms | 21.0 | 21.7 | +0.74 | 200/200 | 통과 |
| 2 | quic-go, 원격 Ed25519 (1,1), signer 왕복 5 ms | 26.2 | 27.3 | +1.05 | 200/200 | 통과 |
| 3 | quic-go, FROST (3,5) nonce 미리 받음, signer 왕복 5 ms | 26.6 | 27.6 | +1.01 | 200/200 | 통과 |
| 4 | quic-go, threshold RSA (3,5), signer 왕복 5 ms | 31.4 | 32.0 | +0.63 | 200/200 | 통과 |
| 5 | aioquic, FROST (3,5) nonce 미리 받음, signer 왕복 5 ms | 27.3 | 28.2 | +0.92 | 200/200 | 통과 |
| 6 | quiche, FROST (3,5) nonce 미리 받음, signer 왕복 5 ms | 26.4 | 26.8 | +0.44 | 200/200 | 통과 |
| 7 | s2n-quic, FROST (3,5) nonce 미리 받음, signer 왕복 5 ms | 26.6 | 27.3 | +0.70 | 200/200 | 통과 |

손실 조건은 FROST (3,5), signer 왕복 5/5/20/20/80 ms, signer 쪽 손실 2%, fastest, 1,000회다. 서명 지연 D_sign을 `signbench`로 측정했다. 기준은 99번째 백분위수(p99)가 60~85 ms 안이다.

| 조건 | Docker 중앙값 / p99 (ms) | 로컬 중앙값 / p99 (ms) | 판정 |
| --- | --- | --- | --- |
| 8. 서명 지연, 손실 2% | 20.6 / 70.7 ± 2.0 | 20.7 / 77.9 | 통과 |

같은 조건을 서버를 거쳐 한 번 더 돌렸다. 서버가 기록한 서명 지연은 중앙값 20.8 ms, p99 69.2 ms였다(1,000회 모두 성공). 한 번씩만 측정했다. 손실은 무작위이므로 p99는 실행마다 달라진다. `signbench`의 p99는 Docker 값(70.7)보다 7.2 ms 길고, 서버를 거친 p99는 1.5 ms 짧다. 둘 다 기준 안이다.

다음 두 조건은 Docker로 측정한 값이 없다. 값만 적는다. 연결 시간의 중앙값이다.

| # | 조건 | 로컬 (ms) | 성공 |
| --- | --- | --- | --- |
| 9 | quic-go, 키를 서버에 둠, Ed25519 인증서, client 왕복 20 ms | 21.5 | 200/200 |
| 10 | quic-go, 키를 서버에 둠, RSA 2048비트 인증서, client 왕복 20 ms | 22.0 | 200/200 |

통과하지 못한 조건은 없다. 그러나 일곱 조건 모두 로컬이 Docker보다 0.44~1.05 ms 길다. 방향이 같다. 원인은 일부만 확인했다.

- 지연 0 ms에서 quic-go의 연결 시간 중앙값은 중계 없이 직접 연결하면 0.967 ms, 중계를 거치면 1.204 ms였다. 중계가 0.24 ms를 더한다.
- 메아리 시험에서 중계 한 번(왕복)이 0.13~0.15 ms를 더했다.
- 이 둘을 더해도 조건 1의 차이 0.74 ms가 다 설명되지는 않는다. 나머지는 조사하지 않았다. Docker 측정 때의 서버 상태가 달랐을 수도 있다. 확인하지 못했다.

## 8. 구현체별 확인

네 구현체 모두 빌드했고, 짧은 시험(`inject`와 FROST (3,5) `sign handshake`)에서 연결이 됐다. 서버가 coordinator 데몬을 거치는 경로는 위 검증의 조건 5~7이 확인한다.

인증서 종류별로 서버가 키를 가지는 경우(`inject --cert-kind`)를 시험했다. 서버 코드는 고치지 않았다.

| 서버 | p256 | ed25519 | rsa |
| --- | --- | --- | --- |
| quic-go | 된다 | 된다 | 된다 |
| aioquic | 된다 | 시작하지 못한다 | 시작하지 못한다 |
| quiche | 된다 | 연결이 모두 실패한다 | 연결이 모두 실패한다 |
| s2n-quic | 된다 | 시작하지 못한다 | 된다 |

원인은 서버 소스에 있다.

- aioquic: `server.py`가 키를 읽은 뒤 타원곡선 키가 아니면 `only EC private keys are supported`로 끝낸다.
- quiche: 키를 쓰는 함수가 `ECDSA_SECP256R1_SHA256`이 아닌 서명 알고리즘이면 실패를 돌려준다. 서버는 뜨지만 client가 `INTERNAL_ERROR (remote)`를 받는다.
- s2n-quic: 키를 읽는 곳이 `neither a P-256 nor an RSA key`로 끝낸다. Ed25519는 데몬을 거칠 때만 rustls로 처리한다.

세 서버는 키를 쪼갠 구성(`sign handshake`)에서는 Ed25519와 RSA 인증서로 서명을 데몬에서 받으므로 문제가 없다. `run_local.py inject`는 안 되는 조합을 시작 전에 오류로 막는다. 일부러 돌려서 실패를 기록하려면 `--allow-unsupported-cert`를 준다.

signer 9대 시험은 FROST (3,9) nonce 미리 받음, fastest, signer 왕복 224/162.5/222.5/176/166.5/162/72/68/2 ms, client 왕복 20 ms, 50회로 했다. 아홉 대가 모두 떴다. 연결 시간 중앙값은 93.84 ms였다. 같은 조건의 threshold RSA (3,9)는 97.91 ms였다. 가장 가까운 signer 세 대의 왕복 중 가장 긴 값이 72 ms이므로, 계산값은 20 + 72 = 92 ms다. 측정값은 계산값보다 1.84 ms 길다(FROST).

## 9. `tc netem`과 다른 점, 한계

- 중계 프로그램이 패킷을 받아서 다시 보낸다. 패킷마다 사용자 영역을 한 번 거친다. 왕복 한 번에 0.13~0.15 ms가 더해진다(위 시험). 검증에서 연결 시간은 Docker 값보다 0.44~1.05 ms 길게 나왔다. 이 차이가 모두 중계 때문인지는 확인하지 못했다(7절). 지연이 작은 조건(왕복 2 ms 이하)에서는 이 값이 상대적으로 크다.
- 부하가 클수록(초당 5,000패킷 이상) 지연의 p99가 흔들린다. 중계에는 전용 코어를 둔다. 한 코어가 많은 링크를 나눠 맡으면 서로 영향을 준다.
- 손실은 패킷마다 서로 독립이다. `netem`의 기본 손실과 같지만 연속 손실(burst)은 넣지 못한다.
- 지연의 흔들림(jitter)은 넣지 못한다. `--signer-jitter-pct`가 0이 아니면 오류를 낸다.
- 지연은 방향마다 R/2다. Docker는 signer 쪽 방향에만 R을 넣었다. 왕복은 같다. 한 방향만 보는 측정(예: 패킷 한 개의 편도 시간)은 다르다.
- 대역폭 제한, 패킷 순서 바꾸기, 중복은 넣지 못한다.
- 모든 프로세스가 같은 커널의 loopback을 쓴다. 가상 이더넷 장치를 거치지 않으므로 Docker보다 경로가 짧다. 이 차이는 따로 측정하지 않았다.
- TCP와 TLS signer 연결에는 손실을 넣지 못한다. 연결의 첫 바이트에 왕복 한 번을 더 붙여서 TCP 연결 맺기를 흉내 낸다. client의 `connect`가 끝나는 시각은 실제 경로보다 이르다.
- 한 서버에서 여러 측정을 동시에 돌리면 서로 영향을 준다. 기본 CPU 배치는 한 번에 한 실행만 가정한다.
- 이 환경은 CPU 배치를 이 서버(16코어 32스레드)에 맞췄다. 다른 서버에서는 CPU 옵션을 직접 줘야 한다.

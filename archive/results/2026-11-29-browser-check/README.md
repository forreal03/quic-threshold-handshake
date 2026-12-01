# 브라우저 TLS 스택의 연결 확인

측정일은 2026년 11월 29일이다. threshold signer가 만든 서명으로 handshake를 마치는 서버에 브라우저가 쓰는 TLS 스택이 연결되는지 확인했다. 지연을 재는 측정이 아니며 연결의 성공 여부만 본다.

## 방법

- 실행 위치는 macOS 26.7.2 한 대이고 모든 process가 loopback으로 통신한다. netem과 container는 쓰지 않았다.
- `server.go`는 인증서의 key를 `tsig.Coordinator`로 두고 같은 port에서 TLS 1.3(TCP, HTTP/2)과 QUIC(HTTP/3)을 함께 받는다. 인증서는 실행할 때 만든 시험용 CA가 `localhost` 이름으로 발급한다. 서명 요청마다 `threshold-sign` 줄을 남긴다.
- signer는 5개이고 구성은 (3, 5)다. threshold RSA는 first 정책, FROST는 precomputation과 hedge 정책을 썼다. signer 연결은 signer당 QUIC 연결 4개다.
- client는 세 가지다. OpenSSL 4.1.0 `s_client`는 대조군이다. `apple_client.swift`는 URLSession(CFNetwork)으로 요청하며 시험용 CA만 anchor로 두고 인증서를 검증한다. Safari는 같은 네트워크 스택을 쓴다. Chromium 계열 브라우저(Chrome/156)는 인증서 오류를 무시하도록 설정하고 page를 열었다.
- `server.go`는 `harness/cmd/` 아래에 두고 build한다. HTTP/3 package가 `go.mod`에 없으므로 `go.mod`와 `go.sum`의 사본에 `github.com/quic-go/quic-go/http3`을 더한 뒤 `go build -modfile`로 build했다.

## 결과

| client | 전송 | threshold RSA (3, 5) | FROST (3, 5), Ed25519 |
| --- | --- | --- | --- |
| OpenSSL 4.1.0 | TLS 1.3(TCP) | 연결됨, `rsa_pss_rsae_sha256` | 연결됨, `ed25519` |
| OpenSSL 4.1.0 | QUIC | 연결됨, `rsa_pss_rsae_sha256` | 연결됨, `ed25519` |
| URLSession(CFNetwork) | TLS 1.3(TCP) | HTTP 200, HTTP/2, 인증서 검증 통과 | 실패, NSURLErrorDomain -1200 |
| URLSession(CFNetwork) | QUIC | HTTP 200, HTTP/3, 인증서 검증 통과 | 실패, NSURLErrorDomain -1200 |
| Chromium 계열(Chrome/156) | TLS 1.3(TCP) | 응답을 받음, HTTP/2 | 실패, `ERR_SSL_VERSION_OR_CIPHER_MISMATCH` |

- FROST 서버의 log에는 실패한 연결마다 "peer doesn't support any of the certificate's signature algorithms"가 남았다. client가 ClientHello에 `ed25519`를 넣지 않았다는 뜻이다.
- threshold RSA 서버의 log에는 서명 요청 11개가 남았고 모두 `*rsa.PSSOptions`였다. 서명에 걸린 시간은 2.9~7.1 ms다. loopback에서 잰 값이므로 다른 문서의 지연과 비교하지 않는다.
- Chromium 계열 브라우저는 응답의 `Alt-Svc`를 받은 뒤에도 HTTP/2로 남았다. 이 브라우저의 QUIC 연결은 확인하지 못했다.

## 파일

| 파일 | 내용 |
| --- | --- |
| `server.go` | 시험용 서버 |
| `apple_client.swift` | URLSession client |
| `clients.txt` | OpenSSL과 URLSession의 출력 |
| `chromium.txt` | Chromium 계열 브라우저에서 읽은 응답과 오류. 서버를 띄운 뒤 두 번째로 연 결과이며 threshold RSA 쪽은 앞서 맺은 연결을 다시 썼다. 첫 연결의 handshake는 `server-rsa.log`의 요청 기록에 있다. |
| `server-rsa.log`, `server-frost.log` | 두 서버의 log |

## 한계

- Safari와 Chrome을 직접 띄워 확인한 것이 아니다. Safari가 쓰는 네트워크 스택과 Chromium 계열의 다른 브라우저로 확인했다.
- 인증서는 시험용 CA가 발급했다. 공개 CA가 threshold key의 인증서를 발급하는 절차는 확인하지 않았다.
- threshold ECDSA는 확인하지 않았다.

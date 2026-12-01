// Throwaway check: serve HTTPS (TLS 1.3 over TCP) and HTTP/3 (QUIC) with a
// certificate whose key is a tsig.Coordinator, so that browser TLS stacks can
// be pointed at it. The leaf is issued by a throwaway local CA for localhost.
package main

import (
	"crypto"
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/rand"
	"crypto/sha256"
	"crypto/tls"
	"crypto/x509"
	"crypto/x509/pkix"
	"encoding/base64"
	"encoding/pem"
	"flag"
	"fmt"
	"io"
	"log"
	"math/big"
	"net"
	"net/http"
	"os"
	"path/filepath"
	"sync/atomic"
	"time"

	"github.com/quic-go/quic-go/http3"

	"github.com/FMsongX2/quic-threshold-handshake/harness/internal/coordd"
)

type loggedSigner struct {
	crypto.Signer
	count *atomic.Int64
}

func (s loggedSigner) Sign(r io.Reader, digest []byte, opts crypto.SignerOpts) ([]byte, error) {
	start := time.Now()
	sig, err := s.Signer.Sign(r, digest, opts)
	log.Printf("threshold-sign n=%d opts=%T ms=%.2f err=%v", s.count.Add(1), opts, float64(time.Since(start).Microseconds())/1000, err)
	return sig, err
}

func main() {
	listen := flag.String("listen", "127.0.0.1:8443", "TCP and UDP listen address")
	out := flag.String("out", "", "directory for ca.pem and spki.txt")
	coordFlags := coordd.RegisterCoordinatorFlags(flag.CommandLine)
	flag.Parse()

	coordinator, err := coordFlags.Coordinator()
	if err != nil {
		log.Fatal(err)
	}

	caKey, err := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	if err != nil {
		log.Fatal(err)
	}
	caTemplate := &x509.Certificate{
		SerialNumber:          big.NewInt(1),
		Subject:               pkix.Name{CommonName: "qth browser test CA"},
		NotBefore:             time.Now().Add(-time.Hour),
		NotAfter:              time.Now().Add(7 * 24 * time.Hour),
		KeyUsage:              x509.KeyUsageCertSign,
		BasicConstraintsValid: true,
		IsCA:                  true,
	}
	caDER, err := x509.CreateCertificate(rand.Reader, caTemplate, caTemplate, &caKey.PublicKey, caKey)
	if err != nil {
		log.Fatal(err)
	}
	caCert, _ := x509.ParseCertificate(caDER)
	leafTemplate := &x509.Certificate{
		SerialNumber: big.NewInt(2),
		Subject:      pkix.Name{CommonName: "localhost"},
		DNSNames:     []string{"localhost"},
		IPAddresses:  []net.IP{net.ParseIP("127.0.0.1")},
		NotBefore:    time.Now().Add(-time.Hour),
		NotAfter:     time.Now().Add(7 * 24 * time.Hour),
		KeyUsage:     x509.KeyUsageDigitalSignature,
		ExtKeyUsage:  []x509.ExtKeyUsage{x509.ExtKeyUsageServerAuth},
	}
	leafDER, err := x509.CreateCertificate(rand.Reader, leafTemplate, caCert, coordinator.Public(), caKey)
	if err != nil {
		log.Fatal(err)
	}
	leaf, _ := x509.ParseCertificate(leafDER)
	spki := sha256.Sum256(leaf.RawSubjectPublicKeyInfo)
	if *out != "" {
		caPEM := pem.EncodeToMemory(&pem.Block{Type: "CERTIFICATE", Bytes: caDER})
		if err := os.WriteFile(filepath.Join(*out, "ca.pem"), caPEM, 0o644); err != nil {
			log.Fatal(err)
		}
		if err := os.WriteFile(filepath.Join(*out, "spki.txt"), []byte(base64.StdEncoding.EncodeToString(spki[:])), 0o644); err != nil {
			log.Fatal(err)
		}
	}

	count := new(atomic.Int64)
	cert := coordd.Certificate(leaf, loggedSigner{Signer: coordinator, count: count})
	tlsConf := &tls.Config{Certificates: []tls.Certificate{cert}, MinVersion: tls.VersionTLS13}

	_, port, _ := net.SplitHostPort(*listen)
	handler := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Alt-Svc", fmt.Sprintf(`h3=":%s"; ma=3600`, port))
		w.Header().Set("Cache-Control", "no-store")
		fmt.Fprintf(w, "qth-ok proto=%s key=%s signatures=%d\n", r.Proto, leaf.PublicKeyAlgorithm, count.Load())
		log.Printf("request proto=%s remote=%s ua=%q", r.Proto, r.RemoteAddr, r.UserAgent())
	})

	h3 := &http3.Server{Addr: *listen, TLSConfig: http3.ConfigureTLSConfig(tlsConf.Clone()), Handler: handler}
	go func() { log.Fatal(h3.ListenAndServe()) }()
	tcp := &http.Server{Addr: *listen, TLSConfig: tlsConf, Handler: handler, ErrorLog: log.Default()}
	log.Printf("ready listen=%s key=%s", *listen, leaf.PublicKeyAlgorithm)
	log.Fatal(tcp.ListenAndServeTLS("", ""))
}

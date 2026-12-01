// Command qth-signer holds one key share and answers the coordinator.
package main

import (
	"crypto/tls"
	"encoding/json"
	"flag"
	"log"
	"net"
	"os"
	"os/signal"
	"sync/atomic"
	"syscall"

	"github.com/FMsongX2/quic-threshold-handshake/harness/internal/tsig"
)

func main() {
	sharePath := flag.String("share", "", "share file written by qth-dealer")
	listen := flag.String("listen", ":7000", "TCP listen address")
	tlsListen := flag.String("tls-listen", ":7001", "TCP listen address of the TLS transport; empty disables it")
	quicListen := flag.String("quic-listen", ":7000", "UDP listen address of the QUIC transport; empty disables it")
	replyDelay := flag.Duration("reply-delay", 0, "time every response is held back, standing in for the round trip to this signer")
	statsPath := flag.String("stats", "", "JSON file for the lock accounting of a FROST signer and the CPU time of the process, written on SIGTERM")
	cpuPath := flag.String("cpu-out", "", "JSON file for the CPU time of the process since it started to serve and the requests it answered, written on SIGTERM")
	rsaBlinding := flag.Bool("rsa-blinding", true, "threshold RSA: blind the power of every share; false trades protection against timing attacks on the share for time")
	rsaExp := flag.String("rsa-exp", tsig.RSAExpGo, "threshold RSA: engine of the power, go, openssl or openssl-vartime (the last two need a build with -tags opensslexp)")
	flag.Parse()

	share, err := tsig.LoadShare(*sharePath)
	if err != nil {
		log.Fatal(err)
	}
	signer, err := tsig.NewSignerWithOptions(share, tsig.SignerOptions{NoBlinding: !*rsaBlinding, RSAExp: *rsaExp})
	if err != nil {
		log.Fatal(err)
	}
	signer.ReplyDelay = *replyDelay
	// ready is the CPU time the process used before it started to serve; the
	// CPU file reports what came after.
	var readyUser, readySys atomic.Int64
	if *statsPath != "" || *cpuPath != "" {
		stop := make(chan os.Signal, 1)
		signal.Notify(stop, syscall.SIGTERM, syscall.SIGINT)
		go func() {
			<-stop
			if *statsPath != "" {
				raw, _ := json.MarshalIndent(signer.FrostLockStats(), "", "  ")
				if err := os.WriteFile(*statsPath, append(raw, '\n'), 0o644); err != nil {
					log.Fatal(err)
				}
			}
			if *cpuPath != "" {
				var usage syscall.Rusage
				syscall.Getrusage(syscall.RUSAGE_SELF, &usage)
				raw, _ := json.MarshalIndent(map[string]int64{
					"user_ns": usage.Utime.Nano() - readyUser.Load(), "sys_ns": usage.Stime.Nano() - readySys.Load(),
					"requests": signer.Served(),
				}, "", "  ")
				if err := os.WriteFile(*cpuPath, append(raw, '\n'), 0o644); err != nil {
					log.Fatal(err)
				}
			}
			os.Exit(0)
		}()
	}
	tlsConf, err := tsig.NewSignerTLS()
	if err != nil {
		log.Fatal(err)
	}
	ln, err := net.Listen("tcp", *listen)
	if err != nil {
		log.Fatal(err)
	}
	if *tlsListen != "" {
		secure, err := tls.Listen("tcp", *tlsListen, tlsConf)
		if err != nil {
			log.Fatal(err)
		}
		go func() { log.Fatal(signer.Serve(secure)) }()
	}
	if *quicListen != "" {
		datagrams, err := tsig.ListenQUIC(*quicListen, tlsConf)
		if err != nil {
			log.Fatal(err)
		}
		go func() { log.Fatal(signer.ServeQUIC(datagrams)) }()
	}
	var usage syscall.Rusage
	syscall.Getrusage(syscall.RUSAGE_SELF, &usage)
	readyUser.Store(usage.Utime.Nano())
	readySys.Store(usage.Stime.Nano())
	log.Printf("ready listen=%s tls=%s quic=%s scheme=%s id=%d", *listen, *tlsListen, *quicListen, share.Scheme, share.ID)
	log.Fatal(signer.Serve(ln))
}

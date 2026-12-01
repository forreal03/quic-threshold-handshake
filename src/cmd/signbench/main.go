// Command qth-signbench drives a coordinator without QUIC and records where
// the time of each signature goes. By default it signs one message at a time.
// With -rate it starts signatures at a fixed rate whether or not earlier ones
// finished, and with -burst it starts them in waves.
package main

import (
	"context"
	"crypto/rand"
	"encoding/json"
	"flag"
	"log"
	"os"
	"strings"
	"sync"
	"time"

	"github.com/FMsongX2/quic-threshold-handshake/harness/internal/tsig"
)

// A TLS 1.3 server CertificateVerify signs 64 spaces, a 33-byte context
// string, a zero byte and a SHA-256 transcript hash.
const ed25519MessageSize = 64 + 33 + 1 + 32

// summary holds the totals of a run, which a sampled trace file cannot give.
type summary struct {
	Signatures int `json:"signatures"`
	Failed     int `json:"failed"`
	// BeginUnixNs is when the first measured signature started and
	// LastStartNs how long after it the last one started. With -rate the
	// second value exceeds the planned span when the generator fell behind.
	BeginUnixNs int64 `json:"begin_unix_ns"`
	LastStartNs int64 `json:"last_start_ns"`
	EndUnixNs   int64 `json:"end_unix_ns"`
}

func main() {
	publicPath := flag.String("public", "", "public.json written by qth-dealer")
	signers := flag.String("signers", "", "comma-separated signer addresses in ID order")
	policy := flag.String("policy", tsig.PolicyFixed, "fixed, fastest, first, load or hedge")
	hedgeWidth := flag.Int("hedge-width", 0, "signers engaged by the hedge policy; 0 means all")
	hedgeDelay := flag.Float64("hedge-delay-factor", 0, "start with t signers and widen after this multiple of their expected response time; 0 widens at once")
	hedgeBudget := flag.Float64("hedge-budget", 0, "largest share of signatures that may widen after the delay; 0 means no limit")
	nudgeDelay := flag.Float64("nudge-delay-factor", 0, "ping signers still silent after this multiple of the expected round trip; 0 disables")
	transport := flag.String("transport", tsig.TransportPersistent, "persistent, per-request, tls, tls-per-request, quic, quic-per-request or quic-0rtt")
	conns := flag.Int("signer-conns", 1, "connections per signer of a persistent transport")
	precompute := flag.Bool("precompute", false, "collect FROST commitments or ECDSA presignatures ahead of time")
	commitPool := flag.Int("commit-pool", 0, "precomputed FROST commitments kept per signer; 0 means the default")
	commitBatch := flag.Int("commit-batch", 0, "FROST commitments per refill request; 0 means a quarter of the pool")
	qlogDir := flag.String("signer-qlog", "", "existing directory for qlog files of the QUIC signer connections")
	n := flag.Int("n", 200, "number of measured signatures")
	warmup := flag.Int("warmup", 5, "signatures made one at a time before measuring")
	gap := flag.Duration("gap", 10*time.Millisecond, "pause between signatures, or between waves with -burst")
	rate := flag.Float64("rate", 0, "start signatures at this rate per second whether or not earlier ones finished")
	burst := flag.Int("burst", 0, "start this many signatures at the same instant and wait for all of them before the next wave")
	traceEvery := flag.Int("trace-every", 1, "with -rate, record the trace of every Nth signature; failures are always recorded")
	outPath := flag.String("out", "", "JSON lines output file")
	summaryPath := flag.String("summary", "", "JSON file for the totals of the run")
	flag.Parse()
	if *rate > 0 && *burst > 0 {
		log.Fatal("-rate and -burst are exclusive")
	}

	pub, err := tsig.LoadPublic(*publicPath)
	if err != nil {
		log.Fatal(err)
	}
	coordinator, err := tsig.NewCoordinator(pub, strings.Split(*signers, ","), tsig.Options{
		Policy: *policy, HedgeWidth: *hedgeWidth, HedgeDelayFactor: *hedgeDelay, HedgeBudget: *hedgeBudget,
		NudgeDelayFactor: *nudgeDelay, Transport: *transport, Conns: *conns, Precompute: *precompute,
		CommitPool: *commitPool, CommitBatch: *commitBatch, SignerQlogDir: *qlogDir,
	})
	if err != nil {
		log.Fatal(err)
	}
	out, err := os.Create(*outPath)
	if err != nil {
		log.Fatal(err)
	}
	defer out.Close()
	enc := json.NewEncoder(out)
	log.Print("ready")

	size := 32
	if pub.Scheme == tsig.SchemeFrost || pub.Scheme == tsig.SchemePlainEd25519 {
		size = ed25519MessageSize
	}
	// sign makes one signature and returns its record: the trace, or the
	// error with the time it took. A failed signature is recorded and the
	// run goes on, so that a rare failure does not hide the rest of the cell.
	sign := func() (record any, start time.Time, ok bool) {
		input := make([]byte, size)
		rand.Read(input)
		start = time.Now()
		_, trace, err := coordinator.SignTraced(context.Background(), input)
		if err != nil {
			return map[string]any{
				"error": err.Error(), "start_unix_ns": start.UnixNano(), "total_ns": time.Since(start).Nanoseconds(),
			}, start, false
		}
		return trace, start, true
	}

	for i := range *warmup {
		if record, _, ok := sign(); !ok {
			log.Printf("warmup signature %d: %v", i, record)
		}
		time.Sleep(*gap)
	}

	var mu sync.Mutex
	var done sync.WaitGroup
	total := summary{Signatures: *n}
	// spawn runs one measured signature in its own goroutine and keeps its
	// record when keep is set or the signature failed.
	records := make([]any, *n)
	spawn := func(k int, keep bool, gate <-chan struct{}) {
		done.Add(1)
		go func() {
			defer done.Done()
			if gate != nil {
				<-gate
			}
			record, start, ok := sign()
			mu.Lock()
			defer mu.Unlock()
			if !ok {
				total.Failed++
			}
			if keep || !ok {
				records[k] = record
			}
			if since := start.UnixNano() - total.BeginUnixNs; since > total.LastStartNs {
				total.LastStartNs = since
			}
		}()
	}

	begin := time.Now()
	total.BeginUnixNs = begin.UnixNano()
	switch {
	case *rate > 0:
		interval := time.Duration(float64(time.Second) / *rate)
		for k := range *n {
			time.Sleep(time.Until(begin.Add(time.Duration(k) * interval)))
			spawn(k, k%*traceEvery == 0, nil)
		}
		done.Wait()
	case *burst > 0:
		for k := 0; k < *n; k += *burst {
			gate := make(chan struct{})
			for j := k; j < min(k+*burst, *n); j++ {
				spawn(j, true, gate)
			}
			close(gate)
			done.Wait()
			time.Sleep(*gap)
		}
	default:
		for k := range *n {
			spawn(k, true, nil)
			done.Wait()
			time.Sleep(*gap)
		}
	}
	total.EndUnixNs = time.Now().UnixNano()

	for _, record := range records {
		if record != nil {
			enc.Encode(record)
		}
	}
	if *summaryPath != "" {
		raw, _ := json.MarshalIndent(total, "", "  ")
		if err := os.WriteFile(*summaryPath, append(raw, '\n'), 0o644); err != nil {
			log.Fatal(err)
		}
	}
	if total.Failed > 0 {
		out.Close()
		log.Fatalf("%d signatures failed", total.Failed)
	}
}

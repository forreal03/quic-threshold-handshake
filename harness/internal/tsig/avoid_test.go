package tsig

import (
	"context"
	"crypto"
	"crypto/ed25519"
	"crypto/rsa"
	"crypto/sha256"
	"encoding/hex"
	"net"
	"sync"
	"sync/atomic"
	"testing"
	"time"
)

// blackhole forwards TCP connections to a signer. While drop is set it reads
// and discards what either side sends, as a host that stopped would.
type blackhole struct {
	addr string
	drop atomic.Bool
}

func newBlackhole(t *testing.T, target string) *blackhole {
	t.Helper()
	ln, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { ln.Close() })
	b := &blackhole{addr: ln.Addr().String()}
	go func() {
		for {
			front, err := ln.Accept()
			if err != nil {
				return
			}
			back, err := net.Dial("tcp", target)
			if err != nil {
				front.Close()
				continue
			}
			pipe := func(dst, src net.Conn) {
				defer dst.Close()
				defer src.Close()
				buf := make([]byte, 64<<10)
				for {
					n, err := src.Read(buf)
					if n > 0 && !b.drop.Load() {
						if _, werr := dst.Write(buf[:n]); werr != nil {
							return
						}
					}
					if err != nil {
						return
					}
				}
			}
			go pipe(back, front)
			go pipe(front, back)
		}
	}()
	return b
}

// startStallable runs one signer per share behind a blackhole. delays orders
// the signers by RTT: signer i answers delays[i] late.
func startStallable(t *testing.T, scheme string, threshold int, delays []time.Duration, wrap func(i int, s *Signer)) (*Public, []string, []*blackhole) {
	t.Helper()
	pub, shares := deal(t, scheme, threshold, len(delays))
	var addrs []string
	var holes []*blackhole
	for i, share := range shares {
		signer, err := NewSigner(share)
		if err != nil {
			t.Fatal(err)
		}
		signer.ReplyDelay = delays[i]
		if wrap != nil {
			wrap(i, signer)
		}
		ln, err := net.Listen("tcp", "127.0.0.1:0")
		if err != nil {
			t.Fatal(err)
		}
		t.Cleanup(func() { ln.Close() })
		go signer.Serve(ln)
		hole := newBlackhole(t, ln.Addr().String())
		holes = append(holes, hole)
		addrs = append(addrs, hole.addr)
	}
	return pub, addrs, holes
}

var stallDelays = []time.Duration{0, 2 * time.Millisecond, 25 * time.Millisecond, 25 * time.Millisecond}

func waitUnbenched(t *testing.T, p *peer) {
	t.Helper()
	deadline := time.Now().Add(5 * time.Second)
	for p.isBenched() {
		if time.Now().After(deadline) {
			t.Fatal("the probe did not bring the signer back")
		}
		time.Sleep(10 * time.Millisecond)
	}
}

func signAndCheck(t *testing.T, c *Coordinator, i int) *Trace {
	t.Helper()
	switch public := c.Public().(type) {
	case ed25519.PublicKey:
		message := []byte{byte(i), 'm'}
		signature, trace, err := c.SignTraced(context.Background(), message)
		if err != nil {
			t.Fatalf("signature %d: %v", i, err)
		}
		if !ed25519.Verify(public, message, signature) {
			t.Fatal("Ed25519 signature rejected")
		}
		return trace
	case *rsa.PublicKey:
		digest := sha256.Sum256([]byte{byte(i)})
		signature, trace, err := c.SignTraced(context.Background(), digest[:])
		if err != nil {
			t.Fatalf("signature %d: %v", i, err)
		}
		if err := rsa.VerifyPSS(public, crypto.SHA256, digest[:], signature, pssOptions); err != nil {
			t.Fatal(err)
		}
		return trace
	}
	t.Fatal("unexpected key type")
	return nil
}

// A stopped signer that is the nearest must stop being chosen after
// AvoidMisses late answers, for FROST fastest and delayed hedge and for
// threshold RSA fastest. Every signature on the way must still verify with
// the standard library, and the probe must bring the signer back.
func TestAvoidStalledSigner(t *testing.T) {
	cases := []struct {
		name      string
		scheme    string
		opts      Options
		wantRetry bool
		wantRescu bool
	}{
		{"frost-fastest", SchemeFrost, Options{Policy: PolicyFastest}, true, false},
		{"frost-fastest-precompute", SchemeFrost, Options{Policy: PolicyFastest, Precompute: true, CommitPool: 8}, true, false},
		{"frost-hedge-delayed", SchemeFrost, Options{Policy: PolicyHedge, HedgeWidth: 3, HedgeDelayFactor: 3}, false, false},
		{"rsa-fastest", SchemeRSA, Options{Policy: PolicyFastest}, false, true},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			pub, addrs, holes := startStallable(t, tc.scheme, 2, stallDelays, nil)
			tc.opts.AvoidMisses, tc.opts.AvoidProbe = 2, 50*time.Millisecond
			c, err := NewCoordinator(pub, addrs, tc.opts)
			if err != nil {
				t.Fatal(err)
			}
			// The first RSA signature runs before the coordinator knows how long
			// a share takes, and may count as late.
			signAndCheck(t, c, 99)
			for i := range 3 {
				if trace := signAndCheck(t, c, i); len(trace.Benched) != 0 || trace.Retries != 0 || trace.Rescued {
					t.Fatalf("healthy signature %d avoided something: %+v", i, trace)
				}
			}
			holes[0].drop.Store(true)
			var retries int
			var rescued bool
			for i := range 6 {
				trace := signAndCheck(t, c, 10+i)
				retries += trace.Retries
				rescued = rescued || trace.Rescued
			}
			if !c.peers[0].isBenched() {
				t.Fatal("the stopped signer was not benched")
			}
			if tc.wantRetry && retries == 0 {
				t.Error("no signature started over without the stalled signer")
			}
			if tc.wantRescu && !rescued {
				t.Error("no signature asked one more signer")
			}
			for i := range 3 {
				start := time.Now()
				trace := signAndCheck(t, c, 20+i)
				if len(trace.Benched) != 1 || trace.Benched[0] != 1 || trace.Retries != 0 || trace.Rescued || trace.HedgeFired {
					t.Fatalf("a benched signer was still chosen: %+v", trace)
				}
				if time.Since(start) > time.Second {
					t.Fatalf("signature took %v with the stopped signer benched", time.Since(start))
				}
			}
			holes[0].drop.Store(false)
			waitUnbenched(t, c.peers[0])
			if trace := signAndCheck(t, c, 30); len(trace.Benched) != 0 {
				t.Fatalf("signer 1 is back but still benched: %+v", trace)
			}
		})
	}
}

// With the option off, nothing is counted, benched or retried.
func TestAvoidIsOffByDefault(t *testing.T) {
	pub, addrs, _ := startStallable(t, SchemeFrost, 2, stallDelays, nil)
	c, err := NewCoordinator(pub, addrs, Options{Policy: PolicyFastest})
	if err != nil {
		t.Fatal(err)
	}
	for i := range 5 {
		if trace := signAndCheck(t, c, i); trace.Benched != nil || trace.Retries != 0 {
			t.Fatalf("%+v", trace)
		}
	}
	for _, p := range c.peers {
		if p.misses != 0 || p.benched {
			t.Fatalf("signer %d counted misses without the option", p.id)
		}
	}
}

func TestAvoidNeedsASupportedPolicy(t *testing.T) {
	pub, addrs, _ := startStallable(t, SchemeFrost, 2, stallDelays[:3], nil)
	for _, opts := range []Options{
		{Policy: PolicyFixed, AvoidMisses: 2},
		{Policy: PolicyHedge, AvoidMisses: 2},
		{Policy: PolicyFastest, AvoidMisses: -1},
	} {
		if _, err := NewCoordinator(pub, addrs, opts); err == nil {
			t.Errorf("%+v accepted", opts)
		}
	}
}

// A nonce signs once. Every commitment a signer receives in a sign request
// must belong to one commitment list: if two sessions shared a commitment,
// two signatures would share a nonce. The check covers sessions of a hedge,
// the commitments of a precomputed pool and a signature that starts over.
func TestFrostCommitmentsBelongToOneSession(t *testing.T) {
	var mu sync.Mutex
	listOf := map[string]string{}
	var reused []string
	wrap := func(_ int, s *Signer) {
		inner := s.handle
		s.handle = func(op Op, payload []byte) ([]byte, error) {
			if op == OpFrostSign {
				_, lists, err := decodeFrostSign(payload)
				if err == nil {
					mu.Lock()
					for _, list := range lists {
						whole := hex.EncodeToString(list.Encode())
						for _, commitment := range list {
							key := hex.EncodeToString(commitment.Encode())
							if previous, ok := listOf[key]; ok && previous != whole {
								reused = append(reused, key)
							}
							listOf[key] = whole
						}
					}
					mu.Unlock()
				}
			}
			return inner(op, payload)
		}
	}
	cases := []Options{
		{Policy: PolicyHedge, HedgeWidth: 4},
		{Policy: PolicyHedge, HedgeWidth: 3, Precompute: true, CommitPool: 8},
		{Policy: PolicyHedge, HedgeWidth: 3, HedgeDelayFactor: 0.01, Precompute: true, CommitPool: 8},
		{Policy: PolicyFastest, Precompute: true, CommitPool: 8},
		{Policy: PolicyFastest, Precompute: true, CommitPool: 8, AvoidMisses: 2},
	}
	for _, opts := range cases {
		pub, addrs, holes := startStallable(t, SchemeFrost, 2, stallDelays, wrap)
		c, err := NewCoordinator(pub, addrs, opts)
		if err != nil {
			t.Fatal(err)
		}
		for i := range 40 {
			if i == 20 && opts.AvoidMisses > 0 {
				holes[0].drop.Store(true)
			}
			signAndCheck(t, c, i)
		}
		if opts.AvoidMisses > 0 && !c.peers[0].isBenched() {
			t.Fatal("the stopped signer was not benched")
		}
	}
	if len(reused) > 0 {
		t.Fatalf("%d commitments appeared in more than one commitment list", len(reused))
	}
	if len(listOf) < 100 {
		t.Fatalf("only %d commitments observed; the hook did not see the sign requests", len(listOf))
	}
}
